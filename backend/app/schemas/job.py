"""Pydantic schemas for Phase 2 job discovery, eligibility, boards, and dashboard."""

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
    """Summary eligibility status preserved for filtering compatibility."""

    VERIFIED_ELIGIBLE = "verified_eligible"
    EXCLUDED = "excluded"
    NEEDS_REVIEW = "needs_review"


class CountryEligibilityStatus(StrEnum):
    """Granular status distinguishing source claims from verified Nigeria eligibility."""

    EXPLICITLY_ELIGIBLE = "explicitly_eligible"
    SOURCE_CLAIMED_GLOBAL = "source_claimed_global"
    EXCLUDED = "excluded"
    NEEDS_VERIFICATION = "needs_verification"


class WorkAuthorizationStatus(StrEnum):
    """Parsed work-authorization constraint state."""

    UNSPECIFIED = "unspecified"
    SPONSORSHIP_UNAVAILABLE = "sponsorship_unavailable"
    REGION_WORK_AUTH_REQUIRED = "region_work_auth_required"
    OPEN_OR_CONTRACTOR = "open_or_contractor"


class FreshnessStatus(StrEnum):
    """Feed-age freshness status (separate from verified application availability)."""

    FRESH = "fresh"
    AGING = "aging"
    STALE = "stale"


class ApplicationAvailability(StrEnum):
    """Verified application openness (separate from feed presence/freshness)."""

    UNVERIFIED = "unverified"
    OPEN_VERIFIED = "open_verified"
    CLOSED_VERIFIED = "closed_verified"
    CHECK_INCONCLUSIVE = "check_inconclusive"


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
    """Separated country, source-claim, work-auth, and evidence result."""

    remote_scope: RemoteScope
    eligible_countries: list[str] = Field(default_factory=list)
    excluded_countries: list[str] = Field(default_factory=list)
    work_auth_requirements: str | None = None
    eligibility_status: EligibilityStatus
    source_claimed_eligibility: str
    country_eligibility_status: CountryEligibilityStatus
    work_authorization_status: WorkAuthorizationStatus
    eligibility_evidence: str


class JobOpportunityOut(BaseModel):
    """API response schema for stored job opportunities."""

    id: str
    source: str
    source_id: str
    company_name: str
    title: str
    location_raw: str
    category: str
    normalized_skills: list[str]
    remote_scope: str
    eligible_countries: list[str]
    excluded_countries: list[str]
    work_auth_requirements: str | None
    eligibility_status: str
    source_claimed_eligibility: str
    country_eligibility_status: str
    work_authorization_status: str
    eligibility_evidence: str
    listing_url: str
    canonical_url: str
    application_url: str | None
    attribution_required: bool
    attribution_text: str | None
    description_normalized: str
    content_fingerprint: str | None
    possible_duplicate_of_id: str | None
    duplicate_similarity: float | None
    duplicate_reason: str | None
    is_active: bool
    freshness_status: str
    application_availability: str
    expiration_reason: str | None
    last_seen_at: datetime
    liveness_checked_at: datetime | None
    posted_at: datetime | None
    discovered_at: datetime

    model_config = {"from_attributes": True}


class DiscoveryRunRequest(BaseModel):
    """Request payload for triggering a multi-source discovery run."""

    sources: list[str] = Field(
        default_factory=lambda: ["remotive", "remoteok", "greenhouse", "ashby", "lever"]
    )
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


class SourceBoardCreate(BaseModel):
    """Create or upsert a configurable ATS board entry."""

    provider: str = Field(pattern="^(greenhouse|ashby|lever)$")
    board_token: str = Field(min_length=1, max_length=128)
    company_name: str = Field(min_length=1, max_length=255)
    source_url: str | None = Field(default=None, max_length=1024)
    category_hint: str | None = Field(default=None, max_length=64)
    enabled: bool = True


class SourceBoardUpdate(BaseModel):
    """Update fields on an existing configured board."""

    company_name: str | None = Field(default=None, min_length=1, max_length=255)
    source_url: str | None = Field(default=None, max_length=1024)
    category_hint: str | None = Field(default=None, max_length=64)
    enabled: bool | None = None


class SourceBoardOut(BaseModel):
    """API representation of a configured ATS board."""

    id: str
    provider: str
    board_token: str
    company_name: str
    source_url: str
    category_hint: str | None
    enabled: bool
    last_synced_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class JobStatsOut(BaseModel):
    """Aggregate counts for the searchable opportunity dashboard."""

    total_jobs: int
    active_jobs: int
    expired_jobs: int
    by_source: dict[str, int]
    by_category: dict[str, int]
    by_country_eligibility: dict[str, int]
    by_freshness: dict[str, int]
    by_application_availability: dict[str, int] = Field(default_factory=dict)
