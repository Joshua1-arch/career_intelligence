"""Phase 7: add project status column to profile_projects.

Revision ID: 0009_phase7_project_portfolio_status
Revises: 0008_phase6_skills_learning_and_prep
Create Date: 2026-12-06
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_phase7_project_portfolio_status"
down_revision: str | None = "0008_phase6_skills_learning_and_prep"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "profile_projects",
        sa.Column("status", sa.String(32), nullable=False, server_default="completed"),
    )


def downgrade() -> None:
    op.drop_column("profile_projects", "status")
