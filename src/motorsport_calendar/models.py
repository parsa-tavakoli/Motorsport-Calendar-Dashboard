"""The shared, source-independent Event schema.

Every connector maps its raw data to a list of :class:`Event`. Everything downstream
(validation, storage, API, frontend) only ever sees this model, which is what makes adding a
new series a local change.

Time handling rule: datetimes must be timezone-aware and are *always normalized to UTC* here.
Conversion to the user's timezone happens only in the presentation layer (API/frontend).
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from .ids import make_event_id


class SessionType(StrEnum):
    FP1 = "fp1"
    FP2 = "fp2"
    FP3 = "fp3"
    PRACTICE = "practice"  # non-numbered practice, e.g. MotoGP "Practice" (sets Q1/Q2 split)
    SPRINT_QUALIFYING = "sprint_qualifying"
    SPRINT = "sprint"
    QUALIFYING = "qualifying"
    WARM_UP = "warm_up"
    RACE = "race"
    # Placeholder for a published race weekend whose session times are not out yet.
    WEEKEND = "weekend"
    OTHER = "other"


class SessionStatus(StrEnum):
    """Status *as reported by the source*.

    Sources that don't report a status (e.g. Jolpica) always yield ``SCHEDULED``; whether a
    session is in the past is derived from its time, not stored.
    """

    SCHEDULED = "scheduled"
    FINISHED = "finished"
    CANCELLED = "cancelled"


class Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    series: str = Field(min_length=1)
    season: int = Field(ge=1950, le=2100)
    round: int = Field(ge=0)
    event_name: str = Field(min_length=1)

    session_type: SessionType
    session_key: str = Field(min_length=1, description="Source session code, unique per round")
    session_name: str = Field(min_length=1, description="Original session name from the source")
    status: SessionStatus = SessionStatus.SCHEDULED

    start_utc: AwareDatetime
    end_utc: AwareDatetime | None = None
    # True when only the date is known (no time); start/end are then midnight-UTC date markers.
    all_day: bool = False

    circuit_name: str | None = None
    country: str | None = None
    city: str | None = None

    source: str = Field(min_length=1)
    source_updated_at: AwareDatetime | None = None
    ingested_at: AwareDatetime

    @model_validator(mode="before")
    @classmethod
    def _fill_id(cls, data: Any) -> Any:
        """Derive ``id`` from the natural key when the caller doesn't pass one."""
        if isinstance(data, dict) and not data.get("id"):
            data = {
                **data,
                "id": make_event_id(
                    data["series"], data["season"], data["round"], data["session_key"]
                ),
            }
        return data

    @field_validator("start_utc", "end_utc", "source_updated_at", "ingested_at")
    @classmethod
    def _to_utc(cls, value: datetime | None) -> datetime | None:
        # AwareDatetime already rejects naive datetimes; here we only normalize the offset.
        return value.astimezone(UTC) if value is not None else None

    @field_validator("series", "session_key")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("event_name", "session_name", "circuit_name", "country", "city")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        return value or None

    @model_validator(mode="after")
    def _check_times(self) -> Self:
        if self.end_utc is not None and self.end_utc < self.start_utc:
            raise ValueError("end_utc must not be before start_utc")
        return self
