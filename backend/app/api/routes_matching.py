"""FastAPI endpoints for AI-powered opportunity matching, review, and skills gaps."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.routes import get_db
from app.integrations.llm_provider import LLMProvider
from app.models.job import JobOpportunityModel
from app.repositories.matching_repo import MatchingRepository
from app.schemas.matching import (
    MatchResultOut,
    MatchReviewUpdate,
    MatchRunOut,
    MatchRunRequest,
    MatchSummaryOut,
    SkillsGapItemOut,
)
from app.services.job_matching import JobMatchingService
from app.services.profile_service import ProfileService

router = APIRouter(prefix="/api/v1/matching", tags=["matching"])


def get_llm_provider(request: Request) -> LLMProvider | None:
    """Return test-injected LLMProvider if configured on app.state."""
    return getattr(request.app.state, "llm_provider", None)


@router.post("/run", response_model=MatchRunOut)
def run_matching_batch(
    payload: MatchRunRequest,
    db: Session = Depends(get_db),
    llm: LLMProvider | None = Depends(get_llm_provider),
) -> MatchRunOut:
    """Evaluate a bounded batch of stored jobs against the master profile."""
    svc = JobMatchingService(db, llm_provider=llm)
    return svc.run_batch(payload)


@router.get("/results", response_model=list[MatchResultOut])
def list_match_results(
    min_score: float | None = Query(default=None, ge=0.0, le=100.0),
    match_category: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    source: str | None = Query(default=None),
    category: str | None = Query(default=None),
    country_eligibility_status: str | None = Query(default=None),
    skill: str | None = Query(default=None),
    q: str | None = Query(default=None),
    sort_by: str = Query(default="score_desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[MatchResultOut]:
    """List ranked/filtered opportunity match results."""
    profile = ProfileService(db).get_or_seed_profile()
    repo = MatchingRepository(db)
    pairs = repo.list_matches(
        profile_id=profile.id,
        min_score=min_score,
        match_category=match_category,
        review_status=review_status,
        source=source,
        category=category,
        country_eligibility_status=country_eligibility_status,
        skill=skill,
        q=q,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )
    return [repo.to_out(match, job) for match, job in pairs]


@router.get("/summary", response_model=MatchSummaryOut)
def get_matching_summary(db: Session = Depends(get_db)) -> MatchSummaryOut:
    """Return aggregate match distribution counts for the dashboard."""
    profile = ProfileService(db).get_or_seed_profile()
    return MatchingRepository(db).get_summary(profile_id=profile.id)


@router.post("/jobs/{job_id}", response_model=MatchResultOut)
def match_single_job(
    job_id: str,
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
    llm: LLMProvider | None = Depends(get_llm_provider),
) -> MatchResultOut:
    """Analyze or retrieve cached match result for a single opportunity."""
    svc = JobMatchingService(db, llm_provider=llm)
    try:
        result, _ = svc.match_job(job_id, force_refresh=force_refresh)
        return result
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/jobs/{job_id}", response_model=MatchResultOut)
def get_job_match(
    job_id: str,
    db: Session = Depends(get_db),
) -> MatchResultOut:
    """Retrieve stored match result for ``job_id``."""
    profile = ProfileService(db).get_or_seed_profile()
    repo = MatchingRepository(db)
    match = repo.get_match(job_id=job_id, profile_id=profile.id)
    if match is None:
        raise HTTPException(
            status_code=404,
            detail="Match result not found for this job; run POST /api/v1/matching/jobs/{job_id} first.",
        )
    job = db.get(JobOpportunityModel, job_id)
    return repo.to_out(match, job)


@router.patch("/jobs/{job_id}/review", response_model=MatchResultOut)
def review_job_match(
    job_id: str,
    payload: MatchReviewUpdate,
    db: Session = Depends(get_db),
) -> MatchResultOut:
    """Persist manual user review (interesting/dismissed/unreviewed + notes)."""
    updated = JobMatchingService(db).review_match(job_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Match result not found")
    return updated


@router.get("/jobs/{job_id}/skills-gap", response_model=list[SkillsGapItemOut])
def get_job_skills_gap(
    job_id: str,
    db: Session = Depends(get_db),
) -> list[SkillsGapItemOut]:
    """Return structured skills-gap items for a matched job."""
    profile = ProfileService(db).get_or_seed_profile()
    repo = MatchingRepository(db)
    match = repo.get_match(job_id=job_id, profile_id=profile.id)
    if match is None:
        raise HTTPException(
            status_code=404,
            detail="Match result not found for this job; run matching first.",
        )
    return [SkillsGapItemOut.model_validate(g) for g in match.skills_gaps]
