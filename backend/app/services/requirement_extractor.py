"""Deterministic and optional-AI job requirement extraction with DB caching."""

from __future__ import annotations

import hashlib
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.matching_agent import MatchingAgent
from app.models.job import JobOpportunityModel
from app.models.matching import JobRequirementExtractionModel
from app.schemas.matching import ExtractedJobRequirements

_SKILL_CATALOG: list[tuple[str, re.Pattern[str]]] = [
    ("Multi-turn prompting", re.compile(r"\bmulti[- ]?turn\s+(?:prompt\w*|conversat\w*)\b", re.IGNORECASE)),
    ("Prompt writing", re.compile(r"\b(prompt\s+writ\w*|prompt\s+engineer\w*|writing\s+realistic\s+prompts)\b", re.IGNORECASE)),
    ("AI output evaluation", re.compile(r"\b(ai\s+output\s+evaluat\w*|llm\s+(?:response\s+)?evaluat\w*|model\s+evaluat\w*|ai\s+evaluat\w*|rat(?:ing|e)\s+(?:ai|model)\s+(?:output|response)\w*)\b", re.IGNORECASE)),
    ("RLHF", re.compile(r"\b(rlhf|human\s+feedback)\b", re.IGNORECASE)),
    ("Image data annotation", re.compile(r"\b(image\s+(?:data\s+)?annotat\w*|image\s+labell?ing)\b", re.IGNORECASE)),
    ("Audio annotation", re.compile(r"\b(audio\s+(?:data\s+)?annotat\w*|audio\s+labell?ing)\b", re.IGNORECASE)),
    ("Video annotation", re.compile(r"\b(video\s+(?:caption\s+)?(?:review|annotat\w*|labell?ing)|egocentric\s+video)\b", re.IGNORECASE)),
    ("Data labelling", re.compile(r"\b(data\s+labell?ing|data\s+annotat\w*)\b", re.IGNORECASE)),
    ("Search quality evaluation", re.compile(r"\b(search\s+quality\s+(?:evaluat\w*|rat\w*)|webpage\s+relevance)\b", re.IGNORECASE)),
    ("Quality assurance", re.compile(r"\b(quality\s+assurance|qa\b|quality\s+control|guideline\s+adherence)\b", re.IGNORECASE)),
    ("Fact-checking", re.compile(r"\bfact[- ]?check\w*\b", re.IGNORECASE)),
    ("Label Studio", re.compile(r"\blabel\s+studio\b", re.IGNORECASE)),
    ("CVAT", re.compile(r"\bcvat\b", re.IGNORECASE)),
    ("Labelbox", re.compile(r"\blabelbox\b", re.IGNORECASE)),
    ("Audacity", re.compile(r"\baudacity\b", re.IGNORECASE)),
    ("Python", re.compile(r"\bpython\b", re.IGNORECASE)),
    ("JavaScript", re.compile(r"\bjavascript\b", re.IGNORECASE)),
    ("TypeScript", re.compile(r"\btypescript\b", re.IGNORECASE)),
    ("React", re.compile(r"\breact(?:\.js)?\b", re.IGNORECASE)),
    ("Next.js", re.compile(r"\bnext\.?js\b", re.IGNORECASE)),
    ("Node.js", re.compile(r"\bnode\.?js\b", re.IGNORECASE)),
    ("FastAPI", re.compile(r"\bfastapi\b", re.IGNORECASE)),
    ("Django", re.compile(r"\bdjango\b", re.IGNORECASE)),
    ("Flask", re.compile(r"\bflask\b", re.IGNORECASE)),
    ("PostgreSQL", re.compile(r"\bpostgres(?:ql)?\b", re.IGNORECASE)),
    ("SQLite", re.compile(r"\bsqlite\b", re.IGNORECASE)),
    ("SQL", re.compile(r"\bsql\b", re.IGNORECASE)),
    ("Docker", re.compile(r"\bdocker\b", re.IGNORECASE)),
    ("Kubernetes", re.compile(r"\bkubernetes\b|\bk8s\b", re.IGNORECASE)),
    ("AWS", re.compile(r"\baws\b|\bamazon\s+web\s+services\b", re.IGNORECASE)),
    ("Git", re.compile(r"\bgit\b", re.IGNORECASE)),
    ("Vercel", re.compile(r"\bvercel\b", re.IGNORECASE)),
    ("Web3", re.compile(r"\bweb3\b|\bblockchain\b|\bevm\b", re.IGNORECASE)),
    ("PyTorch", re.compile(r"\bpytorch\b", re.IGNORECASE)),
    ("TensorFlow", re.compile(r"\btensorflow\b", re.IGNORECASE)),
    ("Machine Learning", re.compile(r"\b(machine\s+learning|model\s+training|mlops)\b", re.IGNORECASE)),
    ("SPSS", re.compile(r"\bspss\b", re.IGNORECASE)),
    ("GraphPad", re.compile(r"\bgraphpad\b", re.IGNORECASE)),
    ("Statistical analysis", re.compile(r"\bstatistical\s+analysis\b", re.IGNORECASE)),
    ("Medical Laboratory Science", re.compile(r"\bmedical\s+laborator\w*\b", re.IGNORECASE)),
    ("Clinical research", re.compile(r"\b(clinical\s+research|biomedical\s+research|laboratory\s+research)\b", re.IGNORECASE)),
    ("Medical laboratory licence", re.compile(r"\b(licen[cs]ed\s+medical\s+lab\w*|mlscn|medical\s+laboratory\s+(?:licence|license|registration))\b", re.IGNORECASE)),
    ("Tutoring and mentoring", re.compile(r"\b(tutor\w*|mentor\w*|technical\s+train\w*)\b", re.IGNORECASE)),
    ("Technical documentation", re.compile(r"\b(technical\s+(?:writing|documentation)|documentation)\b", re.IGNORECASE)),
]

_PREFERRED_CONTEXT_RE = re.compile(
    r"\b(preferred|nice\s+to\s+have|bonus|plus|desirable|optional)\b",
    re.IGNORECASE,
)
_EXPERIENCE_RE = re.compile(
    r"(\d+\+?\s*(?:to\s+\d+\s*)?years?\s+(?:of\s+)?(?:[\w\s/-]{0,40})?experience)",
    re.IGNORECASE,
)
_EDUCATION_RE = re.compile(
    r"((?:bachelor'?s|master'?s|phd|b\.?sc|m\.?sc|degree)\s+(?:in\s+)?[A-Za-z ,/&-]{2,60})",
    re.IGNORECASE,
)
_SENIORITY_RE = re.compile(
    r"\b(principal|staff|senior|sr\.?|lead|mid[- ]?level|junior|jr\.?|entry[- ]?level|intern)\b",
    re.IGNORECASE,
)


def compute_job_content_hash(job: JobOpportunityModel) -> str:
    """Compute a stable SHA-256 hash over the job fields affecting matching."""
    payload = "|".join(
        [
            job.title or "",
            job.location_raw or "",
            job.description_raw or job.description_normalized or "",
            job.country_eligibility_status or "",
            job.work_authorization_status or "",
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def extract_requirements_deterministic(
    *, title: str, location: str, description: str
) -> ExtractedJobRequirements:
    """Extract structured skills, experience, education, and responsibilities without AI."""
    full_text = f"{title}\n{description}".strip()
    lines = [ln.strip(" -*\t") for ln in re.split(r"[\n\r]+|(?<=[.!?])\s+", full_text) if ln.strip()]

    required_skills: list[str] = []
    preferred_skills: list[str] = []

    in_preferred_section = False
    for line in lines:
        lower = line.lower()
        if any(hdr in lower for hdr in ("preferred qualifications", "nice to have", "bonus skills", "desirable:")):
            in_preferred_section = True
        elif any(hdr in lower for hdr in ("required qualifications", "requirements:", "must have", "what you bring")):
            in_preferred_section = False

        is_pref_line = in_preferred_section or bool(_PREFERRED_CONTEXT_RE.search(line))
        for skill_name, pattern in _SKILL_CATALOG:
            if pattern.search(line):
                if is_pref_line and skill_name not in required_skills:
                    if skill_name not in preferred_skills:
                        preferred_skills.append(skill_name)
                else:
                    if skill_name not in required_skills:
                        required_skills.append(skill_name)
                        if skill_name in preferred_skills:
                            preferred_skills.remove(skill_name)

    responsibilities = [
        ln
        for ln in re.split(r"[\n\r]+", description or "")
        if ln.strip().startswith(("-", "*", "•")) and len(ln.strip()) > 12
    ][:8]
    if not responsibilities:
        responsibilities = [
            ln
            for ln in lines
            if any(
                verb in ln.lower()
                for verb in ("evaluate", "annotate", "build", "develop", "analyze", "review", "maintain", "lead", "collaborate")
            )
        ][:5]

    exp_match = _EXPERIENCE_RE.search(full_text)
    edu_match = _EDUCATION_RE.search(full_text)
    sen_match = _SENIORITY_RE.search(title) or _SENIORITY_RE.search(full_text[:600])

    domains: list[str] = []
    for dom, pat in (
        ("AI evaluation & annotation", re.compile(r"\b(ai|llm|annotat|rlhf|prompt)\b", re.IGNORECASE)),
        ("Software & web engineering", re.compile(r"\b(software|web|frontend|backend|full[- ]?stack|api)\b", re.IGNORECASE)),
        ("Medical & clinical research", re.compile(r"\b(medical|clinical|laboratory|biomedical|healthcare)\b", re.IGNORECASE)),
        ("Data & statistical research", re.compile(r"\b(data\s+analy|statistic|research|machine\s+learning)\b", re.IGNORECASE)),
    ):
        if pat.search(full_text):
            domains.append(dom)

    arrangement = None
    if re.search(r"\bremote\b", f"{location} {full_text[:400]}", re.IGNORECASE):
        arrangement = "remote"
    elif re.search(r"\bhybrid\b", f"{location} {full_text[:400]}", re.IGNORECASE):
        arrangement = "hybrid"
    elif re.search(r"\bon[- ]?site\b", f"{location} {full_text[:400]}", re.IGNORECASE):
        arrangement = "onsite"

    emp_type = None
    if m := re.search(r"\b(full[- ]?time|part[- ]?time|contract|freelance)\b", full_text[:1200], re.IGNORECASE):
        emp_type = m.group(1).lower()

    return ExtractedJobRequirements(
        required_skills=required_skills,
        preferred_skills=preferred_skills,
        responsibilities=responsibilities,
        required_experience=exp_match.group(1).strip() if exp_match else None,
        education_requirements=edu_match.group(1).strip() if edu_match else None,
        domain_knowledge=domains,
        employment_type=emp_type,
        working_arrangement=arrangement,
        seniority_level=sen_match.group(1).lower() if sen_match else None,
    )


def get_or_extract_requirements(
    session: Session,
    *,
    job: JobOpportunityModel,
    agent: MatchingAgent | None = None,
    force_refresh: bool = False,
) -> tuple[ExtractedJobRequirements, str, str | None, int, int, float]:
    """Return cached or freshly extracted requirements for ``job``."""
    content_hash = compute_job_content_hash(job)
    if not force_refresh:
        cached = session.execute(
            select(JobRequirementExtractionModel).where(
                JobRequirementExtractionModel.job_id == job.id,
                JobRequirementExtractionModel.job_content_hash == content_hash,
            )
        ).scalar_one_or_none()
        if cached is not None:
            return (
                ExtractedJobRequirements(
                    required_skills=list(cached.required_skills or []),
                    preferred_skills=list(cached.preferred_skills or []),
                    responsibilities=list(cached.responsibilities or []),
                    required_experience=cached.required_experience,
                    education_requirements=cached.education_requirements,
                    domain_knowledge=list(cached.domain_knowledge or []),
                    employment_type=cached.employment_type,
                    working_arrangement=cached.working_arrangement,
                    seniority_level=cached.seniority_level,
                ),
                cached.extraction_mode,
                cached.model_used,
                0,
                0,
                0.0,
            )

    det = extract_requirements_deterministic(
        title=job.title,
        location=job.location_raw,
        description=job.description_raw or job.description_normalized,
    )
    mode = "deterministic_fallback"
    model_used: str | None = None
    tokens_in = 0
    tokens_out = 0
    cost = 0.0

    desc_text = job.description_raw or job.description_normalized or ""
    if agent is not None and len(desc_text.strip()) >= 80:
        ai_res = agent.extract_requirements_ai(
            title=job.title, location=job.location_raw, description=desc_text
        )
        if ai_res is not None:
            ai_req, model_used, tokens_in, tokens_out, cost = ai_res
            # Merge deterministic skills with AI extraction so structured detections aren't lost
            req_merged = list(dict.fromkeys([*det.required_skills, *ai_req.required_skills]))
            pref_merged = [
                s
                for s in dict.fromkeys([*det.preferred_skills, *ai_req.preferred_skills])
                if s not in req_merged
            ]
            det = ExtractedJobRequirements(
                required_skills=req_merged,
                preferred_skills=pref_merged,
                responsibilities=ai_req.responsibilities or det.responsibilities,
                required_experience=ai_req.required_experience or det.required_experience,
                education_requirements=ai_req.education_requirements or det.education_requirements,
                domain_knowledge=list(dict.fromkeys([*det.domain_knowledge, *ai_req.domain_knowledge])),
                employment_type=ai_req.employment_type or det.employment_type,
                working_arrangement=ai_req.working_arrangement or det.working_arrangement,
                seniority_level=ai_req.seniority_level or det.seniority_level,
            )
            mode = "openai"

    existing_row = session.execute(
        select(JobRequirementExtractionModel).where(
            JobRequirementExtractionModel.job_id == job.id,
            JobRequirementExtractionModel.job_content_hash == content_hash,
        )
    ).scalar_one_or_none()
    if existing_row is None:
        existing_row = JobRequirementExtractionModel(
            job_id=job.id,
            job_content_hash=content_hash,
        )
        session.add(existing_row)

    existing_row.extraction_mode = mode
    existing_row.required_skills = det.required_skills
    existing_row.preferred_skills = det.preferred_skills
    existing_row.responsibilities = det.responsibilities
    existing_row.required_experience = det.required_experience
    existing_row.education_requirements = det.education_requirements
    existing_row.domain_knowledge = det.domain_knowledge
    existing_row.employment_type = det.employment_type
    existing_row.working_arrangement = det.working_arrangement
    existing_row.seniority_level = det.seniority_level
    existing_row.model_used = model_used
    existing_row.tokens_in = tokens_in
    existing_row.tokens_out = tokens_out
    existing_row.estimated_cost_usd = cost
    session.flush()

    return det, mode, model_used, tokens_in, tokens_out, cost
