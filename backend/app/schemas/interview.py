"""API schemas for the Phase 4 Stage 3 application timeline and interviews."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.tailoring import ApplicationRecordOut


class NoteCreate(BaseModel):
    """A free-text note attached to an application timeline."""

    text: str = Field(min_length=1, max_length=20000)


class ApplicationEventOut(BaseModel):
    """One append-only timeline event."""

    id: str
    application_id: str
    event_type: str
    source: str
    from_status: str | None
    to_status: str | None
    occurred_at: datetime
    summary: str
    notes: str | None
    details: dict
    related_interview_id: str | None
    is_legacy: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class InterviewSessionStatus(StrEnum):
    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class InterviewMode(StrEnum):
    VIDEO = "video"
    PHONE = "phone"
    ONSITE = "onsite"
    OTHER = "other"


class InterviewQuestion(BaseModel):
    """One interview question with the user's answer and reflection."""

    id: str | None = None
    question: str = Field(default="", max_length=4000)
    my_answer: str = Field(default="", max_length=20000)
    reflection: str = Field(default="", max_length=20000)
    struggled: bool = False
    improvement_note: str = Field(default="", max_length=4000)


class InterviewSessionCreate(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    round_number: int = Field(default=1, ge=1, le=100)
    scheduled_at: datetime | None = None
    interviewer_name: str | None = Field(default=None, max_length=255)
    interviewer_role: str | None = Field(default=None, max_length=255)
    mode: InterviewMode | None = None
    questions: list[InterviewQuestion] = Field(default_factory=list, max_length=100)
    overall_reflection: str | None = Field(default=None, max_length=20000)
    struggled_areas: list[str] = Field(default_factory=list, max_length=50)
    improvement_notes: str | None = Field(default=None, max_length=20000)


class InterviewSessionUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    round_number: int | None = Field(default=None, ge=1, le=100)
    scheduled_at: datetime | None = None
    status: InterviewSessionStatus | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = Field(default=None, max_length=2000)
    interviewer_name: str | None = Field(default=None, max_length=255)
    interviewer_role: str | None = Field(default=None, max_length=255)
    mode: InterviewMode | None = None
    questions: list[InterviewQuestion] | None = Field(default=None, max_length=100)
    overall_reflection: str | None = Field(default=None, max_length=20000)
    struggled_areas: list[str] | None = Field(default=None, max_length=50)
    improvement_notes: str | None = Field(default=None, max_length=20000)


class InterviewSessionOut(BaseModel):
    id: str
    application_id: str
    label: str
    round_number: int
    scheduled_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    status: str
    interviewer_name: str | None
    interviewer_role: str | None
    mode: str | None
    questions: list[dict]
    overall_reflection: str | None
    struggled_areas: list[str]
    improvement_notes: str | None
    deleted_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RecruiterChannel(StrEnum):
    EMAIL = "email"
    LINKEDIN = "linkedin"
    PHONE = "phone"
    OTHER = "other"


class RecruiterResponseType(StrEnum):
    SCREENING_INVITE = "screening_invite"
    INTERVIEW_INVITE = "interview_invite"
    ASSESSMENT_INVITE = "assessment_invite"
    REJECTION = "rejection"
    OFFER = "offer"
    INFORMATION_REQUEST = "information_request"
    OTHER = "other"


class RecruiterResponseCreate(BaseModel):
    occurred_at: datetime
    channel: RecruiterChannel
    response_type: RecruiterResponseType
    notes: str | None = Field(default=None, max_length=20000)


class FollowUpCreate(BaseModel):
    occurred_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=20000)
    next_follow_up_date: datetime | None = None

    @field_validator("next_follow_up_date", mode="before")
    @classmethod
    def _date_only_is_nine_utc(cls, value):
        """A date-only input means 09:00 UTC on that date."""
        if isinstance(value, str) and len(value) == 10:
            parsed = datetime.fromisoformat(value)
            return parsed.replace(hour=9, tzinfo=parsed.tzinfo)
        return value


class FollowUpQueueOut(BaseModel):
    overdue: list[ApplicationRecordOut]
    this_week: list[ApplicationRecordOut]
    later: list[ApplicationRecordOut]


class ApplicationInsightsOut(BaseModel):
    applied_count: int
    progressed_count: int
    progression_rate: float | None
    assessment_count: int
    interview_count: int
    offer_count: int
    confirmed_response_count: int
    confirmed_response_rate: float | None
    pre_application_contact_count: int
    median_days_to_confirmed_response: float | None
    median_days_to_first_scheduled_interview: float | None
    median_days_to_first_completed_interview: float | None
    follow_up_overdue: int
    follow_up_this_week: int
    follow_up_later: int
    cancelled_interview_count: int
    source_notes: str


class LikelyQuestion(BaseModel):
    """One likely interview question with a grounded answer outline."""

    question: str = Field(min_length=1, max_length=500)
    category: str = Field(default="general", max_length=64)
    why_asked: str = Field(default="", max_length=1000)
    answer_outline: str = Field(default="", max_length=4000)


class StarStory(BaseModel):
    """A STAR story whose evidence refs resolve to verified profile entities."""

    question: str = Field(min_length=1, max_length=500)
    situation: str = Field(default="", max_length=4000)
    task: str = Field(default="", max_length=4000)
    action: str = Field(default="", max_length=4000)
    result: str = Field(default="", max_length=4000)
    evidence_refs: list[str] = Field(default_factory=list)


class PrepChecklistItem(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    item: str = Field(min_length=1, max_length=500)
    done: bool = False


class InterviewBriefDraft(BaseModel):
    """Structured AI output for an interview brief (validated after grounding)."""

    likely_questions: list[LikelyQuestion] = Field(default_factory=list)
    star_stories: list[StarStory] = Field(default_factory=list)
    questions_to_ask: list[str] = Field(default_factory=list)
    prep_checklist: list[str] = Field(default_factory=list)


class InterviewBriefGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    force_refresh: bool = False


class InterviewBriefUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_notes: str | None = Field(default=None, max_length=20000)
    logistics_notes: str | None = Field(default=None, max_length=20000)
    checklist_done: dict[str, bool] | None = None


class InterviewBriefOut(BaseModel):
    id: str
    application_id: str
    job_id: str
    profile_id: str
    profile_version: int
    job_content_hash: str
    analysis_mode: str
    ai_status: str
    likely_questions: list[LikelyQuestion]
    star_stories: list[StarStory]
    questions_to_ask: list[str]
    prep_checklist: list[PrepChecklistItem]
    truthfulness_checks: dict
    company_notes: str | None
    logistics_notes: str | None
    generated_at: datetime | None
    model_used: str | None
    tokens_in: int
    tokens_out: int
    estimated_cost_usd: float
    is_stale: bool
    stale_reason: str | None
    created_at: datetime
    updated_at: datetime
