"""Public JSON and RSS job-board adapters (Arbeitnow, Jobicy, Himalayas, WeWorkRemotely)."""

from __future__ import annotations

import random
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, ClassVar

import httpx

from app.core.http_guard import ResolverFn, safe_get
from app.integrations.ats_common import parse_iso_datetime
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


class _BaseFeedAdapter:
    """Shared HTTP fetch + retry helper for public JSON/RSS job boards."""

    name: ClassVar[str] = ""
    default_feed_url: ClassVar[str] = ""
    default_attribution: ClassVar[str] = ""

    def __init__(
        self,
        *,
        feed_url: str | None = None,
        attribution_required: bool = True,
        attribution_text: str | None = None,
        timeout_s: float = 15.0,
        max_retries: int = 3,
        max_redirects: int = 5,
        client: httpx.Client | None = None,
        resolver: ResolverFn | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        self._feed_url = feed_url or self.default_feed_url
        self._attribution_required = attribution_required
        self._attribution_text = attribution_text or self.default_attribution
        self._max_retries = max_retries
        self._max_redirects = max_redirects
        self._resolver = resolver
        self._sleep = sleep
        self._rand = rand
        self._client = client or httpx.Client(timeout=timeout_s)

    def _get_response(self) -> httpx.Response:
        def _call() -> httpx.Response:
            resp = safe_get(
                self._client,
                self._feed_url,
                headers=default_headers(),
                max_redirects=self._max_redirects,
                resolver=self._resolver,
            )
            resp.raise_for_status()
            return resp

        try:
            return call_with_retry(
                _call,
                max_attempts=self._max_retries,
                sleep=self._sleep,
                rand=self._rand,
            )
        except Exception as exc:
            raise SourceFetchError(f"{self.name} fetch failed: {exc}") from exc


@register_adapter("arbeitnow")
class ArbeitnowAdapter(_BaseFeedAdapter):
    """Adapter for Arbeitnow's public JSON job board API."""

    name: ClassVar[str] = "arbeitnow"
    default_feed_url: ClassVar[str] = "https://www.arbeitnow.com/api/job-board-api"
    default_attribution: ClassVar[str] = (
        "Job listing sourced via Arbeitnow (arbeitnow.com). Link back to original listing."
    )

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        payload = self._get_response().json()
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise SourceFetchError("Malformed Arbeitnow response: expected 'data' list.")

        fetched_at = datetime.now(UTC)
        results: list[RawJobPosting] = []
        for item in payload["data"]:
            if not isinstance(item, dict):
                continue
            slug = str(item.get("slug") or "").strip()
            title = str(item.get("title") or "").strip()
            company = str(item.get("company_name") or "").strip() or "Unknown"
            listing_url = str(item.get("url") or "").strip()
            if not slug or not title or not is_http_url(listing_url):
                continue

            loc = str(item.get("location") or "").strip()
            if item.get("remote") is True and "remote" not in loc.lower():
                loc = f"Remote - {loc}" if loc else "Remote"
            desc = strip_html(str(item.get("description") or ""))
            if not matches_query(title=title, description=desc, location=loc, query=query):
                continue

            job_types = item.get("job_types") or []
            emp_type = str(job_types[0]).lower().replace(" ", "_") if job_types else None
            results.append(
                RawJobPosting(
                    source=self.name,
                    source_id=slug,
                    title=title,
                    company_name=company,
                    location_raw=loc,
                    listing_url=listing_url,
                    application_url=listing_url,
                    description_raw=desc,
                    posted_at=parse_iso_datetime(item.get("created_at")),
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                    employment_type=emp_type,
                    work_mode="remote" if item.get("remote") is True else None,
                    source_platform=self.name,
                    source_reliability="high",
                )
            )
            if query.limit_per_source and len(results) >= query.limit_per_source:
                break
        return results


@register_adapter("jobicy")
class JobicyAdapter(_BaseFeedAdapter):
    """Adapter for Jobicy's public remote jobs JSON API."""

    name: ClassVar[str] = "jobicy"
    default_feed_url: ClassVar[str] = "https://jobicy.com/api/v2/remote-jobs"
    default_attribution: ClassVar[str] = (
        "Job listing sourced via Jobicy (jobicy.com). Link back to original listing."
    )

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        payload = self._get_response().json()
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceFetchError("Malformed Jobicy response: expected 'jobs' list.")

        fetched_at = datetime.now(UTC)
        results: list[RawJobPosting] = []
        for item in payload["jobs"]:
            if not isinstance(item, dict):
                continue
            raw_id = item.get("id")
            title = str(item.get("jobTitle") or "").strip()
            company = str(item.get("companyName") or "").strip() or "Unknown"
            listing_url = str(item.get("url") or "").strip()
            if raw_id is None or not title or not is_http_url(listing_url):
                continue

            loc = str(item.get("jobGeo") or "Remote").strip()
            desc = strip_html(str(item.get("jobDescription") or item.get("jobExcerpt") or ""))
            if not matches_query(title=title, description=desc, location=loc, query=query):
                continue

            sal_min = item.get("annualSalaryMin")
            sal_max = item.get("annualSalaryMax")
            cur = str(item.get("salaryCurrency") or "").strip() or None
            comp_text = None
            if sal_min or sal_max:
                comp_text = f"{cur or 'USD'} {sal_min or ''}-{sal_max or ''}/yr".strip("-")

            job_types = item.get("jobType") or []
            emp_hint = (
                str(job_types[0]).lower().replace("-", "_").replace(" ", "_")
                if isinstance(job_types, list) and job_types
                else None
            )
            results.append(
                RawJobPosting(
                    source=self.name,
                    source_id=str(raw_id),
                    title=title,
                    company_name=company,
                    location_raw=f"Remote - {loc}" if "remote" not in loc.lower() else loc,
                    listing_url=listing_url,
                    application_url=listing_url,
                    description_raw=desc,
                    posted_at=parse_iso_datetime(item.get("pubDate")),
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                    employment_type=emp_hint,
                    work_mode="remote",
                    compensation_text=comp_text,
                    compensation_min=float(sal_min) if sal_min else None,
                    compensation_max=float(sal_max) if sal_max else None,
                    compensation_currency=cur,
                    experience_level=str(item.get("jobLevel") or "").lower() or None,
                    source_platform=self.name,
                    source_reliability="high",
                )
            )
            if query.limit_per_source and len(results) >= query.limit_per_source:
                break
        return results


@register_adapter("himalayas")
class HimalayasAdapter(_BaseFeedAdapter):
    """Adapter for Himalayas's public remote jobs JSON API."""

    name: ClassVar[str] = "himalayas"
    default_feed_url: ClassVar[str] = "https://himalayas.app/jobs/api"
    default_attribution: ClassVar[str] = (
        "Job listing sourced via Himalayas (himalayas.app). Link back to original listing."
    )

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        payload = self._get_response().json()
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceFetchError("Malformed Himalayas response: expected 'jobs' list.")

        fetched_at = datetime.now(UTC)
        results: list[RawJobPosting] = []
        for item in payload["jobs"]:
            if not isinstance(item, dict):
                continue
            guid = str(item.get("guid") or item.get("applicationLink") or "").strip()
            title = str(item.get("title") or "").strip()
            company = str(item.get("companyName") or "").strip() or "Unknown"
            app_link = str(item.get("applicationLink") or "").strip()
            listing_url = guid if is_http_url(guid) else app_link
            if not guid or not title or not is_http_url(listing_url):
                continue

            locs = item.get("locationRestrictions") or []
            loc = ", ".join(str(x) for x in locs if x) if isinstance(locs, list) and locs else "Remote"
            desc = strip_html(str(item.get("description") or item.get("excerpt") or ""))
            if not matches_query(title=title, description=desc, location=loc, query=query):
                continue

            min_s = item.get("minSalary")
            max_s = item.get("maxSalary")
            cur = str(item.get("currency") or "").strip() or None
            comp_text = f"{cur or 'USD'} {min_s or ''}-{max_s or ''}".strip("-") if (min_s or max_s) else None

            results.append(
                RawJobPosting(
                    source=self.name,
                    source_id=guid,
                    title=title,
                    company_name=company,
                    location_raw=f"Remote - {loc}" if "remote" not in loc.lower() else loc,
                    listing_url=listing_url,
                    application_url=app_link if is_http_url(app_link) else listing_url,
                    description_raw=desc,
                    posted_at=parse_iso_datetime(item.get("pubDate")),
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                    employment_type=str(item.get("employmentType") or "").lower().replace(" ", "_") or None,
                    work_mode="remote",
                    compensation_text=comp_text,
                    compensation_min=float(min_s) if min_s else None,
                    compensation_max=float(max_s) if max_s else None,
                    compensation_currency=cur,
                    application_deadline=parse_iso_datetime(item.get("expiryDate")),
                    source_platform=self.name,
                    source_reliability="high",
                )
            )
            if query.limit_per_source and len(results) >= query.limit_per_source:
                break
        return results


@register_adapter("weworkremotely")
class WeWorkRemotelyAdapter(_BaseFeedAdapter):
    """Adapter for We Work Remotely's public RSS feed."""

    name: ClassVar[str] = "weworkremotely"
    default_feed_url: ClassVar[str] = "https://weworkremotely.com/remote-jobs.rss"
    default_attribution: ClassVar[str] = (
        "Job listing sourced via We Work Remotely (weworkremotely.com). Link back to original listing."
    )

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        xml_text = self._get_response().text
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            raise SourceFetchError(f"Malformed WeWorkRemotely RSS XML: {exc}") from exc

        fetched_at = datetime.now(UTC)
        results: list[RawJobPosting] = []
        for item in root.findall("./channel/item"):
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if not raw_title or not is_http_url(link):
                continue

            if ":" in raw_title:
                company, title = raw_title.split(":", 1)
                company = company.strip() or "Unknown"
                title = title.strip() or raw_title
            else:
                company, title = "Unknown", raw_title

            region = (item.findtext("region") or "Remote").strip()
            job_type = (item.findtext("type") or "").strip().lower().replace("-", "_").replace(" ", "_") or None
            desc = strip_html(item.findtext("description") or "")
            if not matches_query(title=title, description=desc, location=region, query=query):
                continue

            posted_at: datetime | None = None
            pub_raw = (item.findtext("pubDate") or "").strip()
            if pub_raw:
                try:
                    dt = parsedate_to_datetime(pub_raw)
                    posted_at = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
                except Exception:
                    posted_at = None

            guid = (item.findtext("guid") or link).strip()
            results.append(
                RawJobPosting(
                    source=self.name,
                    source_id=guid,
                    title=title,
                    company_name=company,
                    location_raw=region,
                    listing_url=link,
                    application_url=link,
                    description_raw=desc,
                    posted_at=posted_at,
                    fetched_at=fetched_at,
                    attribution_required=self._attribution_required,
                    attribution_text=self._attribution_text,
                    employment_type=job_type,
                    work_mode="remote",
                    source_platform=self.name,
                    source_reliability="high",
                )
            )
            if query.limit_per_source and len(results) >= query.limit_per_source:
                break
        return results
