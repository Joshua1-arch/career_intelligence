"""Phase 4 Stage 1 tests: CV tailoring, truthfulness guardrails, approval gate, and tracking."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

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

    import pytest

    with pytest.raises(ValueError, match="explicitly approved"):
        svc.update_application_record(
            app_rec.id,
            ApplicationRecordUpdate(status=ApplicationStatus.SUBMITTED_MANUALLY),
        )

    approved = svc.decide_approval(pkg.id, approve=True, reviewer_notes="Verified CV diff.")
    assert approved.approval_status == "approved"
    assert approved.approved_at is not None

    submitted = svc.update_application_record(
        app_rec.id,
        ApplicationRecordUpdate(
            status=ApplicationStatus.SUBMITTED_MANUALLY,
            submission_channel="Company career page",
        ),
    )
    assert submitted.status == "submitted_manually"
    assert submitted.auto_submit_blocked is True

    # Editing an approved package resets approval back to pending_review
    edited = svc.update_package(
        pkg.id,
        TailoredPackageUpdate(tailored_summary="Updated concise summary highlighting React and Next.js."),
    )
    assert edited.approval_status == "pending_review"


def test_truthfulness_guard_strips_hallucinated_skills_and_blocks_fabricated_claims(
    db_session: Session,
) -> None:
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
                    highlighted_skills=["Python", "React", "AWS", "Kubernetes"],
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
    assert "Python" in selected_names
    assert "React" in selected_names
    # Fabricated missing skills MUST be stripped
    assert "AWS" not in selected_names
    assert "Kubernetes" not in selected_names
    assert pkg.truthfulness_checks["passed"] is False
    assert set(pkg.truthfulness_checks["stripped_unverified_skills"]) == {"AWS", "Kubernetes"}

    # Cannot approve package with blocked unverified inferences
    import pytest

    with pytest.raises(ValueError, match="truthfulness check"):
        svc.decide_approval(pkg.id, approve=True)

    # Job excludes Nigeria -> missing_qualification_warnings flags blocker & prevents eligibility confirmation
    assert any(w["category"] == "eligibility" and w["severity"] == "blocker" for w in pkg.missing_qualification_warnings)
    app_rec = svc.prepare_application_record(job_id=job.id, tailored_package_id=pkg.id)
    with pytest.raises(ValueError, match="excluded"):
        svc.update_application_record(
            app_rec.id,
            ApplicationRecordUpdate(eligibility_confirmed=True),
        )


def test_tailoring_and_applications_api_endpoints(tmp_path: Path) -> None:
    db_file = tmp_path / "tailoring_api.db"
    app = create_app(database_url=f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=app.state.engine)

    with app.state.session_factory() as s:
        job = _seed_job(
            s,
            sid="api-tailor-1",
            title="AI Output Evaluator",
            company="EvalCo",
            location="Lagos, Nigeria",
            description="Requirements: multi-turn prompting, AI output evaluation, fact-checking.",
            availability="open_verified",
        )
        s.commit()
        job_id = job.id

    with TestClient(app) as client:
        gen = client.post(f"/api/v1/tailoring/jobs/{job_id}/generate", json={})
        assert gen.status_code == 200
        pkg = gen.json()
        assert pkg["approval_status"] == "pending_review"

        app_resp = client.post("/api/v1/applications", json={"job_id": job_id, "tailored_package_id": pkg["id"]})
        assert app_resp.status_code == 200
        app_id = app_resp.json()["id"]

        appr = client.post(f"/api/v1/tailoring/packages/{pkg['id']}/approve", json={"reviewer_notes": "LGTM"})
        assert appr.status_code == 200
        assert appr.json()["approval_status"] == "approved"

        upd = client.patch(
            f"/api/v1/applications/{app_id}",
            json={"status": "approved_for_manual_apply"},
        )
        assert upd.status_code == 200
        assert upd.json()["status"] == "approved_for_manual_apply"
        assert upd.json()["auto_submit_blocked"] is True

        listed = client.get("/api/v1/applications").json()
        assert len(listed) == 1

    app.state.engine.dispose()
