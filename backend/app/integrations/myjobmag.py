"""MyJobMag public job listings adapter (Nigerian & African opportunities)."""

from __future__ import annotations

import random
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from html import unescape
from typing import ClassVar
from urllib.parse import urljoin

import httpx

from app.core.http_guard import ResolverFn, SSRFError, safe_get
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

DEFAULT_MYJOBMAG_URL = "https://www.myjobmag.com/jobs"
DEFAULT_ATTRIBUTION = "Job listing sourced via MyJobMag (myjobmag.com). Link back to original listing."

_JOB_LINK_RE = re.compile(
    r'<a[^>]+href=["\'](/job/[^"\'#?]+)["\'][^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_DESC_BLOCK_RE = re.compile(
    r'<div[^>]+class=["\'][^"\']*job-details[^"\']*["\'][^>]*>(.*?)</div>',
    re.IGNORECASE | re.DOTALL,
)
_META_DESC_RE = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)


def _split_title_company(raw_anchor_text: str) -> tuple[str, str]:
    cleaned = strip_html(unescape(raw_anchor_text))
    if " at " in cleaned:
        title, company = cleaned.rsplit(" at ", 1)
        return title.strip() or cleaned, company.strip() or "Unknown"
    return cleaned, "Unknown"


@register_adapter("myjobmag")
class MyJobMagAdapter:
    """Adapter for MyJobMag's public Nigerian & African job listings."""

    name: ClassVar[str] = "myjobmag"

    def __init__(
        self,
        *,
        feed_url: str = DEFAULT_MYJOBMAG_URL,
        attribution_required: bool = True,
        attribution_text: str = DEFAULT_ATTRIBUTION,
        timeout_s: float = 15.0,
        max_retries: int = 3,
        max_redirects: int = 5,
        fetch_details: bool = True,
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
        self._fetch_details = fetch_details
        self._resolver = resolver
        self._sleep = sleep
        self._rand = rand
        self._client = client or httpx.Client(timeout=timeout_s)

    def _get_text(self, url: str) -> str:
        def _call() -> str:
            resp = safe_get(
                self._client,
                url,
                headers=default_headers(),
                max_redirects=self._max_redirects,
                resolver=self._resolver,
            )
            resp.raise_for_status()
            return resp.text

        return call_with_retry(
            _call,
            max_attempts=self._max_retries,
            sleep=self._sleep,
            rand=self._rand,
        )

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        try:
            html = self._get_text(self._feed_url)
        except Exception as exc:
            raise SourceFetchError(f"MyJobMag fetch failed: {exc}") from exc

        fetched_at = datetime.now(UTC)
        seen_paths: set[str] = set()
        results: list[RawJobPosting] = []
        limit = query.limit_per_source or 25

        for rel_path, anchor_html in _JOB_LINK_RE.findall(html):
            if rel_path in seen_paths:
                continue
            seen_paths.add(rel_path)

            title, company = _split_title_company(anchor_html)
            listing_url = urljoin(self._feed_url, rel_path)
            if not title or not is_http_url(listing_url):
                continue

            description = ""
            location = "Nigeria"
            if self._fetch_details and len(results) < min(limit, 15):
                try:
                    detail_html = self._get_text(listing_url)
                    block = _DESC_BLOCK_RE.search(detail_html)
                    if block:
                        description = strip_html(block.group(1))
                    else:
                        meta = _META_DESC_RE.search(detail_html)
                        if meta:
                            description = unescape(meta.group(1)).strip()
                except (SourceFetchError, SSRFError, Exception):
                    # Keep the listing even if detail fetch fails transiently
                    description = ""

            if not description:
                description = f"{title} at {company} (Nigeria / Africa job listing on MyJobMag)."

            if not matches_query(
                title=title, description=description, location=location, query=query
            ):
                continue

            source_id = rel_path.rstrip("/").split("/")[-1]
            results.append(
                RawJobPosting(
                    source=self.name,
                    source_id=source_id,
                    title=title,
                    company_name=company,
                    location_raw=location,
                    listing_url=listing_url,
                    application_url=listing_url,
                    description_raw=description,
                    posted_at=None,
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                    source_platform=self.name,
                    source_reliability="high",
                )
            )
            if len(results) >= limit:
                break

        return results
