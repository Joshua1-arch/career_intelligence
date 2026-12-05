"""Truthfulness & anti-fabrication verifier for Phase 4 tailored CV and cover letters."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.profile import CareerProfileModel

_ACTIVE_STATUSES = {"cv_stated", "user_confirmed"}

# Maps common terminology variants onto canonical verified CV skill keys (lowercase)
_SKILL_SYNONYMS: dict[str, str] = {
    "reactjs": "react",
    "react.js": "react",
    "nextjs": "next.js",
    "next": "next.js",
    "nodejs": "node.js",
    "node": "node.js",
    "ts": "typescript",
    "js": "javascript",
    "version control": "git",
    "git version control": "git",
    "ai evaluation": "ai output evaluation and rating",
    "ai output evaluation": "ai output evaluation and rating",
    "llm evaluation": "ai output evaluation and rating",
    "prompt engineering": "prompt writing",
    "prompting": "multi-turn prompting",
    "data labeling": "data labelling",
    "data annotation": "data labelling",
    "image annotation": "image data annotation",
    "audio data annotation": "audio annotation",
    "video captioning": "video caption review",
    "search quality evaluation": "webpage relevance evaluation",
    "qa": "quality assurance",
    "quality control": "quality assurance",
    "technical documentation": "documentation",
    "technical writing": "documentation",
    "statistical analysis": "statistical analysis (spss)",
    "clinical lab science": "medical laboratory science",
    "biomedical research": "clinical research",
    "blockchain": "web3",
    "full stack development": "full-stack web development",
    "full-stack development": "full-stack web development",
    "teaching": "tutoring",
}

_FORBIDDEN_INFERENCE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "Unconfirmed degree classification claimed",
        re.compile(r"\b(first[- ]class|second[- ]class\s+upper|2:1|summa\s+cum\s+laude|magna\s+cum\s+laude|gpa\s+of\s+\d)\b", re.IGNORECASE),
    ),
    (
        "Unconfirmed French fluency claimed",
        re.compile(r"\b(fluent\s+in\s+french|native\s+french|c1\s+french|c2\s+french|bilingual\s+in\s+french)\b", re.IGNORECASE),
    ),
    (
        "Unconfirmed medical registration/licence claimed",
        re.compile(r"\b(licensed\s+medical\s+laboratory\s+scientist|mlscn\s+licensed|registered\s+medical\s+scientist)\b", re.IGNORECASE),
    ),
    (
        "Unverified foreign work authorization claimed",
        re.compile(r"\b(authorized\s+to\s+work\s+in\s+the\s+united\s+states|us\s+citizen|green\s+card\s+holder|eu\s+work\s+permit)\b", re.IGNORECASE),
    ),
]


@dataclass
class TruthfulnessVerificationResult:
    passed: bool
    verified_skills: list[str]
    synonym_mappings: list[dict[str, str]]
    stripped_unverified_skills: list[str]
    warnings: list[str]


def _confirmed_active_skill_map(profile: CareerProfileModel) -> dict[str, str]:
    """Return lowercased skill_name -> canonical skill display name from verified profile."""
    mapping: dict[str, str] = {}
    for sk in profile.skills:
        if sk.verification_status in _ACTIVE_STATUSES:
            mapping[sk.name.lower().strip()] = sk.name
    for proj in profile.projects:
        if proj.verification_status in _ACTIVE_STATUSES:
            for tech in proj.technologies or []:
                mapping.setdefault(tech.lower().strip(), tech)
    return mapping


def verify_tailored_truthfulness(
    *,
    profile: CareerProfileModel,
    highlighted_skills: list[str],
    tailored_headline: str,
    tailored_summary: str,
    tailored_bullets: list[str],
    cover_letter: str,
    missing_required_skills: list[str],
) -> TruthfulnessVerificationResult:
    """Validate tailored text against verified profile facts, honoring synonym aliases."""
    active_map = _confirmed_active_skill_map(profile)
    verified_skills: list[str] = []
    synonym_mappings: list[dict[str, str]] = []
    stripped_skills: list[str] = []
    warnings: list[str] = []

    for candidate in highlighted_skills:
        clc = (candidate or "").lower().strip()
        if not clc:
            continue
        if clc in active_map:
            canonical = active_map[clc]
            if canonical not in verified_skills:
                verified_skills.append(canonical)
            continue

        # Check documented terminology alias before treating as unverified
        alias_target = _SKILL_SYNONYMS.get(clc)
        if alias_target and alias_target in active_map:
            canonical = active_map[alias_target]
            if canonical not in verified_skills:
                verified_skills.append(canonical)
            synonym_mappings.append({"requested": candidate, "canonical_evidence": canonical})
            continue

        matched_key = next(
            (k for k in active_map if (len(clc) >= 4 and clc in k) or (len(k) >= 4 and k in clc)),
            None,
        )
        if matched_key is not None:
            canonical = active_map[matched_key]
            if canonical not in verified_skills:
                verified_skills.append(canonical)
        else:
            stripped_skills.append(candidate)

    if stripped_skills:
        warnings.append(
            f"Stripped {len(stripped_skills)} unverified skill(s) not documented in profile: {', '.join(stripped_skills[:6])}."
        )

    full_text = "\n".join(
        [tailored_headline or "", tailored_summary or "", *(tailored_bullets or []), cover_letter or ""]
    )

    has_grade = any(e.grade_or_classification for e in profile.education)
    has_cert = any(c.verification_status in _ACTIVE_STATUSES for c in profile.certifications)
    french_prof = next((l.proficiency for l in profile.languages if "french" in l.language.lower()), None)
    has_foreign_auth = bool(profile.work_authorization_countries)

    for msg, pat in _FORBIDDEN_INFERENCE_PATTERNS:
        if pat.search(full_text):
            if "degree" in msg.lower() and has_grade:
                continue
            if "licence" in msg.lower() and has_cert:
                continue
            if "french" in msg.lower() and french_prof:
                continue
            if "foreign work" in msg.lower() and has_foreign_auth:
                continue
            warnings.append(f"Blocked unverified inference: {msg}.")

    cv_body = "\n".join([tailored_headline or "", tailored_summary or "", *(tailored_bullets or [])]).lower()
    for missing in missing_required_skills:
        clean_m = missing.replace("(unconfirmed)", "").strip().lower()
        if len(clean_m) < 3 or clean_m in active_map or (_SKILL_SYNONYMS.get(clean_m) in active_map):
            continue
        if re.search(rf"\b{re.escape(clean_m)}\b", cv_body):
            warnings.append(
                f"Tailored CV text references missing/unconfirmed requirement '{missing}'; verify wording does not claim prior mastery."
            )

    passed = not any(w.startswith("Blocked unverified inference:") for w in warnings)
    return TruthfulnessVerificationResult(
        passed=passed,
        verified_skills=verified_skills,
        synonym_mappings=synonym_mappings,
        stripped_unverified_skills=stripped_skills,
        warnings=warnings,
    )
