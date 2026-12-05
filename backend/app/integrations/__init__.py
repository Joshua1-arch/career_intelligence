"""Explicitly import all source adapters so the registry is always populated."""

from app.integrations.base import (
    JobSourceAdapter,
    SourceFetchError,
    available_adapters,
    get_adapter_class,
    register_adapter,
)
from app.integrations.greenhouse import GreenhouseAdapter
from app.integrations.remoteok import RemoteOKAdapter
from app.integrations.remotive import RemotiveAdapter

__all__ = [
    "GreenhouseAdapter",
    "JobSourceAdapter",
    "RemoteOKAdapter",
    "RemotiveAdapter",
    "SourceFetchError",
    "available_adapters",
    "get_adapter_class",
    "register_adapter",
]
