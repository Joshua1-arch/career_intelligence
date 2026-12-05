"""Pydantic schemas for requirement extraction, match scoring, skills gap, and API."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class MatchCategory(StrEnum):
    EXCELLENT = "excellent_match"
    STRONG = "strong_match"
    MODERATE = "moderate_match"
    WEAK = "weak_match"
    POOR = "poor_match"


class ConfidenceLevel(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class GapClassification(StrEnum):
    CONFIRMED_STRENGTH = "confirmed_strength"
    TRANSFERABLE_SKILL = "transferable_skill"
    PARTIALLY_SUPPORTED = "partially_supported"
    MISSING_SKILL = "missing_skill"
    NEEDS_CONFIRMATION = "needs_confirmation"


class ReviewStatus(StrEnum):
    UNREVIEWED = "unreviewed"
    INTERESTED = "interesting"
    DISMISSED = "dismissed"


class ExtractedJobRequirements(BaseModel):
    """Structured requirements extracted from an untrusted job posting."""

    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    required_experience: str | None = None
    education_requirements: str | None = None
    domain_knowledge: list[str] = Field(default_factory=list)
    employment_type: str | None = None
    working_arrangement: str | None = None
    seniority_level: str | None = None


class TransferableSkillItem(BaseModel):
    profile_evidence: str
    job_requirement: str
    rationale: str


class AISemanticMatchOutput(BaseModel):
    """Strict JSON schema for semantic matching via LLMProvider."""

    semantic_strengths: list[str] = Field(default_factory=list)
    relevant_experience: list[str] = Field(default_factory=list)
    relevant_education: list[str] = Field(default_factory=list)
    transferable_skills: list[TransferableSkillItem] = Field(default_factory=list)
    missing_required_skills: list[str] = Field(default_factory=list)
    missing_preferred_skills: list[str] = Field(default_factory=list)
    potential_concerns: list[str] = Field(default_factory=list)
    explanation: str


class SkillsGapItemOut(BaseModel):
    id: str | None = None
    requirement: str
    requirement_type: str
    classification: str
    profile_evidence: str | None = None
    why_it_matters: str
    learnable: bool
    learning_priority: str
    is_application_blocker: bool

    model_config = {"from_attributes": True}


class JobBriefOut(BaseModel):
    """Key existing job fields surfaced alongside match results (no duplication)."""

    id: str
    source: str
    company_name: str
    title: str
    location_raw: str
    category: str
    listing_url: str
    application_url: str | None
    attribution_required: bool
    attribution_text: str | None
    country_eligibility_status: str
    source_claimed_eligibility: str
    work_authorization_status: str
    eligibility_evidence: str
    freshness_status: str
    application_availability: str

    model_config = {"from_attributes": True}


class MatchResultOut(BaseModel):
    id: str
    job_id: str
    profile_id: str
    profile_version: int
    job_content_hash: str
    overall_score: float
    match_category: str
    confidence: str
    analysis_mode: str
    ai_status: str
    component_scores: dict[str, float]
    strengths: list[str]
    relevant_experience: list[str]
    relevant_education: list[str]
    transferable_skills: list[TransferableSkillItem]
    missing_required_skills: list[str]
    missing_preferred_skills: list[str]
    potential_concerns: list[str]
    eligibility_summary: dict[str, object]
    explanation: str
    review_status: str
    review_notes: str | None
    model_used: str | None
    tokens_in: int
    tokens_out: int
    estimated_cost_usd: float
    skills_gaps: list[SkillsGapItemOut] = Field(default_factory=list)
    job: JobBriefOut | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MatchRunRequest(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    source: str | None = None
    category: str | None = None
    only_unmatched: bool = True
    force_refresh: bool = False


class MatchRunOut(BaseModel):
    run_id: str
    profile_id: str
    profile_version: int
    total_evaluated: int
    ai_analyzed: int
    deterministic_only: int
    cache_hits: int
    errors: list[str]
    tokens_in: int
    tokens_out: int
    estimated_cost_usd: float
    started_at: datetime
    completed_at: datetime | None


class MatchReviewUpdate(BaseModel):
    review_status: ReviewStatus
    review_notes: str | None = None


class MatchSummaryOut(BaseModel):
    total_matched: int
    by_category: dict[str, int]
    by_review_status: dict[str, int]
    by_ai_status: dict[str, int]
    average_score: float
