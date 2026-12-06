"""Phase 4 Stage 3 models: application timeline, interview briefs, and sessions."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.job import Base, TimestampMixin, UUIDPKMixin


class ApplicationEventModel(UUIDPKMixin, TimestampMixin, Base):
    """Append-only application timeline event."""

    __tablename__ = "application_events"
    __table_args__ = (
        Index("ix_application_events_application_occurred", "application_id", "occurred_at"),
    )

    application_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("application_records.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    source: Mapped[str] = mapped_column(String(20), index=True)
    from_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    summary: Mapped[str] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    related_interview_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("interview_sessions.id", ondelete="SET NULL"), nullable=True
    )


class InterviewBriefModel(UUIDPKMixin, TimestampMixin, Base):
    """One persisted interview-preparation brief per application."""

    __tablename__ = "interview_briefs"

    application_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("application_records.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("job_opportunities.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    profile_version: Mapped[int] = mapped_column(Integer, default=0)
    job_content_hash: Mapped[str] = mapped_column(String(64), default="")
    analysis_mode: Mapped[str] = mapped_column(String(32), default="deterministic_fallback")
    ai_status: Mapped[str] = mapped_column(String(32), default="unavailable")
    likely_questions: Mapped[list] = mapped_column(JSON, default=list)
    star_stories: Mapped[list] = mapped_column(JSON, default=list)
    questions_to_ask: Mapped[list] = mapped_column(JSON, default=list)
    prep_checklist: Mapped[list] = mapped_column(JSON, default=list)
    truthfulness_checks: Mapped[dict] = mapped_column(JSON, default=dict)
    company_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    logistics_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)


class InterviewSessionModel(UUIDPKMixin, TimestampMixin, Base):
    """A single interview round, with notes and an explicit optional date."""

    __tablename__ = "interview_sessions"

    application_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("application_records.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(120))
    round_number: Mapped[int] = mapped_column(Integer, default=1)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="scheduled", index=True)
    interviewer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    interviewer_role: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mode: Mapped[str | None] = mapped_column(String(30), nullable=True)
    questions: Mapped[list] = mapped_column(JSON, default=list)
    overall_reflection: Mapped[str | None] = mapped_column(Text, nullable=True)
    struggled_areas: Mapped[list] = mapped_column(JSON, default=list)
    improvement_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
