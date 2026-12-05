"""Pydantic schemas for job discovery, normalization, eligibility, and API responses."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class RemoteScope(StrEnum):
    """Granular remote work scope derived from posting location/description."""

    GLOBAL = "global"
    RESTRICTED = "restricted"
    UNSPECIFIED = "unspecified"
    ONSITE_OR_HYBRID = "onsite_or_hybrid"
    UNKNOWN = "unknown"


class EligibilityStatus(StrEnum):
    """Conservative country eligibility status (generic 'Remote' != Nigeria-eligible)."""

    VERIFIED_ELIGIBLE = "verified_eligible"
    EXCLUDED = "excluded"
    NEEDS_REVIEW = "needs_review"


class SearchQuery(BaseModel):
    """Query parameters passed into job source adapters."""

    keywords: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    limit_per_source: int | None = Field(default=50, ge=1, le=500)


class RawJobPosting(BaseModel):
    """Uniform intermediate DTO returned by every ``JobSourceAdapter``."""

    source: str
    source_id: str
    title: str
    company_name: str
    location_raw: str = ""
    listing_url: str
    application_url: str | None = None
    description_raw: str = ""
    posted_at: datetime | None = None
    fetched_at: datetime
    attribution_required: bool = False
    attribution_text: str | None = None


class CountryEligibilityResult(BaseModel):
    """Structured country/work-authorization parsing result."""

    remote_scope: RemoteScope
    eligible_countries: list[str] = Field(default_factory=list)
    excluded_countries: list[str] = Field(default_factory=list)
    work_auth_requirements: str | None = None
    eligibility_status: EligibilityStatus


class JobOpportunityOut(BaseModel):
    """API response schema for stored job opportunities."""

    id: str
    source: str
    source_id: str
    company_name: str
    title: str
    location_raw: str
    remote_scope: str
    eligible_countries: list[str]
    excluded_countries: list[str]
    work_auth_requirements: str | None
    eligibility_status: str
    listing_url: str
    canonical_url: str
    application_url: str | None
    attribution_required: bool
    attribution_text: str | None
    description_normalized: str
    content_fingerprint: str | None
    possible_duplicate_of_id: str | None
    duplicate_similarity: float | None
    posted_at: datetime | None
    discovered_at: datetime

    model_config = {"from_attributes": True}


class DiscoveryRunRequest(BaseModel):
    """Request payload for triggering a multi-source discovery run."""

    sources: list[str] = Field(default_factory=lambda: ["remotive", "remoteok", "greenhouse"])
    keywords: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    limit_per_source: int = Field(default=30, ge=1, le=200)


class DiscoveryRunOut(BaseModel):
    """API response summary for a completed discovery run."""

    run_id: str
    sources_requested: list[str]
    total_fetched: int
    new_stored: int
    exact_duplicates: int
    near_duplicates_flagged: int
    errors: list[str]
    started_at: datetime
    completed_at: datetime | None
