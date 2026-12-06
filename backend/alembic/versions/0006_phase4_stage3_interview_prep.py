"""Phase 4 Stage 3: application timeline, interview briefs, and sessions.

Revision ID: 0006_phase4_stage3_interview_prep
Revises: 0005_phase4_stage2_tracking
Create Date: 2026-12-05
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0006_phase4_stage3_interview_prep"
down_revision: str | None = "0005_phase4_stage2_tracking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "interview_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "application_id",
            sa.String(36),
            sa.ForeignKey("application_records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("round_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="scheduled"),
        sa.Column("interviewer_name", sa.String(255), nullable=True),
        sa.Column("interviewer_role", sa.String(255), nullable=True),
        sa.Column("mode", sa.String(30), nullable=True),
        sa.Column("questions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("overall_reflection", sa.Text(), nullable=True),
        sa.Column("struggled_areas", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("improvement_notes", sa.Text(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_interview_sessions_application_id", "interview_sessions", ["application_id"]
    )
    op.create_index("ix_interview_sessions_status", "interview_sessions", ["status"])
    op.create_index("ix_interview_sessions_deleted_at", "interview_sessions", ["deleted_at"])

    op.create_table(
        "application_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "application_id",
            sa.String(36),
            sa.ForeignKey("application_records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("from_status", sa.String(40), nullable=True),
        sa.Column("to_status", sa.String(40), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("summary", sa.String(255), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "related_interview_id",
            sa.String(36),
            sa.ForeignKey("interview_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_application_events_application_id", "application_events", ["application_id"])
    op.create_index("ix_application_events_event_type", "application_events", ["event_type"])
    op.create_index("ix_application_events_source", "application_events", ["source"])
    op.create_index("ix_application_events_occurred_at", "application_events", ["occurred_at"])
    op.create_index(
        "ix_application_events_application_occurred",
        "application_events",
        ["application_id", "occurred_at"],
    )

    op.create_table(
        "interview_briefs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "application_id",
            sa.String(36),
            sa.ForeignKey("application_records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_id",
            sa.String(36),
            sa.ForeignKey("job_opportunities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("career_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("profile_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("job_content_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column(
            "analysis_mode", sa.String(32), nullable=False, server_default="deterministic_fallback"
        ),
        sa.Column("ai_status", sa.String(32), nullable=False, server_default="unavailable"),
        sa.Column("likely_questions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("star_stories", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("questions_to_ask", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("prep_checklist", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("truthfulness_checks", sa.JSON(), nullable=False),
        sa.Column("company_notes", sa.Text(), nullable=True),
        sa.Column("logistics_notes", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("model_used", sa.String(128), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("application_id", name="uq_interview_brief_application"),
    )
    op.create_index("ix_interview_briefs_application_id", "interview_briefs", ["application_id"])
    op.create_index("ix_interview_briefs_job_id", "interview_briefs", ["job_id"])
    op.create_index("ix_interview_briefs_profile_id", "interview_briefs", ["profile_id"])

    # Legacy baseline: one event per pre-existing application, no status_change.
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, status, applied_at FROM application_records")
    ).fetchall()
    now = datetime.now(UTC)
    for row in rows:
        bind.execute(
            sa.text(
                "INSERT INTO application_events "
                "(id, application_id, event_type, source, occurred_at, summary, details, "
                "created_at, updated_at) "
                "VALUES (:id, :app_id, 'legacy_baseline', 'legacy_baseline', "
                ":occurred_at, :summary, :details, :created_at, :updated_at)"
            ),
            {
                "id": str(uuid.uuid4()),
                "app_id": row.id,
                "occurred_at": row.applied_at or now,
                "summary": "Baseline recorded when the timeline was introduced",
                "details": json.dumps(
                    {"status": row.status, "history_unknown": True}
                ),
                "created_at": now,
                "updated_at": now,
            },
        )


def downgrade() -> None:
    op.drop_table("interview_briefs")
    op.drop_table("application_events")
    op.drop_table("interview_sessions")
