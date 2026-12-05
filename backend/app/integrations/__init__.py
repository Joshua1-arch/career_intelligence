"""Explicitly import all source adapters so the registry is always populated."""

from app.integrations.ashby import AshbyAdapter
from app.integrations.base import (
    JobSourceAdapter,
    SourceFetchError,
    available_adapters,
    get_adapter_class,
    register_adapter,
)
from app.integrations.greenhouse import GreenhouseAdapter
from app.integrations.lever import LeverAdapter
from app.integrations.remoteok import RemoteOKAdapter
from app.integrations.remotive import RemotiveAdapter

__all__ = [
    "AshbyAdapter",
    "GreenhouseAdapter",
    "JobSourceAdapter",
    "LeverAdapter",
    "RemoteOKAdapter",
    "RemotiveAdapter",
    "SourceFetchError",
    "available_adapters",
    "get_adapter_class",
    "register_adapter",
]
