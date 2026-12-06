"""Connector contract: the only thing a new series has to implement.

A connector does two things and nothing else:

1. ``fetch_raw(season)``: talk to the source and return the responses *unchanged*
   (wrapped in a :class:`RawSnapshot`), so they can be archived and re-processed later.
2. ``normalize(snapshot)``: map that raw data to the shared :class:`~..models.Event` schema.
   This must be a pure function of the snapshot (no I/O, no "now"), which is what makes it
   deterministic and trivially testable with recorded fixtures.

Keeping fetch and normalize separate is the classic ELT split: if a mapping bug is found
later, we fix the normalizer and re-run it over the archived raw files, with no re-fetching.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar, Generic, TypeVar

from pydantic import BaseModel, ConfigDict

from ..config import SeriesConfig
from ..http import HttpClient, RawResponse
from ..models import Event


class ConnectorOptions(BaseModel):
    """Base for per-connector ``options`` (validated from config.yaml)."""

    model_config = ConfigDict(extra="forbid", frozen=True)


OptionsT = TypeVar("OptionsT", bound=ConnectorOptions)


@dataclass(frozen=True)
class RawSnapshot:
    """Everything fetched for one (series, season) in one run."""

    series: str
    season: int
    source: str
    fetched_at: datetime
    responses: list[RawResponse] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "series": self.series,
            "season": self.season,
            "source": self.source,
            "fetched_at": self.fetched_at.isoformat(),
            "responses": [r.to_dict() for r in self.responses],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RawSnapshot:
        return cls(
            series=data["series"],
            season=int(data["season"]),
            source=data["source"],
            fetched_at=datetime.fromisoformat(data["fetched_at"]),
            responses=[RawResponse.from_dict(r) for r in data["responses"]],
        )


class BaseConnector(ABC, Generic[OptionsT]):
    #: Registry key referenced by ``connector:`` in config.yaml.
    name: ClassVar[str]
    #: Value stored in ``Event.source`` (identifies the upstream API).
    source: ClassVar[str]
    #: Pydantic model used to validate this connector's ``options``.
    options_model: ClassVar[type[ConnectorOptions]]

    def __init__(self, series_id: str, config: SeriesConfig, http: HttpClient | None) -> None:
        self.series_id = series_id
        self.config = config
        self.options: OptionsT = self.options_model.model_validate(config.options)  # type: ignore[assignment]
        # ``http`` may be None when only normalizing archived snapshots.
        self._http = http

    @property
    def http(self) -> HttpClient:
        if self._http is None:
            raise RuntimeError(f"{self.name}: no HTTP client configured (normalize-only mode)")
        return self._http

    @abstractmethod
    def fetch_raw(self, season: int) -> RawSnapshot:
        """Fetch the season's schedule from the source, unchanged."""

    @abstractmethod
    def normalize(self, snapshot: RawSnapshot, ingested_at: datetime) -> list[Event]:
        """Map a raw snapshot to Events. Must be pure: no network, no clock."""
