"""Time helpers. Parsing is strict; conversion to local time is presentation-only."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(UTC)


def parse_aware(value: str) -> datetime:
    """Parse an ISO-8601 timestamp that MUST carry an offset (``Z``, ``+02:00`` or ``+0200``)."""
    parsed = datetime.fromisoformat(value.strip())
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp has no timezone offset: {value!r}")
    return parsed.astimezone(UTC)


def combine_utc(day: str, clock: str) -> datetime:
    """Combine a date (``2026-03-08``) and a UTC clock time (``04:00:00Z``) into a UTC datetime."""
    return parse_aware(f"{day}T{clock}")


def date_marker_utc(day: str) -> datetime:
    """Midnight UTC of a calendar date, used for date-only (all-day) events."""
    return datetime.combine(date.fromisoformat(day), time.min, tzinfo=UTC)


def to_local(value: datetime, tz: str | ZoneInfo) -> datetime:
    """Convert an aware datetime to the presentation timezone (handles DST via zoneinfo)."""
    if value.tzinfo is None:
        raise ValueError("refusing to convert a naive datetime")
    zone = ZoneInfo(tz) if isinstance(tz, str) else tz
    return value.astimezone(zone)
