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

    # Partial overlap check on individual words (exclude overly generic words)
    req_tokens = {
        t
        for t in re.findall(r"[a-z0-9]+", req_lc)
        if len(t) >= 4 and t not in {"data", "with", "analysis", "engineering", "development", "research", "model"}
    }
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
) -> DeterministicMatchEvaluation:
    """Compute transparent component scores and separate eligibility summary."""
    active_skills = _profile_active_skills(profile)
    desc_text = (job.description_raw or job.description_normalized or "").strip()
    title_lc = (job.title or "").lower()

    strengths: list[str] = []
    transferable_skills: list[TransferableSkillItem] = []
    missing_required: list[str] = []
    missing_preferred: list[str] = []
    potential_concerns: list[str] = []
    skill_classifications: dict[str, tuple[str, str | None]] = {}

    # 1. Required & relevant skills (30 pts)
    req_list = requirements.required_skills
    if req_list:
        req_credit = 0.0
        for req in req_list:
            cls, evidence, rationale = _match_single_requirement(req, active_skills, profile)
            skill_classifications[req] = (cls, evidence)
            if cls == "confirmed_strength":
                req_credit += 1.0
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
        skills_score = round(SCORE_WEIGHTS["required_skills"] * (req_credit / len(req_list)), 1)
    else:
        # Thin posting with no concrete skills extracted -> low speculative score
        skills_score = 9.0
        potential_concerns.append("Job description provides few explicit skill requirements; score confidence is reduced.")

    # 2. Preferred qualifications (10 pts)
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
        pref_score = round(SCORE_WEIGHTS["preferred_qualifications"] * (pref_credit / len(pref_list)), 1)
    else:
        # Proportional neutral credit when no preferred skills are specified
        pref_ratio = skills_score / SCORE_WEIGHTS["required_skills"]
        pref_score = round(SCORE_WEIGHTS["preferred_qualifications"] * pref_ratio, 1)

    # 3. Relevant experience (25 pts) + Seniority alignment (10 pts)
    relevant_experience: list[str] = []
    exp_score = 0.0
    exp_text_tokens = set(re.findall(r"[a-z0-9]{4,}", f"{job.title} {desc_text[:2500]}".lower()))
    for exp in profile.experiences:
        if exp.verification_status == "rejected":
            continue
        blob = f"{exp.role_title} {exp.organization} {exp.description} {' '.join(exp.responsibilities or [])}".lower()
        exp_tokens = set(re.findall(r"[a-z0-9]{4,}", blob))
        overlap = len(exp_tokens & exp_text_tokens)
        if overlap >= 3:
            date_note = f"{exp.start_date} - {exp.end_date or ('Present' if exp.is_current else 'unspecified')}" if exp.start_date else "dates unconfirmed in CV"
            relevant_experience.append(f"{exp.role_title} ({exp.organization}; {date_note})")
    for proj in profile.projects:
        if proj.verification_status == "rejected":
            continue
        blob = f"{proj.name} {proj.description} {' '.join(proj.technologies or [])}".lower()
        if len(set(re.findall(r"[a-z0-9]{4,}", blob)) & exp_text_tokens) >= 2:
            relevant_experience.append(f"Project: {proj.name}")

    # Check if AI evaluation/annotation summary directly matches role
    is_ai_eval_role = bool(
        re.search(r"\b(ai\s+evaluat|annotat|data\s+labell|rlhf|prompt|search\s+quality|model\s+trainer)\b", f"{job.title} {desc_text[:1500]}", re.IGNORECASE)
    )
    if is_ai_eval_role:
        relevant_experience.append("CV AI Evaluation & Annotation summary (multi-turn prompting, output rating, image/audio/video annotation)")

    base_exp_ratio = min(1.0, (len(relevant_experience) * 0.32) + (0.25 * (skills_score / 30.0)))

    # Seniority & years-of-experience realism check (prevents over-scoring Senior/Staff ML roles)
    senior_ml_or_heavy = bool(
        re.search(r"\b(senior|staff|principal|lead\s+ml|5\+\s*years|7\+\s*years|8\+\s*years)\b", f"{job.title} {requirements.required_experience or ''}", re.IGNORECASE)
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
                profile.summary.lower(),
                *[r.lower() for e in profile.experiences for r in (e.responsibilities or [])],
                *[p.description.lower() for p in profile.projects],
                *active_skills.keys(),
            ]
        )
        prof_resp_tokens = set(re.findall(r"[a-z0-9]{4,}", profile_resp_blob))
        matched_resp = 0
        for resp in resp_items:
            rtokens = set(re.findall(r"[a-z0-9]{4,}", resp.lower()))
            if rtokens and (len(rtokens & prof_resp_tokens) / len(rtokens)) >= 0.25:
                matched_resp += 1
        resp_score = round(SCORE_WEIGHTS["responsibilities"] * (matched_resp / len(resp_items)), 1)
    else:
        resp_score = round(SCORE_WEIGHTS["responsibilities"] * (skills_score / 30.0), 1)

    # 5. Education & domain knowledge (10 pts)
    relevant_education: list[str] = []
    edu_score = 4.0  # baseline for documented tertiary study
    is_med_role = bool(re.search(r"\b(medical|clinical|laboratory|biomedical|health|pathology)\b", f"{job.title} {desc_text[:1500]}", re.IGNORECASE))
    is_web_role = bool(re.search(r"\b(software|web|frontend|backend|full[- ]?stack|react|next|python|developer)\b", f"{job.title} {desc_text[:1500]}", re.IGNORECASE))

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
            relevant_education.append("Medical Laboratory Science (LAUTECH) & Web Developer (SQI) support analytical/technical evaluation.")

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
    overall_score = round(min(100.0, sum(component_scores.values())), 1)

    # Confidence drops on thin/vague postings
    if len(desc_text) < 120 or (not req_list and not pref_list):
        confidence = ConfidenceLevel.LOW
    elif len(req_list) >= 3 and len(desc_text) >= 250:
        confidence = ConfidenceLevel.HIGH
    else:
        confidence = ConfidenceLevel.MEDIUM

    # Separate eligibility summary (never overrides or inflates professional match score)
    eligibility_summary: dict[str, object] = {
        "country_eligibility_status": job.country_eligibility_status,
        "source_claimed_eligibility": job.source_claimed_eligibility,
        "work_authorization_status": job.work_authorization_status,
        "work_auth_requirements": job.work_auth_requirements,
        "eligibility_evidence": job.eligibility_evidence,
        "application_availability": job.application_availability,
        "accessible_to_apply": job.country_eligibility_status == "explicitly_eligible",
    }

    if job.country_eligibility_status == "excluded":
        potential_concerns.append(
            f"Country eligibility excluded: {job.eligibility_evidence}"
        )
    elif job.country_eligibility_status == "source_claimed_global":
        potential_concerns.append(
            "Source claims worldwide eligibility, but employer/payroll country eligibility is not independently verified."
        )

    # Concise grounded explanation
    cat = _score_band(overall_score)
    parts = [f"Scored {overall_score}/100 ({cat.value.replace('_', ' ')})."]
    if strengths:
        parts.append(f"Matched {len(strengths)} documented qualification(s).")
    if transferable_skills:
        parts.append(f"Identified {len(transferable_skills)} transferable skill connection(s) with partial credit.")
    if missing_required:
        parts.append(f"Missing or unconfirmed required items: {', '.join(missing_required[:4])}.")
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
    )
