"""Phase 4 Stage 3 Slice 3: follow-up queue and date recording."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.interview import ApplicationEventModel
from app.models.job import Base
from app.models.tailoring import ApplicationRecordModel
from app.schemas.interview import FollowUpCreate
from app.schemas.tailoring import ApplicationStatus
from app.services.application_insights import ApplicationInsightsService
from app.services.interview_service import InterviewService
from tests._insights_helpers import seed_applied
from tests.test_tailoring import _seed_job


def _events(db: Session, app_id: str) -> list[ApplicationEventModel]:
    return list(
        db.scalars(
            select(ApplicationEventModel)
            .where(ApplicationEventModel.application_id == app_id)
            .order_by(ApplicationEventModel.created_at)
        ).all()
    )


def _bucket_ids(queue) -> dict[str, set[str]]:
    return {
        "overdue": {row.id for row in queue.overdue},
        "this_week": {row.id for row in queue.this_week},
        "later": {row.id for row in queue.later},
    }


def test_follow_up_utc_boundaries_are_exact(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixed_now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(
        "app.services.application_insights.utcnow", lambda: fixed_now
    )
    app = seed_applied(db_session, sid="fu-1", applied_at=fixed_now - timedelta(days=3))

    exactly_now = seed_applied(
        db_session, sid="fu-2", applied_at=fixed_now, status="applied_manually"
    )
    exactly_now.follow_up_date = fixed_now
    just_past = seed_applied(db_session, sid="fu-3", applied_at=fixed_now)
    just_past.follow_up_date = fixed_now - timedelta(seconds=1)
    week_edge = seed_applied(db_session, sid="fu-4", applied_at=fixed_now)
    week_edge.follow_up_date = fixed_now + timedelta(days=7)
    past_week = seed_applied(db_session, sid="fu-5", applied_at=fixed_now)
    past_week.follow_up_date = fixed_now + timedelta(days=7, seconds=1)
    terminal = seed_applied(db_session, sid="fu-6", applied_at=fixed_now, status="rejected")
    terminal.follow_up_date = fixed_now - timedelta(days=1)
    cleared = seed_applied(db_session, sid="fu-7", applied_at=fixed_now)
    cleared.follow_up_date = None
    db_session.flush()

    buckets = _bucket_ids(ApplicationInsightsService(db_session).follow_up_queue())
    assert buckets["overdue"] == {exactly_now.id, just_past.id}
    assert buckets["this_week"] == {week_edge.id}
    assert buckets["later"] == {past_week.id}
    assert terminal.id not in set().union(*buckets.values())
    assert cleared.id not in set().union(*buckets.values())
    assert app.id not in set().union(*buckets.values())


def test_follow_up_set_change_and_clear_write_events(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixed_now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(
        "app.services.interview_service.utcnow", lambda: fixed_now
    )
    app = seed_applied(
        db_session, sid="fu-events", applied_at=datetime(2026, 12, 1, tzinfo=UTC)
    )
    service = InterviewService(db_session)
    occurred = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)

    first = service.record_follow_up(
        app.id,
        FollowUpCreate(occurred_at=occurred, next_follow_up_date="2026-12-11"),
    )
    stored = app.follow_up_date
    assert stored.hour == 9
    assert stored.minute == 0
    assert first.details["previous_follow_up_date"] is None
    assert first.details["next_follow_up_date"].startswith("2026-12-11T09:00")

    service.record_follow_up(
        app.id,
        FollowUpCreate(
            occurred_at=occurred,
            next_follow_up_date=datetime(2026, 12, 12, 15, 0, tzinfo=UTC),
        ),
    )
    change = _events(db_session, app.id)[-1]
    assert change.event_type == "follow_up"
    assert change.details["previous_follow_up_date"].startswith("2026-12-11T09:00")
    assert change.details["next_follow_up_date"].startswith("2026-12-12T15:00")

    service.record_follow_up(
        app.id, FollowUpCreate(occurred_at=occurred, next_follow_up_date=None)
    )
    cleared = _events(db_session, app.id)[-1]
    assert app.follow_up_date is None
    assert cleared.details["next_follow_up_date"] is None
    assert cleared.details["previous_follow_up_date"].startswith("2026-12-12T15:00")

    with pytest.raises(ValueError):
        service.record_follow_up(
            app.id,
            FollowUpCreate(occurred_at=occurred, next_follow_up_date=occurred),
        )


def test_backdated_occurred_at_cannot_bypass_future_date_validation(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixed_now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(
        "app.services.interview_service.utcnow", lambda: fixed_now
    )
    app = seed_applied(
        db_session, sid="fu-backdated", applied_at=datetime(2026, 12, 1, tzinfo=UTC)
    )

    with pytest.raises(ValueError, match="future"):
        InterviewService(db_session).record_follow_up(
            app.id,
            FollowUpCreate(
                occurred_at=fixed_now - timedelta(days=30),
                next_follow_up_date=fixed_now - timedelta(days=1),
            ),
        )

    assert app.follow_up_date is None
    assert _events(db_session, app.id) == []


def test_follow_up_without_next_date_only_records_history(db_session: Session) -> None:
    app = seed_applied(
        db_session, sid="fu-history", applied_at=datetime(2026, 12, 1, tzinfo=UTC)
    )
    existing = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
    app.follow_up_date = existing
    db_session.flush()

    event = InterviewService(db_session).record_follow_up(
        app.id,
        FollowUpCreate(
            occurred_at=datetime(2026, 12, 10, 10, 0, tzinfo=UTC), notes="Emailed"
        ),
    )
    assert app.follow_up_date == existing
    assert event.summary == "Follow-up recorded"
    assert event.notes == "Emailed"


def test_follow_up_endpoint_and_queue(tmp_path) -> None:
    now = datetime.now(UTC)
    db_url = f"sqlite:///{(tmp_path / 'followups.db').as_posix()}"
    app = create_app(database_url=db_url)
    Base.metadata.create_all(bind=app.state.engine)
    session = app.state.session_factory()
    job = _seed_job(
        session,
        sid="fu-api",
        title="API Engineer",
        company="Acme",
        location="Remote",
        description="Python.",
    )
    record = ApplicationRecordModel(
        job_id=job.id,
        status=ApplicationStatus.APPLIED_MANUALLY.value,
        applied_at=now - timedelta(days=2),
        follow_up_date=now - timedelta(days=1),
    )
    session.add(record)
    session.commit()
    app_id = record.id
    session.close()

    with TestClient(app) as client:
        queue = client.get("/api/v1/applications/follow-ups")
        assert queue.status_code == 200
        assert [row["id"] for row in queue.json()["overdue"]] == [app_id]

        history = client.post(
            f"/api/v1/applications/{app_id}/follow-ups",
            json={
                "occurred_at": (now - timedelta(hours=1)).isoformat(),
                "notes": "Called and left a message",
            },
        )
        assert history.status_code == 201
        assert history.json()["event_type"] == "follow_up"
        assert [row["id"] for row in client.get(
            "/api/v1/applications/follow-ups"
        ).json()["overdue"]] == [app_id]

        moved = client.post(
            f"/api/v1/applications/{app_id}/follow-ups",
            json={
                "occurred_at": now.isoformat(),
                "next_follow_up_date": (now + timedelta(days=2)).isoformat(),
            },
        )
        assert moved.status_code == 201
        buckets = client.get("/api/v1/applications/follow-ups").json()
        assert buckets["overdue"] == []
        assert [row["id"] for row in buckets["this_week"]] == [app_id]

        cleared = client.post(
            f"/api/v1/applications/{app_id}/follow-ups",
            json={"occurred_at": now.isoformat(), "next_follow_up_date": None},
        )
        assert cleared.status_code == 201
        assert client.get("/api/v1/applications/follow-ups").json() == {
            "overdue": [],
            "this_week": [],
            "later": [],
        }

        invalid = client.post(
            f"/api/v1/applications/{app_id}/follow-ups",
            json={
                "occurred_at": (now - timedelta(days=10)).isoformat(),
                "next_follow_up_date": (now - timedelta(hours=1)).isoformat(),
            },
        )
        assert invalid.status_code == 400
