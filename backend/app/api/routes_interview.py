"""Phase 4 Stage 3 application timeline and interview session endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes import get_db
from app.models.interview import ApplicationEventModel, InterviewSessionModel
from app.models.job import utcnow
from app.repositories.tailoring_repo import TailoringRepository
from app.schemas.interview import (
    ApplicationInsightsOut,
    ApplicationEventOut,
    FollowUpCreate,
    FollowUpQueueOut,
    InterviewBriefGenerateRequest,
    InterviewBriefOut,
    InterviewBriefUpdate,
    InterviewSessionCreate,
    InterviewSessionOut,
    InterviewSessionStatus,
    InterviewSessionUpdate,
    NoteCreate,
    RecruiterResponseCreate,
)
from app.services.application_insights import ApplicationInsightsService
from app.services.interview_service import (
    DuplicateResponseError,
    InterviewService,
    SessionConflictError,
)
from app.services.interview_prep_service import (
    BriefConflictError,
    BriefDailyLimitError,
    BriefGenerationBusyError,
    BriefNotEligibleError,
    InterviewPrepService,
)

router = APIRouter(tags=["application-timeline"])


def _event_out(event: ApplicationEventModel) -> ApplicationEventOut:
    return ApplicationEventOut(
        id=event.id,
        application_id=event.application_id,
        event_type=event.event_type,
        source=event.source,
        from_status=event.from_status,
        to_status=event.to_status,
        occurred_at=event.occurred_at,
        summary=event.summary,
        notes=event.notes,
        details=event.details or {},
        related_interview_id=event.related_interview_id,
        is_legacy=event.event_type == "legacy_baseline",
        created_at=event.created_at,
    )


def _require_application(db: Session, application_id: str) -> None:
    if TailoringRepository(db).get_application(application_id) is None:
        raise HTTPException(status_code=404, detail="Application record not found")


@router.get(
    "/api/v1/applications/{application_id}/timeline",
    response_model=list[ApplicationEventOut],
)
def get_application_timeline(
    application_id: str, db: Session = Depends(get_db)
) -> list[ApplicationEventOut]:
    """All events newest first, with the legacy baseline flagged."""
    _require_application(db, application_id)
    events = db.scalars(
        select(ApplicationEventModel)
        .where(ApplicationEventModel.application_id == application_id)
        .order_by(
            ApplicationEventModel.occurred_at.desc(),
            ApplicationEventModel.created_at.desc(),
        )
    ).all()
    return [_event_out(event) for event in events]


@router.post(
    "/api/v1/applications/{application_id}/notes",
    response_model=ApplicationEventOut,
    status_code=201,
)
def add_application_note(
    application_id: str, payload: NoteCreate, db: Session = Depends(get_db)
) -> ApplicationEventOut:
    """Add a free-text note; never changes application status."""
    _require_application(db, application_id)
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Note text cannot be blank")
    event = ApplicationEventModel(
        application_id=application_id,
        event_type="note",
        source="user",
        occurred_at=utcnow(),
        summary=text[:255],
        notes=text,
        details={},
    )
    db.add(event)
    db.flush()
    return _event_out(event)


@router.get(
    "/api/v1/applications/{application_id}/interviews",
    response_model=list[InterviewSessionOut],
)
def list_interview_sessions(
    application_id: str,
    status: InterviewSessionStatus | None = None,
    deleted: bool = False,
    db: Session = Depends(get_db),
) -> list[InterviewSessionModel]:
    try:
        return InterviewService(db).list_sessions(
            application_id, status=status, deleted_only=deleted
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/api/v1/applications/{application_id}/interviews/upcoming",
    response_model=list[InterviewSessionOut],
)
def list_upcoming_interview_sessions(
    application_id: str,
    db: Session = Depends(get_db),
) -> list[InterviewSessionModel]:
    try:
        return InterviewService(db).list_upcoming(application_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/api/v1/applications/{application_id}/interviews",
    response_model=InterviewSessionOut,
    status_code=201,
)
def create_interview_session(
    application_id: str,
    payload: InterviewSessionCreate,
    db: Session = Depends(get_db),
) -> InterviewSessionModel:
    try:
        return InterviewService(db).create_session(application_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch(
    "/api/v1/applications/{application_id}/interviews/{session_id}",
    response_model=InterviewSessionOut,
)
def update_interview_session(
    application_id: str,
    session_id: str,
    payload: InterviewSessionUpdate,
    db: Session = Depends(get_db),
) -> InterviewSessionModel:
    try:
        return InterviewService(db).update_session(application_id, session_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SessionConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get(
    "/api/v1/applications/{application_id}/interviews/{session_id}",
    response_model=InterviewSessionOut,
)
def get_interview_session(
    application_id: str, session_id: str, db: Session = Depends(get_db)
) -> InterviewSessionModel:
    try:
        return InterviewService(db).get_session(application_id, session_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete(
    "/api/v1/applications/{application_id}/interviews/{session_id}",
    status_code=204,
)
def delete_interview_session(
    application_id: str, session_id: str, db: Session = Depends(get_db)
) -> Response:
    try:
        InterviewService(db).delete_session(application_id, session_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(status_code=204)


@router.post(
    "/api/v1/applications/{application_id}/follow-ups",
    response_model=ApplicationEventOut,
    status_code=201,
)
def record_follow_up(
    application_id: str, payload: FollowUpCreate, db: Session = Depends(get_db)
) -> ApplicationEventOut:
    try:
        event = InterviewService(db).record_follow_up(application_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _event_out(event)


@router.post(
    "/api/v1/applications/{application_id}/recruiter-responses",
    response_model=ApplicationEventOut,
    status_code=201,
)
def record_recruiter_response(
    application_id: str, payload: RecruiterResponseCreate, db: Session = Depends(get_db)
) -> ApplicationEventOut:
    try:
        event = InterviewService(db).record_recruiter_response(application_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DuplicateResponseError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "existing_event_id": exc.event.id,
            },
        ) from exc
    return _event_out(event)


@router.get(
    "/api/v1/applications/follow-ups",
    response_model=FollowUpQueueOut,
)
def get_follow_up_queue(db: Session = Depends(get_db)) -> FollowUpQueueOut:
    return ApplicationInsightsService(db).follow_up_queue()


@router.get(
    "/api/v1/applications/insights",
    response_model=ApplicationInsightsOut,
)
def get_application_insights(db: Session = Depends(get_db)) -> ApplicationInsightsOut:
    return ApplicationInsightsService(db).insights()


@router.post(
    "/api/v1/applications/{application_id}/interview-brief/generate",
    response_model=InterviewBriefOut,
)
def generate_interview_brief(
    application_id: str,
    payload: InterviewBriefGenerateRequest | None = None,
    db: Session = Depends(get_db),
) -> InterviewBriefOut:
    """Create or refresh the one persistent interview brief for this application."""
    try:
        return InterviewPrepService(db).generate(application_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BriefNotEligibleError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (BriefGenerationBusyError, BriefDailyLimitError) as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc


@router.get(
    "/api/v1/applications/{application_id}/interview-brief",
    response_model=InterviewBriefOut,
)
def get_interview_brief(
    application_id: str, db: Session = Depends(get_db)
) -> InterviewBriefOut:
    """Read the stored brief; this endpoint never invokes the provider."""
    try:
        return InterviewPrepService(db).read_brief(application_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch(
    "/api/v1/applications/{application_id}/interview-brief",
    response_model=InterviewBriefOut,
)
def update_interview_brief(
    application_id: str,
    payload: InterviewBriefUpdate,
    db: Session = Depends(get_db),
) -> InterviewBriefOut:
    """Persist company/logistics notes and checklist completion only."""
    try:
        return InterviewPrepService(db).update_brief(application_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BriefConflictError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
