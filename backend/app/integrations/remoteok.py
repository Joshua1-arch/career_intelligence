"""RemoteOK public JSON feed adapter.

Terms & constraints:
- Public feed: https://remoteok.com/api
- Index 0 is a legal/metadata notice and is skipped.
- Attribution and direct link-back URLs are preserved.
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

DEFAULT_REMOTEOK_URL = "https://remoteok.com/api"
DEFAULT_ATTRIBUTION = (
    "Job listing sourced via RemoteOK (remoteok.com). Link back to original listing."
)


def _parse_remoteok_date(item: dict[str, Any]) -> datetime | None:
    epoch = item.get("epoch")
    if isinstance(epoch, (int, float)) and epoch > 0:
        try:
            return datetime.fromtimestamp(float(epoch), tz=UTC)
        except (OverflowError, OSError, ValueError):
            pass
    raw_date = item.get("date")
    if isinstance(raw_date, str) and raw_date.strip():
        try:
            dt = datetime.fromisoformat(raw_date.strip().replace("Z", "+00:00"))
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


@register_adapter("remoteok")
class RemoteOKAdapter:
    """Adapter for RemoteOK's public remote jobs JSON API."""

    name: ClassVar[str] = "remoteok"

    def __init__(
        self,
        *,
        feed_url: str = DEFAULT_REMOTEOK_URL,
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
        """Fetch, validate, and normalize postings from RemoteOK."""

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
            raise SourceFetchError(f"RemoteOK fetch failed: {exc}") from exc

        if not isinstance(payload, list):
            raise SourceFetchError("Malformed RemoteOK response: expected a JSON array.")

        fetched_at = datetime.now(UTC)
        postings: list[RawJobPosting] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            # Index 0 is typically {"last_updated": ..., "legal": ...} without position/url.
            title = str(item.get("position") or item.get("title") or "").strip()
            listing_url = str(item.get("url") or "").strip()
            raw_id = item.get("id") or item.get("slug") or listing_url
            if not title or not is_http_url(listing_url):
                continue

            company = str(item.get("company") or "").strip() or "Unknown"
            location = str(item.get("location") or "").strip()
            description = strip_html(str(item.get("description") or ""))

            if not matches_query(
                title=title, description=description, location=location, query=query
            ):
                continue

            raw_apply = item.get("apply_url")
            app_url = str(raw_apply).strip() if is_http_url(raw_apply) else listing_url
            postings.append(
                RawJobPosting(
                    source=self.name,
                    source_id=str(raw_id),
                    title=title,
                    company_name=company,
                    location_raw=location,
                    listing_url=listing_url,
                    application_url=app_url,
                    description_raw=description,
                    posted_at=_parse_remoteok_date(item),
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                )
            )
            if query.limit_per_source and len(postings) >= query.limit_per_source:
                break

        return postings
