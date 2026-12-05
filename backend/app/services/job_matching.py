"""Job matching orchestration with caching, hybrid AI enrichment, and skills gaps."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.matching_agent import MatchingAgent
from app.integrations.llm_provider import LLMProvider
from app.integrations.openai_provider import OpenAIProvider
from app.models.job import JobOpportunityModel
from app.models.matching import MatchResultModel, SkillsGapModel
from app.models.profile import CareerProfileModel
from app.repositories.matching_repo import MatchingRepository
from app.schemas.matching import (
    MatchResultOut,
    MatchReviewUpdate,
    MatchRunOut,
    MatchRunRequest,
)
from app.services.match_scoring import evaluate_match_deterministic
from app.services.profile_service import ProfileService
from app.services.requirement_extractor import (
    compute_job_content_hash,
    get_or_extract_requirements,
)
from app.services.skills_gap import build_skills_gaps


def _build_trusted_profile_payload(profile: CareerProfileModel) -> dict[str, Any]:
    """Serialize only non-rejected profile facts for AI semantic matching (no secrets)."""
    return {
        "full_name": profile.full_name,
        "headline": profile.headline,
        "summary": profile.summary,
        "education": [
            {
                "degree_or_program": e.degree_or_program,
                "institution": e.institution,
                "years": f"{e.start_year or '?'}-{e.end_year or '?'}",
                "verification_status": e.verification_status,
            }
            for e in profile.education
            if e.verification_status != "rejected"
        ],
        "experiences": [
            {
                "role_title": exp.role_title,
                "organization": exp.organization,
                "start_date": exp.start_date,
                "end_date": exp.end_date,
                "is_current": exp.is_current,
                "responsibilities": exp.responsibilities,
                "verification_status": exp.verification_status,
            }
            for exp in profile.experiences
            if exp.verification_status != "rejected"
        ],
        "skills": [
            {
                "name": sk.name,
                "category": sk.category,
                "verification_status": sk.verification_status,
            }
            for sk in profile.skills
            if sk.verification_status in {"cv_stated", "user_confirmed"}
        ],
        "projects": [
            {
                "name": p.name,
                "description": p.description,
                "technologies": p.technologies,
            }
            for p in profile.projects
            if p.verification_status != "rejected"
        ],
        "languages": [
            {
                "language": l.language,
                "proficiency": l.proficiency,
                "verification_status": l.verification_status,
            }
            for l in profile.languages
        ],
        "certifications": [
            {"name": c.name, "verification_status": c.verification_status}
            for c in profile.certifications
            if c.verification_status in {"cv_stated", "user_confirmed"}
        ],
    }


class JobMatchingService:
    """Orchestrates cached, explainable job matching and skills-gap analysis."""

    def __init__(
        self,
        session: Session,
        *,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self._session = session
        self._repo = MatchingRepository(session)
        self._profile_svc = ProfileService(session)
        self._llm = llm_provider or OpenAIProvider()
        self._agent = MatchingAgent(self._llm)

    def match_job(
        self,
        job_id: str,
        *,
        force_refresh: bool = False,
        matching_run_id: str | None = None,
    ) -> tuple[MatchResultOut, bool]:
        """Match ``job_id`` against the master profile. Returns ``(result, cache_hit)``."""
        job = self._session.get(JobOpportunityModel, job_id)
        if job is None:
            raise LookupError(f"Job opportunity {job_id!r} not found")

        profile = self._profile_svc.get_or_seed_profile()
        job_hash = compute_job_content_hash(job)

        existing = self._repo.get_match(job_id=job.id, profile_id=profile.id)
        if (
            not force_refresh
            and existing is not None
            and existing.profile_version == profile.version
            and existing.job_content_hash == job_hash
        ):
            return self._repo.to_out(existing, job), True

        requirements, req_mode, req_model, req_in, req_out, req_cost = (
            get_or_extract_requirements(
                self._session,
                job=job,
                agent=self._agent,
                force_refresh=force_refresh,
            )
        )

        det = evaluate_match_deterministic(
            job=job,
            profile=profile,
            requirements=requirements,
            extraction_mode=req_mode,
        )

        # Optional semantic enrichment via OpenAI (never overrides scores or eligibility)
        ai_status = "unavailable"
        analysis_mode = "deterministic_fallback"
        model_used = req_model
        total_in = req_in
        total_out = req_out
        total_cost = req_cost

        strengths = list(det.strengths)
        rel_exp = list(det.relevant_experience)
        rel_edu = list(det.relevant_education)
        transferable = list(det.transferable_skills)
        missing_req = list(det.missing_required_skills)
        missing_pref = list(det.missing_preferred_skills)
        concerns = list(det.potential_concerns)
        explanation = det.explanation

        desc_text = (job.description_raw or job.description_normalized or "").strip()
        if len(desc_text) < 80:
            ai_status = "skipped_vague"
        elif self._llm.is_available():
            ai_res = self._agent.analyze_match_ai(
                profile_summary_payload=_build_trusted_profile_payload(profile),
                job_title=job.title,
                job_description=desc_text,
                requirements=requirements,
                deterministic_snapshot={
                    "overall_score": det.overall_score,
                    "component_scores": det.component_scores,
                    "strengths": det.strengths,
                    "missing_required_skills": det.missing_required_skills,
                    "eligibility_status": job.country_eligibility_status,
                },
            )
            if ai_res is not None:
                ai_out, m_name, m_in, m_out, m_cost = ai_res
                ai_status = "completed"
                analysis_mode = "ai_hybrid"
                model_used = m_name
                total_in += m_in
                total_out += m_out
                total_cost += m_cost

                strengths = list(dict.fromkeys([*strengths, *ai_out.semantic_strengths]))
                rel_exp = list(dict.fromkeys([*rel_exp, *ai_out.relevant_experience]))
                rel_edu = list(dict.fromkeys([*rel_edu, *ai_out.relevant_education]))
                if ai_out.transferable_skills:
                    seen_pairs = {(t.profile_evidence.lower(), t.job_requirement.lower()) for t in transferable}
                    for ts in ai_out.transferable_skills:
                        key = (ts.profile_evidence.lower(), ts.job_requirement.lower())
                        if key not in seen_pairs:
                            transferable.append(ts)
                            seen_pairs.add(key)
                concerns = list(dict.fromkeys([*concerns, *ai_out.potential_concerns]))
                if ai_out.explanation.strip():
                    explanation = ai_out.explanation.strip()
            else:
                ai_status = "unavailable"
        else:
            if req_mode == "openai":
                ai_status = "completed"

        gaps = build_skills_gaps(requirements=requirements, evaluation=det)

        if existing is None:
            match_row = MatchResultModel(
                job_id=job.id,
                profile_id=profile.id,
                review_status="unreviewed",
            )
            self._session.add(match_row)
        else:
            match_row = existing
            match_row.skills_gaps.clear()
            self._session.flush()

        match_row.matching_run_id = matching_run_id
        match_row.profile_version = profile.version
        match_row.job_content_hash = job_hash
        match_row.overall_score = det.overall_score
        match_row.match_category = det.match_category.value
        match_row.confidence = det.confidence.value
        match_row.analysis_mode = analysis_mode
        match_row.ai_status = ai_status
        match_row.component_scores = det.component_scores
        match_row.strengths = strengths
        match_row.relevant_experience = rel_exp
        match_row.relevant_education = rel_edu
        match_row.transferable_skills = [t.model_dump() for t in transferable]
        match_row.missing_required_skills = missing_req
        match_row.missing_preferred_skills = missing_pref
        match_row.potential_concerns = concerns
        match_row.eligibility_summary = det.eligibility_summary
        match_row.explanation = explanation
        match_row.model_used = model_used
        match_row.tokens_in = total_in
        match_row.tokens_out = total_out
        match_row.estimated_cost_usd = round(total_cost, 6)
        self._session.flush()

        for g in gaps:
            self._session.add(
                SkillsGapModel(
                    match_result_id=match_row.id,
                    job_id=job.id,
                    requirement=g.requirement,
                    requirement_type=g.requirement_type,
                    classification=g.classification,
                    profile_evidence=g.profile_evidence,
                    why_it_matters=g.why_it_matters,
                    learnable=g.learnable,
                    learning_priority=g.learning_priority,
                    is_application_blocker=g.is_application_blocker,
                )
            )
        self._session.flush()
        self._session.refresh(match_row)
        return self._repo.to_out(match_row, job), False

    def run_batch(self, payload: MatchRunRequest) -> MatchRunOut:
        """Evaluate a bounded batch of stored jobs against the master profile."""
        profile = self._profile_svc.get_or_seed_profile()
        run = self._repo.create_run(
            profile_id=profile.id, profile_version=profile.version
        )

        stmt = select(JobOpportunityModel).where(JobOpportunityModel.is_active.is_(True))
        if payload.source:
            stmt = stmt.where(JobOpportunityModel.source == payload.source)
        if payload.category:
            stmt = stmt.where(JobOpportunityModel.category == payload.category)
        if payload.only_unmatched and not payload.force_refresh:
            matched_ids = select(MatchResultModel.job_id).where(
                MatchResultModel.profile_id == profile.id,
                MatchResultModel.profile_version == profile.version,
            )
            stmt = stmt.where(JobOpportunityModel.id.not_in(matched_ids))

        stmt = (
            stmt.order_by(JobOpportunityModel.discovered_at.desc())
            .offset(payload.offset)
            .limit(payload.limit)
        )
        jobs = list(self._session.execute(stmt).scalars().all())

        total_evaluated = 0
        ai_analyzed = 0
        deterministic_only = 0
        cache_hits = 0
        errors: list[str] = []
        tokens_in = 0
        tokens_out = 0
        cost = 0.0

        for job in jobs:
            try:
                res, was_cached = self.match_job(
                    job.id,
                    force_refresh=payload.force_refresh,
                    matching_run_id=run.id,
                )
                total_evaluated += 1
                if was_cached:
                    cache_hits += 1
                elif res.ai_status == "completed":
                    ai_analyzed += 1
                else:
                    deterministic_only += 1
                tokens_in += res.tokens_in
                tokens_out += res.tokens_out
                cost += res.estimated_cost_usd
            except Exception as exc:
                errors.append(f"{job.id}: {exc}")

        self._repo.complete_run(
            run,
            total_evaluated=total_evaluated,
            ai_analyzed=ai_analyzed,
            deterministic_only=deterministic_only,
            cache_hits=cache_hits,
            errors=errors,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            estimated_cost_usd=cost,
        )

        return MatchRunOut(
            run_id=run.id,
            profile_id=profile.id,
            profile_version=profile.version,
            total_evaluated=run.total_evaluated,
            ai_analyzed=run.ai_analyzed,
            deterministic_only=run.deterministic_only,
            cache_hits=run.cache_hits,
            errors=run.errors,
            tokens_in=run.tokens_in,
            tokens_out=run.tokens_out,
            estimated_cost_usd=run.estimated_cost_usd,
            started_at=run.started_at,
            completed_at=run.completed_at,
        )

    def review_match(
        self, job_id: str, payload: MatchReviewUpdate
    ) -> MatchResultOut | None:
        profile = self._profile_svc.get_or_seed_profile()
        match = self._repo.get_match(job_id=job_id, profile_id=profile.id)
        if match is None:
            return None
        match.review_status = payload.review_status.value
        if payload.review_notes is not None:
            match.review_notes = payload.review_notes
        self._session.flush()
        job = self._session.get(JobOpportunityModel, job_id)
        return self._repo.to_out(match, job)
