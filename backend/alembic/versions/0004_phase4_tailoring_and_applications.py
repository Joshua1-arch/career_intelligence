"""Phase 4 Stage 1 tailored packages and application preparation tracking tables.

Revision ID: 0004_phase4_tailoring
Revises: 0003_phase3_profile_and_matching
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_phase4_tailoring"
down_revision: str | None = "0003_phase3_profile_and_matching"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tailored_packages",
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("job_content_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("analysis_mode", sa.String(length=32), nullable=False, server_default="deterministic_fallback"),
        sa.Column("ai_status", sa.String(length=32), nullable=False, server_default="unavailable"),
        sa.Column("tailored_headline", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("tailored_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("selected_skills", sa.JSON(), nullable=False),
        sa.Column("tailored_experiences", sa.JSON(), nullable=False),
        sa.Column("tailored_projects", sa.JSON(), nullable=False),
        sa.Column("education_snapshot", sa.JSON(), nullable=False),
        sa.Column("languages_snapshot", sa.JSON(), nullable=False),
        sa.Column("certifications_snapshot", sa.JSON(), nullable=False),
        sa.Column("cover_letter", sa.Text(), nullable=False, server_default=""),
        sa.Column("comparison_summary", sa.JSON(), nullable=False),
        sa.Column("missing_qualification_warnings", sa.JSON(), nullable=False),
        sa.Column("truthfulness_checks", sa.JSON(), nullable=False),
        sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="pending_review"),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("docx_cv_path", sa.String(length=512), nullable=True),
        sa.Column("pdf_cv_path", sa.String(length=512), nullable=True),
        sa.Column("docx_cover_letter_path", sa.String(length=512), nullable=True),
        sa.Column("pdf_cover_letter_path", sa.String(length=512), nullable=True),
        sa.Column("model_used", sa.String(length=128), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["job_opportunities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "profile_id", "profile_version", name="uq_tailored_job_prof_ver"),
    )
    op.create_index("ix_tailored_packages_job_id", "tailored_packages", ["job_id"])
    op.create_index("ix_tailored_packages_profile_id", "tailored_packages", ["profile_id"])
    op.create_index("ix_tailored_packages_approval_status", "tailored_packages", ["approval_status"])

    op.create_table(
        "application_records",
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("tailored_package_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="prepared"),
        sa.Column("eligibility_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("liveness_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("package_approved", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("auto_submit_blocked", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("external_application_url", sa.String(length=1024), nullable=True),
        sa.Column("submission_channel", sa.String(length=128), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["job_opportunities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tailored_package_id"], ["tailored_packages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", name="uq_application_record_job"),
    )
    op.create_index("ix_application_records_job_id", "application_records", ["job_id"])
    op.create_index("ix_application_records_status", "application_records", ["status"])


def downgrade() -> None:
    op.drop_index("ix_application_records_status", table_name="application_records")
    op.drop_index("ix_application_records_job_id", table_name="application_records")
    op.drop_table("application_records")

    op.drop_index("ix_tailored_packages_approval_status", table_name="tailored_packages")
    op.drop_index("ix_tailored_packages_profile_id", table_name="tailored_packages")
    op.drop_index("ix_tailored_packages_job_id", table_name="tailored_packages")
    op.drop_table("tailored_packages")
