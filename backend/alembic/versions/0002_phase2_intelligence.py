"""Phase 2 intelligence fields and configurable source_boards table.

Revision ID: 0002_phase2_intelligence
Revises: 0001_initial
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_phase2_intelligence"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_boards",
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("board_token", sa.String(length=128), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False, server_default=""),
        sa.Column("category_hint", sa.String(length=64), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "board_token", name="uq_source_boards_provider_token"),
    )
    op.create_index("ix_source_boards_enabled", "source_boards", ["enabled"])
    op.create_index("ix_source_boards_provider", "source_boards", ["provider"])

    with op.batch_alter_table("job_opportunities") as batch:
        batch.add_column(sa.Column("category", sa.String(length=64), nullable=False, server_default="other"))
        batch.add_column(sa.Column("normalized_skills", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("source_claimed_eligibility", sa.String(length=64), nullable=False, server_default="unknown"))
        batch.add_column(sa.Column("country_eligibility_status", sa.String(length=64), nullable=False, server_default="needs_verification"))
        batch.add_column(sa.Column("work_authorization_status", sa.String(length=64), nullable=False, server_default="unspecified"))
        batch.add_column(sa.Column("eligibility_evidence", sa.Text(), nullable=False, server_default=""))
        batch.add_column(sa.Column("duplicate_reason", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("freshness_status", sa.String(length=32), nullable=False, server_default="fresh"))
        batch.add_column(sa.Column("application_availability", sa.String(length=32), nullable=False, server_default="unverified"))
        batch.add_column(sa.Column("expiration_reason", sa.Text(), nullable=True))
        batch.add_column(sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("liveness_checked_at", sa.DateTime(timezone=True), nullable=True))

    op.execute("UPDATE job_opportunities SET last_seen_at = discovered_at WHERE last_seen_at IS NULL")
    op.create_index("ix_job_opportunities_application_availability", "job_opportunities", ["application_availability"])
    op.create_index("ix_job_opportunities_category", "job_opportunities", ["category"])
    op.create_index("ix_job_opportunities_country_eligibility_status", "job_opportunities", ["country_eligibility_status"])
    op.create_index("ix_job_opportunities_freshness_status", "job_opportunities", ["freshness_status"])
    op.create_index("ix_job_opportunities_is_active", "job_opportunities", ["is_active"])
    op.create_index("ix_job_opportunities_source_claimed_eligibility", "job_opportunities", ["source_claimed_eligibility"])
    op.create_index("ix_job_opportunities_work_authorization_status", "job_opportunities", ["work_authorization_status"])


def downgrade() -> None:
    op.drop_index("ix_job_opportunities_work_authorization_status", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_source_claimed_eligibility", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_is_active", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_freshness_status", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_country_eligibility_status", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_category", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_application_availability", table_name="job_opportunities")

    with op.batch_alter_table("job_opportunities") as batch:
        batch.drop_column("liveness_checked_at")
        batch.drop_column("last_seen_at")
        batch.drop_column("expiration_reason")
        batch.drop_column("application_availability")
        batch.drop_column("freshness_status")
        batch.drop_column("is_active")
        batch.drop_column("duplicate_reason")
        batch.drop_column("eligibility_evidence")
        batch.drop_column("work_authorization_status")
        batch.drop_column("country_eligibility_status")
        batch.drop_column("source_claimed_eligibility")
        batch.drop_column("normalized_skills")
        batch.drop_column("category")

    op.drop_index("ix_source_boards_provider", table_name="source_boards")
    op.drop_index("ix_source_boards_enabled", table_name="source_boards")
    op.drop_table("source_boards")
