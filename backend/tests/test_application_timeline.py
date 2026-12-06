"""Phase 4 Stage 3 Slice 1: centralized status transitions and timeline."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.interview import ApplicationEventModel
from app.models.job import Base
from app.models.tailoring import ApplicationRecordModel, TailoredPackageModel
from app.schemas.tailoring import ApplicationRecordUpdate, ApplicationStatus, TailoredPackageUpdate
from app.services.application_status_service import StatusEventRequiredError, transition
from app.services.profile_service import ProfileService
from app.services.tailoring_service import TailoringService
from tests.test_tailoring import _seed_job


def _events(db: Session, app_id: str) -> list[ApplicationEventModel]:
    return list(
        db.scalars(
            select(ApplicationEventModel)
            .where(ApplicationEventModel.application_id == app_id)
            .order_by(ApplicationEventModel.created_at)
        ).all()
    )


def _seed_app(
    db: Session, *, status: str = "ready_for_review", sid: str = "stage3-1"
) -> tuple[ApplicationRecordModel, TailoredPackageModel]:
    profile = ProfileService(db).get_or_seed_profile()
    job = _seed_job(
        db,
        sid=sid,
        title="Backend Engineer",
        company="Acme",
        location="Remote (US)",
        description="Python and FastAPI. Open to US applicants.",
    )
    package = TailoredPackageModel(
        job_id=job.id, profile_id=profile.id, truthfulness_checks={"passed": True}
    )
    db.add(package)
    db.flush()
    app_rec = ApplicationRecordModel(
        job_id=job.id, tailored_package_id=package.id, status=status
    )
    db.add(app_rec)
    db.flush()
    return app_rec, package


def test_direct_status_write_without_event_is_rejected(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    app_rec.status = ApplicationStatus.APPROVED.value
    with pytest.raises(StatusEventRequiredError):
        db_session.flush()
    db_session.rollback()


def test_transition_is_idempotent_and_writes_one_event(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session)
    assert transition(db_session, app_rec, new_status="approved", source="user") is True
    assert transition(db_session, app_rec, new_status="approved", source="user") is False
    events = _events(db_session, app_rec.id)
    assert len(events) == 1
    assert (events[0].from_status, events[0].to_status) == ("ready_for_review", "approved")


def test_event_failure_rolls_status_back(db_session: Session, monkeypatch) -> None:
    app_rec, _ = _seed_app(db_session)
    db_session.commit()
    original = app_rec.status

    def _boom(**kwargs):
        raise RuntimeError("event insert failed")

    monkeypatch.setattr(
        "app.services.application_status_service.ApplicationEventModel", _boom
    )
    with pytest.raises(RuntimeError):
        transition(db_session, app_rec, new_status="approved", source="user")
    db_session.rollback()

    db_session.refresh(app_rec)
    assert app_rec.status == original
    assert _events(db_session, app_rec.id) == []


def test_user_patch_records_event(db_session: Session) -> None:
    app_rec, _ = _seed_app(db_session, status="discovered")
    TailoringService(db_session).update_application_record(
        app_rec.id, ApplicationRecordUpdate(status=ApplicationStatus.PREPARING)
    )
    events = _events(db_session, app_rec.id)
    assert len(events) == 1
    assert events[0].source == "user"
    assert events[0].to_status == "preparing"


def test_prepare_application_cascade_records_event(db_session: Session) -> None:
    profile = ProfileService(db_session).get_or_seed_profile()
    job = _seed_job(
        db_session,
        sid="stage3-prepare",
        title="Platform Engineer",
        company="Acme",
        location="Remote (US)",
        description="Python.",
    )
    package = TailoredPackageModel(
        job_id=job.id, profile_id=profile.id, approval_status="approved"
    )
    db_session.add(package)
    db_session.flush()

    app_rec = TailoringService(db_session).prepare_application_record(
        job_id=job.id, tailored_package_id=package.id
    )
    events = _events(db_session, app_rec.id)
    assert len(events) == 1
    assert events[0].source == "system"
    assert events[0].to_status == "approved"


def test_approve_and_reject_record_events(db_session: Session) -> None:
    service = TailoringService(db_session)
    app_rec, package = _seed_app(db_session, sid="stage3-approve")

    service.decide_approval(package.id, approve=True)
    approved = _events(db_session, app_rec.id)
    assert [e.to_status for e in approved] == ["approved"]

    service.decide_approval(package.id, approve=False)
    events = _events(db_session, app_rec.id)
    assert [e.to_status for e in events] == ["approved", "ready_for_review"]
    assert all(e.source == "system" for e in events)


def test_package_edit_after_approval_records_event(db_session: Session) -> None:
    service = TailoringService(db_session)
    app_rec, package = _seed_app(db_session, status="approved", sid="stage3-edit")
    package.approval_status = "approved"
    app_rec.package_approved = True
    db_session.flush()

    service.update_package(package.id, TailoredPackageUpdate(tailored_headline="Updated"))
    events = _events(db_session, app_rec.id)
    assert len(events) == 1
    assert events[0].to_status == "ready_for_review"


def test_timeline_and_note_endpoints(tmp_path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'timeline.db').as_posix()}"
    app = create_app(database_url=db_url)
    Base.metadata.create_all(bind=app.state.engine)
    session = app.state.session_factory()
    job = _seed_job(
        session,
        sid="stage3-api",
        title="API Engineer",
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
        assert client.get(f"/api/v1/applications/{app_id}/timeline").json() == []

        note = client.post(
            f"/api/v1/applications/{app_id}/notes", json={"text": "Called the recruiter"}
        )
        assert note.status_code == 201
        assert note.json()["event_type"] == "note"

        changed = client.patch(
            f"/api/v1/applications/{app_id}",
            json={"status": ApplicationStatus.PREPARING.value},
        )
        assert changed.status_code == 200

        timeline = client.get(f"/api/v1/applications/{app_id}/timeline").json()
        assert [event["event_type"] for event in timeline] == ["status_change", "note"]
        assert timeline[0]["to_status"] == "preparing"

        missing = client.get("/api/v1/applications/does-not-exist/timeline")
        assert missing.status_code == 404
