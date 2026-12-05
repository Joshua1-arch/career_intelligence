"""Transparent 0-100 match scoring engine separating suitability from eligibility.

Weighting (100 points total):
- required_skills: 30
- relevant_experience: 25
- responsibilities: 15
- education_domain: 10
- seniority_alignment: 10
- preferred_qualifications: 10
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.job import JobOpportunityModel
from app.models.profile import CareerProfileModel
from app.schemas.matching import (
    ConfidenceLevel,
    ExtractedJobRequirements,
    MatchCategory,
    TransferableSkillItem,
)
from app.services.requirement_extractor import (
    ExtractionDiagnostics,
    assess_extraction_diagnostics,
)

SCORE_WEIGHTS: dict[str, float] = {
    "required_skills": 30.0,
    "relevant_experience": 25.0,
    "responsibilities": 15.0,
    "education_domain": 10.0,
    "seniority_alignment": 10.0,
    "preferred_qualifications": 10.0,
}

# Equivalent/related terms mapping: profile keyword -> (job keyword patterns, rationale)
TRANSFERABLE_RULES: list[tuple[str, str, str]] = [
    (
        "ai output evaluation and rating",
        "ai output evaluation",
        "CV documents evaluating AI outputs against professional standards with concise notes.",
    ),
    (
        "ai output evaluation and rating",
        "rlhf",
        "Evaluating and steering AI assistant responses aligns with RLHF human-feedback tasks (though employer-specific tooling may differ).",
    ),
    (
        "multi-turn prompting",
        "prompt writing",
        "Multi-turn prompting and conversation steering translate directly to prompt engineering/evaluation tasks.",
    ),
    (
        "webpage relevance evaluation",
        "search quality evaluation",
        "Evaluating whether a webpage answers a user's query is directly relevant to search quality rating.",
    ),
    (
        "image data annotation",
        "data labelling",
        "Image, audio, and video annotation experience supports general data labelling workflows.",
    ),
    (
        "audio annotation",
        "data labelling",
        "Audio annotation with Audacity supports broader data labelling workflows.",
    ),
    (
        "video caption review",
        "video annotation",
        "First-person/egocentric video caption review relates to video annotation and quality control.",
    ),
    (
        "medical laboratory science",
        "clinical research",
        "Medical Laboratory Science education and clinical research background relate to clinical/biomedical research support.",
    ),
    (
        "statistical analysis (spss)",
        "statistical analysis",
        "Statistical analysis using SPSS and GraphPad supports quantitative research and data analysis roles.",
    ),
    (
        "react",
        "full-stack web development",
        "React, Next.js, TypeScript, and Node.js experience supports full-stack web roles.",
    ),
    (
        "tutoring",
        "tutoring and mentoring",
        "Teaching at Praise Chapel Model School and mentoring junior agents as Technical Lead support training/tutoring roles.",
    ),
    (
        "documentation",
        "technical documentation",
        "Documenting technical decisions in READMEs and project write-ups transfers to technical documentation.",
    ),
]

_ACTIVE_STATUSES = {"cv_stated", "user_confirmed"}

_DOMAIN_STOPWORDS: set[str] = {
    "with", "that", "this", "from", "have", "will", "your", "their", "work", "working",
    "team", "teams", "role", "roles", "experience", "years", "year", "using", "used",
    "build", "built", "develop", "developed", "development", "maintain", "maintaining",
    "project", "projects", "decisions", "decision", "tools", "tool", "workflows",
    "workflow", "custom", "company", "remote", "including", "across", "strong",
    "ability", "skills", "skill", "knowledge", "design", "designing", "create",
    "creating", "manage", "managing", "review", "ensure", "write", "writing",
    "support", "supporting", "product", "products", "managers", "interfaces",
    "solutions", "solution", "services", "service", "controls", "control", "flexible",
    "schedule", "benefits", "growing", "collaborate", "deliver", "perform", "provide",
    "required", "requirements", "preferred", "qualifications", "responsibilities",
    "senior", "junior", "associate", "lead", "staff", "principal", "engineer",
    "engineering", "systems", "system", "platform", "technical", "data", "analysis",
    "research", "model", "models", "centered", "mobile", "polished", "others",
    "clearly", "concise", "short", "clear", "notes", "detailed", "instructions",
    "business", "operations", "launch", "presence", "against", "professional",
    "standards", "standard", "realistic", "wrong", "answers", "combine", "combining",
}


def _stem_token(tok: str) -> str:
    if len(tok) <= 4:
        return tok
    for suffix in ("ment", "ness", "ing", "ion", "ers", "ied", "ed", "es", "s"):
        if tok.endswith(suffix) and len(tok) - len(suffix) >= 4:
            tok = tok[: -len(suffix)]
            break
    if tok.endswith("e") and len(tok) >= 6:
        tok = tok[:-1]
    return tok


def _domain_tokens(text: str) -> set[str]:
    return {
        _stem_token(t)
        for t in re.findall(r"[a-z0-9]{4,}", (text or "").lower())
        if t not in _DOMAIN_STOPWORDS
    }


@dataclass
class DeterministicMatchEvaluation:
    overall_score: float
    match_category: MatchCategory
    confidence: ConfidenceLevel
    component_scores: dict[str, float]
    strengths: list[str]
    relevant_experience: list[str]
    relevant_education: list[str]
    transferable_skills: list[TransferableSkillItem]
    missing_required_skills: list[str]
    missing_preferred_skills: list[str]
    potential_concerns: list[str]
    eligibility_summary: dict[str, object]
    explanation: str
    skill_classifications: dict[str, tuple[str, str | None]]
    extraction_state: str
    extraction_diagnostics: ExtractionDiagnostics


def _score_band(score: float) -> MatchCategory:
    if score >= 85:
        return MatchCategory.EXCELLENT
    if score >= 70:
        return MatchCategory.STRONG
    if score >= 55:
        return MatchCategory.MODERATE
    if score >= 40:
        return MatchCategory.WEAK
    return MatchCategory.POOR


def _profile_active_skills(profile: CareerProfileModel) -> dict[str, str]:
    """Return lowercased skill_name -> canonical display name for non-rejected skills."""
    result: dict[str, str] = {}
    for sk in profile.skills:
        if sk.verification_status in _ACTIVE_STATUSES:
            result[sk.name.lower().strip()] = f"{sk.name} ({sk.verification_status})"
    for proj in profile.projects:
        if proj.verification_status in _ACTIVE_STATUSES:
            for tech in proj.technologies or []:
                result.setdefault(tech.lower().strip(), f"{tech} (project: {proj.name})")
    return result


def _match_single_requirement(
    req: str,
    active_skills: dict[str, str],
    profile: CareerProfileModel,
) -> tuple[str, str | None, str | None]:
    """Return ``(classification, profile_evidence, transferable_rationale)``."""
    req_lc = req.lower().strip()

    # Unconfirmed professional licence check
    if "licence" in req_lc or "license" in req_lc or "registration" in req_lc:
        has_cert = any(
            c.verification_status in _ACTIVE_STATUSES and "medical" in c.name.lower()
            for c in profile.certifications
        )
        if has_cert:
            return "confirmed_strength", "Confirmed Medical Laboratory licence/certification", None
        return (
            "needs_confirmation",
            "LAUTECH Medical Laboratory Science education is documented, but professional registration/licence is unconfirmed.",
            None,
        )

    # Exact or direct substring match against documented profile skills
    for sk_lc, evidence in active_skills.items():
        if req_lc == sk_lc or (len(req_lc) >= 4 and req_lc in sk_lc) or (len(sk_lc) >= 4 and sk_lc in req_lc):
            return "confirmed_strength", evidence, None

    # Transferable rules (partial credit only, with rationale)
    for prof_key, job_key, rationale in TRANSFERABLE_RULES:
        if job_key in req_lc or req_lc in job_key:
            if prof_key in active_skills:
                return "transferable_skill", active_skills[prof_key], rationale

    # Partial overlap check on non-generic domain words
    req_tokens = _domain_tokens(req_lc)
    if req_tokens:
        for sk_lc, evidence in active_skills.items():
            sk_tokens = set(re.findall(r"[a-z0-9]+", sk_lc))
            if req_tokens & sk_tokens:
                return (
                    "partially_supported",
                    evidence,
                    f"Related background in {evidence}, though exact requirement '{req}' is not explicitly documented.",
                )

    return "missing_skill", None, None


def evaluate_match_deterministic(
    *,
    job: JobOpportunityModel,
    profile: CareerProfileModel,
    requirements: ExtractedJobRequirements,
    extraction_mode: str = "deterministic_fallback",
) -> DeterministicMatchEvaluation:
    """Compute transparent component scores and separate eligibility summary."""
    active_skills = _profile_active_skills(profile)
    desc_text = (job.description_raw or job.description_normalized or "").strip()

    diagnostics = assess_extraction_diagnostics(
        title=job.title,
        description=desc_text,
        requirements=requirements,
        extraction_mode=extraction_mode,
    )

    strengths: list[str] = []
    transferable_skills: list[TransferableSkillItem] = []
    missing_required: list[str] = []
    missing_preferred: list[str] = []
    potential_concerns: list[str] = []
    skill_classifications: dict[str, tuple[str, str | None]] = {}

    # 1. Required & relevant skills (30 pts)
    req_list = requirements.required_skills
    confirmed_req_count = 0
    if req_list:
        req_credit = 0.0
        for req in req_list:
            cls, evidence, rationale = _match_single_requirement(req, active_skills, profile)
            skill_classifications[req] = (cls, evidence)
            if cls == "confirmed_strength":
                req_credit += 1.0
                confirmed_req_count += 1
                strengths.append(f"{req}: documented in profile ({evidence})")
            elif cls == "transferable_skill":
                req_credit += 0.55
                transferable_skills.append(
                    TransferableSkillItem(
                        profile_evidence=evidence or "Profile skill",
                        job_requirement=req,
                        rationale=rationale or "Related experience in profile.",
                    )
                )
            elif cls == "partially_supported":
                req_credit += 0.35
                transferable_skills.append(
                    TransferableSkillItem(
                        profile_evidence=evidence or "Profile skill",
                        job_requirement=req,
                        rationale=rationale or "Partial conceptual overlap only.",
                    )
                )
            elif cls == "needs_confirmation":
                req_credit += 0.20
                missing_required.append(f"{req} (unconfirmed)")
                potential_concerns.append(evidence or f"{req} requires user confirmation.")
            else:
                missing_required.append(req)
        raw_req_ratio = req_credit / len(req_list)
    else:
        raw_req_ratio = 0.0
        potential_concerns.append(
            "No explicit required skills were extracted from this posting; required skill alignment cannot be verified."
        )

    # Separate genuine multi-skill profile fit from sparse/out-of-profile extraction noise
    has_substantial_confirmed_fit = (
        confirmed_req_count >= 3
        and raw_req_ratio >= 0.45
        and not diagnostics.unrecognized_domain_mismatch
    )

    if diagnostics.extraction_state == "evaluated_with_requirements":
        coverage_multiplier = 1.0 if (diagnostics.extraction_coverage >= 0.65 or has_substantial_confirmed_fit) else max(0.60, diagnostics.extraction_coverage)
    elif diagnostics.extraction_state == "unreliably_extracted":
        coverage_multiplier = 0.90 if has_substantial_confirmed_fit else max(0.15, diagnostics.extraction_coverage)
    else:
        coverage_multiplier = 0.0

    skills_score = (
        round(SCORE_WEIGHTS["required_skills"] * raw_req_ratio * coverage_multiplier, 1)
        if req_list
        else 0.0
    )

    # 2. Preferred qualifications (10 pts) — NEVER default empty preferred list to full credit
    pref_list = requirements.preferred_skills
    if pref_list:
        pref_credit = 0.0
        for pref in pref_list:
            cls, evidence, rationale = _match_single_requirement(pref, active_skills, profile)
            skill_classifications.setdefault(pref, (cls, evidence))
            if cls == "confirmed_strength":
                pref_credit += 1.0
                strengths.append(f"Preferred: {pref} ({evidence})")
            elif cls in {"transferable_skill", "partially_supported"}:
                pref_credit += 0.5
                transferable_skills.append(
                    TransferableSkillItem(
                        profile_evidence=evidence or "Profile skill",
                        job_requirement=pref,
                        rationale=rationale or "Related preferred qualification.",
                    )
                )
            else:
                missing_preferred.append(pref)
        pref_score = round(
            SCORE_WEIGHTS["preferred_qualifications"] * (pref_credit / len(pref_list)) * coverage_multiplier,
            1,
        )
    else:
        pref_score = 0.0

    # Domain alignment helpers (precision-focused so non-engineering roles don't falsely match "web")
    title_and_head = f"{job.title} {desc_text[:1500]}"
    is_ai_eval_role = bool(
        re.search(
            r"\b(ai\s+(?:output\s+)?evaluat\w*|annotat\w*|data\s+labell\w*|rlhf|prompt\w*|search\s+quality|model\s+trainer)\b",
            title_and_head,
            re.IGNORECASE,
        )
    )
    is_med_role = bool(
        re.search(
            r"\b(medical\s+laborator\w*|clinical\s+research|biomedical|pathology|medical\s+scientist)\b",
            title_and_head,
            re.IGNORECASE,
        )
    )
    is_web_role = bool(
        not diagnostics.unrecognized_domain_mismatch
        and re.search(
            r"\b(full[- ]?stack|frontend|front[- ]?end|web\s+developer|web\s+engineer\w*|web\s+application|react(?:\.js)?|next\.?js|typescript|javascript|node\.?js)\b",
            title_and_head,
            re.IGNORECASE,
        )
    )

    # 3. Relevant experience (25 pts) + Seniority alignment (10 pts)
    relevant_experience: list[str] = []
    exp_text_tokens = _domain_tokens(f"{job.title} {desc_text[:2500]}")
    for exp in profile.experiences:
        if exp.verification_status == "rejected":
            continue
        blob = f"{exp.role_title} {exp.organization} {exp.description} {' '.join(exp.responsibilities or [])}"
        overlap = len(_domain_tokens(blob) & exp_text_tokens)
        if overlap >= 3:
            date_note = (
                f"{exp.start_date} - {exp.end_date or ('Present' if exp.is_current else 'unspecified')}"
                if exp.start_date
                else "dates unconfirmed in CV"
            )
            relevant_experience.append(f"{exp.role_title} ({exp.organization}; {date_note})")
    for proj in profile.projects:
        if proj.verification_status == "rejected":
            continue
        blob = f"{proj.name} {proj.description} {' '.join(proj.technologies or [])}"
        if len(_domain_tokens(blob) & exp_text_tokens) >= 2:
            relevant_experience.append(f"Project: {proj.name}")

    if is_ai_eval_role:
        relevant_experience.append(
            "CV AI Evaluation & Annotation summary (multi-turn prompting, output rating, image/audio/video annotation)"
        )
    if is_med_role and "clinical research" in active_skills:
        relevant_experience.append(
            "CV Medical Laboratory & Clinical Research analytics background (SPSS, GraphPad, LAUTECH 2020-2025)"
        )

    if relevant_experience:
        base_exp_ratio = min(1.0, (len(relevant_experience) * 0.30) + (0.20 * raw_req_ratio))
        if (is_ai_eval_role or is_med_role) and confirmed_req_count >= 2:
            base_exp_ratio = max(base_exp_ratio, min(0.90, 0.72 * raw_req_ratio))
        elif is_web_role and len(relevant_experience) >= 2 and confirmed_req_count >= 3:
            base_exp_ratio = max(base_exp_ratio, min(0.95, 0.85 * raw_req_ratio))
    else:
        base_exp_ratio = 0.0

    # Gate experience score by domain mismatch or low-overlap partial extraction
    if diagnostics.unrecognized_domain_mismatch:
        base_exp_ratio = min(base_exp_ratio, 0.20)
    elif diagnostics.extraction_state != "evaluated_with_requirements" and not has_substantial_confirmed_fit:
        base_exp_ratio = min(base_exp_ratio, max(0.15, coverage_multiplier))

    # Seniority & years-of-experience realism check
    senior_ml_or_heavy = bool(
        re.search(
            r"\b(senior|staff|principal|lead\s+ml|5\+\s*years|7\+\s*years|8\+\s*years)\b",
            f"{job.title} {requirements.required_experience or ''}",
            re.IGNORECASE,
        )
    )
    years_match = re.search(r"(\d+)\+?\s*years", requirements.required_experience or "", re.IGNORECASE)
    years_needed = int(years_match.group(1)) if years_match else 0

    if senior_ml_or_heavy or years_needed >= 5:
        seniority_score = 3.0
        base_exp_ratio = min(base_exp_ratio, 0.45)
        potential_concerns.append(
            f"Role expects senior/extensive experience ({requirements.required_experience or requirements.seniority_level}); "
            "multiple CV roles lack confirmed start/end dates so total verified years cannot be overstated."
        )
    elif (diagnostics.extraction_state in {"no_requirements_found", "unreliably_extracted"} and not has_substantial_confirmed_fit) or diagnostics.unrecognized_domain_mismatch:
        seniority_score = 3.5 if raw_req_ratio > 0 else 2.0
    elif diagnostics.extraction_state == "unreliably_extracted" and has_substantial_confirmed_fit:
        seniority_score = 7.0
    elif requirements.seniority_level in {"mid", "mid-level"} or years_needed >= 3:
        seniority_score = 7.0
    else:
        seniority_score = 9.0

    exp_score = round(SCORE_WEIGHTS["relevant_experience"] * base_exp_ratio, 1)

    # 4. Responsibilities alignment (15 pts)
    resp_items = requirements.responsibilities
    if resp_items:
        profile_resp_blob = " ".join(
            [
                profile.summary,
                *[r for e in profile.experiences for r in (e.responsibilities or [])],
                *[p.description for p in profile.projects],
                *active_skills.keys(),
            ]
        )
        prof_resp_tokens = _domain_tokens(profile_resp_blob)
        matched_resp = 0
        for resp in resp_items:
            rtokens = _domain_tokens(resp)
            overlap_tokens = rtokens & prof_resp_tokens
            if rtokens and len(overlap_tokens) >= 2 and (len(overlap_tokens) / len(rtokens)) >= 0.30:
                matched_resp += 1
        resp_score = round(
            SCORE_WEIGHTS["responsibilities"] * (matched_resp / len(resp_items)) * max(0.35, coverage_multiplier),
            1,
        )
    else:
        resp_score = 0.0

    # 5. Education & domain knowledge (10 pts)
    relevant_education: list[str] = []
    edu_score = 2.0 if diagnostics.extraction_state == "evaluated_with_requirements" else 1.0

    for edu in profile.education:
        if edu.verification_status == "rejected":
            continue
        deg_lc = edu.degree_or_program.lower()
        if is_med_role and "medical" in deg_lc:
            relevant_education.append(f"{edu.degree_or_program} — {edu.institution} ({edu.start_year}-{edu.end_year})")
            edu_score = 9.0
        elif is_web_role and "web" in deg_lc:
            relevant_education.append(f"{edu.degree_or_program} — {edu.institution} ({edu.start_year}-{edu.end_year})")
            edu_score = max(edu_score, 8.5)
    if is_ai_eval_role:
        edu_score = max(edu_score, 8.5)
        if not relevant_education:
            relevant_education.append(
                "Medical Laboratory Science (LAUTECH) & Web Developer (SQI) support analytical/technical evaluation."
            )

    if is_med_role and not profile.certifications:
        potential_concerns.append(
            "Medical/clinical role: LAUTECH Medical Laboratory Science education is documented, "
            "but professional licence/registration status is unconfirmed."
        )

    component_scores = {
        "required_skills": skills_score,
        "relevant_experience": exp_score,
        "responsibilities": resp_score,
        "education_domain": round(edu_score, 1),
        "seniority_alignment": round(seniority_score, 1),
        "preferred_qualifications": pref_score,
    }
    raw_total = round(min(100.0, sum(component_scores.values())), 1)

    # Confidence reflects extraction certainty; suitability caps distinguish sparse noise vs real skill fit
    if (
        len(desc_text) < 120
        or diagnostics.extraction_state in {"no_requirements_found", "unreliably_extracted"}
        or not req_list
    ):
        confidence = ConfidenceLevel.LOW
    elif len(req_list) >= 3 and len(desc_text) >= 250 and diagnostics.extraction_coverage >= 0.65 and not diagnostics.unrecognized_domain_mismatch:
        confidence = ConfidenceLevel.HIGH
    else:
        confidence = ConfidenceLevel.MEDIUM

    overall_score = raw_total
    if diagnostics.unrecognized_domain_mismatch or not req_list:
        overall_score = min(overall_score, 42.0)
    elif confidence == ConfidenceLevel.LOW:
        if has_substantial_confirmed_fit:
            # Strong documented overlap with incomplete extraction: prevent excellent (>=85), keep honest fit
            overall_score = min(overall_score, 76.0)
        else:
            overall_score = min(overall_score, 42.0)
    elif confidence == ConfidenceLevel.MEDIUM and diagnostics.extraction_coverage < 0.70 and not has_substantial_confirmed_fit:
        overall_score = min(overall_score, 68.0)
    overall_score = round(overall_score, 1)

    # Surface extraction uncertainty in concerns
    if diagnostics.extraction_state == "no_requirements_found":
        potential_concerns.append(
            "Extraction uncertainty: no explicit skill requirements could be identified; score is capped to avoid overstating suitability."
        )
    elif diagnostics.extraction_state == "unreliably_extracted":
        terms_preview = ", ".join(diagnostics.unrecognized_terms[:5])
        extra = f" (unverified terms: {terms_preview})" if terms_preview else ""
        if has_substantial_confirmed_fit:
            potential_concerns.append(
                f"Partial extraction caveat: {confirmed_req_count}/{len(req_list)} identified skills matched cleanly, "
                f"but {diagnostics.unmapped_requirement_cues} additional cue(s){extra} could not be verified deterministically."
            )
        else:
            potential_concerns.append(
                f"Extraction uncertainty: only {diagnostics.recognized_count} skill(s) recognized vs "
                f"{diagnostics.unmapped_requirement_cues} unmapped cue(s){extra}; score is capped at low confidence."
            )
    if diagnostics.unrecognized_domain_mismatch:
        potential_concerns.append(
            f"Primary role specialty ({diagnostics.unrecognized_domain_mismatch}) does not align with verified CV specializations."
        )

    # Separate eligibility & liveness summary (never overrides or inflates professional match score)
    is_closed_or_expired = (not job.is_active) or (job.application_availability == "closed_verified")
    eligibility_summary: dict[str, object] = {
        "country_eligibility_status": job.country_eligibility_status,
        "source_claimed_eligibility": job.source_claimed_eligibility,
        "work_authorization_status": job.work_authorization_status,
        "work_auth_requirements": job.work_auth_requirements,
        "eligibility_evidence": job.eligibility_evidence,
        "application_availability": job.application_availability,
        "is_active": job.is_active,
        "accessible_to_apply": (
            job.country_eligibility_status == "explicitly_eligible"
            and not is_closed_or_expired
        ),
    }

    if is_closed_or_expired:
        potential_concerns.append(
            f"Application closed or expired (availability={job.application_availability}, active={job.is_active}); not actionable for applying."
        )
    if job.country_eligibility_status == "excluded":
        potential_concerns.append(
            f"Country eligibility excluded: {job.eligibility_evidence}"
        )
    elif job.country_eligibility_status == "source_claimed_global":
        potential_concerns.append(
            "Source claims worldwide eligibility, but employer/payroll country eligibility is not independently verified."
        )

    # Clear grounded explanation distinguishing extraction state & missing evidence
    cat = _score_band(overall_score)
    parts = [f"Scored {overall_score}/100 ({cat.value.replace('_', ' ')}, confidence: {confidence.value})."]
    if diagnostics.extraction_state == "no_requirements_found":
        parts.append("No explicit skill requirements were found in this posting; suitability remains unverified.")
    elif diagnostics.extraction_state == "unreliably_extracted" and has_substantial_confirmed_fit:
        parts.append(
            f"Strong documented skill overlap (matched {confirmed_req_count} of {len(req_list)} identified requirements), "
            f"but some requirements could not be verified deterministically ({diagnostics.unmapped_requirement_cues} unmapped cue(s); "
            f"extraction coverage {int(diagnostics.extraction_coverage * 100)}%)."
        )
        if missing_required:
            parts.append(f"Missing or unconfirmed required items: {', '.join(missing_required[:4])}.")
    elif diagnostics.extraction_state == "unreliably_extracted":
        parts.append(
            f"Requirements could not be reliably extracted in full (recognized {diagnostics.recognized_count} skill(s) "
            f"with {diagnostics.unmapped_requirement_cues} unmapped cue(s); extraction coverage {int(diagnostics.extraction_coverage * 100)}%)."
        )
    else:
        if strengths:
            parts.append(f"Matched {len(strengths)} documented qualification(s) (confirmed={confirmed_req_count}).")
        if transferable_skills:
            parts.append(f"Identified {len(transferable_skills)} transferable skill connection(s) with partial credit.")
        if missing_required:
            parts.append(f"Missing or unconfirmed required items: {', '.join(missing_required[:4])}.")
    if not pref_list:
        parts.append("No preferred skills stated (0/10 preferred points awarded).")
    if job.country_eligibility_status != "explicitly_eligible":
        parts.append(f"Application eligibility is {job.country_eligibility_status} (assessed separately from skill fit).")

    return DeterministicMatchEvaluation(
        overall_score=overall_score,
        match_category=cat,
        confidence=confidence,
        component_scores=component_scores,
        strengths=strengths,
        relevant_experience=list(dict.fromkeys(relevant_experience)),
        relevant_education=list(dict.fromkeys(relevant_education)),
        transferable_skills=transferable_skills,
        missing_required_skills=missing_required,
        missing_preferred_skills=missing_preferred,
        potential_concerns=list(dict.fromkeys(potential_concerns)),
        eligibility_summary=eligibility_summary,
        explanation=" ".join(parts),
        skill_classifications=skill_classifications,
        extraction_state=diagnostics.extraction_state,
        extraction_diagnostics=diagnostics,
    )
