"""Persistent, grounded interview-preparation briefs with deterministic fallback."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.interview_agent import BriefAgentResult, InterviewAgent
from app.core.config import get_settings
from app.integrations.llm_provider import LLMProvider
from app.integrations.openai_provider import OpenAIProvider
from app.models.interview import InterviewBriefModel
from app.models.job import JobOpportunityModel, utcnow
from app.models.profile import CareerProfileModel
from app.models.tailoring import ApplicationRecordModel, TailoredPackageModel
from app.schemas.interview import (
    InterviewBriefDraft,
    InterviewBriefOut,
    InterviewBriefUpdate,
    InterviewBriefGenerateRequest,
    LikelyQuestion,
    PrepChecklistItem,
    StarStory,
)
from app.services.job_matching import _build_trusted_profile_payload
from app.services.profile_service import ProfileService
from app.services.requirement_extractor import compute_job_content_hash
from app.services.tailoring_truthfulness import verify_tailored_truthfulness

ELIGIBLE_BRIEF_STATUSES: frozenset[str] = frozenset(
    {"applied_manually", "assessment", "interview", "offer"}
)
_ACTIVE_SKILL_STATUSES = {"cv_stated", "user_confirmed"}


class BriefNotEligibleError(ValueError):
    """Generation was requested for an application status that is not eligible."""


class BriefNotFoundError(LookupError):
    """No stored brief exists for this application."""


class BriefConflictError(ValueError):
    """A manual edit referenced unknown checklist items."""


class BriefGenerationBusyError(RuntimeError):
    """Another generation for this application is already in flight."""


class BriefDailyLimitError(RuntimeError):
    """The configurable daily generation cap has been reached."""


class _GenerationGuard:
    """Process-local in-flight and daily-cap guard for one local user."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._in_flight: set[str] = set()
        self._day: Any = None
        self._count = 0

    def begin(self, application_id: str, *, limit: int) -> None:
        with self._lock:
            today = datetime.now(UTC).date()
            if self._day != today:
                self._day = today
                self._count = 0
            if application_id in self._in_flight:
                raise BriefGenerationBusyError(
                    "An interview brief generation is already running for this application"
                )
            if self._count >= limit:
                raise BriefDailyLimitError(
                    "The daily interview-brief generation limit has been reached"
                )
            self._in_flight.add(application_id)
            self._count += 1

    def finish(self, application_id: str, *, billable: bool) -> None:
        """Release the in-flight slot; refund the allowance unless cost was incurred."""
        with self._lock:
            self._in_flight.discard(application_id)
            if not billable and self._count > 0:
                self._count -= 1

    def reset(self) -> None:
        """Test helper: clear in-flight state and the daily counter."""
        with self._lock:
            self._in_flight.clear()
            self._day = None
            self._count = 0


_GUARD = _GenerationGuard()


def reset_generation_guard() -> None:
    """Testing helper to isolate rate-limit state between tests."""
    _GUARD.reset()


def _normalize_skill_ref(name: str) -> str:
    return f"skill:{name.strip().lower()}"


def _evidence_catalog(profile: CareerProfileModel) -> tuple[list[dict[str, Any]], set[str]]:
    """Return model-visible evidence entries and the exact set of allowed refs."""
    catalog: list[dict[str, Any]] = []
    allowed: set[str] = set()

    for exp in profile.experiences:
        if exp.verification_status == "rejected":
            continue
        ref = f"experience:{exp.id}"
        allowed.add(ref)
        catalog.append(
            {
                "ref": ref,
                "type": "experience",
                "role_title": exp.role_title,
                "organization": exp.organization,
                "start_date": exp.start_date,
                "end_date": exp.end_date,
                "is_current": exp.is_current,
                "responsibilities": list(exp.responsibilities or []),
                "description": exp.description,
            }
        )

    for project in profile.projects:
        if project.verification_status == "rejected":
            continue
        ref = f"project:{project.id}"
        allowed.add(ref)
        catalog.append(
            {
                "ref": ref,
                "type": "project",
                "name": project.name,
                "description": project.description,
                "technologies": list(project.technologies or []),
                "achievements": list(project.achievements or []),
            }
        )

    for claim in profile.claims:
        if claim.verification_status == "rejected":
            continue
        ref = f"claim:{claim.id}"
        allowed.add(ref)
        catalog.append(
            {
                "ref": ref,
                "type": "claim",
                "claim": claim.claim,
                "category": claim.category,
            }
        )

    for skill in profile.skills:
        if skill.verification_status not in _ACTIVE_SKILL_STATUSES:
            continue
        ref = _normalize_skill_ref(skill.name)
        allowed.add(ref)
        catalog.append(
            {
                "ref": ref,
                "type": "skill",
                "name": skill.name,
                "category": skill.category,
                "proficiency": skill.proficiency,
            }
        )

    return catalog, allowed


def _resolve_ref(ref: str, allowed: set[str]) -> str | None:
    raw = (ref or "").strip()
    if not raw or ":" not in raw:
        return None
    prefix, _, value = raw.partition(":")
    prefix = prefix.lower()
    if prefix == "skill":
        candidate = _normalize_skill_ref(value)
    elif prefix in {"experience", "project", "claim"}:
        candidate = f"{prefix}:{value.strip()}"
    else:
        return None
    return candidate if candidate in allowed else None


def _missing_requirements(
    job: JobOpportunityModel, profile: CareerProfileModel
) -> list[str]:
    verified = {skill.name.strip().lower() for skill in profile.skills}
    return sorted(
        {
            skill
            for skill in (job.normalized_skills or [])
            if skill.strip() and skill.strip().lower() not in verified
        }
    )


def _without_dates(start: str | None, end: str | None, is_current: bool) -> str:
    if is_current:
        return f"{start or '?'} to present"
    if start or end:
        return f"{start or '?'} to {end or '?'}"
    return "dates not stated"


def _fallback_star_stories(
    profile: CareerProfileModel, allowed: set[str]
) -> list[StarStory]:
    """Build honest STAR outlines only from verified profile text."""
    stories: list[StarStory] = []

    for exp in profile.experiences:
        if exp.verification_status == "rejected":
            continue
        ref = f"experience:{exp.id}"
        if ref not in allowed:
            continue
        responsibilities = [item.strip() for item in (exp.responsibilities or []) if item.strip()]
        if not responsibilities and exp.description.strip():
            responsibilities = [exp.description.strip()]
        if not responsibilities:
            continue
        stories.append(
            StarStory(
                question=f"Tell me about a time you delivered results as {exp.role_title}.",
                situation=(
                    f"{exp.role_title} at {exp.organization} "
                    f"({_without_dates(exp.start_date, exp.end_date, exp.is_current)})."
                ),
                task=responsibilities[0],
                action="; ".join(responsibilities[:3]),
                result=(
                    "Delivered the responsibilities above in the role; "
                    "use specific outcomes you can verify before the interview."
                ),
                evidence_refs=[ref],
            )
        )
        if len(stories) >= 2:
            break

    if len(stories) < 2:
        for project in profile.projects:
            if project.verification_status == "rejected":
                continue
            ref = f"project:{project.id}"
            if ref not in allowed:
                continue
            detail = project.description.strip() or "Project documented in the profile."
            achievements = [a.strip() for a in (project.achievements or []) if a.strip()]
            stories.append(
                StarStory(
                    question=f"Walk me through your work on {project.name}.",
                    situation=f"Project: {project.name}.",
                    task=detail,
                    action=(
                        f"Used {', '.join(project.technologies)}."
                        if project.technologies
                        else "Completed the project work documented in the profile."
                    ),
                    result=achievements[0] if achievements else "Completed and documented the project.",
                    evidence_refs=[ref],
                )
            )
            break

    if len(stories) < 2:
        for claim in profile.claims:
            if claim.verification_status == "rejected":
                continue
            ref = f"claim:{claim.id}"
            if ref not in allowed:
                continue
            stories.append(
                StarStory(
                    question="Tell me about a time you applied a strength from your background.",
                    situation="Verified profile evidence.",
                    task=claim.claim,
                    action="Describe the concrete actions you personally took.",
                    result="State the outcome you can verify from your own records.",
                    evidence_refs=[ref],
                )
            )
            if len(stories) >= 2:
                break

    if len(stories) < 2:
        for skill in profile.skills:
            if skill.verification_status not in _ACTIVE_SKILL_STATUSES:
                continue
            ref = _normalize_skill_ref(skill.name)
            if ref not in allowed:
                continue
            stories.append(
                StarStory(
                    question=f"Tell me about how you have applied {skill.name}.",
                    situation=f"Verified skill: {skill.name} ({skill.category}).",
                    task="Pick one real task where you used it.",
                    action="Describe only the work you actually did.",
                    result="State a result you can verify; do not invent metrics.",
                    evidence_refs=[ref],
                )
            )
            if len(stories) >= 2:
                break

    return stories


def _fallback_questions(
    job: JobOpportunityModel,
    profile: CareerProfileModel,
    missing: list[str],
) -> list[LikelyQuestion]:
    top_skills = [
        skill.name
        for skill in profile.skills
        if skill.verification_status in _ACTIVE_SKILL_STATUSES
    ][:2]
    questions = [
        LikelyQuestion(
            question=(
                f"Walk me through your background and why you are interested in the "
                f"{job.title} role at {job.company_name}."
            ),
            category="motivation",
            why_asked="Checks fit and motivation.",
            answer_outline="Connect your verified experience to this role and company.",
        ),
        LikelyQuestion(
            question=f"Which parts of your experience best prepare you for {job.title}?",
            category="role_fit",
            why_asked="Tests direct relevance.",
            answer_outline="Use two verified examples from your experience or projects.",
        ),
    ]
    for skill in top_skills:
        questions.append(
            LikelyQuestion(
                question=f"How have you used {skill} in your work?",
                category="technical",
                why_asked="Confirms claimed skill depth.",
                answer_outline=f"Describe a real task where you used {skill}, step by step.",
            )
        )
    for gap in missing[:2]:
        questions.append(
            LikelyQuestion(
                question=f"The role mentions {gap}. How would you approach it?",
                category="gap",
                why_asked="Checks honesty and learning approach.",
                answer_outline="Acknowledge the gap and describe a related verified skill.",
            )
        )
    questions.extend(
        [
            LikelyQuestion(
                question="Tell me about a time you handled competing priorities.",
                category="behavioral",
                why_asked="Tests prioritisation.",
                answer_outline="Use a STAR outline with a real situation and outcome.",
            ),
            LikelyQuestion(
                question="Describe a project you owned end to end.",
                category="behavioral",
                why_asked="Tests ownership.",
                answer_outline="Use a verified project and explain your own decisions.",
            ),
            LikelyQuestion(
                question="How do you work with cross-functional teammates?",
                category="collaboration",
                why_asked="Tests teamwork.",
                answer_outline="Use a verified example of working with other people.",
            ),
            LikelyQuestion(
                question=f"What questions do you have about the team or the {job.title} work?",
                category="closing",
                why_asked="Tests engagement.",
                answer_outline="Ask about the team, priorities, and success in the first 90 days.",
            ),
            LikelyQuestion(
                question=f"What interests you about {job.company_name}'s work?",
                category="motivation",
                why_asked="Tests company research.",
                answer_outline="Name one concrete thing you learned and why it matters to you.",
            ),
        ]
    )
    return questions


def _fallback_questions_to_ask(job: JobOpportunityModel) -> list[str]:
    return [
        f"What are the top priorities for this {job.title} role in the first 90 days?",
        "How does the team measure success for this role?",
        "What does the day-to-day collaboration look like across the team?",
        "What are the biggest challenges the team is facing right now?",
        "What is the next step in the process?",
    ]


def _fallback_checklist() -> list[PrepChecklistItem]:
    items = [
        "Re-read the job description and note the top three requirements.",
        "Review your verified stories and pick the strongest two.",
        "Prepare questions about the team and the role.",
        "Confirm the interview time, format, and location or link.",
        "Test your camera, microphone, and connection if the interview is remote.",
        "Plan a concise two-minute answer to 'tell me about yourself'.",
    ]
    return [
        PrepChecklistItem(id=f"prep-{index}", item=item, done=False)
        for index, item in enumerate(items, start=1)
    ]


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        value = (item or "").strip()
        key = value.lower()
        if value and key not in seen:
            seen.add(key)
            result.append(value)
    return result


class InterviewPrepService:
    """Owns the persistent brief row, generation, staleness, and manual edits."""

    def __init__(self, session: Session, *, llm_provider: LLMProvider | None = None) -> None:
        self._session = session
        self._llm = llm_provider or OpenAIProvider()
        self._agent = InterviewAgent(self._llm)

    # ------------------------------------------------------------------ lookups
    def _require_application(self, application_id: str) -> ApplicationRecordModel:
        app_rec = self._session.get(ApplicationRecordModel, application_id)
        if app_rec is None:
            raise LookupError(f"Application record {application_id!r} not found")
        return app_rec

    def _require_job(self, application: ApplicationRecordModel) -> JobOpportunityModel:
        job = self._session.get(JobOpportunityModel, application.job_id)
        if job is None:
            raise LookupError(f"Job opportunity {application.job_id!r} not found")
        return job

    def _profile_for_application(
        self, application: ApplicationRecordModel
    ) -> CareerProfileModel:
        profile: CareerProfileModel | None = None
        if application.tailored_package_id:
            package = self._session.get(TailoredPackageModel, application.tailored_package_id)
            if package is not None:
                profile = self._session.get(CareerProfileModel, package.profile_id)
        if profile is None:
            profile = ProfileService(self._session).get_or_seed_profile()
        return profile

    def get_row(self, application_id: str) -> InterviewBriefModel | None:
        return self._session.scalars(
            select(InterviewBriefModel).where(
                InterviewBriefModel.application_id == application_id
            )
        ).first()

    def _require_row(self, application_id: str) -> InterviewBriefModel:
        row = self.get_row(application_id)
        if row is None:
            raise BriefNotFoundError("No interview brief has been generated for this application")
        return row

    # --------------------------------------------------------------- staleness
    def _stale_reason(
        self,
        row: InterviewBriefModel,
        *,
        profile: CareerProfileModel,
        job_hash: str,
    ) -> str | None:
        if row.profile_id != profile.id or row.profile_version != profile.version:
            return "profile_changed"
        if row.job_content_hash != job_hash:
            return "job_changed"
        return None

    def to_out(
        self,
        row: InterviewBriefModel,
        *,
        profile: CareerProfileModel | None = None,
        job: JobOpportunityModel | None = None,
    ) -> InterviewBriefOut:
        application = self._session.get(ApplicationRecordModel, row.application_id)
        if application is None:
            raise BriefNotFoundError("The application for this brief no longer exists")
        job = job or self._require_job(application)
        profile = profile or self._profile_for_application(application)
        reason = self._stale_reason(
            row, profile=profile, job_hash=compute_job_content_hash(job)
        )
        return InterviewBriefOut(
            id=row.id,
            application_id=row.application_id,
            job_id=row.job_id,
            profile_id=row.profile_id,
            profile_version=row.profile_version,
            job_content_hash=row.job_content_hash,
            analysis_mode=row.analysis_mode,
            ai_status=row.ai_status,
            likely_questions=[LikelyQuestion(**item) for item in row.likely_questions or []],
            star_stories=[StarStory(**item) for item in row.star_stories or []],
            questions_to_ask=list(row.questions_to_ask or []),
            prep_checklist=[PrepChecklistItem(**item) for item in row.prep_checklist or []],
            truthfulness_checks=dict(row.truthfulness_checks or {}),
            company_notes=row.company_notes,
            logistics_notes=row.logistics_notes,
            generated_at=row.generated_at,
            model_used=row.model_used,
            tokens_in=row.tokens_in,
            tokens_out=row.tokens_out,
            estimated_cost_usd=row.estimated_cost_usd,
            is_stale=reason is not None,
            stale_reason=reason,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def read_brief(self, application_id: str) -> InterviewBriefOut:
        """Read the stored brief; never invokes the provider."""
        self._require_application(application_id)
        row = self._require_row(application_id)
        return self.to_out(row)

    # ------------------------------------------------------------- generation
    def _persist(
        self,
        row: InterviewBriefModel,
        *,
        profile: CareerProfileModel,
        job: JobOpportunityModel,
        job_hash: str,
        analysis_mode: str,
        ai_status: str,
        questions: list[LikelyQuestion],
        stories: list[StarStory],
        questions_to_ask: list[str],
        checklist: list[PrepChecklistItem],
        truthfulness: dict[str, Any],
        model: str | None,
        tokens_in: int,
        tokens_out: int,
        estimated_cost_usd: float,
    ) -> None:
        previous_done = {
            item.get("id"): bool(item.get("done"))
            for item in (row.prep_checklist or [])
            if isinstance(item, dict)
        }
        for item in checklist:
            if item.id in previous_done:
                item.done = previous_done[item.id]

        row.job_id = job.id
        row.profile_id = profile.id
        row.profile_version = profile.version
        row.job_content_hash = job_hash
        row.analysis_mode = analysis_mode
        row.ai_status = ai_status
        row.likely_questions = [item.model_dump() for item in questions]
        row.star_stories = [item.model_dump() for item in stories]
        row.questions_to_ask = list(questions_to_ask)
        row.prep_checklist = [item.model_dump() for item in checklist]
        row.truthfulness_checks = truthfulness
        row.generated_at = utcnow()
        row.model_used = model
        row.tokens_in = tokens_in
        row.tokens_out = tokens_out
        row.estimated_cost_usd = estimated_cost_usd

    def _audit_story(
        self,
        story: StarStory,
        *,
        profile: CareerProfileModel,
        missing: list[str],
    ) -> tuple[bool, list[str], list[str]]:
        skill_names = [
            ref.partition(":")[2]
            for ref in story.evidence_refs
            if ref.lower().startswith("skill:")
        ]
        result = verify_tailored_truthfulness(
            profile=profile,
            highlighted_skills=skill_names,
            tailored_headline=story.question,
            tailored_summary=f"{story.situation}\n{story.task}",
            tailored_bullets=[story.action, story.result],
            cover_letter="",
            missing_required_skills=missing,
        )
        return result.passed, result.warnings, result.verified_skills

    def _prepare_ai_draft(
        self,
        draft: InterviewBriefDraft,
        *,
        profile: CareerProfileModel,
        job: JobOpportunityModel,
        allowed_refs: set[str],
        missing: list[str],
    ) -> tuple[
        list[LikelyQuestion],
        list[StarStory],
        list[str],
        list[PrepChecklistItem],
        dict[str, Any],
    ]:
        questions: list[LikelyQuestion] = []
        seen_questions: set[str] = set()
        for item in draft.likely_questions:
            clean = item.question.strip()
            key = clean.lower()
            if not clean or key in seen_questions:
                continue
            seen_questions.add(key)
            questions.append(
                LikelyQuestion(
                    question=clean,
                    category=(item.category or "general").strip()[:64],
                    why_asked=item.why_asked.strip(),
                    answer_outline=item.answer_outline.strip(),
                )
            )
            if len(questions) >= 12:
                break

        stories: list[StarStory] = []
        dropped: list[dict[str, str]] = []
        warnings: list[str] = []
        verified_skills: list[str] = []
        seen_stories: set[str] = set()
        for item in draft.star_stories:
            refs: list[str] = []
            for ref in item.evidence_refs:
                resolved = _resolve_ref(ref, allowed_refs)
                if resolved and resolved not in refs:
                    refs.append(resolved)
            if not refs:
                dropped.append(
                    {
                        "question": item.question.strip(),
                        "reason": "No evidence reference resolves to a verified profile entity",
                    }
                )
                continue
            candidate = StarStory(
                question=item.question.strip(),
                situation=item.situation.strip(),
                task=item.task.strip(),
                action=item.action.strip(),
                result=item.result.strip(),
                evidence_refs=refs,
            )
            if not candidate.question or candidate.question.lower() in seen_stories:
                continue
            passed, story_warnings, story_skills = self._audit_story(
                candidate, profile=profile, missing=missing
            )
            warnings.extend(story_warnings)
            for skill in story_skills:
                if skill not in verified_skills:
                    verified_skills.append(skill)
            if not passed:
                dropped.append(
                    {
                        "question": candidate.question,
                        "reason": "Blocked by the truthfulness audit",
                    }
                )
                continue
            seen_stories.add(candidate.question.lower())
            stories.append(candidate)
            if len(stories) >= 4:
                break

        questions_to_ask = _dedupe(draft.questions_to_ask)[:8]
        checklist = [
            PrepChecklistItem(id=f"prep-{index}", item=item, done=False)
            for index, item in enumerate(_dedupe(draft.prep_checklist)[:10], start=1)
        ]

        if not questions and not stories:
            raise BriefConflictError("The provider returned no usable brief content")

        if not questions:
            questions = _fallback_questions(job, profile, missing)
        if not checklist:
            checklist = _fallback_checklist()
        if not questions_to_ask:
            questions_to_ask = _fallback_questions_to_ask(job)

        truthfulness = {
            "passed": not dropped,
            "stories_checked": len(draft.star_stories),
            "stories_kept": len(stories),
            "dropped_stories": dropped,
            "warnings": _dedupe(warnings),
            "verified_skills": verified_skills,
            "audit": "evidence_refs_and_tailoring_truthfulness",
        }
        return questions, stories, questions_to_ask, checklist, truthfulness

    def _fallback_payload(
        self,
        *,
        profile: CareerProfileModel,
        job: JobOpportunityModel,
        allowed_refs: set[str],
        missing: list[str],
        ai_status: str,
    ) -> tuple[
        str,
        list[LikelyQuestion],
        list[StarStory],
        list[str],
        list[PrepChecklistItem],
        dict[str, Any],
    ]:
        stories = _fallback_star_stories(profile, allowed_refs)
        dropped: list[dict[str, str]] = []
        warnings: list[str] = []
        verified_skills: list[str] = []
        kept: list[StarStory] = []
        for story in stories:
            passed, story_warnings, story_skills = self._audit_story(
                story, profile=profile, missing=missing
            )
            warnings.extend(story_warnings)
            for skill in story_skills:
                if skill not in verified_skills:
                    verified_skills.append(skill)
            if passed:
                kept.append(story)
            else:
                dropped.append(
                    {
                        "question": story.question,
                        "reason": "Blocked by the truthfulness audit",
                    }
                )

        truthfulness = {
            "passed": not dropped,
            "stories_checked": len(stories),
            "stories_kept": len(kept),
            "dropped_stories": dropped,
            "warnings": _dedupe(warnings),
            "verified_skills": verified_skills,
            "audit": "evidence_refs_and_tailoring_truthfulness",
            "mode": "deterministic_fallback",
        }
        return (
            "deterministic_fallback",
            _fallback_questions(job, profile, missing),
            kept,
            _fallback_questions_to_ask(job),
            _fallback_checklist(),
            truthfulness,
        )

    def generate(
        self, application_id: str, request: InterviewBriefGenerateRequest | None = None
    ) -> InterviewBriefOut:
        """Create or refresh exactly one stored brief according to the refresh rules."""
        request = request or InterviewBriefGenerateRequest()
        application = self._require_application(application_id)
        if application.status not in ELIGIBLE_BRIEF_STATUSES:
            allowed = ", ".join(sorted(ELIGIBLE_BRIEF_STATUSES))
            raise BriefNotEligibleError(
                f"Interview brief generation requires status {allowed}; "
                f"application status is {application.status!r}"
            )

        job = self._require_job(application)
        profile = self._profile_for_application(application)
        job_hash = compute_job_content_hash(job)
        existing = self.get_row(application_id)
        reason = (
            self._stale_reason(existing, profile=profile, job_hash=job_hash)
            if existing is not None
            else None
        )
        if existing is not None and not request.force_refresh and reason is None:
            return self.to_out(existing, profile=profile, job=job)

        limit = get_settings().interview_brief_daily_limit
        _GUARD.begin(application_id, limit=limit)
        billable = False
        try:
            catalog, allowed_refs = _evidence_catalog(profile)
            trusted_payload = _build_trusted_profile_payload(profile)
            trusted_payload["claims"] = [
                {
                    "claim": claim.claim,
                    "category": claim.category,
                    "verification_status": claim.verification_status,
                }
                for claim in profile.claims
                if claim.verification_status != "rejected"
            ]
            missing = _missing_requirements(job, profile)
            result: BriefAgentResult = self._agent.draft_brief(
                candidate_profile_payload=trusted_payload,
                evidence_catalog=catalog,
                job_title=job.title,
                company_name=job.company_name,
                job_location=job.location_raw,
                job_description=job.description_raw or job.description_normalized or "",
                missing_requirements=missing,
            )

            if result.draft is not None:
                try:
                    questions, stories, to_ask, checklist, truth = self._prepare_ai_draft(
                        result.draft,
                        profile=profile,
                        job=job,
                        allowed_refs=allowed_refs,
                        missing=missing,
                    )
                except BriefConflictError:
                    result = BriefAgentResult(draft=None, ai_status="invalid_response")
                else:
                    row = existing or InterviewBriefModel(application_id=application_id)
                    if existing is None:
                        self._session.add(row)
                    self._persist(
                        row,
                        profile=profile,
                        job=job,
                        job_hash=job_hash,
                        analysis_mode="ai_assisted",
                        ai_status="ok",
                        questions=questions,
                        stories=stories,
                        questions_to_ask=to_ask,
                        checklist=checklist,
                        truthfulness=truth,
                        model=result.model,
                        tokens_in=result.tokens_in,
                        tokens_out=result.tokens_out,
                        estimated_cost_usd=result.estimated_cost_usd,
                    )
                    self._session.flush()
                    billable = True
                    return self.to_out(row, profile=profile, job=job)

            if existing is not None:
                # A provider failure never replaces a previously successful brief,
                # stale or not. Only a successful generation may overwrite it.
                return self.to_out(existing, profile=profile, job=job)

            (
                mode,
                questions,
                stories,
                to_ask,
                checklist,
                truth,
            ) = self._fallback_payload(
                profile=profile,
                job=job,
                allowed_refs=allowed_refs,
                missing=missing,
                ai_status=result.ai_status,
            )
            row = InterviewBriefModel(application_id=application_id)
            self._session.add(row)
            self._persist(
                row,
                profile=profile,
                job=job,
                job_hash=job_hash,
                analysis_mode=mode,
                ai_status=result.ai_status,
                questions=questions,
                stories=stories,
                questions_to_ask=to_ask,
                checklist=checklist,
                truthfulness=truth,
                model=None,
                tokens_in=0,
                tokens_out=0,
                estimated_cost_usd=0.0,
            )
            self._session.flush()
            return self.to_out(row, profile=profile, job=job)
        finally:
            _GUARD.finish(application_id, billable=billable)

    # ------------------------------------------------------------ manual edits
    def update_brief(
        self, application_id: str, payload: InterviewBriefUpdate
    ) -> InterviewBriefOut:
        """Persist notes and checklist completion; never generates content."""
        self._require_application(application_id)
        row = self._require_row(application_id)

        if "company_notes" in payload.model_fields_set:
            row.company_notes = payload.company_notes
        if "logistics_notes" in payload.model_fields_set:
            row.logistics_notes = payload.logistics_notes
        if payload.checklist_done is not None:
            checklist = [dict(item) for item in (row.prep_checklist or [])]
            by_id = {item.get("id"): item for item in checklist}
            unknown = sorted(set(payload.checklist_done) - set(by_id))
            if unknown:
                raise BriefConflictError(
                    f"Unknown checklist item id(s): {', '.join(unknown)}"
                )
            for item_id, done in payload.checklist_done.items():
                by_id[item_id]["done"] = bool(done)
            row.prep_checklist = checklist

        self._session.flush()
        return self.to_out(row)
