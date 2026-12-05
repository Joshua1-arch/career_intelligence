"""Phase 4 Stage 2 tracking enhancements (follow_up_date column).

Revision ID: 0005_phase4_stage2_tracking
Revises: 0004_phase4_tailoring
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_phase4_stage2_tracking"
down_revision: str | None = "0004_phase4_tailoring"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "application_records",
        sa.Column("follow_up_date", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("application_records", "follow_up_date")
