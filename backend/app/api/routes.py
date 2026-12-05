"""FastAPI HTTP endpoints for Phase 2 job discovery, boards, and dashboard."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import load_sources_config
from app.integrations.base import JobSourceAdapter
from app.models.job import utcnow
from app.repositories.job_repo import JobRepository
from app.schemas.job import (
    DiscoveryRunOut,
    DiscoveryRunRequest,
    JobOpportunityOut,
    JobStatsOut,
    SearchQuery,
    SourceBoardCreate,
    SourceBoardOut,
    SourceBoardUpdate,
)
from app.services.discovery_service import DiscoveryService
from app.services.freshness import check_url_liveness

router = APIRouter()


def get_db(request: Request) -> Iterator[Session]:
    """Provide a request-scoped SQLAlchemy session."""
    session_factory = request.app.state.session_factory
    session: Session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_injected_adapters(request: Request) -> dict[str, JobSourceAdapter] | None:
    """Return test-injected source adapters if configured on app.state."""
    return getattr(request.app.state, "adapters", None)


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    """Verify application and database connectivity."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


@router.get("/api/v1/sources")
def list_sources() -> dict[str, Any]:
    """Return configured job sources and attribution metadata."""
    return {"sources": load_sources_config()}


@router.get("/api/v1/sources/boards", response_model=list[SourceBoardOut])
def list_source_boards(
    provider: str | None = Query(default=None),
    enabled_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[SourceBoardOut]:
    """List configurable ATS company boards (seeded from YAML on first read)."""
    repo = JobRepository(db)
    repo.seed_boards_from_config(load_sources_config())
    boards = repo.list_boards(provider=provider, enabled_only=enabled_only)
    return [SourceBoardOut.model_validate(b) for b in boards]


@router.post("/api/v1/sources/boards", response_model=SourceBoardOut)
def upsert_source_board(
    payload: SourceBoardCreate,
    db: Session = Depends(get_db),
) -> SourceBoardOut:
    """Add or update a configurable Greenhouse, Ashby, or Lever board."""
    repo = JobRepository(db)
    board = repo.upsert_board(payload)
    return SourceBoardOut.model_validate(board)


@router.patch("/api/v1/sources/boards/{board_id}", response_model=SourceBoardOut)
def update_source_board(
    board_id: str,
    payload: SourceBoardUpdate,
    db: Session = Depends(get_db),
) -> SourceBoardOut:
    """Update or toggle an existing configured ATS board."""
    repo = JobRepository(db)
    board = repo.update_board(board_id, payload)
    if board is None:
        raise HTTPException(status_code=404, detail="Source board not found")
    return SourceBoardOut.model_validate(board)


@router.post("/api/v1/discovery/run", response_model=DiscoveryRunOut)
def run_discovery(
    payload: DiscoveryRunRequest,
    db: Session = Depends(get_db),
    adapters: dict[str, JobSourceAdapter] | None = Depends(get_injected_adapters),
) -> DiscoveryRunOut:
    """Trigger multi-source job discovery and store normalized results."""
    service = DiscoveryService(db, adapters=adapters)
    query = SearchQuery(
        keywords=payload.keywords,
        locations=payload.locations,
        limit_per_source=payload.limit_per_source,
    )
    return service.run_discovery(sources=payload.sources, query=query)


@router.get("/api/v1/jobs/stats", response_model=JobStatsOut)
def get_job_stats(db: Session = Depends(get_db)) -> JobStatsOut:
    """Return aggregate counts across stored job opportunities."""
    return JobRepository(db).get_stats()


@router.get("/api/v1/jobs", response_model=list[JobOpportunityOut])
def list_jobs(
    source: str | None = Query(default=None),
    category: str | None = Query(default=None),
    skill: str | None = Query(default=None),
    eligibility_status: str | None = Query(default=None),
    country_eligibility_status: str | None = Query(default=None),
    remote_scope: str | None = Query(default=None),
    freshness_status: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[JobOpportunityOut]:
    """List normalized, deduplicated job opportunities stored in the database."""
    repo = JobRepository(db)
    rows = repo.list_opportunities(
        source=source,
        category=category,
        skill=skill,
        eligibility_status=eligibility_status,
        country_eligibility_status=country_eligibility_status,
        remote_scope=remote_scope,
        freshness_status=freshness_status,
        is_active=is_active,
        q=q,
        limit=limit,
        offset=offset,
    )
    return [JobOpportunityOut.model_validate(row) for row in rows]


@router.get("/api/v1/jobs/{job_id}", response_model=JobOpportunityOut)
def get_job(job_id: str, db: Session = Depends(get_db)) -> JobOpportunityOut:
    """Fetch a single job opportunity by ID."""
    repo = JobRepository(db)
    row = repo.get_opportunity(job_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Job opportunity not found")
    return JobOpportunityOut.model_validate(row)


@router.post("/api/v1/jobs/{job_id}/check-liveness", response_model=JobOpportunityOut)
def check_job_liveness(job_id: str, db: Session = Depends(get_db)) -> JobOpportunityOut:
    """Run an SSRF-guarded HTTP liveness check on a stored job listing."""
    repo = JobRepository(db)
    row = repo.get_opportunity(job_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Job opportunity not found")

    is_active, availability, reason = check_url_liveness(row.listing_url)
    row.is_active = is_active
    row.application_availability = availability.value
    row.expiration_reason = reason
    row.liveness_checked_at = utcnow()
    db.flush()
    return JobOpportunityOut.model_validate(row)
