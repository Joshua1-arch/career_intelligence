"""Tests for Phase 7: 9-project GitHub portfolio, 4-6 job-specific selection, and clean CV skills."""

from __future__ import annotations

from pathlib import Path

from docx import Document

from app.database.session import create_db_engine, create_session_factory, session_scope
from app.models.job import Base, JobOpportunityModel
from app.models.profile import CareerProfileModel, ProfileProjectModel, ProfileSkillModel
from app.schemas.job import SearchQuery
from app.schemas.profile import LearningPlanItemIn
from app.repositories.profile_repo import ProfileRepository
from app.services.document_exporter import (
    build_cover_letter_render_model,
    build_cv_render_model,
    export_approved_package_documents,
)
from app.services.profile_seed import (
    CURATED_PORTFOLIO_PROJECTS,
    seed_initial_cv_profile,
    sync_curated_portfolio_projects,
)
from app.services.tailoring_service import TailoringService


def test_seeded_portfolio_has_9_projects_with_links_and_preserves_profile_data(tmp_path: Path) -> None:
    db_file = tmp_path / "portfolio.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(engine)
    sf = create_session_factory(engine)

    with session_scope(sf) as s:
        profile = seed_initial_cv_profile(s)
        assert len(profile.projects) == 9
        by_name = {p.name: p for p in profile.projects}
        assert by_name["Career Intelligence"].status == "in_progress"
        assert by_name["Career Intelligence"].url == "https://github.com/Joshua1-arch/career_intelligence"
        assert by_name["RealmsBeyond (beyondrealms)"].url == "https://github.com/Joshua1-arch/RealmsBeyond-main"
        assert by_name["Praisechapel"].url == "https://github.com/Joshua1-arch/Praisechapel"
        assert by_name["AI Agent Platform (aiagent)"].url == "https://github.com/Joshua1-arch/aiagent"
        assert by_name["Voice-Controlled Wallet Agent (pharos-agent)"].url == "https://github.com/Joshua1-arch/pharos-agent"

        # Add custom skill and custom project, then re-sync: neither is lost
        s.add(
            ProfileSkillModel(
                profile_id=profile.id,
                name="GraphQL",
                category="technical_skill",
                verification_status="user_confirmed",
            )
        )
        s.add(
            ProfileProjectModel(
                profile_id=profile.id,
                name="Custom User Project",
                description="User added project",
                technologies=["Python"],
                status="completed",
                source="user_input",
                verification_status="user_confirmed",
            )
        )
        s.flush()
        sync_curated_portfolio_projects(s)
        s.refresh(profile)
        assert any(sk.name == "GraphQL" for sk in profile.skills)
        assert any(pr.name == "Custom User Project" for pr in profile.projects)
        assert len(profile.projects) == 10

    engine.dispose()


def test_job_specific_project_selection_and_clean_docx_pdf_outputs(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "cv_clean.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(engine)
    sf = create_session_factory(engine)

    import app.services.document_exporter as exporter_mod
    monkeypatch.setattr(exporter_mod, "GENERATED_ROOT", tmp_path / "generated")

    with session_scope(sf) as s:
        profile = seed_initial_cv_profile(s)
        # Add a learning-plan skill that must NEVER appear in tailored CV
        ProfileRepository(s).add_learning_plan_item(
            profile.id,
            LearningPlanItemIn(skill_name="Kubernetes", context="Learning for DevOps"),
        )

        jobs = [
            JobOpportunityModel(
                id="job-ai",
                source="ashby",
                source_id="ai-1",
                company_name="AgentCorp",
                title="AI Agent Engineer",
                location_raw="Remote - Nigeria",
                country_eligibility_status="explicitly_eligible",
                is_active=True,
                application_availability="open_verified",
                listing_url="https://jobs.ashbyhq.com/agentcorp/1",
                canonical_url="https://jobs.ashbyhq.com/agentcorp/1",
                category="ai_evaluation_training",
                normalized_skills=["Python", "TypeScript", "Next.js"],
                description_raw="Build autonomous AI agents with Python, TypeScript, OpenAI SDK, and Web3 wallets.",
                description_normalized="Build autonomous AI agents with Python, TypeScript, OpenAI SDK, and Web3 wallets.",
            ),
            JobOpportunityModel(
                id="job-ecom",
                source="greenhouse",
                source_id="ec-1",
                company_name="ShopStack",
                title="Full-Stack Next.js E-Commerce Developer",
                location_raw="Remote - Nigeria",
                country_eligibility_status="explicitly_eligible",
                is_active=True,
                application_availability="open_verified",
                listing_url="https://boards.greenhouse.io/shopstack/1",
                canonical_url="https://boards.greenhouse.io/shopstack/1",
                category="software_and_web",
                normalized_skills=["Next.js", "TypeScript", "MongoDB"],
                description_raw="Build e-commerce storefronts, cart, checkout, MongoDB, Mongoose, and React admin dashboards.",
                description_normalized="Build e-commerce storefronts, cart, checkout, MongoDB, Mongoose, and React admin dashboards.",
            ),
            JobOpportunityModel(
                id="job-med",
                source="myjobmag",
                source_id="med-1",
                company_name="HealthReach",
                title="Medical Laboratory & Public Health Data Analyst",
                location_raw="Lagos, Nigeria",
                country_eligibility_status="explicitly_eligible",
                is_active=True,
                application_availability="open_verified",
                listing_url="https://www.myjobmag.com/job/healthreach-1",
                canonical_url="https://www.myjobmag.com/job/healthreach-1",
                category="medical_life_sciences",
                normalized_skills=["SPSS", "GraphPad Prism", "Python"],
                description_raw="Manage medical outreach data, clinical laboratory analytics, SPSS, and public health reporting.",
                description_normalized="Manage medical outreach data, clinical laboratory analytics, SPSS, and public health reporting.",
            ),
        ]
        s.add_all(jobs)
        s.flush()

        svc = TailoringService(s)
        pkg_ai = svc.generate_for_job("job-ai")
        pkg_ecom = svc.generate_for_job("job-ecom")
        pkg_med = svc.generate_for_job("job-med")

        # Up to 6 genuinely relevant projects per job (never padded to 4 with unrelated roles)
        assert 1 <= len(pkg_ai.tailored_projects) <= 6
        assert 1 <= len(pkg_ecom.tailored_projects) <= 6
        assert 1 <= len(pkg_med.tailored_projects) <= 3

        ai_names = [p["name"] for p in pkg_ai.tailored_projects]
        ecom_names = [p["name"] for p in pkg_ecom.tailored_projects]
        med_names = [p["name"] for p in pkg_med.tailored_projects]

        assert "AI Agent Platform (aiagent)" in ai_names
        assert "Praisechapel" not in ai_names
        assert "RealmsBeyond (beyondrealms)" in ecom_names
        assert "CarolineTouch" in ecom_names
        assert "VaultLetter (Vault)" not in ecom_names
        assert "Voice-Controlled Wallet Agent (pharos-agent)" not in ecom_names
        assert "Medical Outreach Data System" in med_names
        assert "Voice-Controlled Wallet Agent (pharos-agent)" not in med_names
        assert "Regime-Aware Multi-Agent Trading System (regime)" not in med_names
        assert "RealmsBeyond (beyondrealms)" not in med_names

        # Learning-plan skill "Kubernetes" is absent from tailored CV
        assert "Kubernetes" not in str(pkg_ai.selected_skills)

        # Approve and export DOCX/PDF for AI role, inspect rendered text
        svc.decide_approval(pkg_ai.id, approve=True)
        pkg_model = svc._repo.get_package(pkg_ai.id)
        job_model = s.get(JobOpportunityModel, "job-ai")
        assert pkg_model is not None and job_model is not None

        cv_render = build_cv_render_model(pkg=pkg_model, profile=profile)
        cl_render = build_cover_letter_render_model(pkg=pkg_model, profile=profile, job=job_model)

        # Status & GitHub links present in render model
        assert any("(In Progress)" in p[0] for p in cv_render.projects)
        assert all(p[3] and p[3].startswith("https://github.com/Joshua1-arch/") for p in cv_render.projects)

        docx_cv, pdf_cv, docx_cl, pdf_cl = export_approved_package_documents(
            pkg=pkg_model, profile=profile, job=job_model
        )
        assert pdf_cv.exists() and docx_cl.exists() and pdf_cl.exists()
        docx_doc = Document(docx_cv)
        docx_text = "\n".join(p.text for p in docx_doc.paragraphs)

        assert "TECHNICAL SKILLS" in docx_text
        for forbidden in (
            "Verified Skill",
            "User-Confirmed",
            "Verification Status",
            "Confirmed Skill",
            "user_confirmed",
            "Kubernetes",
        ):
            assert forbidden not in docx_text
            assert forbidden not in "\n".join(cl_render.paragraphs)

    engine.dispose()


def test_generic_framework_overlap_does_not_qualify_for_specialised_role(tmp_path: Path) -> None:
    """Technology/framework overlap alone must not qualify a project for a specialised role."""
    from app.services.tailoring_service import evaluate_project_relevance

    db_file = tmp_path / "specialised.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(engine)
    sf = create_session_factory(engine)

    with session_scope(sf) as s:
        profile = seed_initial_cv_profile(s)
        projects = list(profile.projects)

        # Specialised E-Commerce role with heavy Next.js/TypeScript/MongoDB overlap
        ecom_job = JobOpportunityModel(
            id="spec-ecom",
            source="greenhouse",
            source_id="se-1",
            company_name="CartFlow",
            title="Full-Stack Next.js E-Commerce Developer",
            location_raw="Remote",
            country_eligibility_status="explicitly_eligible",
            is_active=True,
            application_availability="open_verified",
            listing_url="https://boards.greenhouse.io/cartflow/1",
            canonical_url="https://boards.greenhouse.io/cartflow/1",
            category="software_and_web",
            normalized_skills=["Next.js", "TypeScript", "MongoDB", "Express", "React"],
            description_raw="Build e-commerce storefronts, cart, checkout, Paystack payments, and inventory management.",
            description_normalized="Build e-commerce storefronts, cart, checkout, Paystack payments, and inventory management.",
        )
        ecom_selected, ecom_audit = evaluate_project_relevance(projects, ecom_job)
        ecom_names = [p.name for p in ecom_selected]
        assert ecom_names == ["RealmsBeyond (beyondrealms)", "CarolineTouch"]
        audit_by_name = {entry["name"]: entry for entry in ecom_audit}
        assert audit_by_name["VaultLetter (Vault)"]["selected"] is False
        assert audit_by_name["Voice-Controlled Wallet Agent (pharos-agent)"]["selected"] is False

        # Specialised AI/LLM role (no Web3) — non-AI Next.js/TypeScript projects must be excluded
        ai_job = JobOpportunityModel(
            id="spec-ai",
            source="ashby",
            source_id="sa-1",
            company_name="ModelOps",
            title="AI / LLM Engineer",
            location_raw="Remote",
            country_eligibility_status="explicitly_eligible",
            is_active=True,
            application_availability="open_verified",
            listing_url="https://jobs.ashbyhq.com/modelops/1",
            canonical_url="https://jobs.ashbyhq.com/modelops/1",
            category="ai_evaluation_training",
            normalized_skills=["Python", "TypeScript", "Next.js", "OpenAI SDK", "LLM"],
            description_raw="Design autonomous AI agents, LLM orchestration, and intelligent automation pipelines.",
            description_normalized="Design autonomous AI agents, LLM orchestration, and intelligent automation pipelines.",
        )
        ai_selected, _ = evaluate_project_relevance(projects, ai_job)
        ai_names = [p.name for p in ai_selected]
        assert set(ai_names) == {
            "AI Agent Platform (aiagent)",
            "Career Intelligence",
            "Voice-Controlled Wallet Agent (pharos-agent)",
            "Regime-Aware Multi-Agent Trading System (regime)",
        }

        # General Full-Stack role (not specialised) — framework and architecture overlap carry weight
        general_job = JobOpportunityModel(
            id="gen-fs",
            source="lever",
            source_id="gf-1",
            company_name="WebWorks",
            title="Full-Stack Software Engineer (Next.js / TypeScript / Node.js)",
            location_raw="Remote",
            country_eligibility_status="explicitly_eligible",
            is_active=True,
            application_availability="open_verified",
            listing_url="https://jobs.lever.co/webworks/1",
            canonical_url="https://jobs.lever.co/webworks/1",
            category="software_and_web",
            normalized_skills=["Next.js", "TypeScript", "React", "MongoDB", "Express", "Node.js", "FastAPI"],
            description_raw="Build scalable full-stack web applications, REST APIs, and admin dashboards.",
            description_normalized="Build scalable full-stack web applications, REST APIs, and admin dashboards.",
        )
        gen_selected, _ = evaluate_project_relevance(projects, general_job)
        assert 4 <= len(gen_selected) <= 6

    engine.dispose()
