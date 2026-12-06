"""Centralized application status transitions and their timeline events.

Every write to ``ApplicationRecordModel.status`` must go through
``transition``. A ``before_flush`` guard fails the transaction if a status
change is flushed without a matching pending ``status_change`` event.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.models.interview import ApplicationEventModel
from app.models.job import utcnow
from app.models.tailoring import ApplicationRecordModel
from app.schemas.tailoring import ApplicationStatus

_VALID_STATUSES = {status.value for status in ApplicationStatus}


class StatusEventRequiredError(RuntimeError):
    """Raised when a status change is flushed without its timeline event."""


def _as_status_value(new_status: ApplicationStatus | str) -> str:
    if isinstance(new_status, Enum):
        return str(new_status.value)
    return str(new_status)


def transition(
    session: Session,
    app_rec: ApplicationRecordModel,
    *,
    new_status: ApplicationStatus | str,
    source: str,
    occurred_at: datetime | None = None,
    summary: str | None = None,
    notes: str | None = None,
    details: dict | None = None,
) -> bool:
    """Apply one status change and its event in the same unit of work.

    Returns ``False`` when the status is unchanged. Never commits or rolls back;
    the caller owns the transaction.
    """
    target = _as_status_value(new_status)
    if target not in _VALID_STATUSES:
        raise ValueError(f"Unknown application status: {target}")
    if app_rec.status == target:
        return False
    if app_rec.id is None:
        # Materialize Python-side column defaults and the UUID before the event.
        session.flush()

    previous = app_rec.status
    when = occurred_at or utcnow()
    app_rec.status = target
    session.add(
        ApplicationEventModel(
            application_id=app_rec.id,
            event_type="status_change",
            source=source,
            from_status=previous,
            to_status=target,
            occurred_at=when,
            summary=summary or f"Status changed from {previous} to {target}",
            notes=notes,
            details=details or {},
        )
    )
    # Flush here so the guard runs and the event exists before any commit.
    session.flush()
    return True


def _guard_status_events(session: Session, flush_context: object, instances: object) -> None:
    for obj in session.dirty:
        if not isinstance(obj, ApplicationRecordModel):
            continue
        history = inspect(obj).attrs.status.history
        if not history.has_changes():
            continue
        new_status = history.added[0] if history.added else obj.status
        matched = any(
            isinstance(pending, ApplicationEventModel)
            and pending.application_id == obj.id
            and pending.event_type == "status_change"
            and pending.to_status == new_status
            for pending in session.new
        )
        if not matched:
            raise StatusEventRequiredError(
                f"Status change for application {obj.id} has no status_change event"
            )


def install_status_guard() -> None:
    """Register the guard once for every ORM session."""
    if getattr(Session, "_application_status_guard", False):
        return
    event.listen(Session, "before_flush", _guard_status_events)
    Session._application_status_guard = True  # type: ignore[attr-defined]
