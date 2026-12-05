"""Phase 4 Stage 1 & Stage 2 tests: tailoring, DOCX/PDF export, security, and tracking."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.integrations.llm_provider import StructuredLLMResponse
from app.main import create_app
from app.models import Base
from app.models.job import JobOpportunityModel
from app.schemas.matching import AISemanticMatchOutput, ExtractedJobRequirements
from app.schemas.tailoring import (
    AITailoringDraft,
    ApplicationRecordUpdate,
    ApplicationStatus,
    TailoredPackageUpdate,
)
from app.services.document_exporter import (
    build_cover_letter_render_model,
    build_cv_render_model,
    safe_package_dir,
)
from app.services.eligibility import parse_country_eligibility
from app.services.profile_service import ProfileService
from app.services.tailoring_service import TailoringService


def _seed_job(
    db: Session,
    *,
    sid: str,
    title: str,
    company: str,
    location: str,
    description: str,
    availability: str = "open_verified",
    is_active: bool = True,
) -> JobOpportunityModel:
    elig = parse_country_eligibility(location, description)
    job = JobOpportunityModel(
        source="greenhouse",
        source_id=sid,
        company_name=company,
        title=title,
        location_raw=location,
        category="software_and_web",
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
        application_availability=availability,
        is_active=is_active,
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


def test_deterministic_tailoring_comparison_warnings_and_approval_gates(db_session: Session) -> None:
    ProfileService(db_session).get_or_seed_profile()
    job = _seed_job(
        db_session,
        sid="tailor-1",
        title="Full-Stack Developer",
        company="NigeriaWeb",
        location="Lagos, Nigeria",
        description=(
            "Requirements:\n"
            "- Build web apps using React, Next.js, TypeScript, JavaScript, Node.js, and Git.\n"
            "- Deploy with Docker and AWS."
        ),
        availability="open_verified",
    )

    svc = TailoringService(db_session)
    pkg = svc.generate_for_job(job.id)
    assert pkg.approval_status == "pending_review"
    assert pkg.truthfulness_checks["passed"] is True
    assert any(w["requirement"] in {"AWS", "Docker"} for w in pkg.missing_qualification_warnings)
    assert pkg.comparison_summary["diff"]["headline"]["original"] != pkg.tailored_headline
    assert pkg.cover_letter

    # Application tracker enforces human approval and blocks manual submission until approved
    app_rec = svc.prepare_application_record(job_id=job.id, tailored_package_id=pkg.id)
    assert app_rec.auto_submit_blocked is True
    assert app_rec.package_approved is False
    assert app_rec.status == "ready_for_review"

    with pytest.raises(ValueError, match="explicitly approved"):
        svc.update_application_record(
            app_rec.id,
            ApplicationRecordUpdate(status=ApplicationStatus.APPLIED_MANUALLY),
        )

    approved = svc.decide_approval(pkg.id, approve=True, reviewer_notes="Verified CV diff.")
    assert approved.approval_status == "approved"
    assert approved.approved_at is not None

    # Advance through all manual tracking stages + follow_up_date
    follow_up = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
    applied = svc.update_application_record(
        app_rec.id,
        ApplicationRecordUpdate(
            status=ApplicationStatus.APPLIED_MANUALLY,
            submission_channel="Company career page",
            follow_up_date=follow_up,
            external_application_url="https://nigeriaweb.example/apply",
            notes="Submitted manually with approved PDF CV.",
        ),
    )
    assert applied.status == "applied_manually"
    assert applied.auto_submit_blocked is True
    assert applied.follow_up_date is not None
    assert applied.external_application_url == "https://nigeriaweb.example/apply"

    for next_status in (
        ApplicationStatus.ASSESSMENT,
        ApplicationStatus.INTERVIEW,
        ApplicationStatus.OFFER,
        ApplicationStatus.WITHDRAWN,
    ):
        updated_st = svc.update_application_record(
            app_rec.id,
            ApplicationRecordUpdate(status=next_status),
        )
        assert updated_st.status == next_status.value

    # Editing an approved package resets approval back to pending_review and clears exports
    edited = svc.update_package(
        pkg.id,
        TailoredPackageUpdate(
            tailored_summary="Updated concise summary highlighting React and Next.js.",
            selected_skills=["React", "NextJS", "TS", "AI Evaluation"],
            tailored_experience_bullets=["Built and deployed Next.js apps with Vercel"],
        ),
    )
    assert edited.approval_status == "pending_review"
    assert edited.docx_cv_path is None
    assert edited.pdf_cv_path is None
    names = [s["name"] for s in edited.selected_skills]
    assert "Next.js" in names and "TypeScript" in names and "AI output evaluation and rating" in names


def test_truthfulness_guard_synonyms_and_anti_fabrication(db_session: Session) -> None:
    ProfileService(db_session).get_or_seed_profile()
    job = _seed_job(
        db_session,
        sid="tailor-hallucinate",
        title="Backend & Medical Specialist",
        company="HallucinateCo",
        location="Remote - US Only",
        description="Requirements: AWS, Kubernetes, Python, and React.",
        availability="unverified",
    )

    class _HallucinatingAI:
        name = "hallucinating-mock"

        def is_available(self) -> bool:
            return True

        def complete_structured(self, *, system_prompt: str, user_prompt: str, response_schema, temperature: float = 0.0):
            if response_schema is ExtractedJobRequirements:
                parsed = ExtractedJobRequirements(required_skills=["AWS", "Kubernetes", "Python", "React"])
            elif response_schema is AISemanticMatchOutput:
                parsed = AISemanticMatchOutput(explanation="Mock match")
            else:
                parsed = AITailoringDraft(
                    tailored_headline="Licensed Medical Laboratory Scientist & AWS Kubernetes Expert",
                    tailored_summary="First-Class Honours graduate fluent in French and authorized to work in the United States.",
                    highlighted_skills=["Python", "ReactJS", "Version Control", "AWS", "Kubernetes"],
                    tailored_experience_bullets=["Built React apps"],
                    cover_letter="Dear Team, I hold First-Class Honours.",
                    tailoring_rationale="Aligned frontend & Python skills.",
                )
            return StructuredLLMResponse(
                parsed=parsed,
                raw_text="{}",
                model="mock-ai",
                tokens_in=50,
                tokens_out=30,
                estimated_cost_usd=0.0001,
            )

    svc = TailoringService(db_session, llm_provider=_HallucinatingAI())
    pkg = svc.generate_for_job(job.id)

    selected_names = [s["name"] for s in pkg.selected_skills]
    # Synonyms ("ReactJS" -> "React", "Version Control" -> "Git") MUST NOT be stripped
    assert "Python" in selected_names
    assert "React" in selected_names
    assert "Git" in selected_names
    assert len(pkg.truthfulness_checks["synonym_mappings"]) >= 2
    # Genuinely unverified missing skills MUST be stripped
    assert "AWS" not in selected_names
    assert "Kubernetes" not in selected_names
    assert pkg.truthfulness_checks["passed"] is False
    assert set(pkg.truthfulness_checks["stripped_unverified_skills"]) == {"AWS", "Kubernetes"}

    with pytest.raises(ValueError, match="truthfulness check"):
        svc.decide_approval(pkg.id, approve=True)

    app_rec = svc.prepare_application_record(job_id=job.id, tailored_package_id=pkg.id)
    with pytest.raises(ValueError, match="excluded"):
        svc.update_application_record(
            app_rec.id,
            ApplicationRecordUpdate(eligibility_confirmed=True),
        )


def test_docx_pdf_export_authorization_and_path_traversal(tmp_path: Path, monkeypatch) -> None:
    # Redirect generated root to tmp_path so tests leave repo clean
    import app.services.document_exporter as exporter

    monkeypatch.setattr(exporter, "GENERATED_ROOT", tmp_path / "generated")

    db_file = tmp_path / "export_api.db"
    app = create_app(database_url=f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=app.state.engine)

    with app.state.session_factory() as s:
        profile = ProfileService(s).get_or_seed_profile()
        job_open = _seed_job(
            s,
            sid="exp-open-1",
            title="AI Output Evaluator",
            company="EvalNigeria",
            location="Lagos, Nigeria",
            description="Requirements: multi-turn prompting, AI output evaluation, React, and Python.",
            availability="open_verified",
        )
        job_excluded = _seed_job(
            s,
            sid="exp-excl-1",
            title="US Only Evaluator",
            company="USOnly",
            location="Remote - US Only",
            description="Requirements: AI output evaluation. Must be US authorized.",
            availability="open_verified",
        )
        job_closed = _seed_job(
            s,
            sid="exp-closed-1",
            title="Closed Evaluator",
            company="ClosedCo",
            location="Lagos, Nigeria",
            description="Requirements: AI output evaluation.",
            availability="closed_verified",
            is_active=False,
        )
        s.commit()
        open_id, excl_id, closed_id = job_open.id, job_excluded.id, job_closed.id
        profile_id = profile.id

    with TestClient(app) as client:
        gen = client.post(f"/api/v1/tailoring/jobs/{open_id}/generate", json={})
        assert gen.status_code == 200
        pkg = gen.json()
        pkg_id = pkg["id"]

        # Unapproved package MUST NOT export or download
        assert client.post(f"/api/v1/tailoring/packages/{pkg_id}/export").status_code == 403
        assert client.get(f"/api/v1/tailoring/packages/{pkg_id}/download/cv/docx").status_code == 403

        # Approve package -> export succeeds
        assert client.post(f"/api/v1/tailoring/packages/{pkg_id}/approve", json={"reviewer_notes": "Approved"}).status_code == 200
        exp = client.post(f"/api/v1/tailoring/packages/{pkg_id}/export")
        assert exp.status_code == 200
        exp_data = exp.json()
        assert exp_data["docx_cv_available"] is True
        assert exp_data["pdf_cv_available"] is True
        assert exp_data["docx_cover_letter_available"] is True
        assert exp_data["pdf_cover_letter_available"] is True

        # Verify DOCX content integrity and PDF header validity
        dl_cv_docx = client.get(f"/api/v1/tailoring/packages/{pkg_id}/download/cv/docx")
        assert dl_cv_docx.status_code == 200
        docx_file = tmp_path / "downloaded_cv.docx"
        docx_file.write_bytes(dl_cv_docx.content)
        doc = Document(str(docx_file))
        docx_text = "\n".join(p.text for p in doc.paragraphs)
        assert "Adekunle Joshua" in docx_text
        assert "Dates unconfirmed in CV" in docx_text
        assert "Medical Laboratory Science" in docx_text

        dl_cv_pdf = client.get(f"/api/v1/tailoring/packages/{pkg_id}/download/cv/pdf")
        assert dl_cv_pdf.status_code == 200
        assert dl_cv_pdf.content.startswith(b"%PDF-")
        assert len(dl_cv_pdf.content) > 1000

        dl_cl_docx = client.get(f"/api/v1/tailoring/packages/{pkg_id}/download/cover_letter/docx")
        dl_cl_pdf = client.get(f"/api/v1/tailoring/packages/{pkg_id}/download/cover_letter/pdf")
        assert dl_cl_docx.status_code == 200 and dl_cl_pdf.status_code == 200
        assert dl_cl_pdf.content.startswith(b"%PDF-")

        # Only cv|cover_letter and docx|pdf are legal download parameters
        assert client.get(f"/api/v1/tailoring/packages/{pkg_id}/download/cv/exe").status_code == 400
        assert client.get(f"/api/v1/tailoring/packages/{pkg_id}/download/resume/pdf").status_code == 400

        # DOCX & PDF share the exact same canonical render model
        with app.state.session_factory() as s:
            from app.models.profile import CareerProfileModel
            from app.models.tailoring import TailoredPackageModel

            pkg_row = s.get(TailoredPackageModel, pkg_id)
            prof_row = s.get(CareerProfileModel, profile_id)
            job_row = s.get(JobOpportunityModel, open_id)
            assert pkg_row and prof_row and job_row
            cv_rm = build_cv_render_model(pkg=pkg_row, profile=prof_row)
            cl_rm = build_cover_letter_render_model(pkg=pkg_row, profile=prof_row, job=job_row)
            assert cv_rm.headline in docx_text
            assert cl_rm.subject_line == "Application for AI Output Evaluator"

        # Editing an approved package revokes export/download authorization immediately
        edit = client.patch(
            f"/api/v1/tailoring/packages/{pkg_id}",
            json={"cover_letter": "Edited cover letter pending re-approval."},
        )
        assert edit.status_code == 200
        assert edit.json()["approval_status"] == "pending_review"
        assert client.get(f"/api/v1/tailoring/packages/{pkg_id}/download/cv/docx").status_code == 403

        # Excluded & closed jobs cannot be exported as final application documents even if approved as reference
        g_ex = client.post(f"/api/v1/tailoring/jobs/{excl_id}/generate", json={}).json()
        client.post(f"/api/v1/tailoring/packages/{g_ex['id']}/approve", json={})
        assert client.post(f"/api/v1/tailoring/packages/{g_ex['id']}/export").status_code == 400

        g_cl = client.post(f"/api/v1/tailoring/jobs/{closed_id}/generate", json={}).json()
        client.post(f"/api/v1/tailoring/packages/{g_cl['id']}/approve", json={})
        assert client.post(f"/api/v1/tailoring/packages/{g_cl['id']}/export").status_code == 400

        # Invalid IDs and path traversal checks
        assert client.get("/api/v1/tailoring/packages/nonexistent-id/download/cv/docx").status_code == 404
        with pytest.raises(ValueError, match="Invalid package"):
            safe_package_dir("../../../etc/passwd")
        with pytest.raises(ValueError, match="Invalid package"):
            safe_package_dir("..\\windows\\system32")

    app.state.engine.dispose()

def test_strict_preparation_rejects_excluded_and_closed_jobs(db_session: Session) -> None:
    ProfileService(db_session).get_or_seed_profile()
    excluded = _seed_job(
        db_session,
        sid="strict-excluded-1",
        title="US Only Engineer",
        company="USOnly",
        location="Remote - US Only",
        description="Requirements: Python. Must be US authorized.",
    )
    closed = _seed_job(
        db_session,
        sid="strict-closed-1",
        title="Closed Engineer",
        company="ClosedCo",
        location="Lagos, Nigeria",
        description="Requirements: Python.",
        availability="closed_verified",
        is_active=False,
    )
    svc = TailoringService(db_session)

    with pytest.raises(ValueError, match="excludes Nigeria"):
        svc.generate_for_job(excluded.id, allow_ineligible_draft=False)
    with pytest.raises(ValueError, match="closed or inactive"):
        svc.generate_for_job(closed.id, allow_ineligible_draft=False)

    # Reference drafts remain available only when explicitly requested.
    assert svc.generate_for_job(excluded.id, allow_ineligible_draft=True).approval_status == "pending_review"


def test_application_tracking_persists_across_sessions(db_session: Session) -> None:
    ProfileService(db_session).get_or_seed_profile()
    job = _seed_job(
        db_session,
        sid="persist-1",
        title="Backend Developer",
        company="PersistCo",
        location="Lagos, Nigeria",
        description="Requirements: Python, FastAPI, SQL.",
        availability="open_verified",
    )
    svc = TailoringService(db_session)
    pkg = svc.generate_for_job(job.id)
    svc.decide_approval(pkg.id, approve=True)
    app_rec = svc.prepare_application_record(job_id=job.id, tailored_package_id=pkg.id)

    follow_up = datetime(2027, 1, 15, 9, 0, tzinfo=UTC)
    svc.update_application_record(
        app_rec.id,
        ApplicationRecordUpdate(
            eligibility_confirmed=True,
            liveness_confirmed=True,
            submission_channel="Company careers page",
        ),
    )
    svc.update_application_record(
        app_rec.id,
        ApplicationRecordUpdate(status=ApplicationStatus.APPLIED_MANUALLY, follow_up_date=follow_up),
    )
    db_session.commit()
    db_session.expire_all()

    reloaded = TailoringService(db_session)._repo.get_application(app_rec.id)  # noqa: SLF001
    assert reloaded is not None
    assert reloaded.status == ApplicationStatus.APPLIED_MANUALLY.value
    assert reloaded.follow_up_date is not None
    assert reloaded.submission_channel == "Company careers page"
    assert reloaded.applied_at is not None
    assert reloaded.auto_submit_blocked is True
