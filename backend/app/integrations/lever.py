"""Lever public Postings API adapter."""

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

DEFAULT_LEVER_BASE_URL = "https://api.lever.co/v0/postings"
DEFAULT_ATTRIBUTION = "Sourced via public Lever Postings API."


@register_adapter("lever")
class LeverAdapter(MultiBoardATSAdapter):
    """Adapter for Lever's public ``/v0/postings/{slug}`` JSON endpoint."""

    name: ClassVar[str] = "lever"

    def __init__(
        self,
        *,
        api_base_url: str = DEFAULT_LEVER_BASE_URL,
        attribution_text: str = DEFAULT_ATTRIBUTION,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            api_base_url=api_base_url,
            attribution_text=attribution_text,
            **kwargs,
        )

    def _board_url(self, token: str) -> tuple[str, dict[str, Any] | None]:
        return f"{self._api_base_url}/{token}", {"mode": "json"}

    def _parse_board_payload(
        self,
        payload: Any,
        token: str,
        company_name: str,
        query: SearchQuery,
        fetched_at: datetime,
    ) -> list[RawJobPosting]:
        if not isinstance(payload, list):
            raise SourceFetchError(
                f"Malformed Lever response for {token!r}: expected JSON array."
            )

        results: list[RawJobPosting] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            raw_id = item.get("id")
            title = str(item.get("text") or "").strip()
            listing_url = str(item.get("hostedUrl") or item.get("applyUrl") or "").strip()
            if raw_id is None or not title or not is_http_url(listing_url):
                continue

            cats = item.get("categories")
            location = (
                str(cats.get("location") or "").strip()
                if isinstance(cats, dict)
                else ""
            )
            workplace = str(item.get("workplaceType") or "").strip().lower()
            if workplace == "remote" and "remote" not in location.lower():
                location = f"Remote - {location}" if location else "Remote"

            raw_desc = item.get("descriptionPlain") or item.get("description") or ""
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
                    posted_at=parse_iso_datetime(item.get("createdAt")),
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                )
            )
        return results
