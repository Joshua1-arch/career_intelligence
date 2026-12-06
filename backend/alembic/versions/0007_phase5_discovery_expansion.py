"""Phase 5: job discovery expansion, unified extraction fields, and source management.

Revision ID: 0007_phase5_discovery_expansion
Revises: 0006_phase4_stage3_interview_prep
Create Date: 2026-12-06
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_phase5_discovery_expansion"
down_revision: str | None = "0006_phase4_stage3_interview_prep"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_configs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_name", sa.String(64), nullable=False),
        sa.Column("category", sa.String(64), nullable=False, server_default="job_board"),
        sa.Column("source_type", sa.String(64), nullable=False, server_default="json_api"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "requires_credentials",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("credentials_env_vars", sa.JSON(), nullable=False),
        sa.Column("api_status", sa.String(32), nullable=False, server_default="ready"),
        sa.Column("reliability", sa.String(32), nullable=False, server_default="standard"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "opportunities_discovered",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "valid_opportunities_extracted",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "duplicates_detected",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("source_name", name="uq_source_configs_name"),
    )
    op.create_index("ix_source_configs_source_name", "source_configs", ["source_name"])
    op.create_index("ix_source_configs_enabled", "source_configs", ["enabled"])

    op.add_column(
        "job_opportunities",
        sa.Column("employment_type", sa.String(64), nullable=False, server_default="unknown"),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("work_mode", sa.String(32), nullable=False, server_default="unknown"),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("compensation_text", sa.String(255), nullable=True),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("compensation_min", sa.Float(), nullable=True),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("compensation_max", sa.Float(), nullable=True),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("compensation_currency", sa.String(16), nullable=True),
    )
    op.add_column(
        "job_opportunities",
        sa.Column(
            "experience_level",
            sa.String(64),
            nullable=False,
            server_default="unspecified",
        ),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("education_requirements", sa.Text(), nullable=True),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("responsibilities", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("application_deadline", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("source_platform", sa.String(64), nullable=False, server_default=""),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("source_author", sa.String(255), nullable=True),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("is_direct_employer", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("is_incomplete", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("scam_risk_flags", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "job_opportunities",
        sa.Column(
            "source_reliability",
            sa.String(32),
            nullable=False,
            server_default="standard",
        ),
    )
    op.add_column(
        "job_opportunities",
        sa.Column("is_saved", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "ix_job_opportunities_employment_type", "job_opportunities", ["employment_type"]
    )
    op.create_index("ix_job_opportunities_work_mode", "job_opportunities", ["work_mode"])
    op.create_index(
        "ix_job_opportunities_experience_level", "job_opportunities", ["experience_level"]
    )
    op.create_index(
        "ix_job_opportunities_source_platform", "job_opportunities", ["source_platform"]
    )
    op.create_index(
        "ix_job_opportunities_is_incomplete", "job_opportunities", ["is_incomplete"]
    )
    op.create_index("ix_job_opportunities_is_saved", "job_opportunities", ["is_saved"])

    op.execute(
        "UPDATE job_opportunities SET source_platform = source WHERE source_platform = ''"
    )


def downgrade() -> None:
    op.drop_index("ix_job_opportunities_is_saved", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_is_incomplete", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_source_platform", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_experience_level", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_work_mode", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_employment_type", table_name="job_opportunities")
    for col in (
        "is_saved",
        "source_reliability",
        "scam_risk_flags",
        "is_incomplete",
        "is_direct_employer",
        "source_author",
        "source_platform",
        "application_deadline",
        "responsibilities",
        "education_requirements",
        "experience_level",
        "compensation_currency",
        "compensation_max",
        "compensation_min",
        "compensation_text",
        "work_mode",
        "employment_type",
    ):
        op.drop_column("job_opportunities", col)

    op.drop_index("ix_source_configs_enabled", table_name="source_configs")
    op.drop_index("ix_source_configs_source_name", table_name="source_configs")
    op.drop_table("source_configs")
