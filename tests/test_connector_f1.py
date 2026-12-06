"""F1 connector + HTTP client behaviour, with the network fully mocked by respx."""

from pathlib import Path

import httpx
import pytest
import respx

from motorsport_calendar.config import SeriesConfig
from motorsport_calendar.connectors import available_connectors, build_connector
from motorsport_calendar.http import FetchError, HttpClient
from motorsport_calendar.raw_store import RawStore
from tests.conftest import INGESTED_AT, load_fixture

SEASON_URL = "https://api.jolpi.ca/ergast/f1/2026.json"


def test_f1_connector_is_registered() -> None:
    assert "f1_jolpica" in available_connectors()


def test_unknown_connector_name_fails_clearly(f1_series_config: SeriesConfig) -> None:
    bad = f1_series_config.model_copy(update={"connector": "nope"})
    with pytest.raises(KeyError, match="unknown connector 'nope'"):
        build_connector("f1", bad, None)


def test_invalid_options_are_rejected(f1_series_config: SeriesConfig) -> None:
    bad = f1_series_config.model_copy(update={"options": {"base_url": "x", "typo": 1}})
    with pytest.raises(ValueError):
        build_connector("f1", bad, None)


@respx.mock
def test_fetch_raw_sends_user_agent_and_returns_unchanged_body(
    http_client: HttpClient, f1_series_config: SeriesConfig
) -> None:
    body = load_fixture("f1/season_2026.json")
    route = respx.get(SEASON_URL).mock(
        return_value=httpx.Response(
            200, json=body, headers={"Last-Modified": "Sun, 06 Dec 2026 23:15:33 GMT"}
        )
    )
    connector = build_connector("f1", f1_series_config, http_client)

    snapshot = connector.fetch_raw(2026)

    assert route.call_count == 1  # 23 races < page size → exactly one call
    request = route.calls.last.request
    assert request.headers["user-agent"] == "motorsport-calendar-dashboard/test"
    assert request.url.params["limit"] == "100"
    assert snapshot.series == "f1" and snapshot.season == 2026
    assert snapshot.responses[0].body == body  # stored unchanged
    assert snapshot.responses[0].headers["last-modified"].startswith("Sun, 06 Dec")
    assert len(connector.normalize(snapshot, INGESTED_AT)) == 115


@respx.mock
def test_fetch_raw_follows_pagination(
    http_client: HttpClient, f1_series_config: SeriesConfig
) -> None:
    races = load_fixture("f1/season_2026.json")["MRData"]["RaceTable"]["Races"]

    def page(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params["offset"])
        chunk = races[offset : offset + 20]  # pretend the server caps pages at 20
        return httpx.Response(
            200,
            json={"MRData": {"total": str(len(races)), "RaceTable": {"Races": chunk}}},
        )

    route = respx.get(SEASON_URL).mock(side_effect=page)
    snapshot = build_connector("f1", f1_series_config, http_client).fetch_raw(2026)

    assert route.call_count == 2
    assert sum(len(r.body["MRData"]["RaceTable"]["Races"]) for r in snapshot.responses) == 23


@respx.mock
def test_retries_transient_errors_with_backoff(
    http_client: HttpClient, f1_series_config: SeriesConfig, sleeps: list[float]
) -> None:
    body = load_fixture("f1/season_2027_empty.json")
    route = respx.get("https://api.jolpi.ca/ergast/f1/2027.json").mock(
        side_effect=[
            httpx.ConnectError("boom"),
            httpx.Response(429, headers={"Retry-After": "7"}),
            httpx.Response(200, json=body),
        ]
    )
    snapshot = build_connector("f1", f1_series_config, http_client).fetch_raw(2027)

    assert route.call_count == 3
    assert snapshot.responses[0].body == body
    assert len(sleeps) == 2
    assert sleeps[1] == 7.0  # Retry-After is honoured


@respx.mock
def test_gives_up_after_max_retries(http_client: HttpClient) -> None:
    route = respx.get(SEASON_URL).mock(return_value=httpx.Response(503))
    with pytest.raises(FetchError, match="after 3 attempts"):
        http_client.get_json(SEASON_URL)
    assert route.call_count == 3  # 1 try + max_retries=2


@respx.mock
def test_client_errors_are_not_retried(http_client: HttpClient) -> None:
    route = respx.get(SEASON_URL).mock(return_value=httpx.Response(404))
    with pytest.raises(FetchError, match="404"):
        http_client.get_json(SEASON_URL)
    assert route.call_count == 1


def test_rate_limit_spaces_requests_per_host(http_config, sleeps: list[float]) -> None:  # type: ignore[no-untyped-def]
    now = [100.0]
    cfg = http_config.model_copy(update={"min_request_interval_seconds": 0.5})
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={}))
    with HttpClient(cfg, transport=transport, sleep=sleeps.append, clock=lambda: now[0]) as c:
        c.get_json("https://a.test/1")
        now[0] += 0.1
        c.get_json("https://a.test/2")  # too soon for the same host → waits
        c.get_json("https://b.test/1")  # different host → no wait
    assert sleeps == [pytest.approx(0.4)]


@respx.mock
def test_raw_store_round_trip(
    tmp_path: Path, http_client: HttpClient, f1_series_config: SeriesConfig
) -> None:
    respx.get(SEASON_URL).mock(
        return_value=httpx.Response(200, json=load_fixture("f1/season_2026.json"))
    )
    connector = build_connector("f1", f1_series_config, http_client)
    snapshot = connector.fetch_raw(2026)

    store = RawStore(tmp_path)
    path = store.save(snapshot)

    assert path.parent == tmp_path / "raw" / "f1" / "2026"
    reloaded = store.latest("f1", 2026)
    assert reloaded == snapshot
    # Re-processing from the archive gives the same events as processing the live fetch.
    assert connector.normalize(reloaded, INGESTED_AT) == connector.normalize(snapshot, INGESTED_AT)
