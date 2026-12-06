"""Phase 4 Stage 3 interview session lifecycle and timeline events."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.interview import ApplicationEventModel, InterviewSessionModel
from app.models.job import utcnow
from app.models.tailoring import ApplicationRecordModel
from app.schemas.interview import (
    FollowUpCreate,
    InterviewQuestion,
    InterviewSessionCreate,
    InterviewSessionStatus,
    InterviewSessionUpdate,
    RecruiterResponseCreate,
)


class SessionConflictError(ValueError):
    """A session transition or immutable field was rejected."""


class DuplicateResponseError(ValueError):
    """An identical recruiter response was already recorded in the same minute."""

    def __init__(self, event: ApplicationEventModel) -> None:
        super().__init__("An identical recruiter response is already recorded")
        self.event = event


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _normalize_questions(items: list[InterviewQuestion] | list[dict]) -> list[dict]:
    normalized: list[dict] = []
    for item in items:
        data = item.model_dump() if isinstance(item, InterviewQuestion) else dict(item)
        data["id"] = data.get("id") or str(uuid.uuid4())
        normalized.append(data)
    return normalized


class InterviewService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _require_application(self, application_id: str) -> ApplicationRecordModel:
        app_rec = self._session.get(ApplicationRecordModel, application_id)
        if app_rec is None:
            raise LookupError(f"Application record {application_id!r} not found")
        return app_rec

    def _require_session(self, application_id: str, session_id: str) -> InterviewSessionModel:
        row = self._session.get(InterviewSessionModel, session_id)
        if row is None or row.application_id != application_id or row.deleted_at is not None:
            raise LookupError(f"Interview session {session_id!r} not found")
        return row

    def _append_event(
        self,
        *,
        application_id: str,
        session_id: str,
        event_type: str,
        summary: str,
        details: dict | None = None,
        occurred_at: datetime | None = None,
    ) -> None:
        self._session.add(
            ApplicationEventModel(
                application_id=application_id,
                related_interview_id=session_id,
                event_type=event_type,
                source="user",
                occurred_at=occurred_at or utcnow(),
                summary=summary[:255],
                details=details or {},
            )
        )
        self._session.flush()

    def _has_scheduling_event(self, session_id: str) -> bool:
        return (
            self._session.scalars(
                select(ApplicationEventModel.id).where(
                    ApplicationEventModel.related_interview_id == session_id,
                    ApplicationEventModel.event_type.in_(
                        ["interview_scheduled", "interview_rescheduled"]
                    ),
                )
            ).first()
            is not None
        )

    def list_sessions(
        self,
        application_id: str,
        *,
        status: InterviewSessionStatus | None = None,
        deleted_only: bool = False,
    ) -> list[InterviewSessionModel]:
        self._require_application(application_id)
        stmt = select(InterviewSessionModel).where(
            InterviewSessionModel.application_id == application_id,
        )
        if deleted_only:
            stmt = stmt.where(InterviewSessionModel.deleted_at.is_not(None))
        else:
            stmt = stmt.where(InterviewSessionModel.deleted_at.is_(None))
        if status is not None:
            stmt = stmt.where(InterviewSessionModel.status == status.value)
        stmt = stmt.order_by(
            InterviewSessionModel.round_number,
            InterviewSessionModel.scheduled_at,
            InterviewSessionModel.created_at,
        )
        return list(self._session.scalars(stmt).all())

    def get_session(self, application_id: str, session_id: str) -> InterviewSessionModel:
        """Return one active session, or raise LookupError for unknown/deleted rows."""
        self._require_application(application_id)
        return self._require_session(application_id, session_id)

    def list_upcoming(
        self, application_id: str | None = None
    ) -> list[InterviewSessionModel]:
        """Future dated sessions; cancelled, deleted, past, and dateless rows never appear."""
        if application_id is not None:
            self._require_application(application_id)
        stmt = select(InterviewSessionModel).where(
            InterviewSessionModel.deleted_at.is_(None),
            InterviewSessionModel.status == InterviewSessionStatus.SCHEDULED.value,
            InterviewSessionModel.scheduled_at.is_not(None),
            InterviewSessionModel.scheduled_at >= utcnow(),
        )
        if application_id is not None:
            stmt = stmt.where(InterviewSessionModel.application_id == application_id)
        stmt = stmt.order_by(
            InterviewSessionModel.scheduled_at, InterviewSessionModel.created_at
        )
        return list(self._session.scalars(stmt).all())

    def create_session(
        self, application_id: str, payload: InterviewSessionCreate
    ) -> InterviewSessionModel:
        self._require_application(application_id)
        now = utcnow()
        row = InterviewSessionModel(
            application_id=application_id,
            label=payload.label.strip(),
            round_number=payload.round_number,
            scheduled_at=payload.scheduled_at,
            status=InterviewSessionStatus.SCHEDULED.value,
            interviewer_name=payload.interviewer_name,
            interviewer_role=payload.interviewer_role,
            mode=payload.mode.value if payload.mode else None,
            questions=_normalize_questions(payload.questions),
            overall_reflection=payload.overall_reflection,
            struggled_areas=payload.struggled_areas,
            improvement_notes=payload.improvement_notes,
        )
        self._session.add(row)
        self._session.flush()

        if payload.scheduled_at is not None:
            self._append_event(
                application_id=application_id,
                session_id=row.id,
                event_type="interview_scheduled",
                summary=f"Interview scheduled: {row.label}",
                details={
                    "scheduled_for": _aware(payload.scheduled_at).isoformat(),
                    "backfilled": _aware(payload.scheduled_at) < now,
                },
            )
        return row

    def update_session(
        self,
        application_id: str,
        session_id: str,
        payload: InterviewSessionUpdate,
    ) -> InterviewSessionModel:
        self._require_application(application_id)
        row = self._require_session(application_id, session_id)
        fields = payload.model_dump(exclude_unset=True)
        now = utcnow()

        requested = fields.get("status")
        target = (
            requested.value
            if isinstance(requested, InterviewSessionStatus)
            else (str(requested) if requested is not None else None)
        )
        if fields.get("completed_at") is not None and target != InterviewSessionStatus.COMPLETED.value:
            raise SessionConflictError(
                "completed_at can only be supplied when completing the session"
            )
        if fields.get("cancelled_at") is not None and target != InterviewSessionStatus.CANCELLED.value:
            raise SessionConflictError(
                "cancelled_at can only be supplied when cancelling the session"
            )

        if "scheduled_at" in fields:
            self._update_scheduled_at(row, fields["scheduled_at"])

        if requested is not None:
            self._apply_status(row, requested, fields, now)

        nullable_fields = {
            "interviewer_name": lambda value: value,
            "interviewer_role": lambda value: value,
            "mode": lambda value: value.value if value else None,
            "overall_reflection": lambda value: value,
            "struggled_areas": lambda value: value,
            "improvement_notes": lambda value: value,
        }
        for name, apply in nullable_fields.items():
            if name in fields:
                setattr(row, name, apply(fields[name]))

        if "label" in fields and fields["label"] is not None:
            row.label = fields["label"].strip()
        if "round_number" in fields and fields["round_number"] is not None:
            row.round_number = fields["round_number"]

        if "questions" in fields and fields["questions"] is not None:
            row.questions = _normalize_questions(fields["questions"])

        self._session.flush()
        return row

    def _update_scheduled_at(
        self, row: InterviewSessionModel, new_value: datetime | None
    ) -> None:
        if row.status != InterviewSessionStatus.SCHEDULED.value:
            if new_value != row.scheduled_at:
                raise SessionConflictError("The scheduled date is immutable once the session is closed")
            return
        if new_value == row.scheduled_at:
            return

        previous = row.scheduled_at
        event_type = (
            "interview_rescheduled"
            if previous is not None or self._has_scheduling_event(row.id)
            else "interview_scheduled"
        )
        row.scheduled_at = new_value
        self._append_event(
            application_id=row.application_id,
            session_id=row.id,
            event_type=event_type,
            summary=(
                f"Interview rescheduled: {row.label}"
                if event_type == "interview_rescheduled"
                else f"Interview scheduled: {row.label}"
            ),
            details={
                "previous_scheduled_for": _aware(previous).isoformat() if previous else None,
                "scheduled_for": _aware(new_value).isoformat() if new_value else None,
            },
        )

    def _apply_status(
        self,
        row: InterviewSessionModel,
        requested: InterviewSessionStatus | str,
        fields: dict,
        now: datetime,
    ) -> None:
        target = requested.value if isinstance(requested, InterviewSessionStatus) else str(requested)
        current = row.status

        if target == current:
            if target == InterviewSessionStatus.COMPLETED.value:
                supplied = fields.get("completed_at")
                if supplied is not None and (
                    row.completed_at is None or _aware(supplied) != _aware(row.completed_at)
                ):
                    raise SessionConflictError("completed_at is immutable")
            if target == InterviewSessionStatus.CANCELLED.value:
                supplied = fields.get("cancelled_at")
                if supplied is not None and (
                    row.cancelled_at is None or _aware(supplied) != _aware(row.cancelled_at)
                ):
                    raise SessionConflictError("cancelled_at is immutable")
            return

        if current != InterviewSessionStatus.SCHEDULED.value:
            raise SessionConflictError(
                f"Cannot move an interview from {current} to {target}; create a new session"
            )

        if target == InterviewSessionStatus.COMPLETED.value:
            completed_at = fields.get("completed_at") or now
            row.completed_at = completed_at
            row.status = target
            self._append_event(
                application_id=row.application_id,
                session_id=row.id,
                event_type="interview_completed",
                summary=f"Interview completed: {row.label}",
                details={"completed_at": _aware(completed_at).isoformat()},
            )
            return

        if target == InterviewSessionStatus.CANCELLED.value:
            cancelled_at = fields.get("cancelled_at") or now
            row.cancelled_at = cancelled_at
            row.status = target
            self._append_event(
                application_id=row.application_id,
                session_id=row.id,
                event_type="interview_cancelled",
                summary=f"Interview cancelled: {row.label}",
                details={
                    "previous_status": current,
                    "scheduled_for": (
                        _aware(row.scheduled_at).isoformat() if row.scheduled_at else None
                    ),
                    "cancelled_at": _aware(cancelled_at).isoformat(),
                    "reason": fields.get("cancellation_reason"),
                },
            )
            return

        raise SessionConflictError(
            f"Cannot move an interview from {current} to {target}; create a new session"
        )

    def delete_session(self, application_id: str, session_id: str) -> None:
        self._require_application(application_id)
        row = self._require_session(application_id, session_id)
        row.deleted_at = utcnow()
        self._session.flush()

    def record_follow_up(
        self, application_id: str, payload: FollowUpCreate
    ) -> ApplicationEventModel:
        """Record a follow-up action and optionally set or clear the next date."""
        app_rec = self._require_application(application_id)
        now = utcnow()
        occurred_at = _aware(payload.occurred_at) if payload.occurred_at else now
        previous = app_rec.follow_up_date
        previous_aware = _aware(previous) if previous is not None else None
        new_date = previous_aware

        if "next_follow_up_date" in payload.model_fields_set:
            new_date = (
                _aware(payload.next_follow_up_date)
                if payload.next_follow_up_date is not None
                else None
            )
            if new_date is not None and new_date <= now:
                raise ValueError("Next follow-up date must be in the future")
            app_rec.follow_up_date = new_date

        if new_date is None and previous_aware is not None:
            summary = "Next follow-up cleared"
        elif previous_aware != new_date:
            summary = "Next follow-up updated"
        else:
            summary = "Follow-up recorded"

        event = ApplicationEventModel(
            application_id=application_id,
            event_type="follow_up",
            source="user",
            occurred_at=occurred_at,
            summary=summary,
            notes=payload.notes,
            details={
                "previous_follow_up_date": (
                    previous_aware.isoformat() if previous_aware is not None else None
                ),
                "next_follow_up_date": (
                    _aware(new_date).isoformat() if new_date is not None else None
                ),
            },
        )
        self._session.add(event)
        self._session.flush()
        return event

    def record_recruiter_response(
        self, application_id: str, payload: RecruiterResponseCreate
    ) -> ApplicationEventModel:
        """Append a confirmed employer reply; never changes application status."""
        app_rec = self._require_application(application_id)
        occurred_at = _aware(payload.occurred_at)
        response_type = payload.response_type.value
        channel = payload.channel.value
        minute = occurred_at.replace(second=0, microsecond=0)

        existing = self._session.scalars(
            select(ApplicationEventModel).where(
                ApplicationEventModel.application_id == application_id,
                ApplicationEventModel.event_type == "recruiter_response",
                ApplicationEventModel.source == "user",
            )
        ).all()
        for event in existing:
            details = event.details or {}
            if (
                details.get("channel") == channel
                and details.get("response_type") == response_type
                and _aware(event.occurred_at).replace(second=0, microsecond=0) == minute
            ):
                raise DuplicateResponseError(event)

        applied_at = _aware(app_rec.applied_at) if app_rec.applied_at else None
        pre_application = applied_at is not None and occurred_at < applied_at
        event = ApplicationEventModel(
            application_id=application_id,
            event_type="recruiter_response",
            source="user",
            occurred_at=occurred_at,
            summary=f"Recruiter response: {response_type.replace('_', ' ')}",
            notes=payload.notes,
            details={
                "channel": channel,
                "response_type": response_type,
                "pre_application": pre_application,
            },
        )
        self._session.add(event)
        self._session.flush()
        return event
