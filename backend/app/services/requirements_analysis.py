"""Unified Job Requirements Analysis, Match Explanation, and Application Destination."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.base import is_http_url
from app.models.job import JobOpportunityModel
from app.models.matching import MatchResultModel
from app.models.profile import CareerProfileModel, LearningPlanItemModel
from app.models.tailoring import ApplicationRecordModel, TailoredPackageModel
from app.services.match_scoring import evaluate_match_deterministic
from app.services.profile_service import ProfileService
from app.services.requirement_extractor import get_or_extract_requirements
from app.services.skills_gap import build_skills_gaps

_BOARD_DOMAINS = (
    "remotive.com",
    "remoteok.com",
    "myjobmag.com",
    "arbeitnow.com",
    "jobicy.com",
    "himalayas.app",
    "weworkremotely.com",
    "linkedin.com",
    "reddit.com",
    "x.com",
    "twitter.com",
    "facebook.com",
)

_SPECIAL_DOC_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Proposal / Project Pitch", re.compile(r"\b(proposal|project\s+pitch)\b", re.IGNORECASE)),
    ("Writing Sample", re.compile(r"\b(writing\s+sample|published\s+article|sample\s+work)\b", re.IGNORECASE)),
    ("Portfolio / GitHub", re.compile(r"\b(portfolio|github\s+profile|work\s+samples?)\b", re.IGNORECASE)),
    ("Academic Transcript / Degree Certificate", re.compile(r"\b(transcript|degree\s+certificate)\b", re.IGNORECASE)),
]


class SkillRequirementItem(BaseModel):
    skill: str
    requirement_type: str  # mandatory | preferred
    classification: str
    profile_evidence: str | None = None
    why_it_matters: str
    in_learning_plan: bool = False
    learning_plan_id: str | None = None
    learning_plan_status: str | None = None


class OtherRequirementItem(BaseModel):
    category: str  # education | certification | experience | location | work_authorization | document
    requirement: str
    requirement_type: str = "stated"
    status: str  # satisfied | needs_confirmation | gap | advisory
    detail: str = ""


class MatchExplanationOut(BaseModel):
    overall_score: float | None = None
    match_category: str | None = None
    suitability_summary: str
    satisfied_requirements: list[str] = Field(default_factory=list)
    missing_or_unverified_requirements: list[str] = Field(default_factory=list)
    unsatisfied_requirements: list[str] = Field(default_factory=list)
    location_and_work_auth_compatibility: str
    improvement_recommendations: list[str] = Field(default_factory=list)


class ApplicationDestinationOut(BaseModel):
    destination_type: str  # company_website | external_job_board | original_listing | unavailable
    destination_label: str
    primary_url: str | None = None
    application_url: str | None = None
    listing_url: str | None = None
    disclaimer: str = (
        "Clicking Apply opens the external destination in a new browser tab; it does not submit your application."
    )


class JobRequirementsAnalysisOut(BaseModel):
    job_id: str
    title: str
    company_name: str
    skills_i_have: list[SkillRequirementItem] = Field(default_factory=list)
    missing_or_unverified_skills: list[SkillRequirementItem] = Field(default_factory=list)
    other_requirements: list[OtherRequirementItem] = Field(default_factory=list)
    special_document_requirements: list[str] = Field(default_factory=list)
    match_explanation: MatchExplanationOut
    application_destination: ApplicationDestinationOut
    tailored_package_id: str | None = None
    tailored_package_status: str | None = None
    application_record_id: str | None = None
    application_status: str | None = None
    preparation_checklist: dict[str, bool] = Field(default_factory=dict)
    submission_reference: str | None = None


def build_application_destination(job: JobOpportunityModel) -> ApplicationDestinationOut:
    """Resolve verified application destination without ever inventing URLs."""
    app_url = job.application_url.strip() if job.application_url and is_http_url(job.application_url) else None
    list_url = job.listing_url.strip() if job.listing_url and is_http_url(job.listing_url) else None

    if app_url:
        host = urlparse(app_url).netloc.lower()
        is_board = any(bd in host for bd in _BOARD_DOMAINS)
        if is_board:
            return ApplicationDestinationOut(
                destination_type="external_job_board",
                destination_label="Apply through External Job Board",
                primary_url=app_url,
                application_url=app_url,
                listing_url=list_url,
            )
        return ApplicationDestinationOut(
            destination_type="company_website",
            destination_label="Apply on Company Website",
            primary_url=app_url,
            application_url=app_url,
            listing_url=list_url,
        )

    if list_url:
        return ApplicationDestinationOut(
            destination_type="original_listing",
            destination_label="View Original Job Listing",
            primary_url=list_url,
            application_url=None,
            listing_url=list_url,
        )

    return ApplicationDestinationOut(
        destination_type="unavailable",
        destination_label="Application Link Unavailable",
        primary_url=None,
        application_url=None,
        listing_url=None,
        disclaimer="Application destination could not be verified from the retrieved listing.",
    )


def build_job_requirements_analysis(
    session: Session, job_id: str
) -> JobRequirementsAnalysisOut:
    """Compare job requirements to verified profile, learning plan, package & tracker."""
    job = session.get(JobOpportunityModel, job_id)
    if job is None:
        raise LookupError(f"Job opportunity {job_id!r} not found")

    profile: CareerProfileModel = ProfileService(session).get_or_seed_profile()
    learning_rows = list(
        session.execute(
            select(LearningPlanItemModel).where(
                LearningPlanItemModel.profile_id == profile.id
            )
        )
        .scalars()
        .all()
    )
    learning_by_key = {row.skill_key: row for row in learning_rows}

    requirements, extraction_mode, _, _, _, _ = get_or_extract_requirements(
        session, job=job
    )
    evaluation = evaluate_match_deterministic(
        profile=profile,
        job=job,
        requirements=requirements,
        extraction_mode=extraction_mode,
    )
    gaps = build_skills_gaps(requirements=requirements, evaluation=evaluation)

    skills_i_have: list[SkillRequirementItem] = []
    missing_or_unverified: list[SkillRequirementItem] = []
    seen_skills: set[str] = set()

    for gap in gaps:
        if gap.requirement == "Requirement extraction coverage":
            continue
        key = gap.requirement.strip().lower()
        if key in seen_skills:
            continue
        seen_skills.add(key)

        lp = learning_by_key.get(key)
        item = SkillRequirementItem(
            skill=gap.requirement,
            requirement_type=gap.requirement_type,
            classification=gap.classification,
            profile_evidence=gap.profile_evidence,
            why_it_matters=gap.why_it_matters,
            in_learning_plan=lp is not None,
            learning_plan_id=lp.id if lp else None,
            learning_plan_status=lp.status if lp else None,
        )
        if gap.classification == "confirmed_strength":
            skills_i_have.append(item)
        else:
            missing_or_unverified.append(item)

    # Separate C. Other Requirements (education, certifications, experience, location, work auth, docs)
    other_reqs: list[OtherRequirementItem] = []
    if job.education_requirements:
        has_edu = bool(profile.education)
        other_reqs.append(
            OtherRequirementItem(
                category="education",
                requirement=job.education_requirements,
                requirement_type="stated",
                status="satisfied" if has_edu else "needs_confirmation",
                detail="Matched against documented education in your profile." if has_edu else "Add or confirm education details in your profile.",
            )
        )
    if job.experience_level and job.experience_level != "unspecified":
        has_exp = bool(profile.experiences)
        other_reqs.append(
            OtherRequirementItem(
                category="experience",
                requirement=f"Experience level: {job.experience_level}",
                requirement_type="stated",
                status="satisfied" if has_exp else "needs_confirmation",
                detail=f"{len(profile.experiences)} experience entries documented." if has_exp else "No work experience entries documented yet.",
            )
        )
    cert_matches = re.findall(
        r"\b(MLSCN|PMP|CISSP|AWS\s+Certified|GCP\s+Certified|Azure\s+Certified|"
        r"(?:medical\s+laboratory|nursing|practicing)\s+licen[cs]e)\b",
        f"{job.title}\n{job.description_normalized or job.description_raw}",
        re.IGNORECASE,
    )
    for lic in dict.fromkeys(m.strip() for m in cert_matches if m.strip()):
        has_cert = any(
            lic.lower() in (c.name or "").lower() for c in profile.certifications
        )
        other_reqs.append(
            OtherRequirementItem(
                category="certification",
                requirement=lic,
                requirement_type="mandatory",
                status="satisfied" if has_cert else "needs_confirmation",
                detail="Confirmed in profile certifications." if has_cert else "Certification/licence not yet verified in profile.",
            )
        )
    other_reqs.append(
        OtherRequirementItem(
            category="location",
            requirement=f"Location / Scope: {job.location_raw or job.remote_scope}",
            requirement_type="stated",
            status="gap" if job.country_eligibility_status == "excluded" else "satisfied" if job.country_eligibility_status == "explicitly_eligible" else "needs_confirmation",
            detail=job.eligibility_evidence or f"Country eligibility: {job.country_eligibility_status}",
        )
    )
    if job.work_auth_requirements:
        other_reqs.append(
            OtherRequirementItem(
                category="work_authorization",
                requirement=job.work_auth_requirements,
                requirement_type="mandatory",
                status="needs_confirmation",
                detail=f"Work authorization status: {job.work_authorization_status}",
            )
        )

    combined_text = f"{job.title}\n{job.description_normalized or job.description_raw}"
    special_docs = [
        label for label, pat in _SPECIAL_DOC_PATTERNS if pat.search(combined_text)
    ]
    for doc_label in special_docs:
        other_reqs.append(
            OtherRequirementItem(
                category="document",
                requirement=f"Additional document requested: {doc_label}",
                requirement_type="stated",
                status="advisory",
                detail="Prepare externally only if required by the application form.",
            )
        )

    # Match explanation (Feature 2)
    stored_match = session.execute(
        select(MatchResultModel).where(MatchResultModel.job_id == job.id)
    ).scalar_one_or_none()
    score = stored_match.overall_score if stored_match else evaluation.overall_score
    category = stored_match.match_category if stored_match else evaluation.match_category.value

    satisfied_list = [f"{s.skill} ({s.requirement_type})" for s in skills_i_have]
    missing_unverified_list = [
        f"{s.skill} ({s.requirement_type}) — {s.classification.replace('_', ' ')}"
        for s in missing_or_unverified
        if s.classification in {"transferable_skill", "partially_supported", "needs_confirmation"}
    ]
    unsatisfied_list = [
        f"{s.skill} ({s.requirement_type})"
        for s in missing_or_unverified
        if s.classification == "missing_skill"
    ]

    if job.country_eligibility_status == "excluded":
        compat_msg = f"Incompatible: listing explicitly excludes Nigeria ({job.eligibility_evidence})."
    elif job.country_eligibility_status == "explicitly_eligible":
        compat_msg = f"Compatible: explicitly accepts applicants from Nigeria ({job.eligibility_evidence})."
    elif job.country_eligibility_status == "source_claimed_global":
        compat_msg = "Potentially compatible (claims worldwide/global remote), but Nigeria eligibility and work authorization should be verified on the application page."
    else:
        compat_msg = "Uncertain: country eligibility and work authorization are not explicitly stated; verify before applying."

    improvements: list[str] = []
    if missing_or_unverified:
        improvements.append(
            "Review each missing/unverified skill above: confirm skills you actually possess to update your profile, or add genuine gaps to your Learning Plan."
        )
    if job.country_eligibility_status in {"source_claimed_global", "needs_verification"}:
        improvements.append("Verify country eligibility and work-authorization terms on the official application page.")
    if special_docs:
        improvements.append(f"Check whether {', '.join(special_docs)} must be attached alongside your CV.")

    suitability = (
        f"You satisfy {len(skills_i_have)} extracted skill requirement(s) directly"
        + (f" with {len(missing_or_unverified)} missing or unverified requirement(s) to review." if missing_or_unverified else ".")
        + " Note: absent skills may reflect an incomplete profile rather than a lack of ability—confirm any skills you hold before regenerating tailored documents."
    )

    # Existing job-specific package & application record
    latest_pkg = (
        session.execute(
            select(TailoredPackageModel)
            .where(TailoredPackageModel.job_id == job.id)
            .order_by(TailoredPackageModel.created_at.desc())
        )
        .scalars()
        .first()
    )
    app_rec = session.execute(
        select(ApplicationRecordModel).where(ApplicationRecordModel.job_id == job.id)
    ).scalar_one_or_none()

    return JobRequirementsAnalysisOut(
        job_id=job.id,
        title=job.title,
        company_name=job.company_name,
        skills_i_have=skills_i_have,
        missing_or_unverified_skills=missing_or_unverified,
        other_requirements=other_reqs,
        special_document_requirements=special_docs,
        match_explanation=MatchExplanationOut(
            overall_score=score,
            match_category=category,
            suitability_summary=suitability,
            satisfied_requirements=satisfied_list,
            missing_or_unverified_requirements=missing_unverified_list,
            unsatisfied_requirements=unsatisfied_list,
            location_and_work_auth_compatibility=compat_msg,
            improvement_recommendations=improvements,
        ),
        application_destination=build_application_destination(job),
        tailored_package_id=latest_pkg.id if latest_pkg else None,
        tailored_package_status=latest_pkg.approval_status if latest_pkg else None,
        application_record_id=app_rec.id if app_rec else None,
        application_status=app_rec.status if app_rec else None,
        preparation_checklist=dict(app_rec.preparation_checklist or {}) if app_rec else {},
        submission_reference=app_rec.submission_reference if app_rec else None,
    )
