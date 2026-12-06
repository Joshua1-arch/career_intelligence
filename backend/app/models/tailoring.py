"""SQLAlchemy 2.0 ORM models for Phase 4 job-specific tailoring and application tracking."""

from __future__ import annotations

from datetime import datetime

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
from sqlalchemy.orm import Mapped, mapped_column

from app.models.job import Base, TimestampMixin, UUIDPKMixin


class TailoredPackageModel(UUIDPKMixin, TimestampMixin, Base):
    """Tailored CV, cover letter, CV-vs-JD comparison, and human approval record."""

    __tablename__ = "tailored_packages"
    __table_args__ = (
        UniqueConstraint("job_id", "profile_id", "profile_version", name="uq_tailored_job_prof_ver"),
    )

    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("job_opportunities.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    profile_version: Mapped[int] = mapped_column(Integer, default=1)
    job_content_hash: Mapped[str] = mapped_column(String(64), default="")

    analysis_mode: Mapped[str] = mapped_column(String(32), default="deterministic_fallback")
    ai_status: Mapped[str] = mapped_column(String(32), default="unavailable")

    # Structured tailored CV & cover letter content (strictly grounded in verified profile facts)
    tailored_headline: Mapped[str] = mapped_column(String(255), default="")
    tailored_summary: Mapped[str] = mapped_column(Text, default="")
    selected_skills: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    tailored_experiences: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    tailored_projects: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    education_snapshot: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    languages_snapshot: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    certifications_snapshot: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    cover_letter: Mapped[str] = mapped_column(Text, default="")

    # CV vs JD comparison, truthfulness audit, and missing-qualification warnings
    comparison_summary: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    missing_qualification_warnings: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)
    truthfulness_checks: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)

    # Human review & approval gate (never auto-submitted)
    approval_status: Mapped[str] = mapped_column(String(32), default="pending_review", index=True)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Document export artifacts (Stage 2)
    docx_cv_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    pdf_cv_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    docx_cover_letter_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    pdf_cover_letter_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # AI telemetry
    model_used: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)


class ApplicationRecordModel(UUIDPKMixin, TimestampMixin, Base):
    """Human-supervised application preparation and status tracking record."""

    __tablename__ = "application_records"
    __table_args__ = (
        UniqueConstraint("job_id", name="uq_application_record_job"),
    )

    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("job_opportunities.id", ondelete="CASCADE"), index=True
    )
    tailored_package_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tailored_packages.id", ondelete="SET NULL"), nullable=True
    )

    # discovered -> preparing -> ready_for_review -> approved -> applied_manually -> assessment -> interview -> offer -> rejected -> withdrawn
    status: Mapped[str] = mapped_column(String(40), default="preparing", index=True)
    eligibility_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    liveness_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    package_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_submit_blocked: Mapped[bool] = mapped_column(Boolean, default=True)

    external_application_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    submission_channel: Mapped[str | None] = mapped_column(String(128), nullable=True)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    follow_up_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    preparation_checklist: Mapped[dict[str, bool]] = mapped_column(JSON, default=dict)
    submission_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
