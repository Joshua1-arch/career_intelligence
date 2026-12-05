"""Repository for opportunities, companies, source boards, discovery runs, and stats."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.job import (
    CompanyModel,
    DiscoveryRunModel,
    JobOpportunityModel,
    SourceBoardModel,
    utcnow,
)
from app.schemas.job import (
    JobStatsOut,
    SourceBoardCreate,
    SourceBoardUpdate,
)
from app.services.fingerprint import (
    CROSSLIST_SIMILARITY_THRESHOLD,
    simhash_similarity,
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _default_board_url(provider: str, token: str) -> str:
    if provider == "greenhouse":
        return f"https://boards.greenhouse.io/{token}"
    if provider == "ashby":
        return f"https://jobs.ashbyhq.com/{token}"
    if provider == "lever":
        return f"https://jobs.lever.co/{token}"
    return ""


def _normalize_company_key(name: str) -> str:
    tokens = _TOKEN_RE.findall((name or "").lower())
    drop = {"inc", "llc", "ltd", "corp", "corporation", "co", "gmbh"}
    return " ".join(t for t in tokens if t not in drop)


def _title_jaccard(a: str, b: str) -> float:
    sa = set(_TOKEN_RE.findall((a or "").lower()))
    sb = set(_TOKEN_RE.findall((b or "").lower()))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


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

    # ── Configurable Source Board Registry ─────────────────────────────────

    def seed_boards_from_config(self, sources_cfg: dict[str, Any]) -> None:
        """Idempotently seed configured ATS boards from YAML if not yet in DB."""
        for provider in ("greenhouse", "ashby", "lever"):
            section = sources_cfg.get(provider)
            if not isinstance(section, dict):
                continue
            for entry in section.get("boards") or []:
                if isinstance(entry, str) and entry.strip():
                    token = entry.strip()
                    company_name = token
                    category_hint = None
                    source_url = _default_board_url(provider, token)
                elif isinstance(entry, dict) and str(entry.get("token") or "").strip():
                    token = str(entry["token"]).strip()
                    company_name = str(entry.get("company_name") or token).strip()
                    category_hint = entry.get("category_hint")
                    source_url = str(
                        entry.get("source_url") or _default_board_url(provider, token)
                    ).strip()
                else:
                    continue

                exists = self._session.execute(
                    select(SourceBoardModel).where(
                        SourceBoardModel.provider == provider,
                        SourceBoardModel.board_token == token,
                    )
                ).scalar_one_or_none()
                if exists is None:
                    self._session.add(
                        SourceBoardModel(
                            provider=provider,
                            board_token=token,
                            company_name=company_name,
                            source_url=source_url,
                            category_hint=category_hint,
                            enabled=True,
                        )
                    )
                elif not exists.source_url and source_url:
                    exists.source_url = source_url
        self._session.flush()

    def list_boards(
        self, *, provider: str | None = None, enabled_only: bool = False
    ) -> list[SourceBoardModel]:
        stmt = select(SourceBoardModel)
        if provider:
            stmt = stmt.where(SourceBoardModel.provider == provider)
        if enabled_only:
            stmt = stmt.where(SourceBoardModel.enabled.is_(True))
        stmt = stmt.order_by(SourceBoardModel.provider, SourceBoardModel.company_name)
        return list(self._session.execute(stmt).scalars().all())

    def upsert_board(self, payload: SourceBoardCreate) -> SourceBoardModel:
        token = payload.board_token.strip()
        resolved_url = (
            payload.source_url.strip()
            if payload.source_url and payload.source_url.strip()
            else _default_board_url(payload.provider, token)
        )
        existing = self._session.execute(
            select(SourceBoardModel).where(
                SourceBoardModel.provider == payload.provider,
                SourceBoardModel.board_token == token,
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.company_name = payload.company_name.strip()
            existing.source_url = resolved_url
            existing.category_hint = payload.category_hint
            existing.enabled = payload.enabled
            self._session.flush()
            return existing

        board = SourceBoardModel(
            provider=payload.provider,
            board_token=token,
            company_name=payload.company_name.strip(),
            source_url=resolved_url,
            category_hint=payload.category_hint,
            enabled=payload.enabled,
        )
        self._session.add(board)
        self._session.flush()
        return board

    def update_board(
        self, board_id: str, payload: SourceBoardUpdate
    ) -> SourceBoardModel | None:
        board = self._session.get(SourceBoardModel, board_id)
        if board is None:
            return None
        if payload.company_name is not None:
            board.company_name = payload.company_name.strip()
        if payload.source_url is not None:
            board.source_url = payload.source_url.strip()
        if payload.category_hint is not None:
            board.category_hint = payload.category_hint
        if payload.enabled is not None:
            board.enabled = payload.enabled
        self._session.flush()
        return board

    # ── Opportunity Dedup & Queries ────────────────────────────────────────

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
        title: str = "",
        company_name: str = "",
        source: str = "",
        threshold: float = CROSSLIST_SIMILARITY_THRESHOLD,
        scan_limit: int = 1000,
    ) -> tuple[str, float, str] | None:
        """Return ``(existing_job_id, similarity, reason)`` for cross-platform near-dups."""
        rows = self._session.execute(
            select(
                JobOpportunityModel.id,
                JobOpportunityModel.content_fingerprint,
                JobOpportunityModel.title,
                JobOpportunityModel.company_name,
                JobOpportunityModel.source,
            )
            .order_by(JobOpportunityModel.discovered_at.desc())
            .limit(scan_limit)
        ).all()

        best_id: str | None = None
        best_sim = 0.0
        best_reason = ""
        target_co = _normalize_company_key(company_name)

        for row_id, row_fp, row_title, row_co, row_source in rows:
            if content_fingerprint and row_fp:
                sim = simhash_similarity(content_fingerprint, row_fp)
                if sim >= threshold and sim > best_sim:
                    best_id = row_id
                    best_sim = sim
                    best_reason = "simhash"
                    continue

            if (
                source
                and row_source != source
                and target_co
                and _normalize_company_key(row_co) == target_co
            ):
                title_sim = _title_jaccard(title, row_title)
                if title_sim >= 0.85 and title_sim > best_sim:
                    best_id = row_id
                    best_sim = title_sim
                    best_reason = "company_title_match"

        if best_id is not None:
            return best_id, round(best_sim, 4), best_reason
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
        category: str | None = None,
        skill: str | None = None,
        eligibility_status: str | None = None,
        country_eligibility_status: str | None = None,
        remote_scope: str | None = None,
        freshness_status: str | None = None,
        is_active: bool | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[JobOpportunityModel]:
        """List stored job opportunities with optional Phase 2 filters."""
        stmt = select(JobOpportunityModel)
        if source:
            stmt = stmt.where(JobOpportunityModel.source == source)
        if category:
            stmt = stmt.where(JobOpportunityModel.category == category)
        if eligibility_status:
            stmt = stmt.where(
                JobOpportunityModel.eligibility_status == eligibility_status
            )
        if country_eligibility_status:
            stmt = stmt.where(
                JobOpportunityModel.country_eligibility_status
                == country_eligibility_status
            )
        if remote_scope:
            stmt = stmt.where(JobOpportunityModel.remote_scope == remote_scope)
        if freshness_status:
            stmt = stmt.where(JobOpportunityModel.freshness_status == freshness_status)
        if is_active is not None:
            stmt = stmt.where(JobOpportunityModel.is_active.is_(is_active))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    JobOpportunityModel.title.ilike(like),
                    JobOpportunityModel.company_name.ilike(like),
                    JobOpportunityModel.description_normalized.ilike(like),
                )
            )

        stmt = stmt.order_by(JobOpportunityModel.discovered_at.desc())
        rows = list(self._session.execute(stmt).scalars().all())
        if skill and skill.strip():
            target = skill.strip().lower()
            rows = [
                r
                for r in rows
                if any(s.lower() == target for s in (r.normalized_skills or []))
            ]
        return rows[offset : offset + limit]

    def get_stats(self) -> JobStatsOut:
        """Compute aggregate counts for the dashboard."""
        rows = list(self._session.execute(select(JobOpportunityModel)).scalars().all())
        by_source = dict(Counter(r.source for r in rows))
        by_category = dict(Counter(r.category for r in rows))
        by_country = dict(Counter(r.country_eligibility_status for r in rows))
        by_freshness = dict(Counter(r.freshness_status for r in rows))
        by_availability = dict(Counter(r.application_availability for r in rows))
        active_count = sum(1 for r in rows if r.is_active)
        return JobStatsOut(
            total_jobs=len(rows),
            active_jobs=active_count,
            expired_jobs=len(rows) - active_count,
            by_source=by_source,
            by_category=by_category,
            by_country_eligibility=by_country,
            by_freshness=by_freshness,
            by_application_availability=by_availability,
        )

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
