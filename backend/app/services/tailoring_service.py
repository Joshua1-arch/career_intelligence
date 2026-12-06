"""Phase 4 job-specific CV tailoring, cover letter, comparison, and approval service."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.agents.tailoring_agent import TailoringAgent
from app.integrations.llm_provider import LLMProvider
from app.integrations.openai_provider import OpenAIProvider
from app.models.interview import ApplicationEventModel
from app.models.job import JobOpportunityModel
from app.models.job import utcnow
from app.models.profile import CareerProfileModel
from app.models.tailoring import ApplicationRecordModel, TailoredPackageModel
from app.repositories.tailoring_repo import TailoringRepository
from app.schemas.matching import MatchResultOut
from app.schemas.tailoring import (
    ApplicationRecordOut,
    ApplicationRecordUpdate,
    ApplicationStatus,
    ApprovalStatus,
    DocumentExportOut,
    TailoredPackageOut,
    TailoredPackageUpdate,
)
from app.services.application_status_service import transition
from app.services.document_exporter import (
    export_approved_package_documents,
    resolve_authorized_download_path,
)
from app.services.job_matching import JobMatchingService, _build_trusted_profile_payload
from app.services.profile_service import ProfileService
from app.services.requirement_extractor import compute_job_content_hash
from app.services.tailoring_truthfulness import verify_tailored_truthfulness


def _build_missing_warnings(
    *, job: JobOpportunityModel, match: MatchResultOut
) -> list[dict[str, object]]:
    """Compile mandatory skill gaps, unconfirmed profile items, and eligibility blockers."""
    warnings: list[dict[str, object]] = []

    for gap in match.skills_gaps:
        if gap.classification in {"missing_skill", "needs_confirmation"} and gap.requirement_type in {
            "mandatory",
            "diagnostic",
        }:
            severity = "blocker" if gap.is_application_blocker else "high"
            cat = (
                "licence"
                if "licence" in gap.requirement.lower() or "license" in gap.requirement.lower()
                else ("language" if "fluency" in gap.requirement.lower() or "german" in gap.requirement.lower() else "skill")
            )
            warnings.append(
                {
                    "requirement": gap.requirement,
                    "severity": severity,
                    "category": cat,
                    "message": gap.why_it_matters,
                }
            )

    if job.country_eligibility_status == "excluded":
        warnings.append(
            {
                "requirement": "Nigeria country eligibility",
                "severity": "blocker",
                "category": "eligibility",
                "message": f"Posting excludes Nigeria ({job.eligibility_evidence}). Do not apply unless employer confirms exception.",
            }
        )
    elif job.country_eligibility_status != "explicitly_eligible":
        warnings.append(
            {
                "requirement": "Nigeria country eligibility verification",
                "severity": "advisory",
                "category": "eligibility",
                "message": f"Country eligibility is '{job.country_eligibility_status}' ({job.eligibility_evidence}); verify contractor/payroll acceptance from Nigeria before applying.",
            }
        )

    if not job.is_active or job.application_availability == "closed_verified":
        warnings.append(
            {
                "requirement": "Open application page",
                "severity": "blocker",
                "category": "liveness",
                "message": "Listing is marked closed or expired; verify application page before preparing submission.",
            }
        )
    elif job.application_availability != "open_verified":
        warnings.append(
            {
                "requirement": "Verify open application page",
                "severity": "advisory",
                "category": "liveness",
                "message": f"Application page liveness is currently '{job.application_availability}'; run Check Liveness before applying.",
            }
        )

    return warnings


def _build_deterministic_tailoring(
    *,
    profile: CareerProfileModel,
    job: JobOpportunityModel,
    match: MatchResultOut,
) -> tuple[str, str, list[str], list[str], str, str]:
    """Produce a grounded, deterministic tailored draft when AI is unavailable."""
    active_skills = [
        sk.name for sk in profile.skills if sk.verification_status in {"cv_stated", "user_confirmed"}
    ]
    matched_names: list[str] = []
    strengths_blob = " ".join(match.strengths).lower()
    for sk_name in active_skills:
        if sk_name.lower() in strengths_blob:
            matched_names.append(sk_name)
    for sk_name in active_skills:
        if sk_name not in matched_names and len(matched_names) < 12:
            matched_names.append(sk_name)

    headline = f"{profile.full_name} — Tailored for {job.title}"
    if len(headline) > 200:
        headline = headline[:197] + "..."

    top_skills_str = ", ".join(matched_names[:6]) if matched_names else "documented technical and analytical skills"
    summary = (
        f"{profile.summary.strip()} Targeting the {job.title} role at {job.company_name}, "
        f"highlighting strengths in {top_skills_str}."
    )

    bullets: list[str] = []
    for exp in profile.experiences:
        if exp.verification_status == "rejected":
            continue
        date_str = (
            f"{exp.start_date} - {exp.end_date or ('Present' if exp.is_current else 'dates unconfirmed')}"
            if exp.start_date
            else "dates unconfirmed in CV"
        )
        for resp in (exp.responsibilities or [])[:2]:
            bullets.append(f"[{exp.role_title}, {exp.organization}; {date_str}] {resp}")
    for proj in select_relevant_projects(profile.projects, job):
        status_note = " (In Progress)" if getattr(proj, "status", "completed") == "in_progress" else ""
        bullets.append(f"[Project: {proj.name}{status_note}] {proj.description}")

    gap_note = ""
    if match.missing_required_skills:
        gap_note = (
            f"\n\nWhere specific requirements such as {', '.join(match.missing_required_skills[:3])} "
            "are outside my current CV record, I am transparent about those gaps and ready to ramp up rapidly."
        )

    cover_letter = (
        f"Dear Hiring Team at {job.company_name},\n\n"
        f"I am writing to express my interest in the {job.title} opportunity. "
        f"Based on my documented background in {top_skills_str} and experience across "
        f"{', '.join(e.role_title for e in profile.experiences[:3])}, I bring hands-on execution "
        f"directly relevant to your team.{gap_note}\n\n"
        f"Sincerely,\n{profile.full_name}"
    )

    rationale = (
        f"Deterministic tailoring aligned {len(matched_names)} relevant skills and {len(bullets)} "
        f"documented experience/project bullets for {job.title} without inventing unconfirmed qualifications."
    )
    return headline, summary, matched_names, bullets, cover_letter, rationale


PROJECT_RELEVANCE_THRESHOLD = 4.0


def evaluate_project_relevance(
    projects: list[Any],
    job: JobOpportunityModel,
    *,
    max_count: int = 6,
    threshold: float = PROJECT_RELEVANCE_THRESHOLD,
) -> tuple[list[Any], list[dict[str, Any]]]:
    """Score and select up to ``max_count`` genuinely relevant projects without padding."""
    candidates = [p for p in projects if getattr(p, "verification_status", "") != "rejected"]
    if not candidates:
        return [], []

    job_text = " ".join(
        [
            job.title or "",
            job.category or "",
            job.description_normalized or job.description_raw or "",
            " ".join(str(s) for s in (job.normalized_skills or [])),
        ]
    ).lower()
    job_tokens = set(re.findall(r"[a-z0-9.+#-]+", job_text))

    is_med_role = job.category == "medical_life_sciences" or bool(
        job_tokens & {"medical", "clinical", "laboratory", "healthcare", "public", "outreach", "epidemiology", "biomedical", "pathology"}
    )
    is_data_role = bool(
        job_tokens & {"analyst", "analytics", "spss", "graphpad", "statistical", "statistics", "reporting", "data"}
    )
    is_ecom_role = bool(
        job_tokens & {"e-commerce", "ecommerce", "storefront", "shopping", "cart", "checkout", "retail", "merchandise", "catalog", "inventory", "paystack", "stripe", "shopify", "woocommerce"}
    )
    is_ai_role = job.category == "ai_evaluation_training" or bool(
        job_tokens & {"ai", "llm", "agent", "agents", "rag", "openai", "anthropic", "evaluation", "nlp", "ml", "automation"}
    )
    is_web_role = job.category == "software_and_web" or bool(
        job_tokens & {"react", "next.js", "nextjs", "typescript", "javascript", "frontend", "backend", "full-stack", "fullstack", "e-commerce", "ecommerce", "mongodb", "fastapi", "express", "website", "api"}
    )
    is_web3_role = bool(
        job_tokens & {"web3", "blockchain", "solidity", "solana", "evm", "wallet", "crypto", "defi", "hardhat"}
    )
    is_specialised_role = is_med_role or is_ecom_role or is_ai_role or is_web3_role
    is_general_fullstack_role = is_web_role and not is_specialised_role

    scored: list[tuple[float, int, Any, list[str]]] = []
    for idx, proj in enumerate(candidates):
        score = 0.0
        reasons: list[str] = []
        pname = (proj.name or "").lower()
        pdesc = (proj.description or "").lower()
        ptechs = [str(t) for t in (proj.technologies or [])]

        matched_techs: list[str] = []
        for tech in ptechs:
            tl = tech.lower()
            if tl in job_text or tl in job_tokens:
                matched_techs.append(tech)
        if matched_techs:
            # Technology overlap alone must not cross the threshold for specialised roles;
            # general full-stack roles can weigh framework/stack overlap more heavily.
            if is_general_fullstack_role:
                score += min(6.0, 2.0 * len(matched_techs))
            else:
                score += min(2.5, 0.8 * len(matched_techs))
            reasons.append(f"Matching technologies: {', '.join(matched_techs)}")

        # Direct domain, implemented features & responsibilities alignment
        if is_med_role:
            if "medical outreach" in pname:
                score += 8.0
                reasons.append("Direct healthcare/public-health outreach data system match")
            elif "career intelligence" in pname and (is_data_role or "python" in job_tokens):
                score += 3.5
                reasons.append("Demonstrates Python/SQLite data-workflow and analytical reporting")
            elif not is_web_role and not is_ai_role and not is_web3_role:
                # Pure medical/public-health role: avoid dragging unrelated web/crypto/AI apps above threshold
                score = min(score, 2.5)

        if is_ecom_role:
            if "realmsbeyond" in pname:
                score += 7.0
                reasons.append("Full-stack Next.js/MongoDB e-commerce with cart, checkout, payments, and admin dashboard")
            elif "carolinetouch" in pname:
                score += 5.0
                reasons.append("Full-stack Next.js + MongoDB/Mongoose brand storefront and media-management application")

        if is_ai_role:
            if any(k in pname for k in ("ai agent", "wallet agent", "regime")):
                score += 6.0
                reasons.append("Demonstrates AI-agent / LLM / intelligent-system implementation")
            elif "career intelligence" in pname:
                score += 5.5
                reasons.append("Demonstrates LLM matching, prompt-injection defense, and AI tailoring")

        if is_general_fullstack_role:
            if "realmsbeyond" in pname:
                score += 4.5
                reasons.append("Full-stack Next.js/MongoDB application with auth, payments, and admin dashboard")
            elif "career intelligence" in pname:
                score += 4.5
                reasons.append("Full-stack Next.js + FastAPI + SQLAlchemy/SQLite API & dashboard")
            elif "carolinetouch" in pname:
                score += 4.0
                reasons.append("Full-stack Next.js + MongoDB/Mongoose + Cloudinary application")
            elif "praisechapel" in pname:
                score += 3.5
                reasons.append("Multi-page React/Vite website with dedicated admin portal")
            elif "ai agent" in pname or "vaultletter" in pname:
                if any(k in job_tokens for k in ("express", "node.js", "nodejs", "api", "backend", "full-stack", "fullstack", "next.js", "nextjs")):
                    score += 3.5
                    reasons.append("Full-stack Next.js + Express/Node.js API architecture")

        if is_web3_role and any(k in pname for k in ("wallet agent", "vaultletter", "regime", "ai agent")):
            score += 4.5
            reasons.append("Direct Web3/blockchain/wallet implementation")

        if not reasons:
            reasons.append("No direct domain, feature, or stack overlap with this role")

        scored.append((score, -idx, proj, reasons))

    scored.sort(reverse=True)
    selected = [proj for sc, _, proj, _ in scored if sc >= threshold][:max_count]
    if not selected:
        # Only if zero projects hit threshold, pick at most 2 with positive score
        selected = [proj for sc, _, proj, _ in scored if sc > 0][:2]

    selected_ids = {id(p) for p in selected}
    audit_log = [
        {
            "name": p.name,
            "score": round(sc, 2),
            "selected": id(p) in selected_ids,
            "reasons": reasons,
        }
        for sc, _, p, reasons in scored
    ]
    return selected, audit_log


def select_relevant_projects(
    projects: list[Any],
    job: JobOpportunityModel,
    *,
    max_count: int = 6,
    threshold: float = PROJECT_RELEVANCE_THRESHOLD,
) -> list[Any]:
    """Select up to ``max_count`` genuinely relevant non-rejected projects for ``job``."""
    selected, _ = evaluate_project_relevance(
        projects, job, max_count=max_count, threshold=threshold
    )
    return selected


class TailoringService:
    """Orchestrates Stage 1 CV tailoring, cover letters, diffs, warnings, and approval."""

    def __init__(
        self,
        session: Session,
        *,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self._session = session
        self._repo = TailoringRepository(session)
        self._profile_svc = ProfileService(session)
        self._llm = llm_provider or OpenAIProvider()
        self._agent = TailoringAgent(self._llm)
        self._matching_svc = JobMatchingService(session, llm_provider=self._llm)

    def generate_for_job(
        self,
        job_id: str,
        *,
        force_refresh: bool = False,
        allow_ineligible_draft: bool = True,
    ) -> TailoredPackageOut:
        """Create or refresh a tailored CV & cover letter package for ``job_id``."""
        job = self._session.get(JobOpportunityModel, job_id)
        if job is None:
            raise LookupError(f"Job opportunity {job_id!r} not found")

        if job.country_eligibility_status == "excluded" and not allow_ineligible_draft:
            raise ValueError(
                "Job explicitly excludes Nigeria; pass allow_ineligible_draft=True only for reference drafts."
            )
        if not allow_ineligible_draft and (
            not job.is_active or job.application_availability == "closed_verified"
        ):
            raise ValueError(
                "Job is closed or inactive; a tailored application cannot be prepared."
            )

        profile = self._profile_svc.get_or_seed_profile()
        job_hash = compute_job_content_hash(job)
        existing = self._repo.get_package_for_job_version(
            job_id=job.id, profile_id=profile.id, profile_version=profile.version
        )
        if not force_refresh and existing is not None and existing.job_content_hash == job_hash:
            return self._repo.to_package_out(existing, job)

        match_res, _ = self._matching_svc.match_job(job.id, force_refresh=force_refresh)
        warnings = _build_missing_warnings(job=job, match=match_res)

        (
            det_headline,
            det_summary,
            det_skills,
            det_bullets,
            det_cover,
            det_rationale,
        ) = _build_deterministic_tailoring(profile=profile, job=job, match=match_res)

        analysis_mode = "deterministic_fallback"
        ai_status = "unavailable"
        model_used: str | None = None
        tokens_in = 0
        tokens_out = 0
        cost = 0.0

        headline = det_headline
        summary = det_summary
        raw_skills = det_skills
        bullets = det_bullets
        cover_letter = det_cover
        rationale = det_rationale

        if self._llm.is_available():
            ai_res = self._agent.draft_tailoring(
                candidate_profile_payload=_build_trusted_profile_payload(profile),
                job_title=job.title,
                company_name=job.company_name,
                job_location=job.location_raw,
                job_description=job.description_raw or job.description_normalized,
                matched_strengths=match_res.strengths,
                missing_requirements=match_res.missing_required_skills,
                eligibility_status=job.country_eligibility_status,
            )
            if ai_res is not None:
                draft, model_used, tokens_in, tokens_out, cost = ai_res
                analysis_mode = "ai_hybrid"
                ai_status = "completed"
                headline = (draft.tailored_headline or det_headline)[:255]
                summary = draft.tailored_summary or det_summary
                raw_skills = draft.highlighted_skills or det_skills
                bullets = draft.tailored_experience_bullets or det_bullets
                cover_letter = draft.cover_letter or det_cover
                rationale = draft.tailoring_rationale or det_rationale

        truth = verify_tailored_truthfulness(
            profile=profile,
            highlighted_skills=raw_skills,
            tailored_headline=headline,
            tailored_summary=summary,
            tailored_bullets=bullets,
            cover_letter=cover_letter,
            missing_required_skills=match_res.missing_required_skills,
        )

        selected_skills_payload: list[dict[str, object]] = []
        skill_status_by_lc = {
            sk.name.lower().strip(): (sk.category, sk.verification_status) for sk in profile.skills
        }
        for sname in truth.verified_skills:
            cat, vstatus = skill_status_by_lc.get(sname.lower().strip(), ("technical", "cv_stated"))
            selected_skills_payload.append(
                {"name": sname, "category": cat, "verification_status": vstatus}
            )

        exp_snapshots = [
            {
                "role_title": e.role_title,
                "organization": e.organization,
                "start_date": e.start_date,
                "end_date": e.end_date,
                "is_current": e.is_current,
                "verification_status": e.verification_status,
                "responsibilities": list(e.responsibilities or []),
            }
            for e in profile.experiences
            if e.verification_status != "rejected"
        ]
        selected_projects = select_relevant_projects(profile.projects, job)
        proj_snapshots = [
            {
                "name": p.name,
                "description": p.description,
                "technologies": list(p.technologies or []),
                "achievements": list(p.achievements or []),
                "url": p.url,
                "status": getattr(p, "status", "completed"),
            }
            for p in selected_projects
        ]
        edu_snapshots = [
            {
                "degree_or_program": e.degree_or_program,
                "institution": e.institution,
                "start_year": e.start_year,
                "end_year": e.end_year,
                "grade_or_classification": e.grade_or_classification,
                "verification_status": e.verification_status,
            }
            for e in profile.education
            if e.verification_status != "rejected"
        ]
        lang_snapshots = [
            {
                "language": l.language,
                "proficiency": l.proficiency,
                "verification_status": l.verification_status,
            }
            for l in profile.languages
        ]
        cert_snapshots = [
            {
                "name": c.name,
                "issuer": c.issuer,
                "verification_status": c.verification_status,
            }
            for c in profile.certifications
            if c.verification_status in {"cv_stated", "user_confirmed"}
        ]

        comparison_summary: dict[str, Any] = {
            "match_score": match_res.overall_score,
            "match_category": match_res.match_category,
            "match_confidence": match_res.confidence,
            "tailoring_rationale": rationale,
            "matched_strengths": match_res.strengths,
            "missing_required_skills": match_res.missing_required_skills,
            "transferable_skills": [t.model_dump() for t in match_res.transferable_skills],
            "tailored_experience_bullets": bullets,
            "diff": {
                "headline": {"original": profile.headline, "tailored": headline},
                "summary": {"original": profile.summary, "tailored": summary},
                "emphasized_skills_count": len(selected_skills_payload),
            },
        }

        truthfulness_checks: dict[str, Any] = {
            "passed": truth.passed,
            "synonym_mappings": truth.synonym_mappings,
            "stripped_unverified_skills": truth.stripped_unverified_skills,
            "warnings": truth.warnings,
            "verified_against_profile_version": profile.version,
        }

        if existing is None:
            pkg = TailoredPackageModel(
                job_id=job.id,
                profile_id=profile.id,
                profile_version=profile.version,
            )
            self._session.add(pkg)
        else:
            pkg = existing

        pkg.job_content_hash = job_hash
        pkg.analysis_mode = analysis_mode
        pkg.ai_status = ai_status
        pkg.tailored_headline = headline
        pkg.tailored_summary = summary
        pkg.selected_skills = selected_skills_payload
        pkg.tailored_experiences = exp_snapshots
        pkg.tailored_projects = proj_snapshots
        pkg.education_snapshot = edu_snapshots
        pkg.languages_snapshot = lang_snapshots
        pkg.certifications_snapshot = cert_snapshots
        pkg.cover_letter = cover_letter
        pkg.comparison_summary = comparison_summary
        pkg.missing_qualification_warnings = warnings
        pkg.truthfulness_checks = truthfulness_checks
        # Regenerating resets approval and invalidates prior exported files
        pkg.approval_status = ApprovalStatus.PENDING_REVIEW.value
        pkg.approved_at = None
        pkg.docx_cv_path = None
        pkg.pdf_cv_path = None
        pkg.docx_cover_letter_path = None
        pkg.pdf_cover_letter_path = None
        pkg.model_used = model_used
        pkg.tokens_in = tokens_in
        pkg.tokens_out = tokens_out
        pkg.estimated_cost_usd = round(cost, 6)
        self._session.flush()
        self._session.refresh(pkg)
        return self._repo.to_package_out(pkg, job)

    def update_package(self, package_id: str, payload: TailoredPackageUpdate) -> TailoredPackageOut:
        pkg = self._repo.get_package(package_id)
        if pkg is None:
            raise LookupError(f"Tailored package {package_id!r} not found")
        profile = self._profile_svc.get_or_seed_profile()

        if payload.tailored_headline is not None:
            pkg.tailored_headline = payload.tailored_headline.strip()
        if payload.tailored_summary is not None:
            pkg.tailored_summary = payload.tailored_summary.strip()
        if payload.cover_letter is not None:
            pkg.cover_letter = payload.cover_letter.strip()
        if payload.reviewer_notes is not None:
            pkg.reviewer_notes = payload.reviewer_notes

        comp_copy = dict(pkg.comparison_summary or {})
        if payload.tailored_experience_bullets is not None:
            comp_copy["tailored_experience_bullets"] = [
                b.strip() for b in payload.tailored_experience_bullets if b.strip()
            ]

        candidate_skills = (
            payload.selected_skills
            if payload.selected_skills is not None
            else [str(s.get("name", "")) for s in (pkg.selected_skills or [])]
        )

        truth = verify_tailored_truthfulness(
            profile=profile,
            highlighted_skills=candidate_skills,
            tailored_headline=pkg.tailored_headline,
            tailored_summary=pkg.tailored_summary,
            tailored_bullets=list(comp_copy.get("tailored_experience_bullets", [])),
            cover_letter=pkg.cover_letter,
            missing_required_skills=list(comp_copy.get("missing_required_skills", [])),
        )

        skill_status_by_lc = {
            sk.name.lower().strip(): (sk.category, sk.verification_status) for sk in profile.skills
        }
        pkg.selected_skills = [
            {
                "name": sname,
                "category": skill_status_by_lc.get(sname.lower().strip(), ("technical", "cv_stated"))[0],
                "verification_status": skill_status_by_lc.get(sname.lower().strip(), ("technical", "cv_stated"))[1],
            }
            for sname in truth.verified_skills
        ]

        diff = dict(comp_copy.get("diff", {}))
        diff["headline"] = {"original": profile.headline, "tailored": pkg.tailored_headline}
        diff["summary"] = {"original": profile.summary, "tailored": pkg.tailored_summary}
        diff["emphasized_skills_count"] = len(pkg.selected_skills)
        comp_copy["diff"] = diff
        pkg.comparison_summary = comp_copy

        pkg.truthfulness_checks = {
            "passed": truth.passed,
            "synonym_mappings": truth.synonym_mappings,
            "stripped_unverified_skills": truth.stripped_unverified_skills,
            "warnings": truth.warnings,
            "verified_against_profile_version": profile.version,
        }
        # Manual edit returns status to pending_review and invalidates prior exported files
        pkg.approval_status = ApprovalStatus.PENDING_REVIEW.value
        pkg.approved_at = None
        pkg.docx_cv_path = None
        pkg.pdf_cv_path = None
        pkg.docx_cover_letter_path = None
        pkg.pdf_cover_letter_path = None
        self._session.flush()

        app_rec = self._repo.get_application_for_job(pkg.job_id)
        if app_rec is not None:
            app_rec.package_approved = False
            if app_rec.status == ApplicationStatus.APPROVED.value:
                transition(
                    self._session,
                    app_rec,
                    new_status=ApplicationStatus.READY_FOR_REVIEW,
                    source="system",
                    summary="Package edited after approval; returned for review",
                )
            self._session.flush()

        return self._repo.to_package_out(pkg)

    def decide_approval(
        self, package_id: str, *, approve: bool, reviewer_notes: str | None = None
    ) -> TailoredPackageOut:
        pkg = self._repo.get_package(package_id)
        if pkg is None:
            raise LookupError(f"Tailored package {package_id!r} not found")

        if approve:
            checks = pkg.truthfulness_checks or {}
            if not checks.get("passed", False):
                raise ValueError(
                    "Cannot approve tailored package while truthfulness check has blocked inferences: "
                    + "; ".join(checks.get("warnings", []))
                )
            pkg.approval_status = ApprovalStatus.APPROVED.value
            pkg.approved_at = datetime.now(UTC)
        else:
            pkg.approval_status = ApprovalStatus.REJECTED.value
            pkg.approved_at = None
            pkg.docx_cv_path = None
            pkg.pdf_cv_path = None
            pkg.docx_cover_letter_path = None
            pkg.pdf_cover_letter_path = None

        if reviewer_notes is not None:
            pkg.reviewer_notes = reviewer_notes
        self._session.flush()

        # Sync existing application record if one is linked
        app_rec = self._repo.get_application_for_job(pkg.job_id)
        if app_rec is not None:
            app_rec.tailored_package_id = pkg.id
            app_rec.package_approved = pkg.approval_status == ApprovalStatus.APPROVED.value
            if app_rec.package_approved and app_rec.status in {
                ApplicationStatus.DISCOVERED.value,
                ApplicationStatus.PREPARING.value,
                ApplicationStatus.READY_FOR_REVIEW.value,
            }:
                transition(
                    self._session,
                    app_rec,
                    new_status=ApplicationStatus.APPROVED,
                    source="system",
                    summary="Package approved; application approved",
                )
            elif not app_rec.package_approved and app_rec.status == ApplicationStatus.APPROVED.value:
                transition(
                    self._session,
                    app_rec,
                    new_status=ApplicationStatus.READY_FOR_REVIEW,
                    source="system",
                    summary="Package approval withdrawn; application returned for review",
                )
            self._session.flush()

        return self._repo.to_package_out(pkg)

    def export_documents(self, package_id: str) -> DocumentExportOut:
        """Generate DOCX and PDF CV + cover letter files for an approved package."""
        pkg = self._repo.get_package(package_id)
        if pkg is None:
            raise LookupError(f"Tailored package {package_id!r} not found")
        job = self._session.get(JobOpportunityModel, pkg.job_id)
        if job is None:
            raise LookupError(f"Job opportunity {pkg.job_id!r} not found")
        profile = self._profile_svc.get_or_seed_profile()

        docx_cv, pdf_cv, docx_cl, pdf_cl = export_approved_package_documents(
            pkg=pkg, profile=profile, job=job
        )
        pkg.docx_cv_path = str(docx_cv)
        pkg.pdf_cv_path = str(pdf_cv)
        pkg.docx_cover_letter_path = str(docx_cl)
        pkg.pdf_cover_letter_path = str(pdf_cl)
        self._session.flush()
        return DocumentExportOut(
            package_id=pkg.id,
            approval_status=pkg.approval_status,
            docx_cv_available=docx_cv.exists(),
            pdf_cv_available=pdf_cv.exists(),
            docx_cover_letter_available=docx_cl.exists(),
            pdf_cover_letter_available=pdf_cl.exists(),
        )

    def get_authorized_download(self, package_id: str, doc_type: str, fmt: str):
        pkg = self._repo.get_package(package_id)
        if pkg is None:
            raise LookupError(f"Tailored package {package_id!r} not found")
        job = self._session.get(JobOpportunityModel, pkg.job_id)
        if job is None:
            raise LookupError(f"Job opportunity {pkg.job_id!r} not found")
        return resolve_authorized_download_path(pkg=pkg, job=job, doc_type=doc_type, fmt=fmt)

    def prepare_application_record(
        self, *, job_id: str, tailored_package_id: str | None = None, notes: str | None = None
    ) -> ApplicationRecordOut:
        """Create or update a human-supervised application preparation tracker record."""
        job = self._session.get(JobOpportunityModel, job_id)
        if job is None:
            raise LookupError(f"Job opportunity {job_id!r} not found")

        pkg = (
            self._repo.get_package(tailored_package_id)
            if tailored_package_id
            else self._repo.get_latest_package_for_job(job.id)
        )
        existing = self._repo.get_application_for_job(job.id)
        if existing is None:
            existing = ApplicationRecordModel(
                job_id=job.id,
                status=ApplicationStatus.READY_FOR_REVIEW.value if pkg else ApplicationStatus.PREPARING.value,
                auto_submit_blocked=True,
            )
            self._session.add(existing)

        existing.tailored_package_id = pkg.id if pkg else None
        existing.package_approved = bool(pkg and pkg.approval_status == ApprovalStatus.APPROVED.value)
        if existing.package_approved and existing.status in {
            ApplicationStatus.DISCOVERED.value,
            ApplicationStatus.PREPARING.value,
            ApplicationStatus.READY_FOR_REVIEW.value,
        }:
            transition(
                self._session,
                existing,
                new_status=ApplicationStatus.APPROVED,
                source="system",
                summary="Application approved with its tailored package",
            )
        existing.eligibility_confirmed = job.country_eligibility_status == "explicitly_eligible"
        existing.liveness_confirmed = bool(
            job.is_active and job.application_availability == "open_verified"
        )
        existing.external_application_url = job.application_url or job.listing_url
        existing.auto_submit_blocked = True
        if notes is not None:
            existing.notes = notes
        self._session.flush()
        return self._repo.to_application_out(existing, job)

    def update_application_record(
        self, app_id: str, payload: ApplicationRecordUpdate
    ) -> ApplicationRecordOut:
        app_rec = self._repo.get_application(app_id)
        if app_rec is None:
            raise LookupError(f"Application record {app_id!r} not found")
        job = self._session.get(JobOpportunityModel, app_rec.job_id)
        if job is None:
            raise LookupError(f"Job opportunity {app_rec.job_id!r} not found")

        if payload.eligibility_confirmed is not None:
            if payload.eligibility_confirmed and job.country_eligibility_status == "excluded":
                raise ValueError("Cannot mark Nigeria eligibility confirmed for an excluded listing.")
            app_rec.eligibility_confirmed = payload.eligibility_confirmed

        if payload.liveness_confirmed is not None:
            if payload.liveness_confirmed and (not job.is_active or job.application_availability == "closed_verified"):
                raise ValueError("Cannot mark application page verified open for a closed/expired listing.")
            app_rec.liveness_confirmed = payload.liveness_confirmed

        if payload.status is not None:
            if payload.status in {
                ApplicationStatus.APPROVED,
                ApplicationStatus.APPLIED_MANUALLY,
                ApplicationStatus.ASSESSMENT,
                ApplicationStatus.INTERVIEW,
                ApplicationStatus.OFFER,
            }:
                if not app_rec.package_approved:
                    raise ValueError("Tailored package must be explicitly approved before transitioning to this status.")
                if job.country_eligibility_status == "excluded" or not app_rec.eligibility_confirmed:
                    raise ValueError("Country eligibility must be confirmed before advancing application status.")
                if not job.is_active or job.application_availability == "closed_verified" or not app_rec.liveness_confirmed:
                    raise ValueError("Open application page liveness must be confirmed before advancing application status.")
            transition(
                self._session,
                app_rec,
                new_status=payload.status,
                source="user",
                summary=f"Status changed to {payload.status.value}",
            )
            if payload.status == ApplicationStatus.APPLIED_MANUALLY and app_rec.applied_at is None:
                app_rec.applied_at = payload.applied_at or datetime.now(UTC)

        if payload.external_application_url is not None:
            app_rec.external_application_url = payload.external_application_url.strip() or None
        if payload.submission_channel is not None:
            app_rec.submission_channel = payload.submission_channel
        if payload.applied_at is not None:
            app_rec.applied_at = payload.applied_at
        if "follow_up_date" in payload.model_fields_set:
            previous = app_rec.follow_up_date
            app_rec.follow_up_date = payload.follow_up_date
            previous_aware = (
                previous
                if previous is None or previous.tzinfo
                else previous.replace(tzinfo=UTC)
            )
            new_aware = (
                payload.follow_up_date
                if payload.follow_up_date is None or payload.follow_up_date.tzinfo
                else payload.follow_up_date.replace(tzinfo=UTC)
            )
            if previous_aware != new_aware:
                self._session.add(
                    ApplicationEventModel(
                        application_id=app_rec.id,
                        event_type="follow_up",
                        source="user",
                        occurred_at=utcnow(),
                        summary=(
                            "Next follow-up cleared"
                            if new_aware is None
                            else "Next follow-up updated"
                        ),
                        details={
                            "previous_follow_up_date": (
                                previous_aware.isoformat()
                                if previous_aware is not None
                                else None
                            ),
                            "next_follow_up_date": (
                                new_aware.isoformat() if new_aware is not None else None
                            ),
                        },
                    )
                )
        if payload.notes is not None:
            app_rec.notes = payload.notes
        if payload.preparation_checklist is not None:
            merged = dict(app_rec.preparation_checklist or {})
            for k, v in payload.preparation_checklist.items():
                merged[str(k)] = bool(v)
            app_rec.preparation_checklist = merged
        if payload.submission_reference is not None:
            app_rec.submission_reference = payload.submission_reference.strip() or None

        app_rec.auto_submit_blocked = True
        self._session.flush()
        return self._repo.to_application_out(app_rec, job)

    def confirm_external_submission(
        self,
        *,
        job_id: str,
        submitted: bool = True,
        submission_reference: str | None = None,
        notes: str | None = None,
        submission_channel: str | None = None,
        external_application_url: str | None = None,
        eligibility_confirmed: bool | None = None,
        liveness_confirmed: bool | None = None,
    ) -> ApplicationRecordOut:
        """Record user-confirmed external submission (or 'not submitted yet') safely."""
        job = self._session.get(JobOpportunityModel, job_id)
        if job is None:
            raise LookupError(f"Job opportunity {job_id!r} not found")

        app_rec = self._repo.get_application_for_job(job.id)
        if app_rec is None:
            self.prepare_application_record(job_id=job.id, notes=notes)
            app_rec = self._repo.get_application_for_job(job.id)
            assert app_rec is not None

        if not submitted:
            # User explicitly chose "Not submitted yet" — keep pre-submit state untouched
            if notes is not None:
                app_rec.notes = notes
            app_rec.auto_submit_blocked = True
            self._session.flush()
            return self._repo.to_application_out(app_rec, job)

        if job.country_eligibility_status == "excluded":
            raise ValueError("Cannot confirm submission for a listing that excludes Nigeria.")
        if not job.is_active or job.application_availability == "closed_verified":
            raise ValueError("Cannot confirm submission for a closed or expired listing.")
        if not app_rec.package_approved:
            raise ValueError(
                "Tailored package must be explicitly approved before confirming external submission."
            )

        if eligibility_confirmed is True:
            app_rec.eligibility_confirmed = True
        if liveness_confirmed is True:
            app_rec.liveness_confirmed = True
        if not app_rec.eligibility_confirmed:
            raise ValueError("Country eligibility must be confirmed before confirming submission.")
        if not app_rec.liveness_confirmed:
            raise ValueError("Open application page liveness must be confirmed before confirming submission.")

        if external_application_url:
            app_rec.external_application_url = external_application_url.strip()
        if submission_channel:
            app_rec.submission_channel = submission_channel.strip()
        if submission_reference is not None:
            app_rec.submission_reference = submission_reference.strip() or None
        if notes is not None:
            app_rec.notes = notes

        applied_ts = datetime.now(UTC)
        app_rec.applied_at = app_rec.applied_at or applied_ts
        checklist = dict(app_rec.preparation_checklist or {})
        checklist["submit_externally"] = True
        checklist["record_status"] = True
        app_rec.preparation_checklist = checklist

        transition(
            self._session,
            app_rec,
            new_status=ApplicationStatus.APPLIED_MANUALLY,
            source="user",
            occurred_at=applied_ts,
            summary="User confirmed external application submission",
            notes=notes,
            details={
                "submission_reference": app_rec.submission_reference,
                "external_application_url": app_rec.external_application_url,
            },
        )
        app_rec.auto_submit_blocked = True
        self._session.flush()
        return self._repo.to_application_out(app_rec, job)
