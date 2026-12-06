"""Pydantic schemas for Phase 4 job-specific CV tailoring, review, export, and tracking."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.matching import JobBriefOut


class ApprovalStatus(StrEnum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class ApplicationStatus(StrEnum):
    DISCOVERED = "discovered"
    PREPARING = "preparing"
    READY_FOR_REVIEW = "ready_for_review"
    APPROVED = "approved"
    APPLIED_MANUALLY = "applied_manually"
    ASSESSMENT = "assessment"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class AITailoringDraft(BaseModel):
    """Strict structured schema produced by the TailoringAgent."""

    tailored_headline: str
    tailored_summary: str
    highlighted_skills: list[str] = Field(default_factory=list)
    tailored_experience_bullets: list[str] = Field(default_factory=list)
    cover_letter: str
    tailoring_rationale: str


class MissingQualificationWarning(BaseModel):
    requirement: str
    severity: str  # blocker | high | advisory
    category: str  # skill | licence | language | seniority | eligibility | liveness
    message: str


class TailoredPackageGenerateRequest(BaseModel):
    force_refresh: bool = False
    allow_ineligible_draft: bool = True


class TailoredPackageUpdate(BaseModel):
    tailored_headline: str | None = Field(default=None, max_length=255)
    tailored_summary: str | None = None
    selected_skills: list[str] | None = None
    tailored_experience_bullets: list[str] | None = None
    cover_letter: str | None = None
    reviewer_notes: str | None = None


class ApprovalDecisionRequest(BaseModel):
    reviewer_notes: str | None = None


class DocumentExportOut(BaseModel):
    package_id: str
    approval_status: str
    docx_cv_available: bool
    pdf_cv_available: bool
    docx_cover_letter_available: bool
    pdf_cover_letter_available: bool


class TailoredPackageOut(BaseModel):
    id: str
    job_id: str
    profile_id: str
    profile_version: int
    job_content_hash: str
    analysis_mode: str
    ai_status: str
    tailored_headline: str
    tailored_summary: str
    selected_skills: list[dict[str, object]]
    tailored_experiences: list[dict[str, object]]
    tailored_projects: list[dict[str, object]]
    education_snapshot: list[dict[str, object]]
    languages_snapshot: list[dict[str, object]]
    certifications_snapshot: list[dict[str, object]]
    cover_letter: str
    comparison_summary: dict[str, object]
    missing_qualification_warnings: list[dict[str, object]]
    truthfulness_checks: dict[str, object]
    approval_status: str
    reviewer_notes: str | None
    approved_at: datetime | None
    docx_cv_path: str | None
    pdf_cv_path: str | None
    docx_cover_letter_path: str | None
    pdf_cover_letter_path: str | None
    model_used: str | None
    tokens_in: int
    tokens_out: int
    estimated_cost_usd: float
    job: JobBriefOut | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ApplicationRecordCreate(BaseModel):
    job_id: str
    tailored_package_id: str | None = None
    notes: str | None = None


class ApplicationRecordUpdate(BaseModel):
    status: ApplicationStatus | None = None
    eligibility_confirmed: bool | None = None
    liveness_confirmed: bool | None = None
    external_application_url: str | None = Field(default=None, max_length=1024)
    submission_channel: str | None = None
    applied_at: datetime | None = None
    follow_up_date: datetime | None = None
    notes: str | None = None
    preparation_checklist: dict[str, bool] | None = None
    submission_reference: str | None = Field(default=None, max_length=255)


class ConfirmExternalSubmissionRequest(BaseModel):
    job_id: str
    submitted: bool = True
    submission_reference: str | None = Field(default=None, max_length=255)
    notes: str | None = None
    submission_channel: str | None = Field(default=None, max_length=128)
    external_application_url: str | None = Field(default=None, max_length=1024)
    eligibility_confirmed: bool | None = None
    liveness_confirmed: bool | None = None


class ApplicationRecordOut(BaseModel):
    id: str
    job_id: str
    tailored_package_id: str | None
    status: str
    eligibility_confirmed: bool
    liveness_confirmed: bool
    package_approved: bool
    auto_submit_blocked: bool
    external_application_url: str | None
    submission_channel: str | None
    applied_at: datetime | None
    follow_up_date: datetime | None
    next_interview_at: datetime | None = None
    latest_recruiter_response_at: datetime | None = None
    notes: str | None
    preparation_checklist: dict[str, bool] = Field(default_factory=dict)
    submission_reference: str | None = None
    job: JobBriefOut | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
