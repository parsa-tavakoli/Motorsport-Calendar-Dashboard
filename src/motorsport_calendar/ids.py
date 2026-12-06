"""Deterministic event identifiers.

Why deterministic? Ingestion runs repeatedly and must *upsert* the same session rather than
create duplicates; the frontend can also keep stable references (e.g. URLs, toggles).

Why ``session_key`` and not ``session_type``? Some sessions share a type within one round:
MotoGP has Q1 and Q2, both ``qualifying``. The key is the source's own session code,
lower-cased (``q1``, ``q2``, ``fp1``, ``race``...), which is unique within a round.

Why truncated SHA-1? It is not used for security, only as a compact, uniform key.
16 hex chars = 64 bits, so the collision probability for a few thousand rows is ~1e-13.
"""

from __future__ import annotations

import hashlib

ID_LENGTH = 16


def make_event_id(series: str, season: int, round_: int, session_key: str) -> str:
    """Return a stable id for one session, e.g. ``make_event_id("f1", 2026, 13, "race")``."""
    if not series or not session_key:
        raise ValueError("series and session_key must be non-empty")
    canonical = f"{series.strip().lower()}|{season}|{round_}|{session_key.strip().lower()}"
    return hashlib.sha1(canonical.encode("utf-8")).hexdigest()[:ID_LENGTH]
