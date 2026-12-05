"""Scenario matching tests Cases A-H grounded in Adekunle Joshua's CV profile."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.job import JobOpportunityModel
from app.services.eligibility import parse_country_eligibility
from app.services.job_matching import JobMatchingService
from app.services.profile_service import ProfileService


def _seed_job(
    db: Session,
    *,
    sid: str,
    title: str,
    company: str,
    location: str,
    description: str,
) -> JobOpportunityModel:
    elig = parse_country_eligibility(location, description)
    job = JobOpportunityModel(
        source="greenhouse",
        source_id=sid,
        company_name=company,
        title=title,
        location_raw=location,
        category="other",
        normalized_skills=[],
        remote_scope=elig.remote_scope.value,
        eligible_countries=elig.eligible_countries,
        excluded_countries=elig.excluded_countries,
        work_auth_requirements=elig.work_auth_requirements,
        eligibility_status=elig.eligibility_status.value,
        source_claimed_eligibility=elig.source_claimed_eligibility,
        country_eligibility_status=elig.country_eligibility_status.value,
        work_authorization_status=elig.work_authorization_status.value,
        eligibility_evidence=elig.eligibility_evidence,
        listing_url=f"https://boards.greenhouse.io/test/jobs/{sid}",
        canonical_url=f"https://boards.greenhouse.io/test/jobs/{sid}",
        description_raw=description,
        description_normalized=description.lower(),
        last_seen_at=datetime.now(UTC),
        discovered_at=datetime.now(UTC),
    )
    db.add(job)
    db.flush()
    return job


def test_matching_cases_a_through_h(db_session: Session) -> None:
    ProfileService(db_session).get_or_seed_profile()
    svc = JobMatchingService(db_session)

    # Case A: AI Evaluator -> Strong/Excellent match
    job_a = _seed_job(
        db_session,
        sid="case-a",
        title="AI Output Evaluator",
        company="EvalLab",
        location="Worldwide",
        description=(
            "Requirements:\n"
            "- Write realistic multi-turn prompting tasks and steer AI assistant conversations.\n"
            "- Perform AI output evaluation and rating against quality assurance rubrics.\n"
            "- Perform image data annotation and fact-checking with concise written feedback.\n"
            "- Use Labelbox or Label Studio."
        ),
    )
    res_a, _ = svc.match_job(job_a.id)
    assert res_a.overall_score >= 70.0
    assert res_a.match_category in {"strong_match", "excellent_match"}

    # Case B: Data Annotator -> Strong/Excellent match
    job_b = _seed_job(
        db_session,
        sid="case-b",
        title="Multimodal Data Annotator (Image, Audio, Video)",
        company="DataScale",
        location="Remote",
        description=(
            "Responsibilities:\n"
            "- Annotate image data and audio data according to detailed instructions.\n"
            "- Review video caption annotations and ensure guideline adherence and quality assurance.\n"
            "- Experience with CVAT, Label Studio, or Audacity."
        ),
    )
    res_b, _ = svc.match_job(job_b.id)
    assert res_b.overall_score >= 70.0

    # Case C: Full-stack Developer -> Strong match
    job_c = _seed_job(
        db_session,
        sid="case-c",
        title="Full-Stack Web Developer (React / Next.js)",
        company="WebBuild",
        location="Remote",
        description=(
            "Required skills: React, Next.js, TypeScript, JavaScript, Node.js, Git, and Vercel deployment.\n"
            "- Build and deploy full-stack web applications.\n"
            "- Document technical architecture decisions."
        ),
    )
    res_c, _ = svc.match_job(job_c.id)
    assert res_c.overall_score >= 70.0

    # Case D: Python Backend Developer (Django/FastAPI/PostgreSQL unconfirmed) -> Partial match
    job_d = _seed_job(
        db_session,
        sid="case-d",
        title="Python Backend Developer",
        company="ApiCorp",
        location="Remote",
        description=(
            "Requirements:\n"
            "- 4+ years of production backend experience with Python, Django, FastAPI, PostgreSQL, and Docker.\n"
            "- Design distributed backend APIs and database schemas."
        ),
    )
    res_d, _ = svc.match_job(job_d.id)
    assert 25.0 <= res_d.overall_score < 65.0
    assert res_d.overall_score < res_c.overall_score
    assert "Django" in res_d.missing_required_skills
    assert "PostgreSQL" in res_d.missing_required_skills
    gap_map = {g.requirement: g.classification for g in res_d.skills_gaps}
    assert gap_map["Python"] == "confirmed_strength"
    assert gap_map["Django"] == "missing_skill"

    # Case E: Medical Laboratory Research Assistant -> Domain match, licence unconfirmed
    job_e = _seed_job(
        db_session,
        sid="case-e",
        title="Medical Laboratory Research Assistant",
        company="BioMed Institute",
        location="Lagos, Nigeria",
        description=(
            "Requirements:\n"
            "- Education in Medical Laboratory Science.\n"
            "- Support clinical research data collection and statistical analysis using SPSS and GraphPad.\n"
            "- Must disclose Medical Laboratory Licence / registration status if applicable."
        ),
    )
    res_e, _ = svc.match_job(job_e.id)
    assert res_e.overall_score >= 55.0
    assert res_e.eligibility_summary["country_eligibility_status"] == "explicitly_eligible"
    assert any("licence" in c.lower() or "registration" in c.lower() for c in res_e.potential_concerns)

    # Case F: Senior Machine Learning Engineer -> Lower match than evaluator/full-stack
    job_f = _seed_job(
        db_session,
        sid="case-f",
        title="Senior Machine Learning Engineer",
        company="DeepModel",
        location="Remote",
        description=(
            "Requirements:\n"
            "- 6+ years of production machine learning engineering experience.\n"
            "- Deep expertise in PyTorch, TensorFlow, Kubernetes, AWS, and Docker.\n"
            "- Lead large-scale distributed model training pipelines."
        ),
    )
    res_f, _ = svc.match_job(job_f.id)
    assert res_f.overall_score < 55.0
    assert res_f.overall_score < res_a.overall_score
    assert res_f.overall_score < res_c.overall_score

    # Case G: Strong skills match, but excludes Nigeria -> High score + excluded eligibility
    job_g = _seed_job(
        db_session,
        sid="case-g",
        title="AI Evaluator & Prompt Specialist",
        company="USOnlyAI",
        location="Remote - US Only",
        description=(
            "Required: Multi-turn prompting, AI output evaluation, quality assurance, and Python.\n"
            "Must be legally authorized to work in the United States."
        ),
    )
    res_g, _ = svc.match_job(job_g.id)
    assert res_g.overall_score >= 70.0
    assert res_g.eligibility_summary["country_eligibility_status"] == "excluded"
    assert res_g.eligibility_summary["accessible_to_apply"] is False

    # Case H: Worldwide claim with unclear work authorization -> source_claimed_global
    job_h = _seed_job(
        db_session,
        sid="case-h",
        title="Webpage Relevance Evaluator",
        company="GlobalSearch",
        location="Worldwide",
        description=(
            "Evaluate webpage relevance and perform fact-checking with concise written feedback.\n"
            "Remote worldwide contractor opportunity."
        ),
    )
    res_h, _ = svc.match_job(job_h.id)
    assert res_h.eligibility_summary["country_eligibility_status"] == "source_claimed_global"
    assert res_h.eligibility_summary["accessible_to_apply"] is False
