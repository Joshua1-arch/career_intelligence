"""Greenhouse public Job Board API adapter."""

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

DEFAULT_GREENHOUSE_BASE_URL = "https://boards-api.greenhouse.io/v1/boards"
DEFAULT_ATTRIBUTION = "Sourced via public Greenhouse Job Board API."


@register_adapter("greenhouse")
class GreenhouseAdapter(MultiBoardATSAdapter):
    """Adapter over Greenhouse's public Job Board API for configured board tokens."""

    name: ClassVar[str] = "greenhouse"

    def __init__(
        self,
        *,
        api_base_url: str = DEFAULT_GREENHOUSE_BASE_URL,
        attribution_text: str = DEFAULT_ATTRIBUTION,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            api_base_url=api_base_url,
            attribution_text=attribution_text,
            **kwargs,
        )

    def _board_url(self, token: str) -> tuple[str, dict[str, Any] | None]:
        return f"{self._api_base_url}/{token}/jobs", {"content": "true"}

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
                f"Malformed Greenhouse response for {token!r}: expected 'jobs' list."
            )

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
                    posted_at=parse_iso_datetime(
                        item.get("updated_at") or item.get("first_published")
                    ),
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                )
            )
        return results
