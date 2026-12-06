from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from motorsport_calendar.config import HttpConfig, SeriesConfig
from motorsport_calendar.connectors.base import RawSnapshot
from motorsport_calendar.http import HttpClient, RawResponse

FIXTURES = Path(__file__).parent / "fixtures"
INGESTED_AT = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def load_fixture(relpath: str) -> Any:
    with (FIXTURES / relpath).open(encoding="utf-8") as fh:
        return json.load(fh)


def make_snapshot(
    body: Any,
    *,
    series: str = "f1",
    season: int = 2026,
    source: str = "jolpica-f1",
    headers: dict[str, str] | None = None,
) -> RawSnapshot:
    """Wrap a recorded response body exactly as a connector would after fetching it."""
    fetched = datetime(2026, 12, 7, 11, 59, tzinfo=UTC)
    return RawSnapshot(
        series=series,
        season=season,
        source=source,
        fetched_at=fetched,
        responses=[
            RawResponse(
                url=f"https://example.test/{season}.json",
                status_code=200,
                fetched_at=fetched,
                headers=headers or {},
                body=body,
            )
        ],
    )


@pytest.fixture
def http_config() -> HttpConfig:
    return HttpConfig(
        user_agent="motorsport-calendar-dashboard/test",
        timeout_seconds=5,
        max_retries=2,
        backoff_base_seconds=1.0,
        min_request_interval_seconds=0.0,
    )


@pytest.fixture
def sleeps() -> list[float]:
    return []


@pytest.fixture
def http_client(http_config: HttpConfig, sleeps: list[float]) -> HttpClient:
    # Record sleeps instead of sleeping, so retry/backoff tests are instant.
    client = HttpClient(http_config, sleep=sleeps.append)
    yield client  # type: ignore[misc]
    client.close()


@pytest.fixture
def f1_series_config() -> SeriesConfig:
    return SeriesConfig(
        display_name="Formula 1",
        color="#e10600",
        connector="f1_jolpica",
        options={"base_url": "https://api.jolpi.ca/ergast/f1"},
    )


SnapshotFactory = Callable[..., RawSnapshot]
