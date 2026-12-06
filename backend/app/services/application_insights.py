"""Phase 4 Stage 3 pipeline insights, follow-up queue, and interview metrics."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.interview import ApplicationEventModel, InterviewSessionModel
from app.models.job import utcnow
from app.models.tailoring import ApplicationRecordModel
from app.repositories.tailoring_repo import TailoringRepository
from app.schemas.interview import ApplicationInsightsOut, FollowUpQueueOut
from app.schemas.tailoring import ApplicationRecordOut

TERMINAL_STATUSES = {"offer", "rejected", "withdrawn"}
PROGRESSION_STATUSES = {"assessment", "interview", "offer"}
STAGE_STATUSES = ("assessment", "interview", "offer")
SOURCE_NOTES = "Rates use recorded events only; legacy baselines excluded."


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _median(values: list[float]) -> float | None:
    return float(median(values)) if values else None


def _days(start: datetime, end: datetime) -> float:
    return (_aware(end) - _aware(start)).total_seconds() / 86400


class ApplicationInsightsService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = TailoringRepository(session)

    def _applications(self) -> list[ApplicationRecordModel]:
        return list(
            self._session.scalars(
                select(ApplicationRecordModel).order_by(
                    ApplicationRecordModel.created_at
                )
            ).all()
        )

    def _events_by_application(
        self, application_ids: list[str]
    ) -> dict[str, list[ApplicationEventModel]]:
        grouped: dict[str, list[ApplicationEventModel]] = {
            app_id: [] for app_id in application_ids
        }
        if not application_ids:
            return grouped
        events = self._session.scalars(
            select(ApplicationEventModel)
            .where(
                ApplicationEventModel.application_id.in_(application_ids),
                ApplicationEventModel.source != "legacy_baseline",
            )
            .order_by(
                ApplicationEventModel.occurred_at, ApplicationEventModel.id
            )
        ).all()
        for event in events:
            grouped.setdefault(event.application_id, []).append(event)
        return grouped

    def follow_up_queue(self) -> FollowUpQueueOut:
        """Active applications bucketed by exact UTC boundaries."""
        now = utcnow()
        week_end = now + timedelta(days=7)
        buckets: dict[str, list[ApplicationRecordModel]] = {
            "overdue": [],
            "this_week": [],
            "later": [],
        }
        for app_rec in self._applications():
            if app_rec.status in TERMINAL_STATUSES or app_rec.follow_up_date is None:
                continue
            due = _aware(app_rec.follow_up_date)
            if due <= now:
                buckets["overdue"].append(app_rec)
            elif due <= week_end:
                buckets["this_week"].append(app_rec)
            else:
                buckets["later"].append(app_rec)

        def serialize(rows: list[ApplicationRecordModel]) -> list[ApplicationRecordOut]:
            rows = sorted(rows, key=lambda row: _aware(row.follow_up_date))
            return [self._repo.to_application_out(row) for row in rows]

        return FollowUpQueueOut(
            overdue=serialize(buckets["overdue"]),
            this_week=serialize(buckets["this_week"]),
            later=serialize(buckets["later"]),
        )

    def _first_scheduled_at(
        self, sessions: list[InterviewSessionModel], events: list[ApplicationEventModel]
    ) -> datetime | None:
        """Earliest original scheduled date across qualifying sessions."""
        scheduled_events: dict[str, ApplicationEventModel] = {}
        for event in events:
            if (
                event.event_type == "interview_scheduled"
                and event.related_interview_id
                and (event.details or {}).get("scheduled_for")
            ):
                current = scheduled_events.get(event.related_interview_id)
                if current is None or (
                    _aware(event.occurred_at), event.id
                ) < (_aware(current.occurred_at), current.id):
                    scheduled_events[event.related_interview_id] = event

        candidates: list[datetime] = []
        for session in sessions:
            if session.status == "cancelled" or session.scheduled_at is None:
                continue
            event = scheduled_events.get(session.id)
            if event is None:
                continue
            try:
                candidates.append(
                    _aware(datetime.fromisoformat(event.details["scheduled_for"]))
                )
            except (TypeError, ValueError):
                continue
        return min(candidates) if candidates else None

    def insights(self) -> ApplicationInsightsOut:
        apps = [app for app in self._applications() if app.applied_at is not None]
        app_ids = [app.id for app in apps]
        events_by_app = self._events_by_application(app_ids)

        progressed_apps: set[str] = set()
        stage_apps: dict[str, set[str]] = {status: set() for status in STAGE_STATUSES}
        response_apps: set[str] = set()
        pre_application_contact_apps: set[str] = set()
        response_days: list[float] = []

        for app_rec in apps:
            applied_at = _aware(app_rec.applied_at)
            app_events = events_by_app.get(app_rec.id, [])
            qualifying_status_changes = [
                event
                for event in app_events
                if event.event_type == "status_change"
                and event.to_status in PROGRESSION_STATUSES
                and _aware(event.occurred_at) >= applied_at
            ]
            if qualifying_status_changes:
                progressed_apps.add(app_rec.id)
            for event in qualifying_status_changes:
                if event.to_status in stage_apps:
                    stage_apps[event.to_status].add(app_rec.id)

            recruiter_events = [
                event
                for event in app_events
                if event.event_type == "recruiter_response"
                and event.source == "user"
            ]
            eligible = [
                event
                for event in recruiter_events
                if _aware(event.occurred_at) >= applied_at
            ]
            if eligible:
                response_apps.add(app_rec.id)
                first_at = min(_aware(event.occurred_at) for event in eligible)
                response_days.append(_days(applied_at, first_at))
            elif recruiter_events:
                pre_application_contact_apps.add(app_rec.id)

        sessions_by_app: dict[str, list[InterviewSessionModel]] = {
            app_id: [] for app_id in app_ids
        }
        if app_ids:
            sessions = self._session.scalars(
                select(InterviewSessionModel).where(
                    InterviewSessionModel.application_id.in_(app_ids),
                    InterviewSessionModel.deleted_at.is_(None),
                )
            ).all()
            for session in sessions:
                sessions_by_app.setdefault(session.application_id, []).append(session)

        scheduled_days: list[float] = []
        completed_days: list[float] = []
        for app_rec in apps:
            applied_at = _aware(app_rec.applied_at)
            app_sessions = sessions_by_app.get(app_rec.id, [])
            app_events = events_by_app.get(app_rec.id, [])

            first_scheduled_at = self._first_scheduled_at(app_sessions, app_events)
            if first_scheduled_at is not None and first_scheduled_at >= applied_at:
                scheduled_days.append(_days(applied_at, first_scheduled_at))

            completion_candidates = [
                _aware(session.completed_at)
                for session in app_sessions
                if session.status == "completed"
                and session.completed_at is not None
                and _aware(session.completed_at) >= applied_at
            ]
            if completion_candidates:
                completed_days.append(
                    _days(applied_at, min(completion_candidates))
                )

        cancelled_total = len(
            self._session.scalars(
                select(InterviewSessionModel.id).where(
                    InterviewSessionModel.status == "cancelled",
                    InterviewSessionModel.deleted_at.is_(None),
                )
            ).all()
        )

        queue = self.follow_up_queue()
        applied_count = len(apps)
        progressed_count = len(progressed_apps)
        confirmed_count = len(response_apps)

        return ApplicationInsightsOut(
            applied_count=applied_count,
            progressed_count=progressed_count,
            progression_rate=(
                progressed_count / applied_count if applied_count else None
            ),
            assessment_count=len(stage_apps["assessment"]),
            interview_count=len(stage_apps["interview"]),
            offer_count=len(stage_apps["offer"]),
            confirmed_response_count=confirmed_count,
            confirmed_response_rate=(
                confirmed_count / applied_count if applied_count else None
            ),
            pre_application_contact_count=len(pre_application_contact_apps),
            median_days_to_confirmed_response=_median(response_days),
            median_days_to_first_scheduled_interview=_median(scheduled_days),
            median_days_to_first_completed_interview=_median(completed_days),
            follow_up_overdue=len(queue.overdue),
            follow_up_this_week=len(queue.this_week),
            follow_up_later=len(queue.later),
            cancelled_interview_count=cancelled_total,
            source_notes=SOURCE_NOTES,
        )
