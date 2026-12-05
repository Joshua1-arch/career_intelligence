"""Repository for normalized job opportunities, companies, and discovery runs."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.job import (
    CompanyModel,
    DiscoveryRunModel,
    JobOpportunityModel,
    utcnow,
)
from app.services.fingerprint import (
    CROSSLIST_SIMILARITY_THRESHOLD,
    simhash_similarity,
)


class JobRepository:
    """Data-access layer over SQLAlchemy models."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_or_create_company(self, name: str) -> CompanyModel:
        """Return existing company matching ``name`` or create a new row."""
        cleaned = (name or "Unknown").strip() or "Unknown"
        row = self._session.execute(
            select(CompanyModel).where(CompanyModel.name == cleaned)
        ).scalar_one_or_none()
        if row is None:
            row = CompanyModel(name=cleaned)
            self._session.add(row)
            self._session.flush()
        return row

    def find_exact_duplicate(
        self, *, source: str, source_id: str, canonical_url: str
    ) -> JobOpportunityModel | None:
        """Look up existing listing by exact (source, source_id) or canonical_url."""
        stmt = select(JobOpportunityModel).where(
            or_(
                (JobOpportunityModel.source == source)
                & (JobOpportunityModel.source_id == source_id),
                JobOpportunityModel.canonical_url == canonical_url,
            )
        )
        return self._session.execute(stmt).scalars().first()

    def find_near_duplicate(
        self,
        content_fingerprint: str | None,
        *,
        threshold: float = CROSSLIST_SIMILARITY_THRESHOLD,
        scan_limit: int = 1000,
    ) -> tuple[str, float] | None:
        """Return ``(existing_job_id, similarity)`` for a SimHash match, if any."""
        if not content_fingerprint:
            return None

        rows = self._session.execute(
            select(JobOpportunityModel.id, JobOpportunityModel.content_fingerprint)
            .where(JobOpportunityModel.content_fingerprint.is_not(None))
            .order_by(JobOpportunityModel.discovered_at.desc())
            .limit(scan_limit)
        ).all()

        best_id: str | None = None
        best_sim = 0.0
        for row_id, row_fp in rows:
            sim = simhash_similarity(content_fingerprint, row_fp)
            if sim >= threshold and sim > best_sim:
                best_id = row_id
                best_sim = sim

        if best_id is not None:
            return best_id, round(best_sim, 4)
        return None

    def create_opportunity(self, job: JobOpportunityModel) -> JobOpportunityModel:
        """Persist a new ``JobOpportunityModel``."""
        self._session.add(job)
        self._session.flush()
        return job

    def get_opportunity(self, job_id: str) -> JobOpportunityModel | None:
        """Fetch a single opportunity by primary key."""
        return self._session.get(JobOpportunityModel, job_id)

    def list_opportunities(
        self,
        *,
        source: str | None = None,
        eligibility_status: str | None = None,
        remote_scope: str | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[JobOpportunityModel]:
        """List stored job opportunities with optional filters."""
        stmt = select(JobOpportunityModel)
        if source:
            stmt = stmt.where(JobOpportunityModel.source == source)
        if eligibility_status:
            stmt = stmt.where(
                JobOpportunityModel.eligibility_status == eligibility_status
            )
        if remote_scope:
            stmt = stmt.where(JobOpportunityModel.remote_scope == remote_scope)
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    JobOpportunityModel.title.ilike(like),
                    JobOpportunityModel.company_name.ilike(like),
                    JobOpportunityModel.description_normalized.ilike(like),
                )
            )
        stmt = (
            stmt.order_by(JobOpportunityModel.discovered_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())

    def create_discovery_run(
        self,
        *,
        sources_requested: list[str],
        query_params: dict[str, object],
    ) -> DiscoveryRunModel:
        """Insert a discovery run audit record."""
        run = DiscoveryRunModel(
            sources_requested=sources_requested,
            query_params=query_params,
        )
        self._session.add(run)
        self._session.flush()
        return run

    def complete_discovery_run(
        self,
        run: DiscoveryRunModel,
        *,
        total_fetched: int,
        new_stored: int,
        exact_duplicates: int,
        near_duplicates_flagged: int,
        errors: list[str],
    ) -> DiscoveryRunModel:
        """Finalize discovery run metrics."""
        run.total_fetched = total_fetched
        run.new_stored = new_stored
        run.exact_duplicates = exact_duplicates
        run.near_duplicates_flagged = near_duplicates_flagged
        run.errors = errors
        run.completed_at = utcnow()
        self._session.flush()
        return run
