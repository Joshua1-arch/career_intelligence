"""SQLAlchemy 2.0 ORM models for companies, source boards, discovery runs, and jobs."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class UUIDPKMixin:
    """UUID string primary key portable across SQLite and PostgreSQL."""

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )


class TimestampMixin:
    """Audit timestamps portable across SQLite and PostgreSQL."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class CompanyModel(UUIDPKMixin, TimestampMixin, Base):
    """Normalized company record."""

    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("name", name="uq_companies_name"),)

    name: Mapped[str] = mapped_column(String(255))
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)


class SourceBoardModel(UUIDPKMixin, TimestampMixin, Base):
    """Configurable ATS company board registry (Greenhouse, Ashby, Lever)."""

    __tablename__ = "source_boards"
    __table_args__ = (
        UniqueConstraint("provider", "board_token", name="uq_source_boards_provider_token"),
    )

    provider: Mapped[str] = mapped_column(String(32), index=True)
    board_token: Mapped[str] = mapped_column(String(128))
    company_name: Mapped[str] = mapped_column(String(255))
    source_url: Mapped[str] = mapped_column(Text, default="")
    category_hint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class DiscoveryRunModel(UUIDPKMixin, Base):
    """Audit log of a multi-source discovery execution."""

    __tablename__ = "discovery_runs"

    sources_requested: Mapped[list[str]] = mapped_column(JSON, default=list)
    query_params: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    total_fetched: Mapped[int] = mapped_column(Integer, default=0)
    new_stored: Mapped[int] = mapped_column(Integer, default=0)
    exact_duplicates: Mapped[int] = mapped_column(Integer, default=0)
    near_duplicates_flagged: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list[str]] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class JobOpportunityModel(UUIDPKMixin, TimestampMixin, Base):
    """Normalized, deduplicated job opportunity with Phase 2 intelligence fields."""

    __tablename__ = "job_opportunities"
    __table_args__ = (
        UniqueConstraint("source", "source_id", name="uq_job_opportunities_source"),
        UniqueConstraint("canonical_url", name="uq_job_opportunities_canonical_url"),
    )

    source: Mapped[str] = mapped_column(String(64), index=True)
    source_id: Mapped[str] = mapped_column(String(255))
    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("companies.id"), nullable=True
    )
    company_name: Mapped[str] = mapped_column(String(255), index=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    location_raw: Mapped[str] = mapped_column(String(255), default="")

    # Phase 2 categorized domain & normalized skills
    category: Mapped[str] = mapped_column(String(64), default="other", index=True)
    normalized_skills: Mapped[list[str]] = mapped_column(JSON, default=list)

    # Separated country & work-authorization eligibility fields
    remote_scope: Mapped[str] = mapped_column(String(32), default="unknown", index=True)
    eligible_countries: Mapped[list[str]] = mapped_column(JSON, default=list)
    excluded_countries: Mapped[list[str]] = mapped_column(JSON, default=list)
    work_auth_requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    eligibility_status: Mapped[str] = mapped_column(
        String(32), default="needs_review", index=True
    )
    source_claimed_eligibility: Mapped[str] = mapped_column(
        String(64), default="unknown", index=True
    )
    country_eligibility_status: Mapped[str] = mapped_column(
        String(64), default="needs_verification", index=True
    )
    work_authorization_status: Mapped[str] = mapped_column(
        String(64), default="unspecified", index=True
    )
    eligibility_evidence: Mapped[str] = mapped_column(Text, default="")

    # Source attribution & URLs
    listing_url: Mapped[str] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(String(1024))
    application_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    attribution_required: Mapped[bool] = mapped_column(Boolean, default=False)
    attribution_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Description & non-destructive cross-platform near-duplicate tracking
    description_raw: Mapped[str] = mapped_column(Text, default="")
    description_normalized: Mapped[str] = mapped_column(Text, default="")
    content_fingerprint: Mapped[str | None] = mapped_column(
        String(16), nullable=True, index=True
    )
    possible_duplicate_of_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("job_opportunities.id"), nullable=True
    )
    duplicate_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    duplicate_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Freshness (feed age) kept separate from verified application availability
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    freshness_status: Mapped[str] = mapped_column(
        String(32), default="fresh", index=True
    )
    application_availability: Mapped[str] = mapped_column(
        String(32), default="unverified", index=True
    )
    expiration_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    liveness_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    posted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    discovery_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("discovery_runs.id"), nullable=True
    )

    # Phase 5: Unified extraction, quality, compensation, and bookmarking
    employment_type: Mapped[str] = mapped_column(String(64), default="unknown", index=True)
    work_mode: Mapped[str] = mapped_column(String(32), default="unknown", index=True)
    compensation_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    compensation_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    compensation_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    compensation_currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    experience_level: Mapped[str] = mapped_column(
        String(64), default="unspecified", index=True
    )
    education_requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    responsibilities: Mapped[list[str]] = mapped_column(JSON, default=list)
    application_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source_platform: Mapped[str] = mapped_column(String(64), default="", index=True)
    source_author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_direct_employer: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_incomplete: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    scam_risk_flags: Mapped[list[str]] = mapped_column(JSON, default=list)
    source_reliability: Mapped[str] = mapped_column(String(32), default="standard")
    is_saved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class SourceConfigModel(UUIDPKMixin, TimestampMixin, Base):
    """Per-source health, credentials status, and discovery telemetry."""

    __tablename__ = "source_configs"
    __table_args__ = (UniqueConstraint("source_name", name="uq_source_configs_name"),)

    source_name: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(64), default="job_board")
    source_type: Mapped[str] = mapped_column(String(64), default="json_api")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    requires_credentials: Mapped[bool] = mapped_column(Boolean, default=False)
    credentials_env_vars: Mapped[list[str]] = mapped_column(JSON, default=list)
    api_status: Mapped[str] = mapped_column(String(32), default="ready")
    reliability: Mapped[str] = mapped_column(String(32), default="standard")
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    opportunities_discovered: Mapped[int] = mapped_column(Integer, default=0)
    valid_opportunities_extracted: Mapped[int] = mapped_column(Integer, default=0)
    duplicates_detected: Mapped[int] = mapped_column(Integer, default=0)
