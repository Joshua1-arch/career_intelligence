"""SQLAlchemy repository for tailored application packages and application records."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.interview import ApplicationEventModel, InterviewSessionModel
from app.models.job import JobOpportunityModel, utcnow
from app.models.tailoring import ApplicationRecordModel, TailoredPackageModel
from app.schemas.matching import JobBriefOut
from app.schemas.tailoring import ApplicationRecordOut, TailoredPackageOut


class TailoringRepository:
    """CRUD helpers for Phase 4 tailored packages and application preparation records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_package(self, package_id: str) -> TailoredPackageModel | None:
        return self._session.get(TailoredPackageModel, package_id)

    def get_package_for_job_version(
        self, *, job_id: str, profile_id: str, profile_version: int
    ) -> TailoredPackageModel | None:
        return self._session.execute(
            select(TailoredPackageModel).where(
                TailoredPackageModel.job_id == job_id,
                TailoredPackageModel.profile_id == profile_id,
                TailoredPackageModel.profile_version == profile_version,
            )
        ).scalar_one_or_none()

    def get_latest_package_for_job(self, job_id: str) -> TailoredPackageModel | None:
        return self._session.execute(
            select(TailoredPackageModel)
            .where(TailoredPackageModel.job_id == job_id)
            .order_by(TailoredPackageModel.profile_version.desc(), TailoredPackageModel.updated_at.desc())
        ).scalars().first()

    def list_packages(self, *, approval_status: str | None = None, limit: int = 100) -> list[TailoredPackageModel]:
        stmt = select(TailoredPackageModel)
        if approval_status:
            stmt = stmt.where(TailoredPackageModel.approval_status == approval_status)
        stmt = stmt.order_by(TailoredPackageModel.updated_at.desc()).limit(limit)
        return list(self._session.execute(stmt).scalars().all())

    def get_application_for_job(self, job_id: str) -> ApplicationRecordModel | None:
        return self._session.execute(
            select(ApplicationRecordModel).where(ApplicationRecordModel.job_id == job_id)
        ).scalar_one_or_none()

    def get_application(self, app_id: str) -> ApplicationRecordModel | None:
        return self._session.get(ApplicationRecordModel, app_id)

    def list_applications(self, *, status: str | None = None, limit: int = 100) -> list[ApplicationRecordModel]:
        stmt = select(ApplicationRecordModel)
        if status:
            stmt = stmt.where(ApplicationRecordModel.status == status)
        stmt = stmt.order_by(ApplicationRecordModel.updated_at.desc()).limit(limit)
        return list(self._session.execute(stmt).scalars().all())

    def to_package_out(
        self, row: TailoredPackageModel, job: JobOpportunityModel | None = None
    ) -> TailoredPackageOut:
        job_row = job or self._session.get(JobOpportunityModel, row.job_id)
        return TailoredPackageOut(
            id=row.id,
            job_id=row.job_id,
            profile_id=row.profile_id,
            profile_version=row.profile_version,
            job_content_hash=row.job_content_hash,
            analysis_mode=row.analysis_mode,
            ai_status=row.ai_status,
            tailored_headline=row.tailored_headline,
            tailored_summary=row.tailored_summary,
            selected_skills=list(row.selected_skills or []),
            tailored_experiences=list(row.tailored_experiences or []),
            tailored_projects=list(row.tailored_projects or []),
            education_snapshot=list(row.education_snapshot or []),
            languages_snapshot=list(row.languages_snapshot or []),
            certifications_snapshot=list(row.certifications_snapshot or []),
            cover_letter=row.cover_letter,
            comparison_summary=dict(row.comparison_summary or {}),
            missing_qualification_warnings=list(row.missing_qualification_warnings or []),
            truthfulness_checks=dict(row.truthfulness_checks or {}),
            approval_status=row.approval_status,
            reviewer_notes=row.reviewer_notes,
            approved_at=row.approved_at,
            docx_cv_path=row.docx_cv_path,
            pdf_cv_path=row.pdf_cv_path,
            docx_cover_letter_path=row.docx_cover_letter_path,
            pdf_cover_letter_path=row.pdf_cover_letter_path,
            model_used=row.model_used,
            tokens_in=row.tokens_in,
            tokens_out=row.tokens_out,
            estimated_cost_usd=row.estimated_cost_usd,
            job=JobBriefOut.model_validate(job_row) if job_row else None,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def to_application_out(
        self, row: ApplicationRecordModel, job: JobOpportunityModel | None = None
    ) -> ApplicationRecordOut:
        job_row = job or self._session.get(JobOpportunityModel, row.job_id)
        next_interview_at = self._session.scalar(
            select(func.min(InterviewSessionModel.scheduled_at)).where(
                InterviewSessionModel.application_id == row.id,
                InterviewSessionModel.deleted_at.is_(None),
                InterviewSessionModel.status == "scheduled",
                InterviewSessionModel.scheduled_at >= utcnow(),
            )
        )
        latest_recruiter_response_at = None
        if row.applied_at is not None:
            latest_recruiter_response_at = self._session.scalar(
                select(func.max(ApplicationEventModel.occurred_at)).where(
                    ApplicationEventModel.application_id == row.id,
                    ApplicationEventModel.event_type == "recruiter_response",
                    ApplicationEventModel.source == "user",
                    ApplicationEventModel.occurred_at >= row.applied_at,
                )
            )
        return ApplicationRecordOut(
            id=row.id,
            job_id=row.job_id,
            tailored_package_id=row.tailored_package_id,
            status=row.status,
            eligibility_confirmed=row.eligibility_confirmed,
            liveness_confirmed=row.liveness_confirmed,
            package_approved=row.package_approved,
            auto_submit_blocked=row.auto_submit_blocked,
            external_application_url=row.external_application_url,
            submission_channel=row.submission_channel,
            applied_at=row.applied_at,
            follow_up_date=row.follow_up_date,
            next_interview_at=next_interview_at,
            latest_recruiter_response_at=latest_recruiter_response_at,
            notes=row.notes,
            preparation_checklist=dict(row.preparation_checklist or {}),
            submission_reference=row.submission_reference,
            job=JobBriefOut.model_validate(job_row) if job_row else None,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
