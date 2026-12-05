"""Shared JobSourceAdapter protocol, registry, HTTP retry, and HTML helpers."""

from __future__ import annotations

import random
import re
import time
from collections.abc import Callable
from html import unescape
from typing import Any, ClassVar, Protocol, TypeVar, runtime_checkable

import httpx

from app.core.http_guard import SSRFError
from app.schemas.job import RawJobPosting, SearchQuery

T = TypeVar("T")
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_DEFAULT_USER_AGENT = "CareerIntelligence/0.1 (job-discovery; +https://localhost)"


class SourceFetchError(RuntimeError):
    """Raised when a source connector fails or receives a malformed payload."""


@runtime_checkable
class JobSourceAdapter(Protocol):
    """Contract implemented by every job discovery source adapter."""

    name: ClassVar[str]

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        """Fetch and return normalized ``RawJobPosting`` items matching ``query``."""
        ...


_ADAPTER_REGISTRY: dict[str, type[JobSourceAdapter]] = {}


def register_adapter(
    name: str,
) -> Callable[[type[JobSourceAdapter]], type[JobSourceAdapter]]:
    """Register a ``JobSourceAdapter`` implementation under ``name``."""

    def decorator(cls: type[JobSourceAdapter]) -> type[JobSourceAdapter]:
        _ADAPTER_REGISTRY[name] = cls
        return cls

    return decorator


def available_adapters() -> list[str]:
    """Return sorted registered adapter names."""
    return sorted(_ADAPTER_REGISTRY)


def get_adapter_class(name: str) -> type[JobSourceAdapter]:
    """Return the adapter class registered under ``name``."""
    try:
        return _ADAPTER_REGISTRY[name]
    except KeyError as exc:
        raise SourceFetchError(
            f"Unknown job source adapter {name!r}. Available: {available_adapters()}"
        ) from exc


def is_retryable_http_error(exc: Exception) -> bool:
    """Retry transient transport errors, 429, and 5xx; never retry 4xx/SSRF."""
    if isinstance(exc, SSRFError):
        return False
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or code >= 500
    return isinstance(exc, httpx.TransportError)


def call_with_retry(
    fn: Callable[[], T],
    *,
    max_attempts: int = 3,
    base_delay_s: float = 0.5,
    sleep: Callable[[float], None] = time.sleep,
    rand: Callable[[], float] = random.random,
) -> T:
    """Invoke ``fn`` with bounded exponential backoff on retryable HTTP errors."""
    attempts = max(1, max_attempts)
    last_exc: Exception | None = None
    for attempt in range(attempts):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if not is_retryable_http_error(exc) or attempt >= attempts - 1:
                raise
            delay = base_delay_s * (2**attempt) + rand() * 0.25
            sleep(delay)
    assert last_exc is not None
    raise last_exc


def strip_html(raw_html: str) -> str:
    """Deterministically convert HTML job descriptions into clean plaintext."""
    if not raw_html:
        return ""
    text = unescape(_TAG_RE.sub(" ", raw_html))
    return _WS_RE.sub(" ", text).strip()


def matches_query(
    *,
    title: str,
    description: str,
    location: str,
    query: SearchQuery,
) -> bool:
    """Client-side keyword/location filter shared across feed-style adapters."""
    if query.keywords:
        haystack = f"{title} {description}".lower()
        if not any(kw.strip().lower() in haystack for kw in query.keywords if kw.strip()):
            return False
    if query.locations:
        loc_lower = location.lower()
        if not any(loc.strip().lower() in loc_lower for loc in query.locations if loc.strip()):
            return False
    return True


def default_headers() -> dict[str, str]:
    """Default polite HTTP request headers."""
    return {
        "User-Agent": _DEFAULT_USER_AGENT,
        "Accept": "application/json",
    }


def is_http_url(value: Any) -> bool:
    """Return True when ``value`` is a non-empty http/https URL string."""
    return isinstance(value, str) and value.strip().lower().startswith(("http://", "https://"))
