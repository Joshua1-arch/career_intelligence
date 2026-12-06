"""Pydantic schemas for the Master Career Profile, sections, claims, and completeness."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class VerificationStatus(StrEnum):
    """Source & confirmation status for profile claims and records."""

    CV_STATED = "cv_stated"
    USER_CONFIRMED = "user_confirmed"
    NEEDS_CONFIRMATION = "needs_confirmation"
    UNVERIFIED = "unverified"
    REJECTED = "rejected"


class SkillCategory(StrEnum):
    """Structured skill buckets."""

    TECHNICAL_SKILL = "technical_skill"
    AI_ANNOTATION_SKILL = "ai_annotation_skill"
    TOOL_TECHNOLOGY = "tool_technology"
    DOMAIN_EXPERTISE = "domain_expertise"
    SOFT_OR_RESEARCH_SKILL = "soft_or_research_skill"


class EducationIn(BaseModel):
    degree_or_program: str = Field(min_length=1, max_length=255)
    institution: str = Field(min_length=1, max_length=255)
    start_year: str | None = None
    end_year: str | None = None
    grade_or_classification: str | None = None
    notes: str | None = None
    source: str = "user_input"
    verification_status: VerificationStatus = VerificationStatus.USER_CONFIRMED


class EducationUpdate(BaseModel):
    degree_or_program: str | None = None
    institution: str | None = None
    start_year: str | None = None
    end_year: str | None = None
    grade_or_classification: str | None = None
    notes: str | None = None
    verification_status: VerificationStatus | None = None


class EducationOut(BaseModel):
    id: str
    degree_or_program: str
    institution: str
    start_year: str | None
    end_year: str | None
    grade_or_classification: str | None
    notes: str | None
    source: str
    verification_status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExperienceIn(BaseModel):
    role_title: str = Field(min_length=1, max_length=255)
    organization: str = Field(min_length=1, max_length=255)
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool = False
    description: str = ""
    responsibilities: list[str] = Field(default_factory=list)
    source: str = "user_input"
    verification_status: VerificationStatus = VerificationStatus.USER_CONFIRMED


class ExperienceUpdate(BaseModel):
    role_title: str | None = None
    organization: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool | None = None
    description: str | None = None
    responsibilities: list[str] | None = None
    verification_status: VerificationStatus | None = None


class ExperienceOut(BaseModel):
    id: str
    role_title: str
    organization: str
    start_date: str | None
    end_date: str | None
    is_current: bool
    description: str
    responsibilities: list[str]
    source: str
    verification_status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    url: str | None = None
    status: str = "completed"
    source: str = "user_input"
    verification_status: VerificationStatus = VerificationStatus.USER_CONFIRMED


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    technologies: list[str] | None = None
    achievements: list[str] | None = None
    url: str | None = None
    status: str | None = None
    verification_status: VerificationStatus | None = None


class ProjectOut(BaseModel):
    id: str
    name: str
    description: str
    technologies: list[str]
    achievements: list[str]
    url: str | None
    status: str = "completed"
    source: str
    verification_status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    category: SkillCategory = SkillCategory.TECHNICAL_SKILL
    proficiency: str | None = None
    source: str = "user_input"
    source_section: str = "User Profile"
    verification_status: VerificationStatus = VerificationStatus.USER_CONFIRMED


class SkillUpdate(BaseModel):
    name: str | None = None
    category: SkillCategory | None = None
    proficiency: str | None = None
    verification_status: VerificationStatus | None = None


class SkillOut(BaseModel):
    id: str
    name: str
    category: str
    proficiency: str | None
    source: str
    source_section: str
    verification_status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class LanguageIn(BaseModel):
    language: str = Field(min_length=1, max_length=128)
    proficiency: str | None = None
    source: str = "user_input"
    verification_status: VerificationStatus = VerificationStatus.USER_CONFIRMED


class LanguageUpdate(BaseModel):
    language: str | None = None
    proficiency: str | None = None
    verification_status: VerificationStatus | None = None


class LanguageOut(BaseModel):
    id: str
    language: str
    proficiency: str | None
    source: str
    verification_status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CertificationIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    issuer: str | None = None
    credential_id: str | None = None
    issued_date: str | None = None
    source: str = "user_input"
    verification_status: VerificationStatus = VerificationStatus.USER_CONFIRMED


class CertificationUpdate(BaseModel):
    name: str | None = None
    issuer: str | None = None
    credential_id: str | None = None
    issued_date: str | None = None
    verification_status: VerificationStatus | None = None


class CertificationOut(BaseModel):
    id: str
    name: str
    issuer: str | None
    credential_id: str | None
    issued_date: str | None
    source: str
    verification_status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ClaimIn(BaseModel):
    claim: str = Field(min_length=1)
    category: str = "general"
    source: str = "user_input"
    source_section: str = "User Input"
    verification_status: VerificationStatus = VerificationStatus.USER_CONFIRMED
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    reviewer_notes: str | None = None


class ClaimUpdate(BaseModel):
    claim: str | None = None
    category: str | None = None
    verification_status: VerificationStatus | None = None
    reviewer_notes: str | None = None


class ClaimActionRequest(BaseModel):
    reviewer_notes: str | None = None


class ClaimOut(BaseModel):
    id: str
    claim: str
    category: str
    source: str
    source_section: str
    verification_status: str
    confidence: float
    reviewer_notes: str | None
    evidence_history: list[dict[str, object]]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProfileCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    headline: str = ""
    summary: str = ""
    primary_location: str | None = None
    source_document: str = "user_input"
    preferred_categories: list[str] = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    location_preferences: dict[str, object] = Field(default_factory=dict)
    work_authorization_countries: list[str] = Field(default_factory=list)
    willing_to_relocate: bool | None = None
    willing_onsite: bool | None = None
    preferred_working_hours: str | None = None
    salary_expectation: str | None = None
    career_interests: list[str] = Field(default_factory=list)


class ProfileUpdate(BaseModel):
    full_name: str | None = None
    headline: str | None = None
    summary: str | None = None
    primary_location: str | None = None
    preferred_categories: list[str] | None = None
    employment_types: list[str] | None = None
    location_preferences: dict[str, object] | None = None
    work_authorization_countries: list[str] | None = None
    willing_to_relocate: bool | None = None
    willing_onsite: bool | None = None
    preferred_working_hours: str | None = None
    salary_expectation: str | None = None
    career_interests: list[str] | None = None


class ConfirmationPromptItem(BaseModel):
    field_key: str
    question: str
    current_value: object = None
    status: str = "needs_confirmation"
    section: str


class ProfileCompletenessOut(BaseModel):
    profile_id: str
    profile_version: int
    completeness_percentage: float
    completeness_note: str
    verification_breakdown: dict[str, int]
    missing_or_unconfirmed_fields: list[str]
    pending_questions: list[ConfirmationPromptItem]


class CareerProfileOut(BaseModel):
    id: str
    full_name: str
    headline: str
    summary: str
    primary_location: str | None
    version: int
    source_document: str
    preferred_categories: list[str]
    employment_types: list[str]
    location_preferences: dict[str, object]
    work_authorization_countries: list[str]
    willing_to_relocate: bool | None
    willing_onsite: bool | None
    preferred_working_hours: str | None
    salary_expectation: str | None
    career_interests: list[str]
    education: list[EducationOut]
    experiences: list[ExperienceOut]
    projects: list[ProjectOut]
    skills: list[SkillOut]
    languages: list[LanguageOut]
    certifications: list[CertificationOut]
    claims: list[ClaimOut]
    completeness: ProfileCompletenessOut | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class LearningPlanStatus(StrEnum):
    LEARNING = "learning"
    COMPLETED = "completed"
    ACQUIRED = "acquired"


class LearningPlanItemIn(BaseModel):
    skill_name: str = Field(min_length=1, max_length=255)
    target_job_id: str | None = None
    context: str = ""
    status: LearningPlanStatus = LearningPlanStatus.LEARNING


class LearningPlanItemUpdate(BaseModel):
    status: LearningPlanStatus | None = None
    context: str | None = None


class LearningPlanItemOut(BaseModel):
    id: str
    profile_id: str
    skill_name: str
    skill_key: str
    target_job_id: str | None
    context: str
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
