"""Tests for Master Career Profile seeding, CRUD, claims verification, and completeness."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.profile import CareerProfileModel
from app.schemas.profile import ClaimIn, SkillCategory, SkillIn
from app.services.profile_service import ProfileService
from app.services.profile_verification import compute_profile_completeness


def test_cv_seed_preserves_facts_and_leaves_unconfirmed_fields_unknown(
    db_session: Session,
) -> None:
    svc = ProfileService(db_session)
    profile = svc.get_or_seed_profile()

    assert profile.full_name == "Adekunle Joshua"
    assert "AI Evaluator" in profile.headline
    assert profile.source_document == "Adekunle_Joshua_CV_Corrected.pdf"
    assert len(profile.education) == 2
    assert len(profile.experiences) == 5
    assert len(profile.projects) == 2
    assert len(profile.skills) >= 40
    assert len(profile.certifications) == 0  # never invented

    # Undated roles must remain None, not fabricated
    tutor = next(e for e in profile.experiences if e.role_title == "Tutor")
    assert tutor.start_date is None
    assert tutor.verification_status == "needs_confirmation"

    # French proficiency must remain None, not assumed fluent/native
    french = next(l for l in profile.languages if l.language == "French")
    assert french.proficiency is None
    assert french.verification_status == "needs_confirmation"

    # Unconfirmed foreign work authorization / relocation remain empty/None
    assert profile.work_authorization_countries == []
    assert profile.willing_to_relocate is None

    comp = compute_profile_completeness(profile)
    assert comp.completeness_percentage < 100.0
    assert "not suitability" in comp.completeness_note
    assert any(q.field_key == "french_proficiency" for q in comp.pending_questions)
    assert any(q.field_key == "work_authorization_countries" for q in comp.pending_questions)


def test_profile_claim_confirmation_rejection_and_version_bump(
    db_session: Session,
) -> None:
    svc = ProfileService(db_session)
    profile = svc.get_or_seed_profile()
    initial_version = profile.version

    claim = svc.repo.add_claim(
        profile.id,
        ClaimIn(
            claim="Completed internal rubric QA pilot",
            category="ai_evaluation",
            source="user_input",
            source_section="Experience",
            verification_status="needs_confirmation",
        ),
    )
    assert profile.version == initial_version + 1

    confirmed = svc.repo.set_claim_status(claim.id, "user_confirmed", "Verified by user")
    assert confirmed is not None
    assert confirmed.verification_status == "user_confirmed"
    assert len(confirmed.evidence_history) == 2
    assert profile.version == initial_version + 2

    rejected = svc.repo.set_claim_status(claim.id, "rejected", "Remove claim")
    assert rejected is not None
    assert rejected.verification_status == "rejected"
    assert len(rejected.evidence_history) == 3

    added_skill = svc.repo.add_skill(
        profile.id,
        SkillIn(name="FastAPI", category=SkillCategory.TECHNICAL_SKILL),
    )
    assert added_skill.name == "FastAPI"
    assert svc.repo.delete_skill(added_skill.id) is True


def test_profile_api_persistence_and_section_edits(tmp_path: Path) -> None:
    db_file = tmp_path / "profile_api.db"
    app = create_app(database_url=f"sqlite:///{db_file.as_posix()}")
    from app.models import Base

    Base.metadata.create_all(bind=app.state.engine)

    with TestClient(app) as client:
        resp = client.get("/api/v1/profile")
        assert resp.status_code == 200
        data = resp.json()
        assert data["full_name"] == "Adekunle Joshua"
        v1 = data["version"]

        # Confirm relocation & work authorization via PATCH
        patch_resp = client.patch(
            "/api/v1/profile",
            json={
                "primary_location": "Nigeria",
                "work_authorization_countries": ["Nigeria"],
                "willing_to_relocate": True,
                "employment_types": ["contract", "full-time"],
            },
        )
        assert patch_resp.status_code == 200
        updated = patch_resp.json()
        assert updated["version"] == v1 + 1
        assert updated["work_authorization_countries"] == ["Nigeria"]

        # Confirm French proficiency
        french = next(l for l in updated["languages"] if l["language"] == "French")
        lang_resp = client.patch(
            f"/api/v1/profile/languages/{french['id']}",
            json={"proficiency": "Basic", "verification_status": "user_confirmed"},
        )
        assert lang_resp.status_code == 200
        assert lang_resp.json()["proficiency"] == "Basic"

        # Add, update, and delete skill
        sk_resp = client.post(
            "/api/v1/profile/skills",
            json={"name": "SQL", "category": "technical_skill"},
        )
        assert sk_resp.status_code == 200
        sk_id = sk_resp.json()["id"]
        assert client.patch(
            f"/api/v1/profile/skills/{sk_id}",
            json={"proficiency": "Intermediate"},
        ).status_code == 200
        assert client.delete(f"/api/v1/profile/skills/{sk_id}").status_code == 200

        # Confirm & reject claims
        claims = client.get("/api/v1/profile/claims").json()
        assert len(claims) > 0
        c_id = claims[0]["id"]
        assert client.post(
            f"/api/v1/profile/claims/{c_id}/confirm",
            json={"reviewer_notes": "Confirmed"},
        ).json()["verification_status"] == "user_confirmed"
        assert client.post(
            f"/api/v1/profile/claims/{c_id}/reject",
            json={"reviewer_notes": "Not relevant"},
        ).json()["verification_status"] == "rejected"

        comp = client.get("/api/v1/profile/completeness").json()
        assert comp["completeness_percentage"] > 40.0

    app.state.engine.dispose()
