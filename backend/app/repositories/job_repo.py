"""Repository for opportunities, companies, source boards, discovery runs, and stats."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.job import (
    CompanyModel,
    DiscoveryRunModel,
    JobOpportunityModel,
    SourceBoardModel,
    SourceConfigModel,
    utcnow,
)
from app.models.matching import MatchResultModel
from app.services.url_normalizer import canonicalize_url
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

    # ── Configurable Source Registry (All Platforms) ───────────────────────

    @staticmethod
    def _credentials_configured(env_vars: list[str], settings: Settings | None) -> bool:
        if not env_vars or settings is None:
            return not env_vars
        mapping = {
            "REDDIT_CLIENT_ID": bool(settings.reddit_client_id),
            "REDDIT_CLIENT_SECRET": bool(settings.reddit_client_secret),
            "X_BEARER_TOKEN": bool(settings.x_bearer_token),
            "LINKEDIN_ACCESS_TOKEN": bool(settings.linkedin_access_token),
            "META_ACCESS_TOKEN": bool(settings.meta_access_token),
        }
        return all(mapping.get(var, False) for var in env_vars)

    def seed_source_configs_from_yaml(
        self,
        sources_cfg: dict[str, Any],
        *,
        settings: Settings | None = None,
    ) -> None:
        """Idempotently seed all configured sources into ``source_configs``."""
        for source_name, section in sources_cfg.items():
            if not isinstance(section, dict):
                continue
            env_vars = [str(v) for v in (section.get("credentials_env_vars") or [])]
            req_creds = bool(section.get("requires_credentials", bool(env_vars)))
            creds_ok = self._credentials_configured(env_vars, settings)
            default_status = (
                "ready"
                if creds_ok
                else ("partner_approval_required" if source_name == "linkedin" else "credentials_required")
            )
            if not section.get("enabled", True):
                default_status = "disabled"

            existing = self._session.execute(
                select(SourceConfigModel).where(
                    SourceConfigModel.source_name == source_name
                )
            ).scalar_one_or_none()
            if existing is None:
                self._session.add(
                    SourceConfigModel(
                        source_name=source_name,
                        category=str(section.get("category") or "job_board"),
                        source_type=str(section.get("source_type") or "json_api"),
                        enabled=bool(section.get("enabled", True)),
                        requires_credentials=req_creds,
                        credentials_env_vars=env_vars,
                        api_status=default_status,
                        reliability=str(section.get("reliability") or "standard"),
                    )
                )
            else:
                existing.category = str(section.get("category") or existing.category)
                existing.source_type = str(section.get("source_type") or existing.source_type)
                existing.requires_credentials = req_creds
                existing.credentials_env_vars = env_vars
                existing.reliability = str(section.get("reliability") or existing.reliability)
                if not existing.enabled:
                    existing.api_status = "disabled"
                elif not creds_ok:
                    existing.api_status = (
                        "partner_approval_required"
                        if source_name == "linkedin"
                        else "credentials_required"
                    )
                elif existing.api_status in {"disabled", "credentials_required", "partner_approval_required"}:
                    existing.api_status = "ready"
        self._session.flush()

    def list_source_configs(self) -> list[SourceConfigModel]:
        stmt = select(SourceConfigModel).order_by(
            SourceConfigModel.category, SourceConfigModel.source_name
        )
        return list(self._session.execute(stmt).scalars().all())

    def get_source_config(self, source_name: str) -> SourceConfigModel | None:
        return self._session.execute(
            select(SourceConfigModel).where(SourceConfigModel.source_name == source_name)
        ).scalar_one_or_none()

    def update_source_config(
        self, source_name: str, *, enabled: bool, settings: Settings | None = None
    ) -> SourceConfigModel | None:
        cfg = self.get_source_config(source_name)
        if cfg is None:
            return None
        cfg.enabled = enabled
        if not enabled:
            cfg.api_status = "disabled"
        else:
            creds_ok = self._credentials_configured(cfg.credentials_env_vars or [], settings)
            cfg.api_status = (
                "ready"
                if creds_ok
                else ("partner_approval_required" if source_name == "linkedin" else "credentials_required")
            )
        self._session.flush()
        return cfg

    def record_source_sync_result(
        self,
        source_name: str,
        *,
        discovered: int = 0,
        extracted: int = 0,
        duplicates: int = 0,
        error: str | None = None,
        api_status: str | None = None,
    ) -> None:
        cfg = self.get_source_config(source_name)
        if cfg is None:
            return
        if error is None:
            cfg.last_synced_at = utcnow()
            cfg.last_error = None
            cfg.api_status = api_status or "ready"
            cfg.opportunities_discovered += discovered
            cfg.valid_opportunities_extracted += extracted
            cfg.duplicates_detected += duplicates
        else:
            cfg.last_error = error
            if api_status:
                cfg.api_status = api_status
        self._session.flush()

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
        application_url: str | None = None,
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
                JobOpportunityModel.application_url,
            )
            .order_by(JobOpportunityModel.discovered_at.desc())
            .limit(scan_limit)
        ).all()

        best_id: str | None = None
        best_sim = 0.0
        best_reason = ""
        target_co = _normalize_company_key(company_name)
        target_app_url = canonicalize_url(application_url) if application_url else ""

        for row_id, row_fp, row_title, row_co, row_source, row_app_url in rows:
            if (
                target_app_url
                and row_app_url
                and source
                and row_source != source
                and canonicalize_url(row_app_url) == target_app_url
            ):
                return row_id, 1.0, "application_url_match"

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

    def toggle_bookmark(self, job_id: str, is_saved: bool) -> JobOpportunityModel | None:
        job = self.get_opportunity(job_id)
        if job is None:
            return None
        job.is_saved = is_saved
        self._session.flush()
        return job

    def search_opportunities_paginated(
        self,
        *,
        q: str | None = None,
        category: str | None = None,
        employment_type: str | None = None,
        company: str | None = None,
        source: str | None = None,
        location: str | None = None,
        work_mode: str | None = None,
        country_eligibility_status: str | None = None,
        application_availability: str | None = None,
        has_compensation: bool | None = None,
        experience_level: str | None = None,
        posted_within_days: int | None = None,
        freshness_status: str | None = None,
        min_match_score: float | None = None,
        saved_only: bool | None = None,
        sort_by: str = "recently_discovered",
        page: int = 1,
        page_size: int = 5,
    ) -> tuple[list[tuple[JobOpportunityModel, float | None, str | None]], int]:
        """Server-side filtered, sorted, deterministically paginated opportunities."""
        from datetime import timedelta

        stmt = select(
            JobOpportunityModel,
            MatchResultModel.overall_score,
            MatchResultModel.match_category,
        ).outerjoin(
            MatchResultModel,
            MatchResultModel.job_id == JobOpportunityModel.id,
        )

        if source:
            stmt = stmt.where(JobOpportunityModel.source == source)
        if category:
            stmt = stmt.where(JobOpportunityModel.category == category)
        if employment_type:
            stmt = stmt.where(JobOpportunityModel.employment_type == employment_type)
        if company and company.strip():
            stmt = stmt.where(
                JobOpportunityModel.company_name.ilike(f"%{company.strip()}%")
            )
        if location and location.strip():
            loc_like = f"%{location.strip()}%"
            stmt = stmt.where(
                or_(
                    JobOpportunityModel.location_raw.ilike(loc_like),
                    JobOpportunityModel.eligibility_evidence.ilike(loc_like),
                )
            )
        if work_mode:
            stmt = stmt.where(JobOpportunityModel.work_mode == work_mode)
        if country_eligibility_status:
            stmt = stmt.where(
                JobOpportunityModel.country_eligibility_status
                == country_eligibility_status
            )
        if application_availability:
            stmt = stmt.where(
                JobOpportunityModel.application_availability == application_availability
            )
        if has_compensation is True:
            stmt = stmt.where(
                or_(
                    JobOpportunityModel.compensation_text.is_not(None),
                    JobOpportunityModel.compensation_min.is_not(None),
                )
            )
        if experience_level:
            stmt = stmt.where(JobOpportunityModel.experience_level == experience_level)
        if posted_within_days is not None and posted_within_days > 0:
            cutoff = utcnow() - timedelta(days=posted_within_days)
            stmt = stmt.where(
                or_(
                    JobOpportunityModel.posted_at >= cutoff,
                    JobOpportunityModel.discovered_at >= cutoff,
                )
            )
        if freshness_status:
            stmt = stmt.where(JobOpportunityModel.freshness_status == freshness_status)
        if min_match_score is not None:
            stmt = stmt.where(MatchResultModel.overall_score >= min_match_score)
        if saved_only is True:
            stmt = stmt.where(JobOpportunityModel.is_saved.is_(True))
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    JobOpportunityModel.title.ilike(like),
                    JobOpportunityModel.company_name.ilike(like),
                    JobOpportunityModel.location_raw.ilike(like),
                    JobOpportunityModel.description_normalized.ilike(like),
                )
            )

        total = int(
            self._session.execute(
                select(func.count()).select_from(stmt.subquery())
            ).scalar_one()
        )

        if sort_by == "best_match":
            order_cols = (
                case((MatchResultModel.overall_score.is_(None), 1), else_=0).asc(),
                MatchResultModel.overall_score.desc(),
                JobOpportunityModel.discovered_at.desc(),
                JobOpportunityModel.id.asc(),
            )
        elif sort_by == "recently_published":
            order_cols = (
                case((JobOpportunityModel.posted_at.is_(None), 1), else_=0).asc(),
                JobOpportunityModel.posted_at.desc(),
                JobOpportunityModel.discovered_at.desc(),
                JobOpportunityModel.id.asc(),
            )
        elif sort_by == "company_name":
            order_cols = (
                func.lower(JobOpportunityModel.company_name).asc(),
                JobOpportunityModel.discovered_at.desc(),
                JobOpportunityModel.id.asc(),
            )
        elif sort_by == "compensation":
            comp_expr = func.coalesce(
                JobOpportunityModel.compensation_max,
                JobOpportunityModel.compensation_min,
            )
            order_cols = (
                case((comp_expr.is_(None), 1), else_=0).asc(),
                comp_expr.desc(),
                JobOpportunityModel.discovered_at.desc(),
                JobOpportunityModel.id.asc(),
            )
        else:
            order_cols = (
                JobOpportunityModel.discovered_at.desc(),
                JobOpportunityModel.id.asc(),
            )

        page_size = min(max(1, page_size), 5)
        offset = max(0, (page - 1) * page_size)
        paged_stmt = stmt.order_by(*order_cols).limit(page_size).offset(offset)
        rows = [
            (row[0], row[1], row[2])
            for row in self._session.execute(paged_stmt).all()
        ]
        return rows, total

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
