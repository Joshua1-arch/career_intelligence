"""FastAPI HTTP endpoints for Milestone 1 job discovery."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import load_sources_config
from app.integrations.base import JobSourceAdapter
from app.repositories.job_repo import JobRepository
from app.schemas.job import (
    DiscoveryRunOut,
    DiscoveryRunRequest,
    JobOpportunityOut,
    SearchQuery,
)
from app.services.discovery_service import DiscoveryService, build_configured_adapters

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


def get_adapters(request: Request) -> dict[str, JobSourceAdapter]:
    """Provide configured or test-injected source adapters."""
    injected: dict[str, JobSourceAdapter] | None = getattr(
        request.app.state, "adapters", None
    )
    return injected if injected is not None else build_configured_adapters()


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    """Verify application and database connectivity."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


@router.get("/api/v1/sources")
def list_sources() -> dict[str, Any]:
    """Return configured job sources and attribution metadata."""
    return {"sources": load_sources_config()}


@router.post("/api/v1/discovery/run", response_model=DiscoveryRunOut)
def run_discovery(
    payload: DiscoveryRunRequest,
    db: Session = Depends(get_db),
    adapters: dict[str, JobSourceAdapter] = Depends(get_adapters),
) -> DiscoveryRunOut:
    """Trigger multi-source job discovery and store normalized results."""
    service = DiscoveryService(db, adapters=adapters)
    query = SearchQuery(
        keywords=payload.keywords,
        locations=payload.locations,
        limit_per_source=payload.limit_per_source,
    )
    return service.run_discovery(sources=payload.sources, query=query)


@router.get("/api/v1/jobs", response_model=list[JobOpportunityOut])
def list_jobs(
    source: str | None = Query(default=None),
    eligibility_status: str | None = Query(default=None),
    remote_scope: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[JobOpportunityOut]:
    """List normalized, deduplicated job opportunities stored in the database."""
    repo = JobRepository(db)
    rows = repo.list_opportunities(
        source=source,
        eligibility_status=eligibility_status,
        remote_scope=remote_scope,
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
