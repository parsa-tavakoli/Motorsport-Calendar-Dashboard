"""A small, polite HTTP client shared by all connectors.

Responsibilities, kept in one place so every connector gets them for free:

* descriptive ``User-Agent`` (from config),
* timeouts,
* per-host rate limiting (minimum gap between requests),
* retries with exponential backoff + jitter on transient failures
  (connection errors, timeouts, HTTP 429 and 5xx), honouring ``Retry-After``.

Retries are hand-rolled (~30 lines) rather than pulled from a library so the policy is explicit
and easy to test: ``sleep`` and ``clock`` are injectable, so tests run instantly.
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

from .config import HttpConfig
from .timeutil import utcnow

log = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
# Response headers worth keeping alongside raw payloads (useful for caching/debugging).
KEPT_HEADERS = ("last-modified", "etag", "cache-control", "date", "age")
MAX_BACKOFF_SECONDS = 60.0


class FetchError(RuntimeError):
    """Raised when a request ultimately fails (after retries, or on a non-retryable status)."""


@dataclass(frozen=True)
class RawResponse:
    """One HTTP response, kept *unchanged* (parsed JSON body) plus fetch metadata."""

    url: str
    status_code: int
    fetched_at: datetime
    headers: dict[str, str]
    body: Any

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "status_code": self.status_code,
            "fetched_at": self.fetched_at.isoformat(),
            "headers": self.headers,
            "body": self.body,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RawResponse:
        return cls(
            url=data["url"],
            status_code=data["status_code"],
            fetched_at=datetime.fromisoformat(data["fetched_at"]),
            headers=dict(data["headers"]),
            body=data["body"],
        )


@dataclass
class HttpClient:
    config: HttpConfig
    transport: httpx.BaseTransport | None = None  # injectable for tests
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    _last_request_at: dict[str, float] = field(default_factory=dict, init=False)
    _client: httpx.Client = field(init=False)

    def __post_init__(self) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": self.config.user_agent, "Accept": "application/json"},
            timeout=self.config.timeout_seconds,
            transport=self.transport,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- public API ----------------------------------------------------------------------

    def get_json(self, url: str, params: Mapping[str, str | int] | None = None) -> RawResponse:
        """GET ``url`` and return the parsed JSON body with metadata, retrying transient errors."""
        attempts = self.config.max_retries + 1
        last_error: Exception | None = None

        for attempt in range(1, attempts + 1):
            self._respect_rate_limit(url)
            try:
                response = self._client.get(url, params=params)
            except httpx.TransportError as exc:  # DNS, connect, read timeout, ...
                last_error = exc
                log.warning("GET %s failed (attempt %d/%d): %s", url, attempt, attempts, exc)
            else:
                if response.status_code in RETRYABLE_STATUS:
                    last_error = FetchError(f"HTTP {response.status_code} from {response.url}")
                    log.warning(
                        "GET %s -> %d (attempt %d/%d)",
                        url,
                        response.status_code,
                        attempt,
                        attempts,
                    )
                    if attempt < attempts:
                        self.sleep(self._backoff(attempt, response.headers.get("retry-after")))
                    continue
                if response.is_error:
                    # 4xx other than 429: retrying won't help (bad URL, gone, forbidden).
                    raise FetchError(f"HTTP {response.status_code} from {response.url}")
                return self._to_raw(response)

            if attempt < attempts:
                self.sleep(self._backoff(attempt, None))

        raise FetchError(f"giving up on {url} after {attempts} attempts: {last_error}")

    # -- internals -----------------------------------------------------------------------

    def _respect_rate_limit(self, url: str) -> None:
        host = urlsplit(url).netloc
        gap = self.config.min_request_interval_seconds
        last = self._last_request_at.get(host)
        if last is not None:
            wait = gap - (self.clock() - last)
            if wait > 0:
                self.sleep(wait)
        self._last_request_at[host] = self.clock()

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after is not None:
            try:
                return min(float(retry_after), MAX_BACKOFF_SECONDS)
            except ValueError:
                pass  # HTTP-date form: fall back to exponential backoff
        base = self.config.backoff_base_seconds * (2 ** (attempt - 1))
        # "Full jitter" avoids synchronized retries; capped to keep runs bounded.
        return float(min(MAX_BACKOFF_SECONDS, random.uniform(0, base) + base / 2))

    @staticmethod
    def _to_raw(response: httpx.Response) -> RawResponse:
        try:
            body = response.json()
        except ValueError as exc:
            raise FetchError(f"non-JSON response from {response.url}") from exc
        headers = {k: response.headers[k] for k in KEPT_HEADERS if k in response.headers}
        return RawResponse(
            url=str(response.url),
            status_code=response.status_code,
            fetched_at=utcnow(),
            headers=headers,
            body=body,
        )
