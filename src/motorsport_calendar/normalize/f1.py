"""Jolpica-F1 raw schedule → Events.

Raw race shape (abridged)::

    {"season": "2026", "round": "2", "raceName": "Chinese Grand Prix",
     "Circuit": {"circuitName": "...", "Location": {"locality": "Shanghai", "country": "China"}},
     "date": "2026-03-15", "time": "07:00:00Z",              # the race itself
     "FirstPractice": {"date": "...", "time": "...Z"},
     "SprintQualifying": {...}, "Sprint": {...}, "Qualifying": {...}}

Notes:
* Session keys present vary per weekend (sprint weekends have no FP2/FP3).
* Times are UTC (``Z``). Older/TBC entries may have a date but no time; those become
  ``all_day`` events rather than being dropped or given a fake time.
* Jolpica gives no end times and no session status.
* Any *unknown* session-like key (a dict with a ``date``) is kept as ``OTHER`` so that a new
  format added upstream shows up in the calendar instead of silently disappearing.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

from ..connectors.base import RawSnapshot
from ..models import Event, SessionType
from ..timeutil import combine_utc, date_marker_utc

# Jolpica key → (our session type, stable session_key used in the event id).
SESSION_KEYS: dict[str, tuple[SessionType, str]] = {
    "FirstPractice": (SessionType.FP1, "fp1"),
    "SecondPractice": (SessionType.FP2, "fp2"),
    "ThirdPractice": (SessionType.FP3, "fp3"),
    "SprintQualifying": (SessionType.SPRINT_QUALIFYING, "sprint_qualifying"),
    "SprintShootout": (SessionType.SPRINT_QUALIFYING, "sprint_qualifying"),  # 2023 name
    "Sprint": (SessionType.SPRINT, "sprint"),
    "Qualifying": (SessionType.QUALIFYING, "qualifying"),
}

# Keys of a race object that are never sessions.
_NON_SESSION_KEYS = {"Circuit"}


def normalize_f1(snapshot: RawSnapshot, *, ingested_at: datetime) -> list[Event]:
    events: list[Event] = []
    for response in snapshot.responses:
        updated_at = _last_modified(response.headers)
        for race in response.body["MRData"]["RaceTable"]["Races"]:
            events.extend(_race_events(race, snapshot, updated_at, ingested_at))
    return events


def _race_events(
    race: dict[str, Any],
    snapshot: RawSnapshot,
    updated_at: datetime | None,
    ingested_at: datetime,
) -> Iterator[Event]:
    circuit = race.get("Circuit") or {}
    location = circuit.get("Location") or {}
    common: dict[str, Any] = {
        "series": snapshot.series,
        "season": int(race["season"]),
        "round": int(race["round"]),
        "event_name": race["raceName"],
        "circuit_name": circuit.get("circuitName"),
        "country": location.get("country"),
        "city": location.get("locality"),
        "source": snapshot.source,
        "source_updated_at": updated_at,
        "ingested_at": ingested_at,
    }

    for key, value in race.items():
        if key in _NON_SESSION_KEYS or not isinstance(value, dict) or "date" not in value:
            continue
        session_type, session_key = SESSION_KEYS.get(key, (SessionType.OTHER, _snake(key)))
        yield Event(
            **common,
            session_type=session_type,
            session_key=session_key,
            session_name=_humanize(key),
            **_timing(value["date"], value.get("time")),
        )

    # The race itself lives on the top-level object, not in a nested dict.
    yield Event(
        **common,
        session_type=SessionType.RACE,
        session_key="race",
        session_name="Race",
        **_timing(race["date"], race.get("time")),
    )


def _timing(day: str, clock: str | None) -> dict[str, Any]:
    if clock:
        return {"start_utc": combine_utc(day, clock), "all_day": False}
    return {"start_utc": date_marker_utc(day), "all_day": True}


def _last_modified(headers: dict[str, str]) -> datetime | None:
    value = headers.get("last-modified")
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None


_CAMEL = re.compile(r"(?<!^)(?=[A-Z])")


def _humanize(key: str) -> str:
    """``SprintQualifying`` → ``Sprint Qualifying``."""
    return _CAMEL.sub(" ", key)


def _snake(key: str) -> str:
    """``SprintQualifying`` → ``sprint_qualifying``."""
    return _CAMEL.sub("_", key).lower()
