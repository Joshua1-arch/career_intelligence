"""Ashby public Job Board API adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar

from app.integrations.ats_common import MultiBoardATSAdapter, parse_iso_datetime
from app.integrations.base import (
    SourceFetchError,
    is_http_url,
    matches_query,
    register_adapter,
    strip_html,
)
from app.schemas.job import RawJobPosting, SearchQuery

DEFAULT_ASHBY_BASE_URL = "https://api.ashbyhq.com/posting-api/job-board"
DEFAULT_ATTRIBUTION = "Sourced via public Ashby Job Board API."


@register_adapter("ashby")
class AshbyAdapter(MultiBoardATSAdapter):
    """Adapter for Ashby's public posting API (used by Mercor, Cohere, etc.)."""

    name: ClassVar[str] = "ashby"

    def __init__(
        self,
        *,
        api_base_url: str = DEFAULT_ASHBY_BASE_URL,
        attribution_text: str = DEFAULT_ATTRIBUTION,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            api_base_url=api_base_url,
            attribution_text=attribution_text,
            **kwargs,
        )

    def _board_url(self, token: str) -> tuple[str, dict[str, Any] | None]:
        return f"{self._api_base_url}/{token}", {"includeCompensation": "true"}

    def _parse_board_payload(
        self,
        payload: Any,
        token: str,
        company_name: str,
        query: SearchQuery,
        fetched_at: datetime,
    ) -> list[RawJobPosting]:
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceFetchError(
                f"Malformed Ashby response for {token!r}: expected 'jobs' list."
            )

        results: list[RawJobPosting] = []
        for item in payload["jobs"]:
            if not isinstance(item, dict):
                continue
            raw_id = item.get("id")
            title = str(item.get("title") or "").strip()
            listing_url = str(item.get("jobUrl") or item.get("applyUrl") or "").strip()
            if raw_id is None or not title or not is_http_url(listing_url):
                continue

            location = str(item.get("location") or "").strip()
            if item.get("isRemote") is True and "remote" not in location.lower():
                location = f"Remote - {location}" if location else "Remote"

            raw_desc = item.get("descriptionPlain") or item.get("descriptionHtml") or ""
            description = strip_html(str(raw_desc))
            if not matches_query(
                title=title, description=description, location=location, query=query
            ):
                continue

            raw_apply = item.get("applyUrl")
            app_url = str(raw_apply).strip() if is_http_url(raw_apply) else listing_url
            results.append(
                RawJobPosting(
                    source=self.name,
                    source_id=f"{token}:{raw_id}",
                    title=title,
                    company_name=company_name,
                    location_raw=location,
                    listing_url=listing_url,
                    application_url=app_url,
                    description_raw=description,
                    posted_at=parse_iso_datetime(item.get("publishedAt")),
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                )
            )
        return results
