"""Shared fixtures for Phase 4 Stage 3 Slice 3 insight tests."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.tailoring import ApplicationRecordModel
from tests.test_tailoring import _seed_job

UTC = UTC


def seed_applied(
    db: Session,
    *,
    sid: str,
    applied_at: datetime,
    status: str = "applied_manually",
) -> ApplicationRecordModel:
    job = _seed_job(
        db,
        sid=sid,
        title="Engineer",
        company="Acme",
        location="Remote",
        description="Python.",
    )
    app_rec = ApplicationRecordModel(
        job_id=job.id,
        status=status,
        applied_at=applied_at,
        eligibility_confirmed=True,
        liveness_confirmed=True,
    )
    db.add(app_rec)
    db.flush()
    return app_rec
