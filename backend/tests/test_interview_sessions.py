"""Phase 4 Stage 3 Slice 2: interview session CRUD and lifecycle."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.interview import ApplicationEventModel, InterviewSessionModel
from app.models.job import Base
from app.models.tailoring import ApplicationRecordModel
from app.schemas.interview import (
    InterviewSessionCreate,
    InterviewSessionStatus,
    InterviewSessionUpdate,
)
from app.schemas.tailoring import ApplicationStatus
from app.services.interview_service import InterviewService, SessionConflictError
from tests.test_application_timeline import _seed_app
from tests.test_tailoring import _seed_job


def _session_events(db: Session, session_id: str) -> list[ApplicationEventModel]:
    return list(
        db.scalars(
            select(ApplicationEventModel)
            .where(ApplicationEventModel.related_interview_id == session_id)
            .order_by(ApplicationEventModel.created_at)
        ).all()
    )


def _create(
    db: Session, app_id: str, **kwargs
) -> InterviewSessionModel:
    payload = InterviewSessionCreate(label=kwargs.pop("label", "Recruiter screen"), **kwargs)
    return InterviewService(db).create_session(app_id, payload)


def test_create_without_date_writes_no_event(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    assert row.status == "scheduled"
    assert row.questions == []
    assert _session_events(db_session, row.id) == []


def test_create_with_past_date_records_one_backfilled_event(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    when = datetime.now(UTC) - timedelta(days=3)
    row = _create(db_session, app_rec.id, scheduled_at=when)
    events = _session_events(db_session, row.id)
    assert [event.event_type for event in events] == ["interview_scheduled"]
    assert events[0].source == "user"
    assert events[0].details["backfilled"] is True
    assert events[0].occurred_at.date() == datetime.now(UTC).date()


def test_create_with_future_date_is_not_backfilled(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id, scheduled_at=datetime.now(UTC) + timedelta(days=2))
    details = _session_events(db_session, row.id)[0].details
    assert details["backfilled"] is False


def test_reschedule_and_clear_date_append_history(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    first = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    second = datetime(2026, 12, 12, 9, 30, tzinfo=UTC)
    row = _create(db_session, app_rec.id, scheduled_at=first)

    InterviewService(db_session).update_session(
        app_rec.id, row.id, InterviewSessionUpdate(scheduled_at=second)
    )
    events = _session_events(db_session, row.id)
    assert [event.event_type for event in events] == [
        "interview_scheduled",
        "interview_rescheduled",
    ]
    assert events[1].details["previous_scheduled_for"].startswith("2026-12-10T15:00")
    assert events[1].details["scheduled_for"].startswith("2026-12-12T09:30")

    InterviewService(db_session).update_session(
        app_rec.id, row.id, InterviewSessionUpdate(scheduled_at=None)
    )
    events = _session_events(db_session, row.id)
    assert events[-1].event_type == "interview_rescheduled"
    assert events[-1].details["scheduled_for"] is None
    assert row.scheduled_at is None
    assert row.status == "scheduled"

    # A session that had a date before is rescheduled, not newly scheduled.
    InterviewService(db_session).update_session(
        app_rec.id, row.id, InterviewSessionUpdate(scheduled_at=first)
    )
    events = _session_events(db_session, row.id)
    assert events[-1].event_type == "interview_rescheduled"
    assert events[-1].details["previous_scheduled_for"] is None


def test_first_date_on_dateless_session_is_scheduled_event(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    when = datetime(2026, 12, 20, 11, 0, tzinfo=UTC)
    InterviewService(db_session).update_session(
        app_rec.id, row.id, InterviewSessionUpdate(scheduled_at=when)
    )
    events = _session_events(db_session, row.id)
    assert [event.event_type for event in events] == ["interview_scheduled"]
    assert events[0].details["scheduled_for"].startswith("2026-12-20T11:00")


def test_completion_is_idempotent_and_completed_at_immutable(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    service = InterviewService(db_session)

    service.update_session(
        app_rec.id, row.id, InterviewSessionUpdate(status=InterviewSessionStatus.COMPLETED)
    )
    assert row.status == "completed"
    assert row.completed_at is not None
    events = _session_events(db_session, row.id)
    assert [event.event_type for event in events] == ["interview_completed"]

    service.update_session(
        app_rec.id, row.id, InterviewSessionUpdate(status=InterviewSessionStatus.COMPLETED)
    )
    assert len(_session_events(db_session, row.id)) == 1

    with pytest.raises(SessionConflictError):
        service.update_session(
            app_rec.id,
            row.id,
            InterviewSessionUpdate(
                status=InterviewSessionStatus.COMPLETED,
                completed_at=datetime(2020, 1, 1, tzinfo=UTC),
            ),
        )

    with pytest.raises(SessionConflictError):
        service.update_session(
            app_rec.id, row.id, InterviewSessionUpdate(status=InterviewSessionStatus.SCHEDULED)
        )


def test_completion_accepts_explicit_completed_at(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    when = datetime(2026, 12, 11, 17, 0, tzinfo=UTC)
    InterviewService(db_session).update_session(
        app_rec.id,
        row.id,
        InterviewSessionUpdate(status=InterviewSessionStatus.COMPLETED, completed_at=when),
    )
    assert row.completed_at == when
    assert _session_events(db_session, row.id)[0].details["completed_at"].startswith(
        "2026-12-11T17:00"
    )


def test_notes_and_questions_editable_after_completion(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    service = InterviewService(db_session)
    service.update_session(
        app_rec.id, row.id, InterviewSessionUpdate(status=InterviewSessionStatus.COMPLETED)
    )
    service.update_session(
        app_rec.id,
        row.id,
        InterviewSessionUpdate(
            questions=[
                {
                    "question": "Tell me about a production incident.",
                    "my_answer": "I described the CI outage.",
                    "reflection": "I rambled.",
                    "struggled": True,
                    "improvement_note": "Lead with the result.",
                }
            ],
            overall_reflection="Good overall.",
            struggled_areas=["conciseness"],
        ),
    )
    assert row.questions[0]["id"]
    assert row.questions[0]["struggled"] is True
    assert row.overall_reflection == "Good overall."


def test_cancellation_preserves_notes_and_date(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    when = datetime(2026, 12, 15, 14, 0, tzinfo=UTC)
    row = _create(
        db_session,
        app_rec.id,
        scheduled_at=when,
        questions=[{"question": "Why us?", "my_answer": "Mission.", "struggled": False}],
        improvement_notes="Prepare more examples.",
    )
    service = InterviewService(db_session)
    service.update_session(
        app_rec.id,
        row.id,
        InterviewSessionUpdate(
            status=InterviewSessionStatus.CANCELLED, cancellation_reason="Role paused"
        ),
    )
    assert row.status == "cancelled"
    assert row.cancelled_at is not None
    assert row.scheduled_at == when
    assert row.questions[0]["question"] == "Why us?"
    assert row.improvement_notes == "Prepare more examples."

    events = _session_events(db_session, row.id)
    assert [event.event_type for event in events] == [
        "interview_scheduled",
        "interview_cancelled",
    ]
    assert events[1].details["previous_status"] == "scheduled"
    assert events[1].details["reason"] == "Role paused"
    assert events[1].details["scheduled_for"].startswith("2026-12-15T14:00")

    service.update_session(
        app_rec.id, row.id, InterviewSessionUpdate(status=InterviewSessionStatus.CANCELLED)
    )
    assert len(_session_events(db_session, row.id)) == 2


@pytest.mark.parametrize(
    ("start", "target"),
    [
        ("cancelled", "scheduled"),
        ("cancelled", "completed"),
        ("completed", "cancelled"),
    ],
)
def test_forbidden_transitions_conflict(db_session: Session, start: str, target: str) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    service = InterviewService(db_session)
    service.update_session(
        app_rec.id, row.id, InterviewSessionUpdate(status=InterviewSessionStatus(start))
    )
    with pytest.raises(SessionConflictError):
        service.update_session(
            app_rec.id, row.id, InterviewSessionUpdate(status=InterviewSessionStatus(target))
        )


def test_soft_delete_retains_row_notes_and_events(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    when = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    row = _create(
        db_session,
        app_rec.id,
        scheduled_at=when,
        questions=[{"question": "Strengths?", "my_answer": "Focus."}],
    )
    service = InterviewService(db_session)
    service.delete_session(app_rec.id, row.id)

    stored = db_session.get(InterviewSessionModel, row.id)
    assert stored is not None
    assert stored.deleted_at is not None
    assert stored.questions[0]["my_answer"] == "Focus."
    assert not any(event.event_type == "interview_cancelled" for event in _session_events(
        db_session, row.id
    ))
    assert InterviewService(db_session).list_sessions(app_rec.id) == []
    with pytest.raises(LookupError):
        service.delete_session(app_rec.id, row.id)


def test_default_list_includes_cancelled_and_completed_but_not_deleted(
    db_session: Session,
) -> None:
    app_rec, _ = _seed_app(db_session)
    service = InterviewService(db_session)
    screen = _create(
        db_session,
        app_rec.id,
        label="Screen",
        round_number=1,
        questions=[{"question": "Why us?", "my_answer": "Mission."}],
    )
    technical = _create(db_session, app_rec.id, label="Technical", round_number=2)
    final = _create(db_session, app_rec.id, label="Final", round_number=3)
    removed = _create(db_session, app_rec.id, label="Deleted", round_number=4)

    service.update_session(
        app_rec.id,
        screen.id,
        InterviewSessionUpdate(
            status=InterviewSessionStatus.CANCELLED, cancellation_reason="Role paused"
        ),
    )
    service.update_session(
        app_rec.id, technical.id, InterviewSessionUpdate(status=InterviewSessionStatus.COMPLETED)
    )
    service.delete_session(app_rec.id, removed.id)

    listed = service.list_sessions(app_rec.id)
    assert [row.label for row in listed] == ["Screen", "Technical", "Final"]
    assert {row.id for row in listed} == {screen.id, technical.id, final.id}
    assert listed[0].status == "cancelled"
    assert listed[0].questions[0]["my_answer"] == "Mission."
    assert listed[1].status == "completed"
    assert listed[2].status == "scheduled"

    scheduled = service.list_sessions(
        app_rec.id, status=InterviewSessionStatus.SCHEDULED
    )
    assert [row.id for row in scheduled] == [final.id]
    cancelled = service.list_sessions(
        app_rec.id, status=InterviewSessionStatus.CANCELLED
    )
    assert [row.id for row in cancelled] == [screen.id]

    cancellation_events = [
        event
        for event in _session_events(db_session, screen.id)
        if event.event_type == "interview_cancelled"
    ]
    assert cancellation_events[0].details["reason"] == "Role paused"

    with pytest.raises(LookupError):
        service.list_sessions("does-not-exist")


def test_get_single_session_and_404_after_soft_delete(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    service = InterviewService(db_session)

    assert service.get_session(app_rec.id, row.id).id == row.id
    with pytest.raises(LookupError):
        service.get_session(app_rec.id, "missing")
    with pytest.raises(LookupError):
        service.get_session("missing", row.id)

    service.delete_session(app_rec.id, row.id)
    with pytest.raises(LookupError):
        service.get_session(app_rec.id, row.id)


def test_upcoming_excludes_cancelled_deleted_dateless_and_past(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    now = datetime.now(UTC)
    service = InterviewService(db_session)
    future = _create(
        db_session, app_rec.id, label="Future", scheduled_at=now + timedelta(days=2)
    )
    later = _create(
        db_session, app_rec.id, label="Later", scheduled_at=now + timedelta(days=5)
    )
    past = _create(
        db_session, app_rec.id, label="Past", scheduled_at=now - timedelta(days=2)
    )
    dateless = _create(db_session, app_rec.id, label="Dateless")
    cancelled = _create(
        db_session, app_rec.id, label="Cancelled", scheduled_at=now + timedelta(days=3)
    )
    deleted = _create(
        db_session, app_rec.id, label="Deleted", scheduled_at=now + timedelta(days=4)
    )

    service.update_session(
        app_rec.id,
        cancelled.id,
        InterviewSessionUpdate(status=InterviewSessionStatus.CANCELLED),
    )
    service.delete_session(app_rec.id, deleted.id)

    upcoming = service.list_upcoming(app_rec.id)
    assert [row.label for row in upcoming] == ["Future", "Later"]
    assert future.id in [row.id for row in upcoming]
    assert {row.id for row in upcoming}.isdisjoint(
        {past.id, dateless.id, cancelled.id, deleted.id}
    )
    assert later.id in [row.id for row in upcoming]


def test_timestamps_require_their_transition(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    service = InterviewService(db_session)
    when = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)

    with pytest.raises(SessionConflictError):
        service.update_session(
            app_rec.id, row.id, InterviewSessionUpdate(completed_at=when)
        )
    with pytest.raises(SessionConflictError):
        service.update_session(
            app_rec.id, row.id, InterviewSessionUpdate(cancelled_at=when)
        )
    assert row.completed_at is None
    assert row.cancelled_at is None
    assert _session_events(db_session, row.id) == []


def test_repeated_cancellation_cannot_overwrite_cancelled_at(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    service = InterviewService(db_session)
    original = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)
    service.update_session(
        app_rec.id,
        row.id,
        InterviewSessionUpdate(
            status=InterviewSessionStatus.CANCELLED, cancelled_at=original
        ),
    )
    assert row.cancelled_at == original

    service.update_session(
        app_rec.id, row.id, InterviewSessionUpdate(status=InterviewSessionStatus.CANCELLED)
    )
    assert len(_session_events(db_session, row.id)) == 1

    with pytest.raises(SessionConflictError):
        service.update_session(
            app_rec.id,
            row.id,
            InterviewSessionUpdate(
                status=InterviewSessionStatus.CANCELLED,
                cancelled_at=datetime(2026, 12, 17, 9, 0, tzinfo=UTC),
            ),
        )
    assert row.cancelled_at == original


def test_event_failure_rolls_back_the_status_change(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    app_rec, _ = _seed_app(db_session)
    row = _create(db_session, app_rec.id)
    service = InterviewService(db_session)
    db_session.commit()

    def fail(*args, **kwargs):
        raise RuntimeError("event insert failed")

    monkeypatch.setattr(InterviewService, "_append_event", fail)
    with pytest.raises(RuntimeError):
        service.update_session(
            app_rec.id, row.id, InterviewSessionUpdate(status=InterviewSessionStatus.COMPLETED)
        )

    db_session.rollback()
    db_session.expire_all()
    reloaded = db_session.get(InterviewSessionModel, row.id)
    assert reloaded is not None
    assert reloaded.status == "scheduled"
    assert reloaded.completed_at is None
    assert _session_events(db_session, row.id) == []


def test_session_api_round_trip_and_persistence(tmp_path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'interviews.db').as_posix()}"
    app = create_app(database_url=db_url)
    Base.metadata.create_all(bind=app.state.engine)
    session = app.state.session_factory()
    job = _seed_job(
        session,
        sid="stage3-sessions-api",
        title="Platform Engineer",
        company="Acme",
        location="Remote (US)",
        description="Python.",
    )
    app_rec = ApplicationRecordModel(
        job_id=job.id, status=ApplicationStatus.DISCOVERED.value
    )
    session.add(app_rec)
    session.commit()
    app_id = app_rec.id
    session.close()

    with TestClient(app) as client:
        created = client.post(
            f"/api/v1/applications/{app_id}/interviews",
            json={
                "label": "Recruiter screen",
                "round_number": 1,
                "scheduled_at": "2026-12-22T15:00:00Z",
                "mode": "video",
            },
        )
        assert created.status_code == 201
        session_id = created.json()["id"]
        assert created.json()["status"] == "scheduled"

        listing = client.get(f"/api/v1/applications/{app_id}/interviews").json()
        assert [row["id"] for row in listing] == [session_id]
        upcoming = client.get(
            f"/api/v1/applications/{app_id}/interviews/upcoming"
        ).json()
        assert [row["id"] for row in upcoming] == [session_id]
        fetched = client.get(
            f"/api/v1/applications/{app_id}/interviews/{session_id}"
        )
        assert fetched.status_code == 200
        assert fetched.json()["label"] == "Recruiter screen"

        patched = client.patch(
            f"/api/v1/applications/{app_id}/interviews/{session_id}",
            json={
                "status": "completed",
                "questions": [{"question": "Why this role?", "my_answer": "Growth."}],
            },
        )
        assert patched.status_code == 200
        assert patched.json()["status"] == "completed"
        assert patched.json()["questions"][0]["id"]
        assert (
            client.get(
                f"/api/v1/applications/{app_id}/interviews/upcoming"
            ).json()
            == []
        )

        conflict = client.patch(
            f"/api/v1/applications/{app_id}/interviews/{session_id}",
            json={"status": "scheduled"},
        )
        assert conflict.status_code == 409

        timeline = client.get(f"/api/v1/applications/{app_id}/timeline").json()
        assert [event["event_type"] for event in timeline] == [
            "interview_completed",
            "interview_scheduled",
        ]
        assert timeline[0]["related_interview_id"] == session_id

        deleted = client.delete(
            f"/api/v1/applications/{app_id}/interviews/{session_id}"
        )
        assert deleted.status_code == 204
        assert client.get(f"/api/v1/applications/{app_id}/interviews").json() == []
        assert (
            client.get(
                f"/api/v1/applications/{app_id}/interviews/{session_id}"
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"/api/v1/applications/{app_id}/interviews/{session_id}",
                json={"label": "Renamed"},
            ).status_code
            == 404
        )

        missing = client.post(
            "/api/v1/applications/does-not-exist/interviews", json={"label": "Screen"}
        )
        assert missing.status_code == 404
