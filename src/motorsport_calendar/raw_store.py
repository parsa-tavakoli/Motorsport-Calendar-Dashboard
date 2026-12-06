"""Append-only archive of raw API snapshots.

Layout: ``{data_dir}/raw/{series}/{season}/{YYYYMMDDTHHMMSSZ}.json``.
Files are never modified, so any past run can be re-normalized after a mapping fix
(the "keep raw, transform later" ELT practice). Not committed to git.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .connectors.base import RawSnapshot

TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"


class RawStore:
    def __init__(self, data_dir: Path) -> None:
        self.root = Path(data_dir) / "raw"

    def save(self, snapshot: RawSnapshot) -> Path:
        folder = self.root / snapshot.series / str(snapshot.season)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{snapshot.fetched_at.strftime(TIMESTAMP_FORMAT)}.json"
        # Write to a temp file then rename: a crash never leaves a half-written snapshot.
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(snapshot.to_dict(), fh, ensure_ascii=False, indent=1)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return path

    def load(self, path: Path) -> RawSnapshot:
        with Path(path).open(encoding="utf-8") as fh:
            return RawSnapshot.from_dict(json.load(fh))

    def latest(self, series: str, season: int) -> RawSnapshot | None:
        folder = self.root / series / str(season)
        files = sorted(folder.glob("*.json")) if folder.is_dir() else []
        return self.load(files[-1]) if files else None
