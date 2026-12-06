"""Formula 1 via the Jolpica-F1 API (Ergast-compatible).

Endpoint: ``GET {base_url}/{season}.json?limit=100&offset=N`` → ``MRData.RaceTable.Races``.
One request per season covers the whole calendar (23-24 races), so a run costs ~1 call per
season. The response is paginated (``total``/``limit``/``offset``), and we follow it
defensively in case a season ever exceeds the page size.
Rate limits (2026): 4 req/s burst, 500 req/hour unauthenticated. See docs/sources.md.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import HttpUrl

from ..models import Event
from ..normalize.f1 import normalize_f1
from ..timeutil import utcnow
from .base import BaseConnector, ConnectorOptions, RawSnapshot
from .registry import register

PAGE_SIZE = 100
MAX_PAGES = 5  # hard stop: a season will never have 500 races; guards against a looping API


class F1JolpicaOptions(ConnectorOptions):
    base_url: HttpUrl = HttpUrl("https://api.jolpi.ca/ergast/f1")


@register
class F1JolpicaConnector(BaseConnector[F1JolpicaOptions]):
    name = "f1_jolpica"
    source = "jolpica-f1"
    options_model = F1JolpicaOptions

    def fetch_raw(self, season: int) -> RawSnapshot:
        url = f"{str(self.options.base_url).rstrip('/')}/{season}.json"
        responses = []
        offset = 0
        for _ in range(MAX_PAGES):
            raw = self.http.get_json(url, params={"limit": PAGE_SIZE, "offset": offset})
            responses.append(raw)
            fetched, total = _page_counts(raw.body)
            offset += fetched
            if fetched == 0 or offset >= total:
                break
        return RawSnapshot(
            series=self.series_id,
            season=season,
            source=self.source,
            fetched_at=utcnow(),
            responses=responses,
        )

    def normalize(self, snapshot: RawSnapshot, ingested_at: datetime) -> list[Event]:
        return normalize_f1(snapshot, ingested_at=ingested_at)


def _page_counts(body: Any) -> tuple[int, int]:
    mr = body["MRData"]
    return len(mr["RaceTable"]["Races"]), int(mr["total"])
