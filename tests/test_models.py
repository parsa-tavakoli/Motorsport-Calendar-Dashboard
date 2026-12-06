from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from pydantic import ValidationError

from motorsport_calendar.ids import make_event_id
from motorsport_calendar.models import Event, SessionStatus, SessionType


def _fields(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "series": "f1",
        "season": 2026,
        "round": 13,
        "event_name": "Italian Grand Prix",
        "session_type": SessionType.RACE,
        "session_key": "race",
        "session_name": "Race",
        "start_utc": datetime(2026, 9, 6, 13, 0, tzinfo=UTC),
        "source": "jolpica-f1",
        "ingested_at": datetime(2026, 12, 7, tzinfo=UTC),
    }
    return base | overrides


def test_id_is_derived_from_natural_key() -> None:
    event = Event(**_fields())
    assert event.id == make_event_id("f1", 2026, 13, "race")
    assert event.status is SessionStatus.SCHEDULED


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Event(**_fields(start_utc=datetime(2026, 9, 6, 13, 0)))  # noqa: DTZ001


def test_offset_datetimes_are_normalized_to_utc() -> None:
    rome_summer = timezone(timedelta(hours=2))
    event = Event(**_fields(start_utc=datetime(2026, 9, 6, 15, 0, tzinfo=rome_summer)))
    assert event.start_utc == datetime(2026, 9, 6, 13, 0, tzinfo=UTC)
    assert event.start_utc.utcoffset() == timedelta(0)


def test_end_before_start_is_rejected() -> None:
    with pytest.raises(ValidationError, match="end_utc"):
        Event(**_fields(end_utc=datetime(2026, 9, 6, 12, 0, tzinfo=UTC)))


def test_text_fields_are_cleaned() -> None:
    event = Event(**_fields(event_name="  GRAND  PRIX OF ITALY ", city="", series="F1"))
    assert event.event_name == "GRAND PRIX OF ITALY"
    assert event.city is None
    assert event.series == "f1"


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Event(**_fields(colour="red"))


def test_events_are_immutable() -> None:
    event = Event(**_fields())
    with pytest.raises(ValidationError):
        event.round = 2  # type: ignore[misc]
