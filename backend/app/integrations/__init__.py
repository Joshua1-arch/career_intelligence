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
from app.integrations.job_boards import (
    ArbeitnowAdapter,
    HimalayasAdapter,
    JobicyAdapter,
    WeWorkRemotelyAdapter,
)
from app.integrations.lever import LeverAdapter
from app.integrations.myjobmag import MyJobMagAdapter
from app.integrations.remoteok import RemoteOKAdapter
from app.integrations.remotive import RemotiveAdapter
from app.integrations.social_sources import (
    FacebookAdapter,
    LinkedInAdapter,
    RedditAdapter,
    SourceCredentialError,
    XAdapter,
)

__all__ = [
    "ArbeitnowAdapter",
    "AshbyAdapter",
    "FacebookAdapter",
    "GreenhouseAdapter",
    "HimalayasAdapter",
    "JobSourceAdapter",
    "JobicyAdapter",
    "LeverAdapter",
    "LinkedInAdapter",
    "MyJobMagAdapter",
    "RedditAdapter",
    "RemoteOKAdapter",
    "RemotiveAdapter",
    "SourceCredentialError",
    "SourceFetchError",
    "WeWorkRemotelyAdapter",
    "XAdapter",
    "available_adapters",
    "get_adapter_class",
    "register_adapter",
]
