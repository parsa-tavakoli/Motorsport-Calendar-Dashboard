"""Source connectors. Importing this package registers every built-in connector."""

from . import f1_jolpica  # noqa: F401  (import for registration side effect)
from .base import BaseConnector, ConnectorOptions, RawSnapshot
from .registry import available_connectors, build_connector, register

__all__ = [
    "BaseConnector",
    "ConnectorOptions",
    "RawSnapshot",
    "available_connectors",
    "build_connector",
    "register",
]
