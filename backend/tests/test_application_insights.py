"""Phase 4 Stage 3 Slice 3: recruiter responses, progression, and interview metrics."""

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
from app.schemas.interview import (
    InterviewSessionCreate,
    InterviewSessionStatus,
    InterviewSessionUpdate,
    RecruiterResponseCreate,
    RecruiterResponseType,
)
from app.schemas.tailoring import ApplicationStatus
from app.services.application_insights import ApplicationInsightsService
from app.services.application_status_service import transition
from app.services.interview_service import (
    DuplicateResponseError,
    InterviewService,
)
from app.repositories.tailoring_repo import TailoringRepository
from tests._insights_helpers import seed_applied
from tests.test_tailoring import _seed_job


def _event(
    db: Session,
    app_id: str,
    *,
    event_type: str,
    occurred_at: datetime,
    to_status: str | None = None,
    source: str = "user",
) -> ApplicationEventModel:
    row = ApplicationEventModel(
        application_id=app_id,
        event_type=event_type,
        source=source,
        to_status=to_status,
        occurred_at=occurred_at,
        summary="fixture",
        details={},
    )
    db.add(row)
    db.flush()
    return row


def _session(db: Session, app_id: str, **kwargs):
    return InterviewService(db).create_session(
        app_id, InterviewSessionCreate(label=kwargs.pop("label", "Round"), **kwargs)
    )


def test_recruiter_responses_do_not_change_status_and_deduplicate(
    db_session: Session,
) -> None:
    applied = datetime(2026, 1, 1, tzinfo=UTC)
    app = seed_applied(db_session, sid="resp-1", applied_at=applied)
    service = InterviewService(db_session)
    occurred = datetime(2026, 1, 2, 10, 30, tzinfo=UTC)

    event = service.record_recruiter_response(
        app.id,
        RecruiterResponseCreate(
            occurred_at=occurred,
            channel="email",
            response_type=RecruiterResponseType.INTERVIEW_INVITE,
            notes="Asked for availability",
        ),
    )
    db_session.refresh(app)
    assert app.status == "applied_manually"
    assert event.details["pre_application"] is False
    assert event.details["channel"] == "email"

    with pytest.raises(DuplicateResponseError):
        service.record_recruiter_response(
            app.id,
            RecruiterResponseCreate(
                occurred_at=occurred.replace(second=45),
                channel="email",
                response_type=RecruiterResponseType.INTERVIEW_INVITE,
            ),
        )
    assert len(
        db_session.scalars(
            select(ApplicationEventModel).where(
                ApplicationEventModel.application_id == app.id,
                ApplicationEventModel.event_type == "recruiter_response",
            )
        ).all()
    ) == 1

    service.record_recruiter_response(
        app.id,
        RecruiterResponseCreate(
            occurred_at=occurred,
            channel="phone",
            response_type=RecruiterResponseType.SCREENING_INVITE,
        ),
    )
    assert len(
        db_session.scalars(
            select(ApplicationEventModel).where(
                ApplicationEventModel.application_id == app.id,
                ApplicationEventModel.event_type == "recruiter_response",
            )
        ).all()
    ) == 2

    out = TailoringRepository(db_session).to_application_out(app)
    assert out.latest_recruiter_response_at.replace(tzinfo=UTC) == occurred


def test_duplicate_recruiter_response_endpoint_returns_409(tmp_path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'responses.db').as_posix()}"
    app = create_app(database_url=db_url)
    Base.metadata.create_all(bind=app.state.engine)
    session = app.state.session_factory()
    job = _seed_job(
        session,
        sid="resp-api",
        title="API Engineer",
        company="Acme",
        location="Remote",
        description="Python.",
    )
    record = ApplicationRecordModel(
        job_id=job.id,
        status=ApplicationStatus.APPLIED_MANUALLY.value,
        applied_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    session.add(record)
    session.commit()
    app_id = record.id
    session.close()

    payload = {
        "occurred_at": "2026-01-02T10:30:00Z",
        "channel": "email",
        "response_type": "interview_invite",
        "notes": "Asked for availability",
    }
    with TestClient(app) as client:
        first = client.post(
            f"/api/v1/applications/{app_id}/recruiter-responses", json=payload
        )
        assert first.status_code == 201

        duplicate = client.post(
            f"/api/v1/applications/{app_id}/recruiter-responses",
            json={**payload, "occurred_at": "2026-01-02T10:30:45Z"},
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["detail"]["existing_event_id"] == first.json()["id"]

    session = app.state.session_factory()
    responses = session.scalars(
        select(ApplicationEventModel).where(
            ApplicationEventModel.application_id == app_id,
            ApplicationEventModel.event_type == "recruiter_response",
        )
    ).all()
    session.close()
    assert len(responses) == 1


def test_response_rate_median_and_pre_application_exclusion(
    db_session: Session,
) -> None:
    applied = datetime(2026, 1, 1, tzinfo=UTC)
    eligible = seed_applied(db_session, sid="resp-2", applied_at=applied)
    pre_app = seed_applied(
        db_session, sid="resp-3", applied_at=datetime(2026, 1, 10, tzinfo=UTC)
    )
    no_applied = seed_applied(
        db_session,
        sid="resp-4",
        applied_at=datetime(2026, 1, 10, tzinfo=UTC),
    )
    no_applied.applied_at = None
    db_session.flush()

    service = InterviewService(db_session)
    service.record_recruiter_response(
        eligible.id,
        RecruiterResponseCreate(
            occurred_at=datetime(2026, 1, 3, tzinfo=UTC),
            channel="email",
            response_type=RecruiterResponseType.SCREENING_INVITE,
        ),
    )
    service.record_recruiter_response(
        eligible.id,
        RecruiterResponseCreate(
            occurred_at=datetime(2026, 1, 7, tzinfo=UTC),
            channel="email",
            response_type=RecruiterResponseType.INTERVIEW_INVITE,
        ),
    )
    service.record_recruiter_response(
        pre_app.id,
        RecruiterResponseCreate(
            occurred_at=datetime(2026, 1, 2, tzinfo=UTC),
            channel="linkedin",
            response_type=RecruiterResponseType.INFORMATION_REQUEST,
        ),
    )
    service.record_recruiter_response(
        no_applied.id,
        RecruiterResponseCreate(
            occurred_at=datetime(2026, 1, 4, tzinfo=UTC),
            channel="email",
            response_type=RecruiterResponseType.OTHER,
        ),
    )

    result = ApplicationInsightsService(db_session).insights()
    assert result.applied_count == 2
    assert result.confirmed_response_count == 1
    assert result.confirmed_response_rate == 0.5
    assert result.pre_application_contact_count == 1
    assert result.median_days_to_confirmed_response == 2.0


def test_progression_counts_overlap_and_ignore_pre_application_and_legacy(
    db_session: Session,
) -> None:
    jan1 = datetime(2026, 1, 1, tzinfo=UTC)
    first = seed_applied(db_session, sid="prog-1", applied_at=jan1)
    second = seed_applied(
        db_session, sid="prog-2", applied_at=datetime(2026, 1, 5, tzinfo=UTC)
    )
    pre_app = seed_applied(
        db_session, sid="prog-3", applied_at=datetime(2026, 1, 10, tzinfo=UTC)
    )
    missing_applied = seed_applied(db_session, sid="prog-4", applied_at=jan1)
    missing_applied.applied_at = None

    transition(
        db_session, first, new_status="assessment", source="user",
        occurred_at=datetime(2026, 1, 2, tzinfo=UTC),
    )
    transition(
        db_session, first, new_status="interview", source="user",
        occurred_at=datetime(2026, 1, 3, tzinfo=UTC),
    )
    transition(
        db_session, first, new_status="offer", source="user",
        occurred_at=datetime(2026, 1, 4, tzinfo=UTC),
    )
    transition(
        db_session, second, new_status="assessment", source="user",
        occurred_at=datetime(2026, 1, 6, tzinfo=UTC),
    )
    _event(
        db_session,
        pre_app.id,
        event_type="status_change",
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        to_status="interview",
    )
    _event(
        db_session,
        pre_app.id,
        event_type="legacy_baseline",
        occurred_at=datetime(2026, 1, 2, tzinfo=UTC),
        to_status="offer",
        source="legacy_baseline",
    )
    _event(
        db_session,
        missing_applied.id,
        event_type="status_change",
        occurred_at=datetime(2026, 1, 2, tzinfo=UTC),
        to_status="offer",
    )
    db_session.flush()

    result = ApplicationInsightsService(db_session).insights()
    assert result.applied_count == 3
    assert result.progressed_count == 2
    assert result.progression_rate == pytest.approx(2 / 3)
    assert result.assessment_count == 2
    assert result.interview_count == 1
    assert result.offer_count == 1


def test_legacy_baseline_is_excluded_even_when_it_qualifies(
    db_session: Session,
) -> None:
    applied = datetime(2026, 1, 1, tzinfo=UTC)
    app = seed_applied(db_session, sid="legacy-only", applied_at=applied)
    _event(
        db_session,
        app.id,
        event_type="legacy_baseline",
        occurred_at=datetime(2026, 1, 2, tzinfo=UTC),
        to_status="offer",
        source="legacy_baseline",
    )

    result = ApplicationInsightsService(db_session).insights()
    assert result.applied_count == 1
    assert result.progressed_count == 0
    assert result.progression_rate == 0.0
    assert result.assessment_count == 0
    assert result.interview_count == 0
    assert result.offer_count == 0


def test_interview_metrics_use_original_schedule_and_actual_completion(
    db_session: Session,
) -> None:
    jan1 = datetime(2026, 1, 1, tzinfo=UTC)
    app = seed_applied(db_session, sid="metric-1", applied_at=jan1)
    service = InterviewService(db_session)

    first = _session(
        db_session,
        app.id,
        label="Screen",
        scheduled_at=datetime(2026, 1, 3, tzinfo=UTC),
    )
    service.update_session(
        app.id,
        first.id,
        InterviewSessionUpdate(scheduled_at=datetime(2026, 1, 9, tzinfo=UTC)),
    )
    service.update_session(
        app.id,
        first.id,
        InterviewSessionUpdate(
            status=InterviewSessionStatus.COMPLETED,
            completed_at=datetime(2026, 1, 12, tzinfo=UTC),
        ),
    )

    cancelled = _session(
        db_session,
        app.id,
        label="Cancelled",
        scheduled_at=datetime(2026, 1, 5, tzinfo=UTC),
    )
    service.update_session(
        app.id,
        cancelled.id,
        InterviewSessionUpdate(status=InterviewSessionStatus.CANCELLED),
    )

    deleted = _session(
        db_session,
        app.id,
        label="Deleted",
        scheduled_at=datetime(2026, 1, 2, tzinfo=UTC),
    )
    service.delete_session(app.id, deleted.id)

    _session(db_session, app.id, label="Dateless")
    _session(
        db_session,
        app.id,
        label="Second round",
        scheduled_at=datetime(2026, 1, 4, tzinfo=UTC),
    )

    result = ApplicationInsightsService(db_session).insights()
    assert result.applied_count == 1
    assert result.median_days_to_first_scheduled_interview == 2.0
    assert result.median_days_to_first_completed_interview == 11.0
    assert result.cancelled_interview_count == 1


def test_interview_medians_ignore_cancelled_and_soft_deleted_only(
    db_session: Session,
) -> None:
    jan1 = datetime(2026, 1, 1, tzinfo=UTC)
    app = seed_applied(db_session, sid="metric-2", applied_at=jan1)
    service = InterviewService(db_session)

    cancelled = _session(
        db_session,
        app.id,
        scheduled_at=datetime(2026, 1, 2, tzinfo=UTC),
    )
    service.update_session(
        app.id,
        cancelled.id,
        InterviewSessionUpdate(status=InterviewSessionStatus.CANCELLED),
    )
    deleted = _session(
        db_session,
        app.id,
        scheduled_at=datetime(2026, 1, 3, tzinfo=UTC),
    )
    service.delete_session(app.id, deleted.id)
    _session(db_session, app.id, label="Dateless")

    result = ApplicationInsightsService(db_session).insights()
    assert result.median_days_to_first_scheduled_interview is None
    assert result.median_days_to_first_completed_interview is None
    assert result.cancelled_interview_count == 1


def test_future_interview_sets_next_date_but_not_completed(
    db_session: Session,
) -> None:
    now = datetime.now(UTC)
    app = seed_applied(db_session, sid="metric-3", applied_at=now - timedelta(days=3))
    future = now + timedelta(days=2)
    _session(db_session, app.id, scheduled_at=future)

    result = ApplicationInsightsService(db_session).insights()
    assert result.median_days_to_first_scheduled_interview == pytest.approx(5.0)
    assert result.median_days_to_first_completed_interview is None
    out = TailoringRepository(db_session).to_application_out(app)
    assert out.next_interview_at is not None


def test_empty_pipeline_returns_unknown_medians_not_zero(db_session: Session) -> None:
    result = ApplicationInsightsService(db_session).insights()
    assert result.applied_count == 0
    assert result.progression_rate is None
    assert result.confirmed_response_rate is None
    assert result.median_days_to_confirmed_response is None
    assert result.median_days_to_first_scheduled_interview is None
    assert result.median_days_to_first_completed_interview is None
    assert result.cancelled_interview_count == 0
    queue = ApplicationInsightsService(db_session).follow_up_queue()
    assert queue.overdue == []
    assert queue.this_week == []
    assert queue.later == []
