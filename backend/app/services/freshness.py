"""Listing freshness evaluation, expired-phrase detection, and HTTP liveness checks.

Keeps feed-age ``freshness_status`` (fresh/aging/stale) distinct from verified
``application_availability`` (unverified/open_verified/closed_verified/check_inconclusive).
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from app.core.http_guard import ResolverFn, SSRFError, safe_get
from app.integrations.base import default_headers
from app.schemas.job import ApplicationAvailability, FreshnessStatus

_EXPIRED_PHRASES = (
    "no longer accepting applications",
    "not accepting applications",
    "application deadline has passed",
    "this job is no longer available",
    "posting is no longer available",
    "position has been filled",
    "this position has been filled",
    "job has expired",
    "posting has expired",
    "job requisition is closed",
    "this job listing has been removed",
    "this opening is no longer active",
    "the job you are looking for is no longer open",
)


def detect_expired_phrase(text: str) -> str | None:
    """Return the matched expiration phrase if ``text`` indicates a closed posting."""
    lower = (text or "").lower()
    for phrase in _EXPIRED_PHRASES:
        if phrase in lower:
            return phrase
    return None


def compute_freshness(
    *,
    posted_at: datetime | None,
    last_seen_at: datetime,
    text: str = "",
    now: datetime | None = None,
) -> tuple[FreshnessStatus, ApplicationAvailability, bool, str | None]:
    """Return ``(freshness_status, application_availability, is_active, expiration_reason)``."""
    ref = now or datetime.now(UTC)
    anchor = posted_at or last_seen_at
    if anchor.tzinfo is None:
        anchor = anchor.replace(tzinfo=UTC)

    age_days = max(0, (ref - anchor).days)
    if age_days <= 14:
        freshness = FreshnessStatus.FRESH
    elif age_days <= 45:
        freshness = FreshnessStatus.AGING
    else:
        freshness = FreshnessStatus.STALE

    if phrase := detect_expired_phrase(text):
        return (
            freshness,
            ApplicationAvailability.CLOSED_VERIFIED,
            False,
            f"Matched closed phrase: {phrase!r}",
        )

    return freshness, ApplicationAvailability.UNVERIFIED, True, None


def check_url_liveness(
    url: str,
    *,
    client: httpx.Client | None = None,
    resolver: ResolverFn | None = None,
    timeout_s: float = 10.0,
) -> tuple[bool, ApplicationAvailability, str | None]:
    """Check whether ``url`` is still accepting applications via SSRF-guarded GET."""
    own_client = client is None
    http_client = client or httpx.Client(timeout=timeout_s)
    try:
        resp = safe_get(
            http_client,
            url,
            headers=default_headers(),
            max_redirects=5,
            resolver=resolver,
        )
        if resp.status_code in {404, 410}:
            return False, ApplicationAvailability.CLOSED_VERIFIED, f"HTTP {resp.status_code}"
        if resp.status_code >= 400:
            return (
                True,
                ApplicationAvailability.CHECK_INCONCLUSIVE,
                f"HTTP {resp.status_code} (unconfirmed)",
            )
        if phrase := detect_expired_phrase(resp.text[:8000]):
            return (
                False,
                ApplicationAvailability.CLOSED_VERIFIED,
                f"Matched closed phrase: {phrase!r}",
            )
        return True, ApplicationAvailability.OPEN_VERIFIED, None
    except SSRFError as exc:
        return (
            False,
            ApplicationAvailability.CLOSED_VERIFIED,
            f"Blocked by SSRF guard: {exc}",
        )
    except Exception as exc:
        return (
            True,
            ApplicationAvailability.CHECK_INCONCLUSIVE,
            f"Liveness check inconclusive: {exc}",
        )
    finally:
        if own_client:
            http_client.close()
