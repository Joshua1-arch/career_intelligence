"""SQLAlchemy 2.0 ORM models for requirement extraction, matching, and skills gaps."""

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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.job import Base, TimestampMixin, UUIDPKMixin, utcnow


class JobRequirementExtractionModel(UUIDPKMixin, TimestampMixin, Base):
    """Cached structured requirements extracted from a job opportunity."""

    __tablename__ = "job_requirement_extractions"
    __table_args__ = (
        UniqueConstraint("job_id", "job_content_hash", name="uq_job_req_job_hash"),
    )

    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("job_opportunities.id", ondelete="CASCADE"), index=True
    )
    job_content_hash: Mapped[str] = mapped_column(String(64), index=True)
    extraction_mode: Mapped[str] = mapped_column(String(32), default="deterministic_fallback")

    required_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    preferred_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    responsibilities: Mapped[list[str]] = mapped_column(JSON, default=list)
    required_experience: Mapped[str | None] = mapped_column(Text, nullable=True)
    education_requirements: Mapped[str | None] = mapped_column(Text, nullable=True)
    domain_knowledge: Mapped[list[str]] = mapped_column(JSON, default=list)
    employment_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    working_arrangement: Mapped[str | None] = mapped_column(String(64), nullable=True)
    seniority_level: Mapped[str | None] = mapped_column(String(64), nullable=True)

    model_used: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)


class MatchingRunModel(UUIDPKMixin, Base):
    """Audit log of a batch opportunity matching execution."""

    __tablename__ = "matching_runs"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    profile_version: Mapped[int] = mapped_column(Integer, default=1)
    total_evaluated: Mapped[int] = mapped_column(Integer, default=0)
    ai_analyzed: Mapped[int] = mapped_column(Integer, default=0)
    deterministic_only: Mapped[int] = mapped_column(Integer, default=0)
    cache_hits: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list[str]] = mapped_column(JSON, default=list)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class MatchResultModel(UUIDPKMixin, TimestampMixin, Base):
    """Cached, explainable match score pairing a JobOpportunity and CareerProfile."""

    __tablename__ = "match_results"
    __table_args__ = (
        UniqueConstraint("job_id", "profile_id", name="uq_match_results_job_profile"),
    )

    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("job_opportunities.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    matching_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("matching_runs.id", ondelete="SET NULL"), nullable=True
    )
    profile_version: Mapped[int] = mapped_column(Integer, default=1)
    job_content_hash: Mapped[str] = mapped_column(String(64), default="")

    overall_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    match_category: Mapped[str] = mapped_column(String(32), default="poor_match", index=True)
    confidence: Mapped[str] = mapped_column(String(16), default="medium")
    analysis_mode: Mapped[str] = mapped_column(String(32), default="deterministic_fallback")
    ai_status: Mapped[str] = mapped_column(String(32), default="unavailable")

    component_scores: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    strengths: Mapped[list[str]] = mapped_column(JSON, default=list)
    relevant_experience: Mapped[list[str]] = mapped_column(JSON, default=list)
    relevant_education: Mapped[list[str]] = mapped_column(JSON, default=list)
    transferable_skills: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)
    missing_required_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    missing_preferred_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    potential_concerns: Mapped[list[str]] = mapped_column(JSON, default=list)
    eligibility_summary: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    explanation: Mapped[str] = mapped_column(Text, default="")

    # Manual review persistence
    review_status: Mapped[str] = mapped_column(String(32), default="unreviewed", index=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    model_used: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)

    skills_gaps: Mapped[list[SkillsGapModel]] = relationship(
        back_populates="match_result", cascade="all, delete-orphan"
    )


class SkillsGapModel(UUIDPKMixin, Base):
    """Per-requirement skills-gap classification linked to a match result."""

    __tablename__ = "skills_gaps"

    match_result_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("match_results.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("job_opportunities.id", ondelete="CASCADE"), index=True
    )
    requirement: Mapped[str] = mapped_column(String(255))
    requirement_type: Mapped[str] = mapped_column(String(32), default="mandatory")
    classification: Mapped[str] = mapped_column(String(32), index=True)
    profile_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    why_it_matters: Mapped[str] = mapped_column(Text, default="")
    learnable: Mapped[bool] = mapped_column(Boolean, default=True)
    learning_priority: Mapped[str] = mapped_column(String(16), default="medium")
    is_application_blocker: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    match_result: Mapped[MatchResultModel] = relationship(back_populates="skills_gaps")
