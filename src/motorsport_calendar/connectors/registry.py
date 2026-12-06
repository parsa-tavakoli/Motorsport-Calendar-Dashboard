"""Connector registry: maps the ``connector:`` name in config.yaml to a class.

Connectors self-register with ``@register``; the pipeline only ever calls
:func:`build_connector`, so it never imports a specific connector.
"""

from __future__ import annotations

from typing import Any, TypeVar

from ..config import SeriesConfig
from ..http import HttpClient
from .base import BaseConnector

_REGISTRY: dict[str, type[BaseConnector[Any]]] = {}

C = TypeVar("C", bound=type[BaseConnector[Any]])


def register(cls: C) -> C:
    name = cls.name
    if name in _REGISTRY and _REGISTRY[name] is not cls:
        raise ValueError(f"connector name already registered: {name!r}")
    _REGISTRY[name] = cls
    return cls


def available_connectors() -> list[str]:
    return sorted(_REGISTRY)


def build_connector(
    series_id: str, config: SeriesConfig, http: HttpClient | None
) -> BaseConnector[Any]:
    try:
        cls = _REGISTRY[config.connector]
    except KeyError:
        raise KeyError(
            f"series {series_id!r} uses unknown connector {config.connector!r}; "
            f"available: {available_connectors()}"
        ) from None
    return cls(series_id, config, http)
