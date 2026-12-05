"""Greenhouse public Job Board API adapter.

Uses a configurable list of company board tokens (from backend/config/sources.yaml),
retries transient failures, and trips a per-run circuit breaker after N consecutive
board failures while keeping results from healthy boards.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Sequence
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

DEFAULT_GREENHOUSE_BASE_URL = "https://boards-api.greenhouse.io/v1/boards"
DEFAULT_ATTRIBUTION = "Sourced via public Greenhouse Job Board API."


def _parse_gh_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def _normalize_boards(
    boards: Sequence[str | dict[str, Any]],
) -> list[tuple[str, str]]:
    normalized: list[tuple[str, str]] = []
    for entry in boards:
        if isinstance(entry, str) and entry.strip():
            token = entry.strip()
            normalized.append((token, token))
        elif isinstance(entry, dict) and str(entry.get("token") or "").strip():
            token = str(entry["token"]).strip()
            company_name = str(entry.get("company_name") or token).strip()
            normalized.append((token, company_name))
    return normalized


@register_adapter("greenhouse")
class GreenhouseAdapter:
    """Adapter over Greenhouse's public Job Board API for configured board tokens."""

    name: ClassVar[str] = "greenhouse"

    def __init__(
        self,
        *,
        boards: Sequence[str | dict[str, Any]] = (),
        api_base_url: str = DEFAULT_GREENHOUSE_BASE_URL,
        attribution_required: bool = False,
        attribution_text: str = DEFAULT_ATTRIBUTION,
        timeout_s: float = 15.0,
        max_retries: int = 3,
        max_redirects: int = 5,
        circuit_breaker_threshold: int = 3,
        client: httpx.Client | None = None,
        resolver: ResolverFn | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        self._boards = _normalize_boards(boards)
        self._api_base_url = api_base_url.rstrip("/")
        self._attribution_required = attribution_required
        self._attribution_text = attribution_text
        self._max_retries = max_retries
        self._max_redirects = max_redirects
        self._circuit_breaker_threshold = circuit_breaker_threshold
        self._resolver = resolver
        self._sleep = sleep
        self._rand = rand
        self._client = client or httpx.Client(timeout=timeout_s)
        self.last_errors: list[str] = []

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        """Poll configured Greenhouse boards; isolate single-board failures."""
        self.last_errors = []
        if not self._boards:
            return []

        postings: list[RawJobPosting] = []
        consecutive_failures = 0

        for token, company_name in self._boards:
            try:
                board_postings = self._fetch_board(token, company_name, query)
                postings.extend(board_postings)
                consecutive_failures = 0
                if query.limit_per_source and len(postings) >= query.limit_per_source:
                    return postings[: query.limit_per_source]
            except SourceFetchError as exc:
                consecutive_failures += 1
                self.last_errors.append(str(exc))
                if consecutive_failures >= self._circuit_breaker_threshold:
                    break

        return postings

    def _fetch_board(
        self, token: str, company_name: str, query: SearchQuery
    ) -> list[RawJobPosting]:
        url = f"{self._api_base_url}/{token}/jobs"

        def _call() -> Any:
            resp = safe_get(
                self._client,
                url,
                params={"content": "true"},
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
        except Exception as exc:
            raise SourceFetchError(
                f"Greenhouse board {token!r} fetch failed: {exc}"
            ) from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceFetchError(
                f"Malformed Greenhouse response for {token!r}: expected 'jobs' list."
            )

        fetched_at = datetime.now(UTC)
        results: list[RawJobPosting] = []
        for item in payload["jobs"]:
            if not isinstance(item, dict):
                continue
            raw_id = item.get("id")
            title = str(item.get("title") or "").strip()
            listing_url = str(item.get("absolute_url") or "").strip()
            if raw_id is None or not title or not is_http_url(listing_url):
                continue

            loc_obj = item.get("location")
            location = (
                str(loc_obj.get("name") or "").strip()
                if isinstance(loc_obj, dict)
                else ""
            )
            description = strip_html(str(item.get("content") or ""))

            if not matches_query(
                title=title, description=description, location=location, query=query
            ):
                continue

            results.append(
                RawJobPosting(
                    source=self.name,
                    source_id=f"{token}:{raw_id}",
                    title=title,
                    company_name=company_name,
                    location_raw=location,
                    listing_url=listing_url,
                    application_url=listing_url,
                    description_raw=description,
                    posted_at=_parse_gh_datetime(
                        item.get("updated_at") or item.get("first_published")
                    ),
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                )
            )
        return results
