"""Typed application config loaded from ``config.yaml``.

The YAML file is parsed into pydantic models so a typo (e.g. a bad colour or an unknown
timezone) fails loudly at startup instead of surfacing as a weird bug at runtime.
Connector-specific ``options`` stay a plain dict here; each connector validates them with its
own ``Options`` model, so this module never needs to know about individual sources.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

CONFIG_ENV_VAR = "MSC_CONFIG"
DEFAULT_CONFIG_PATH = Path("config.yaml")


class _Strict(BaseModel):
    # Reject unknown keys: catches typos in config.yaml.
    model_config = ConfigDict(extra="forbid", frozen=True)


class HttpConfig(_Strict):
    user_agent: str = Field(min_length=1)
    timeout_seconds: float = Field(default=20, gt=0)
    max_retries: int = Field(default=3, ge=0)
    backoff_base_seconds: float = Field(default=1.0, ge=0)
    min_request_interval_seconds: float = Field(default=0.5, ge=0)


class RefreshConfig(_Strict):
    min_interval_minutes: int = Field(default=360, ge=0)


class SeriesConfig(_Strict):
    enabled: bool = True
    display_name: str
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    connector: str
    options: dict[str, Any] = Field(default_factory=dict)


class AppConfig(_Strict):
    timezone: str = "Europe/Rome"
    data_dir: Path = Path("data")
    refresh: RefreshConfig = RefreshConfig()
    http: HttpConfig
    series: dict[str, SeriesConfig]

    @field_validator("timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown IANA timezone: {value!r}") from exc
        return value

    @field_validator("series")
    @classmethod
    def _lowercase_ids(cls, value: dict[str, SeriesConfig]) -> dict[str, SeriesConfig]:
        bad = [key for key in value if key != key.lower() or not key.isidentifier()]
        if bad:
            raise ValueError(f"series ids must be lowercase identifiers, got {bad}")
        return value

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def enabled_series(self) -> dict[str, SeriesConfig]:
        return {sid: cfg for sid, cfg in self.series.items() if cfg.enabled}


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load config from ``path``, else ``$MSC_CONFIG``, else ``./config.yaml``."""
    resolved = Path(path or os.environ.get(CONFIG_ENV_VAR) or DEFAULT_CONFIG_PATH)
    with resolved.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return AppConfig.model_validate(data)
