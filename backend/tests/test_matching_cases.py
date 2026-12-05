"""Regression tests Cases A-J (deterministic fallback & mocked AI provider) + eligibility."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.integrations.llm_provider import StructuredLLMResponse
from app.models.job import JobOpportunityModel
from app.schemas.matching import AISemanticMatchOutput, ExtractedJobRequirements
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


def test_matching_cases_a_through_j_deterministic(db_session: Session) -> None:
    ProfileService(db_session).get_or_seed_profile()
    svc = JobMatchingService(db_session)

    # Case A: Strong AI evaluator role matching documented experience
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
    assert res_a.confidence in {"medium", "high"}

    # Case B: Strong data annotation role matching documented experience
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
    assert res_b.match_category in {"strong_match", "excellent_match"}

    # Case C: Strong full-stack developer role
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
    assert res_c.match_category in {"strong_match", "excellent_match"}

    # Case D: Python backend developer requiring Django and PostgreSQL (not confirmed in profile)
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
    assert res_d.overall_score < 40.0
    assert res_d.overall_score < res_c.overall_score
    assert "Django" in res_d.missing_required_skills
    assert "PostgreSQL" in res_d.missing_required_skills
    gap_map = {g.requirement: g.classification for g in res_d.skills_gaps}
    assert gap_map["Python"] == "confirmed_strength"
    assert gap_map["Django"] == "missing_skill"
    assert gap_map["PostgreSQL"] == "missing_skill"

    # Case E: Product Designer requiring Figma, UX research, prototyping, design systems (must NOT inflate via QA)
    job_e = _seed_job(
        db_session,
        sid="case-e",
        title="Product Designer",
        company="DesignCo",
        location="Remote - US Only",
        description=(
            "Requirements:\n"
            "- 3+ years of Product Design experience creating user-centered web and mobile interfaces.\n"
            "- Proficiency in Figma, UX research, wireframing, prototyping, and design systems.\n"
            "- Collaborate with QA and product managers to ship polished designs.\n"
            "- Must be legally authorized to work in the United States."
        ),
    )
    res_e, _ = svc.match_job(job_e.id)
    assert res_e.overall_score < 30.0
    assert res_e.match_category == "poor_match"
    assert res_e.component_scores["preferred_qualifications"] == 0.0
    assert res_e.eligibility_summary["country_eligibility_status"] == "excluded"
    assert res_e.eligibility_summary["accessible_to_apply"] is False

    # Case F: Golang developer requiring Go, Kubernetes, distributed systems (never equate Python/JS to Go)
    job_f = _seed_job(
        db_session,
        sid="case-f",
        title="Golang Backend Engineer",
        company="CloudSys",
        location="Worldwide",
        description=(
            "Requirements:\n"
            "- Strong production experience with Go / Golang, Kubernetes, Raft consensus, and distributed systems.\n"
            "- Design low-latency networked storage services in Linux environments."
        ),
    )
    res_f, _ = svc.match_job(job_f.id)
    assert res_f.overall_score < 25.0
    assert res_f.match_category == "poor_match"
    assert any("Go" in item for item in res_f.missing_required_skills)
    assert "Kubernetes" in res_f.missing_required_skills
    assert res_f.eligibility_summary["country_eligibility_status"] == "source_claimed_global"
    assert res_f.eligibility_summary["accessible_to_apply"] is False

    # Case G: Job description with very little usable information
    job_g = _seed_job(
        db_session,
        sid="case-g",
        title="Operations Associate",
        company="VagueCo",
        location="Remote",
        description="Join our growing remote team. Great benefits and flexible schedule.",
    )
    res_g, _ = svc.match_job(job_g.id)
    assert res_g.overall_score <= 20.0
    assert res_g.confidence == "low"
    assert "no explicit skill requirements" in res_g.explanation.lower()
    assert any(g.requirement_type == "diagnostic" for g in res_g.skills_gaps)

    # Case H: Extractor recognizes only one requirement from a much larger technical set
    job_h = _seed_job(
        db_session,
        sid="case-h",
        title="Senior Platform Architect",
        company="ScaleInfra",
        location="Remote",
        description=(
            "Requirements:\n"
            "- Architect enterprise multi-region cloud infrastructure using Terraform, Ansible, Istio, Consul, "
            "Kafka, Cassandra, Prometheus, and Grafana.\n"
            "- Maintain strict compliance controls and Python automation scripts.\n"
            "- Lead cross-org security audits and incident response."
        ),
    )
    res_h, _ = svc.match_job(job_h.id)
    assert res_h.overall_score <= 35.0
    assert res_h.confidence == "low"
    assert "could not be reliably extracted" in res_h.explanation.lower()
    assert any(g.requirement_type == "diagnostic" for g in res_h.skills_gaps)

    # Case I: Job with no preferred skills explicitly stated -> preferred_qualifications must be 0.0 (never 10.0)
    job_i = _seed_job(
        db_session,
        sid="case-i",
        title="AI Prompt & Rubric Evaluator",
        company="PromptEval",
        location="Worldwide",
        description=(
            "Requirements:\n"
            "- Write multi-turn prompting tasks and perform AI output evaluation with fact-checking.\n"
            "- Provide concise written feedback."
        ),
    )
    res_i, _ = svc.match_job(job_i.id)
    assert res_i.component_scores["preferred_qualifications"] == 0.0
    assert res_i.overall_score >= 70.0
    assert "no preferred skills stated" in res_i.explanation.lower()

    # Case J: Job with no required skills explicitly stated -> required_skills=0.0, low confidence, capped
    job_j = _seed_job(
        db_session,
        sid="case-j",
        title="Generalist Operations Fellow",
        company="FellowCo",
        location="Worldwide",
        description=(
            "Responsibilities:\n"
            "- Coordinate cross-functional team meetings and maintain internal operations notes.\n"
            "- Review weekly stakeholder schedules and summarize team updates."
        ),
    )
    res_j, _ = svc.match_job(job_j.id)
    assert res_j.component_scores["required_skills"] == 0.0
    assert res_j.confidence == "low"
    assert res_j.overall_score <= 35.0

    # Additional domain/eligibility checks preserved: Medical Lab Nigeria role + Senior ML role
    job_med = _seed_job(
        db_session,
        sid="case-med",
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
    res_med, _ = svc.match_job(job_med.id)
    assert res_med.overall_score >= 55.0
    assert res_med.eligibility_summary["country_eligibility_status"] == "explicitly_eligible"
    assert res_med.eligibility_summary["accessible_to_apply"] is True
    assert any("licence" in c.lower() or "registration" in c.lower() for c in res_med.potential_concerns)

    # Case K: Strong skill overlap with incomplete deterministic extraction (must NOT collapse to poor_match)
    job_partial_ext = _seed_job(
        db_session,
        sid="case-partial-ext",
        title="Full-Stack Developer",
        company="ModernWeb",
        location="Worldwide",
        description=(
            "Requirements:\n"
            "- Build web apps with React, Next.js, TypeScript, JavaScript, Node.js, Git, and Vercel.\n"
            "- Experience integrating Convex, Clerk, Temporal, PostHog, TriggerDev, and Sentry.\n"
            "- Document technical decisions and maintain clean architecture."
        ),
    )
    res_k, _ = svc.match_job(job_partial_ext.id)
    assert res_k.overall_score >= 55.0
    assert res_k.match_category in {"moderate_match", "strong_match"}
    assert "could not be verified" in res_k.explanation.lower() or "matched 7" in res_k.explanation.lower()

    # Case L: Language-specific role with undocumented language (German)
    job_lang = _seed_job(
        db_session,
        sid="case-lang",
        title="Data Annotation Specialist - German Writer/Translator",
        company="LangEval",
        location="Worldwide",
        description=(
            "Requirements:\n"
            "- Must be fluent in German for translation and German writer evaluation tasks.\n"
            "- Experience with data labelling and quality assurance reviews."
        ),
    )
    res_lang, _ = svc.match_job(job_lang.id)
    assert "German fluency" in res_lang.missing_required_skills
    assert any(
        g.requirement == "German fluency" and g.classification == "missing_skill"
        for g in res_lang.skills_gaps
    )
    assert res_lang.overall_score < 60.0

    # Case M: Eligible skills/country, but application is closed/expired -> NOT accessible
    job_closed = _seed_job(
        db_session,
        sid="case-closed",
        title="AI Output Evaluator",
        company="ClosedEval",
        location="Lagos, Nigeria",
        description=(
            "Requirements:\n"
            "- Multi-turn prompting and AI output evaluation against rubrics.\n"
            "- Quality assurance and fact-checking."
        ),
    )
    job_closed.is_active = False
    job_closed.application_availability = "closed_verified"
    db_session.flush()
    res_closed, _ = svc.match_job(job_closed.id)
    assert res_closed.overall_score >= 65.0
    assert res_closed.eligibility_summary["country_eligibility_status"] == "explicitly_eligible"
    assert res_closed.eligibility_summary["application_availability"] == "closed_verified"
    assert res_closed.eligibility_summary["accessible_to_apply"] is False
    assert any("closed or expired" in c.lower() for c in res_closed.potential_concerns)


def test_matching_cases_mocked_ai_provider_consistency(db_session: Session) -> None:
    """Verify mocked OpenAI extraction + semantic enrichment remain accurate for A/E/F/J."""
    ProfileService(db_session).get_or_seed_profile()

    class _MockStructuredAIProvider:
        name = "mock-openai"

        def is_available(self) -> bool:
            return True

        def complete_structured(self, *, system_prompt: str, user_prompt: str, response_schema, temperature: float = 0.0):
            if response_schema is ExtractedJobRequirements:
                if "Product Designer" in user_prompt:
                    parsed = ExtractedJobRequirements(
                        required_skills=["Figma", "UX research", "Prototyping", "Design systems"],
                        preferred_skills=["Motion design"],
                        responsibilities=["Create wireframes and conduct usability studies"],
                        required_experience="3+ years Product Design",
                        seniority_level="mid-level",
                    )
                elif "Golang" in user_prompt:
                    parsed = ExtractedJobRequirements(
                        required_skills=["Go / Golang", "Kubernetes", "Distributed systems", "Raft consensus"],
                        preferred_skills=["Linux kernel tuning"],
                        responsibilities=["Build distributed storage nodes"],
                        seniority_level="mid-level",
                    )
                elif "Generalist" in user_prompt:
                    parsed = ExtractedJobRequirements(
                        required_skills=[],
                        preferred_skills=[],
                        responsibilities=["Coordinate schedules"],
                    )
                else:
                    parsed = ExtractedJobRequirements(
                        required_skills=["AI output evaluation", "Multi-turn prompting", "Fact-checking"],
                        preferred_skills=[],
                        responsibilities=["Evaluate AI model outputs against rubrics"],
                    )
                return StructuredLLMResponse(
                    parsed=parsed,
                    raw_text="{}",
                    model="gpt-4o-mini",
                    tokens_in=110,
                    tokens_out=45,
                    estimated_cost_usd=0.000044,
                )

            return StructuredLLMResponse(
                parsed=AISemanticMatchOutput(
                    semantic_strengths=[],
                    transferable_skills=[],
                    potential_concerns=[],
                    explanation="",
                ),
                raw_text="{}",
                model="gpt-4o-mini",
                tokens_in=150,
                tokens_out=40,
                estimated_cost_usd=0.000047,
            )

    svc = JobMatchingService(db_session, llm_provider=_MockStructuredAIProvider())

    j_ai = _seed_job(
        db_session,
        sid="ai-case-a",
        title="AI Output Evaluator",
        company="EvalAI",
        location="Worldwide",
        description=(
            "Write multi-turn prompting conversations, perform AI output evaluation against rubrics, "
            "and verify facts with concise written notes."
        ),
    )
    r_ai, _ = svc.match_job(j_ai.id)
    assert r_ai.analysis_mode == "ai_hybrid"
    assert r_ai.overall_score >= 70.0
    assert r_ai.component_scores["preferred_qualifications"] == 0.0

    j_des = _seed_job(
        db_session,
        sid="ai-case-e",
        title="Product Designer",
        company="DesignCo",
        location="Remote - US Only",
        description=(
            "Requirements: Figma, UX research, prototyping, design systems, and collaboration with QA teams. "
            "Must be authorized to work in the United States."
        ),
    )
    r_des, _ = svc.match_job(j_des.id)
    assert r_des.overall_score < 30.0
    assert r_des.eligibility_summary["country_eligibility_status"] == "excluded"

    j_go = _seed_job(
        db_session,
        sid="ai-case-f",
        title="Golang Engineer",
        company="CloudSys",
        location="Worldwide",
        description="Build distributed storage systems in Go / Golang, Raft consensus, and Kubernetes clusters.",
    )
    r_go, _ = svc.match_job(j_go.id)
    assert r_go.overall_score < 25.0

    j_noreq = _seed_job(
        db_session,
        sid="ai-case-j",
        title="Generalist Coordinator",
        company="OpsCo",
        location="Remote",
        description=(
            "Coordinate weekly cross-team meetings, organize stakeholder notes, and keep team calendars updated "
            "across international timezones."
        ),
    )
    r_noreq, _ = svc.match_job(j_noreq.id)
    assert r_noreq.component_scores["required_skills"] == 0.0
    assert r_noreq.confidence == "low"
    assert r_noreq.overall_score <= 35.0
