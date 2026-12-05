"""Remotive public remote jobs adapter.

Terms & constraints:
- Unauthenticated public API: https://remotive.com/api/remote-jobs
- Listings are delayed 24h on the free feed.
- Attribution and original Remotive listing URL must be preserved.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, ClassVar

import httpx

from app.core.http_guard import ResolverFn, safe_get
from app.integrations.base import (
    SourceFetchError,
    call_with_retry,
    default_headers,
    is_http_url,
    matches_query,
    register_adapter,
    strip_html,
)
from app.schemas.job import RawJobPosting, SearchQuery

DEFAULT_REMOTIVE_URL = "https://remotive.com/api/remote-jobs"
DEFAULT_ATTRIBUTION = (
    "Job listing sourced via Remotive (remotive.com). "
    "Listings are delayed 24h; link back to original listing."
)


def _parse_iso_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


@register_adapter("remotive")
class RemotiveAdapter:
    """Adapter for Remotive's public remote jobs JSON feed."""

    name: ClassVar[str] = "remotive"

    def __init__(
        self,
        *,
        feed_url: str = DEFAULT_REMOTIVE_URL,
        attribution_required: bool = True,
        attribution_text: str = DEFAULT_ATTRIBUTION,
        timeout_s: float = 15.0,
        max_retries: int = 3,
        max_redirects: int = 5,
        client: httpx.Client | None = None,
        resolver: ResolverFn | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        self._feed_url = feed_url
        self._attribution_required = attribution_required
        self._attribution_text = attribution_text
        self._max_retries = max_retries
        self._max_redirects = max_redirects
        self._resolver = resolver
        self._sleep = sleep
        self._rand = rand
        self._client = client or httpx.Client(timeout=timeout_s)

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        """Fetch, validate, and normalize postings from Remotive."""

        def _call() -> Any:
            resp = safe_get(
                self._client,
                self._feed_url,
                headers=default_headers(),
                max_redirects=self._max_redirects,
                resolver=self._resolver,
            )
            resp.raise_for_status()
            return resp.json()

        try:
            payload = call_with_retry(
                _call,
                max_attempts=self._max_retries,
                sleep=self._sleep,
                rand=self._rand,
            )
        except SourceFetchError:
            raise
        except Exception as exc:
            raise SourceFetchError(f"Remotive fetch failed: {exc}") from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceFetchError(
                "Malformed Remotive response: expected JSON object with 'jobs' list."
            )

        fetched_at = datetime.now(UTC)
        postings: list[RawJobPosting] = []
        for item in payload["jobs"]:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            listing_url = str(item.get("url") or "").strip()
            raw_id = item.get("id")
            if not title or not is_http_url(listing_url) or raw_id is None:
                continue

            company = str(item.get("company_name") or "").strip() or "Unknown"
            location = str(item.get("candidate_required_location") or "").strip()
            description = strip_html(str(item.get("description") or ""))

            if not matches_query(
                title=title, description=description, location=location, query=query
            ):
                continue

            app_url = item.get("url") if is_http_url(item.get("url")) else None
            postings.append(
                RawJobPosting(
                    source=self.name,
                    source_id=str(raw_id),
                    title=title,
                    company_name=company,
                    location_raw=location,
                    listing_url=listing_url,
                    application_url=str(app_url) if app_url else None,
                    description_raw=description,
                    posted_at=_parse_iso_datetime(item.get("publication_date")),
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                )
            )
            if query.limit_per_source and len(postings) >= query.limit_per_source:
                break

        return postings
