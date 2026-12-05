"""Initial schema for companies, discovery_runs, and job_opportunities.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_companies_name"),
    )

    op.create_table(
        "discovery_runs",
        sa.Column("sources_requested", sa.JSON(), nullable=False),
        sa.Column("query_params", sa.JSON(), nullable=False),
        sa.Column("total_fetched", sa.Integer(), nullable=False),
        sa.Column("new_stored", sa.Integer(), nullable=False),
        sa.Column("exact_duplicates", sa.Integer(), nullable=False),
        sa.Column("near_duplicates_flagged", sa.Integer(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "job_opportunities",
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.String(length=255), nullable=False),
        sa.Column("company_id", sa.String(length=36), nullable=True),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("location_raw", sa.String(length=255), nullable=False),
        sa.Column("remote_scope", sa.String(length=32), nullable=False),
        sa.Column("eligible_countries", sa.JSON(), nullable=False),
        sa.Column("excluded_countries", sa.JSON(), nullable=False),
        sa.Column("work_auth_requirements", sa.Text(), nullable=True),
        sa.Column("eligibility_status", sa.String(length=32), nullable=False),
        sa.Column("listing_url", sa.Text(), nullable=False),
        sa.Column("canonical_url", sa.String(length=1024), nullable=False),
        sa.Column("application_url", sa.Text(), nullable=True),
        sa.Column("attribution_required", sa.Boolean(), nullable=False),
        sa.Column("attribution_text", sa.Text(), nullable=True),
        sa.Column("description_raw", sa.Text(), nullable=False),
        sa.Column("description_normalized", sa.Text(), nullable=False),
        sa.Column("content_fingerprint", sa.String(length=16), nullable=True),
        sa.Column("possible_duplicate_of_id", sa.String(length=36), nullable=True),
        sa.Column("duplicate_similarity", sa.Float(), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discovered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("discovery_run_id", sa.String(length=36), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
        sa.ForeignKeyConstraint(["discovery_run_id"], ["discovery_runs.id"]),
        sa.ForeignKeyConstraint(["possible_duplicate_of_id"], ["job_opportunities.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("canonical_url", name="uq_job_opportunities_canonical_url"),
        sa.UniqueConstraint("source", "source_id", name="uq_job_opportunities_source"),
    )
    op.create_index("ix_job_opportunities_company_name", "job_opportunities", ["company_name"])
    op.create_index("ix_job_opportunities_content_fingerprint", "job_opportunities", ["content_fingerprint"])
    op.create_index("ix_job_opportunities_eligibility_status", "job_opportunities", ["eligibility_status"])
    op.create_index("ix_job_opportunities_remote_scope", "job_opportunities", ["remote_scope"])
    op.create_index("ix_job_opportunities_source", "job_opportunities", ["source"])
    op.create_index("ix_job_opportunities_title", "job_opportunities", ["title"])


def downgrade() -> None:
    op.drop_index("ix_job_opportunities_title", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_source", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_remote_scope", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_eligibility_status", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_content_fingerprint", table_name="job_opportunities")
    op.drop_index("ix_job_opportunities_company_name", table_name="job_opportunities")
    op.drop_table("job_opportunities")
    op.drop_table("discovery_runs")
    op.drop_table("companies")
