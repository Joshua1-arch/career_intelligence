"""Phase 6: skills learning plan, application preparation checklist, and submission reference.

Revision ID: 0008_phase6_skills_learning_and_prep
Revises: 0007_phase5_discovery_expansion
Create Date: 2026-12-06
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_phase6_skills_learning_and_prep"
down_revision: str | None = "0007_phase5_discovery_expansion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "learning_plan_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("career_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("skill_name", sa.String(255), nullable=False),
        sa.Column("skill_key", sa.String(255), nullable=False),
        sa.Column(
            "target_job_id",
            sa.String(36),
            sa.ForeignKey("job_opportunities.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("context", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="learning"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "profile_id", "skill_key", name="uq_learning_plan_profile_skill"
        ),
    )
    op.create_index("ix_learning_plan_items_profile_id", "learning_plan_items", ["profile_id"])
    op.create_index("ix_learning_plan_items_skill_name", "learning_plan_items", ["skill_name"])
    op.create_index("ix_learning_plan_items_skill_key", "learning_plan_items", ["skill_key"])
    op.create_index("ix_learning_plan_items_status", "learning_plan_items", ["status"])

    op.add_column(
        "application_records",
        sa.Column(
            "preparation_checklist",
            sa.JSON(),
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "application_records",
        sa.Column("submission_reference", sa.String(255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("application_records", "submission_reference")
    op.drop_column("application_records", "preparation_checklist")

    op.drop_index("ix_learning_plan_items_status", table_name="learning_plan_items")
    op.drop_index("ix_learning_plan_items_skill_key", table_name="learning_plan_items")
    op.drop_index("ix_learning_plan_items_skill_name", table_name="learning_plan_items")
    op.drop_index("ix_learning_plan_items_profile_id", table_name="learning_plan_items")
    op.drop_table("learning_plan_items")
