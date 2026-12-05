"""Repository for match results, skills gaps, and matching run history."""

from __future__ import annotations

from collections import Counter

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.job import JobOpportunityModel, utcnow
from app.models.matching import MatchingRunModel, MatchResultModel, SkillsGapModel
from app.schemas.matching import (
    JobBriefOut,
    MatchResultOut,
    MatchSummaryOut,
    SkillsGapItemOut,
)


class MatchingRepository:
    """Data-access layer for opportunity matching results and skills gaps."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_match(self, *, job_id: str, profile_id: str) -> MatchResultModel | None:
        stmt = (
            select(MatchResultModel)
            .options(selectinload(MatchResultModel.skills_gaps))
            .where(
                MatchResultModel.job_id == job_id,
                MatchResultModel.profile_id == profile_id,
            )
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_matches(
        self,
        *,
        profile_id: str,
        min_score: float | None = None,
        match_category: str | None = None,
        review_status: str | None = None,
        source: str | None = None,
        category: str | None = None,
        country_eligibility_status: str | None = None,
        skill: str | None = None,
        q: str | None = None,
        sort_by: str = "score_desc",
        limit: int = 50,
        offset: int = 0,
    ) -> list[tuple[MatchResultModel, JobOpportunityModel]]:
        stmt = (
            select(MatchResultModel, JobOpportunityModel)
            .join(JobOpportunityModel, MatchResultModel.job_id == JobOpportunityModel.id)
            .options(selectinload(MatchResultModel.skills_gaps))
            .where(MatchResultModel.profile_id == profile_id)
        )
        if min_score is not None:
            stmt = stmt.where(MatchResultModel.overall_score >= min_score)
        if match_category:
            stmt = stmt.where(MatchResultModel.match_category == match_category)
        if review_status:
            stmt = stmt.where(MatchResultModel.review_status == review_status)
        if source:
            stmt = stmt.where(JobOpportunityModel.source == source)
        if category:
            stmt = stmt.where(JobOpportunityModel.category == category)
        if country_eligibility_status:
            stmt = stmt.where(
                JobOpportunityModel.country_eligibility_status
                == country_eligibility_status
            )
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    JobOpportunityModel.title.ilike(like),
                    JobOpportunityModel.company_name.ilike(like),
                    JobOpportunityModel.description_normalized.ilike(like),
                )
            )

        if sort_by == "recent":
            stmt = stmt.order_by(MatchResultModel.updated_at.desc())
        else:
            stmt = stmt.order_by(
                MatchResultModel.overall_score.desc(),
                MatchResultModel.updated_at.desc(),
            )

        pairs = list(self._session.execute(stmt).all())
        if skill and skill.strip():
            target = skill.strip().lower()
            pairs = [
                (m, j)
                for m, j in pairs
                if any(s.lower() == target for s in (j.normalized_skills or []))
            ]
        return pairs[offset : offset + limit]

    def get_summary(self, *, profile_id: str) -> MatchSummaryOut:
        rows = list(
            self._session.execute(
                select(MatchResultModel).where(MatchResultModel.profile_id == profile_id)
            )
            .scalars()
            .all()
        )
        avg = (
            round(sum(r.overall_score for r in rows) / len(rows), 1) if rows else 0.0
        )
        return MatchSummaryOut(
            total_matched=len(rows),
            by_category=dict(Counter(r.match_category for r in rows)),
            by_review_status=dict(Counter(r.review_status for r in rows)),
            by_ai_status=dict(Counter(r.ai_status for r in rows)),
            average_score=avg,
        )

    def create_run(self, *, profile_id: str, profile_version: int) -> MatchingRunModel:
        run = MatchingRunModel(
            profile_id=profile_id,
            profile_version=profile_version,
        )
        self._session.add(run)
        self._session.flush()
        return run

    def complete_run(
        self,
        run: MatchingRunModel,
        *,
        total_evaluated: int,
        ai_analyzed: int,
        deterministic_only: int,
        cache_hits: int,
        errors: list[str],
        tokens_in: int,
        tokens_out: int,
        estimated_cost_usd: float,
    ) -> MatchingRunModel:
        run.total_evaluated = total_evaluated
        run.ai_analyzed = ai_analyzed
        run.deterministic_only = deterministic_only
        run.cache_hits = cache_hits
        run.errors = errors
        run.tokens_in = tokens_in
        run.tokens_out = tokens_out
        run.estimated_cost_usd = round(estimated_cost_usd, 6)
        run.completed_at = utcnow()
        self._session.flush()
        return run

    def to_out(
        self, match: MatchResultModel, job: JobOpportunityModel | None = None
    ) -> MatchResultOut:
        out = MatchResultOut.model_validate(match)
        out.skills_gaps = [SkillsGapItemOut.model_validate(g) for g in match.skills_gaps]
        if job is not None:
            out.job = JobBriefOut.model_validate(job)
        return out
