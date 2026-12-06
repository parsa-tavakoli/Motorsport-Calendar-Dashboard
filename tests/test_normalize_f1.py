from collections import Counter
from datetime import UTC, datetime
from typing import Any

import pytest

from motorsport_calendar.models import Event, SessionStatus, SessionType
from motorsport_calendar.normalize.f1 import normalize_f1
from tests.conftest import INGESTED_AT, load_fixture, make_snapshot


@pytest.fixture(scope="module")
def events_2026() -> list[Event]:
    snapshot = make_snapshot(
        load_fixture("f1/season_2026.json"),
        headers={"last-modified": "Sun, 06 Dec 2026 23:15:33 GMT"},
    )
    return normalize_f1(snapshot, ingested_at=INGESTED_AT)


def _round(events: list[Event], rnd: int) -> dict[str, Event]:
    return {e.session_key: e for e in events if e.round == rnd}


def _minimal_body(race: dict[str, Any]) -> dict[str, Any]:
    return {"MRData": {"total": "1", "RaceTable": {"season": "2026", "Races": [race]}}}


def _race(**extra: Any) -> dict[str, Any]:
    return {
        "season": "2026",
        "round": "1",
        "raceName": "Test Grand Prix",
        "Circuit": {"circuitName": "Test Ring", "Location": {"locality": "X", "country": "Y"}},
        "date": "2026-03-08",
        "time": "04:00:00Z",
        **extra,
    }


def test_session_counts_for_full_season(events_2026: list[Event]) -> None:
    # Fixture: 23 rounds, 6 of them sprint weekends. Every weekend has 5 sessions incl. race.
    assert len(events_2026) == 23 * 5
    per_type = Counter(e.session_type for e in events_2026)
    assert per_type[SessionType.RACE] == 23
    assert per_type[SessionType.QUALIFYING] == 23
    assert per_type[SessionType.FP1] == 23
    assert per_type[SessionType.SPRINT] == 6
    assert per_type[SessionType.SPRINT_QUALIFYING] == 6
    assert per_type[SessionType.FP2] == per_type[SessionType.FP3] == 17


def test_regular_weekend_mapping(events_2026: list[Event]) -> None:
    italy = _round(events_2026, 13)
    assert set(italy) == {"fp1", "fp2", "fp3", "qualifying", "race"}
    race = italy["race"]
    assert race.event_name == "Italian Grand Prix"
    assert race.series == "f1"
    assert race.season == 2026
    assert race.session_name == "Race"
    assert race.start_utc == datetime(2026, 9, 6, 13, 0, tzinfo=UTC)
    assert race.end_utc is None  # Jolpica provides no end times
    assert race.status is SessionStatus.SCHEDULED
    assert race.all_day is False
    assert race.circuit_name == "Autodromo Nazionale di Monza"
    assert race.city == "Monza"
    assert race.country == "Italy"
    assert race.source == "jolpica-f1"
    assert italy["fp1"].session_name == "First Practice"


def test_sprint_weekend_mapping(events_2026: list[Event]) -> None:
    china = _round(events_2026, 2)
    assert set(china) == {"fp1", "sprint_qualifying", "sprint", "qualifying", "race"}
    assert china["sprint"].start_utc == datetime(2026, 3, 14, 3, 0, tzinfo=UTC)
    assert china["sprint_qualifying"].session_name == "Sprint Qualifying"
    assert china["sprint_qualifying"].session_type is SessionType.SPRINT_QUALIFYING


def test_ids_are_unique_and_metadata_propagated(events_2026: list[Event]) -> None:
    assert len({e.id for e in events_2026}) == len(events_2026)
    assert all(e.start_utc.tzinfo is UTC for e in events_2026)
    assert all(e.ingested_at == INGESTED_AT for e in events_2026)
    assert all(
        e.source_updated_at == datetime(2026, 12, 6, 23, 15, 33, tzinfo=UTC) for e in events_2026
    )


def test_normalization_is_deterministic() -> None:
    body = load_fixture("f1/season_2026.json")
    first = normalize_f1(make_snapshot(body), ingested_at=INGESTED_AT)
    second = normalize_f1(make_snapshot(body), ingested_at=INGESTED_AT)
    assert first == second


def test_unpublished_season_yields_no_events() -> None:
    body = load_fixture("f1/season_2027_empty.json")
    assert normalize_f1(make_snapshot(body, season=2027), ingested_at=INGESTED_AT) == []


def test_missing_time_becomes_all_day_event() -> None:
    race = _race(Qualifying={"date": "2026-03-07"})  # time not yet announced
    race.pop("time")
    events = {
        e.session_key: e
        for e in normalize_f1(make_snapshot(_minimal_body(race)), ingested_at=INGESTED_AT)
    }
    assert events["qualifying"].all_day is True
    assert events["qualifying"].start_utc == datetime(2026, 3, 7, tzinfo=UTC)
    assert events["race"].all_day is True


def test_legacy_sprint_shootout_maps_to_sprint_qualifying() -> None:
    race = _race(SprintShootout={"date": "2026-03-07", "time": "01:00:00Z"})
    events = normalize_f1(make_snapshot(_minimal_body(race)), ingested_at=INGESTED_AT)
    shootout = next(e for e in events if e.session_name == "Sprint Shootout")
    assert shootout.session_type is SessionType.SPRINT_QUALIFYING


def test_unknown_session_key_is_kept_as_other() -> None:
    race = _race(HyperPole={"date": "2026-03-07", "time": "02:00:00Z"})
    events = normalize_f1(make_snapshot(_minimal_body(race)), ingested_at=INGESTED_AT)
    other = next(e for e in events if e.session_type is SessionType.OTHER)
    assert other.session_key == "hyper_pole"
    assert other.session_name == "Hyper Pole"
