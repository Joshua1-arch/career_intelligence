"""Tests for Phase 6: Job Requirements Analysis, Learning Plan, Application Destination & Submission."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database.session import create_db_engine, create_session_factory
from app.main import create_app
from app.models.job import Base, JobOpportunityModel
from app.models.profile import CareerProfileModel, ProfileSkillModel
from app.models.tailoring import TailoredPackageModel


@pytest.fixture()
def workflow_env(tmp_path: Path):
    db_file = tmp_path / "phase6_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(engine)
    sf = create_session_factory(engine)

    with sf() as s:
        profile = CareerProfileModel(
            id="prof-p6",
            full_name="Ada Lovelace",
            headline="Full-Stack Python & AI Evaluation Engineer",
            primary_location="Lagos, Nigeria",
        )
        s.add(profile)
        s.flush()
        s.add(
            ProfileSkillModel(
                profile_id=profile.id,
                name="Python",
                category="technical_skill",
                proficiency="Advanced",
                verification_status="cv_stated",
            )
        )
        # Job 1: direct application_url, eligible, open, mandatory + preferred skills
        s.add(
            JobOpportunityModel(
                id="job-direct",
                source="greenhouse",
                source_id="gh-1",
                company_name="Acme AI",
                title="Senior Python & Rust Engineer",
                location_raw="Remote - Nigeria",
                country_eligibility_status="explicitly_eligible",
                eligibility_evidence="Explicitly accepts Nigeria",
                is_active=True,
                application_availability="open_verified",
                listing_url="https://boards.greenhouse.io/acme/jobs/1",
                canonical_url="https://boards.greenhouse.io/acme/jobs/1",
                application_url="https://careers.acme.example/apply/1",
                normalized_skills=["Python", "Rust"],
                education_requirements="B.Sc in Computer Science",
                experience_level="senior",
                description_raw=(
                    "Required: Python and Rust. "
                    "Preferred: Docker is a plus. "
                    "Must hold B.Sc in Computer Science. Portfolio optional."
                ),
                description_normalized=(
                    "Required: Python and Rust. "
                    "Preferred: Docker is a plus. "
                    "Must hold B.Sc in Computer Science. Portfolio optional."
                ),
            )
        )
        # Job 2: no application_url -> fallback to listing_url
        s.add(
            JobOpportunityModel(
                id="job-listing-only",
                source="myjobmag",
                source_id="mjm-1",
                company_name="Lagos Health",
                title="Medical Lab Scientist",
                location_raw="Lagos, Nigeria",
                country_eligibility_status="explicitly_eligible",
                is_active=True,
                application_availability="unverified",
                listing_url="https://www.myjobmag.com/job/med-lab-1",
                canonical_url="https://www.myjobmag.com/job/med-lab-1",
                application_url=None,
                normalized_skills=["Python"],
                description_raw="Seeking Medical Lab Scientist in Lagos.",
                description_normalized="Seeking Medical Lab Scientist in Lagos.",
            )
        )
        # Job 3: excluded job (cannot submit)
        s.add(
            JobOpportunityModel(
                id="job-excluded",
                source="ashby",
                source_id="ash-ex",
                company_name="US Only Corp",
                title="Backend Engineer",
                location_raw="US Only",
                country_eligibility_status="excluded",
                is_active=True,
                application_availability="open_verified",
                listing_url="https://jobs.ashbyhq.com/usonly/1",
                canonical_url="https://jobs.ashbyhq.com/usonly/1",
                application_url="https://jobs.ashbyhq.com/usonly/1/apply",
                description_raw="US work authorization required.",
                description_normalized="US work authorization required.",
            )
        )
        s.commit()

    app = create_app(database_url=db_url)
    with TestClient(app) as client:
        yield client, sf
    engine.dispose()


def test_requirements_analysis_skill_confirm_learning_plan_and_no_duplicates(workflow_env) -> None:
    client, sf = workflow_env

    # 1. Initial requirements analysis: Python matched, Rust/Docker missing/unverified
    res = client.get("/api/v1/jobs/job-direct/requirements-analysis")
    assert res.status_code == 200
    data = res.json()
    have_names = {s["skill"].lower() for s in data["skills_i_have"]}
    missing_map = {s["skill"].lower(): s for s in data["missing_or_unverified_skills"]}
    assert "python" in have_names
    assert "rust" in missing_map
    assert missing_map["rust"]["requirement_type"] == "mandatory"
    assert missing_map["docker"]["requirement_type"] == "preferred"
    assert any(r["category"] == "education" for r in data["other_requirements"])
    assert "Portfolio / GitHub" in data["special_document_requirements"]

    # Destination classification: company_website vs original_listing
    assert data["application_destination"]["destination_type"] == "company_website"
    assert data["application_destination"]["destination_label"] == "Apply on Company Website"
    assert data["application_destination"]["primary_url"] == "https://careers.acme.example/apply/1"

    res2 = client.get("/api/v1/jobs/job-listing-only/requirements-analysis").json()
    assert res2["application_destination"]["destination_type"] == "original_listing"
    assert res2["application_destination"]["destination_label"] == "View Original Job Listing"
    assert res2["application_destination"]["primary_url"] == "https://www.myjobmag.com/job/med-lab-1"

    # Baseline match before confirming Rust
    match_before = client.post("/api/v1/matching/jobs/job-direct").json()

    # 2. Confirm existing skill ("Rust") -> updates profile & prevents duplicates
    s1 = client.post(
        "/api/v1/profile/skills",
        json={"name": "Rust", "proficiency": "Intermediate", "verification_status": "user_confirmed"},
    )
    assert s1.status_code == 200
    s2 = client.post(
        "/api/v1/profile/skills",
        json={"name": "rust", "proficiency": "Advanced", "verification_status": "user_confirmed"},
    )
    assert s2.status_code == 200
    assert s1.json()["id"] == s2.json()["id"]  # No duplicate created

    # Subsequent matching & tailoring immediately use confirmed skill "Rust"
    match_after = client.post("/api/v1/matching/jobs/job-direct?force_refresh=true").json()
    assert match_after["overall_score"] > match_before["overall_score"]
    assert any("rust" in st.lower() for st in match_after["strengths"])

    # 3. Add "Docker" to Learning Plan (never falsely added to CV skills!)
    lp1 = client.post(
        "/api/v1/profile/learning-plan",
        json={"skill_name": "Docker", "target_job_id": "job-direct", "context": "Preferred for Acme AI"},
    )
    assert lp1.status_code == 200
    lp_dup = client.post(
        "/api/v1/profile/learning-plan",
        json={"skill_name": "docker", "target_job_id": "job-listing-only", "context": "Also seen elsewhere"},
    )
    assert lp_dup.status_code == 200
    assert lp1.json()["id"] == lp_dup.json()["id"]  # No duplicate learning plan item

    # Docker must NOT be in verified profile skills or tailored CV yet
    prof = client.get("/api/v1/profile").json()
    assert "docker" not in {s["name"].lower() for s in prof["skills"]}

    # 4. Generate tailored package for job-direct; Rust IS included, Docker is NOT
    pkg = client.post("/api/v1/tailoring/jobs/job-direct/generate", json={}).json()
    selected_names = {s["name"] if isinstance(s, dict) else s for s in pkg["selected_skills"]}
    assert "Rust" in selected_names
    assert "Docker" not in selected_names

    # 5. Update learning plan status -> completed -> does NOT auto-add to profile until promoted
    upd_lp = client.patch(
        f"/api/v1/profile/learning-plan/{lp1.json()['id']}",
        json={"status": "completed"},
    )
    assert upd_lp.status_code == 200
    assert upd_lp.json()["status"] == "completed"
    prof_after_complete = client.get("/api/v1/profile").json()
    assert "docker" not in {s["name"].lower() for s in prof_after_complete["skills"]}

    prom = client.post(f"/api/v1/profile/learning-plan/{lp1.json()['id']}/promote?proficiency=Intermediate")
    assert prom.status_code == 200
    assert prom.json()["learning_item"]["status"] == "acquired"
    assert prom.json()["verified_skill"]["name"] == "Docker"


def test_checklist_and_external_submission_gates(workflow_env) -> None:
    client, _ = workflow_env

    # Generate package (unapproved initially) and prepare application
    pkg = client.post("/api/v1/tailoring/jobs/job-direct/generate", json={}).json()
    app_rec = client.post(
        "/api/v1/applications",
        json={"job_id": "job-direct", "tailored_package_id": pkg["id"]},
    ).json()
    assert app_rec["status"] == "ready_for_review"

    # Persist checklist without changing submission status
    chk = client.patch(
        f"/api/v1/applications/{app_rec['id']}",
        json={"preparation_checklist": {"review_requirements": True, "open_destination": True}},
    )
    assert chk.status_code == 200
    assert chk.json()["preparation_checklist"]["open_destination"] is True
    assert chk.json()["status"] == "ready_for_review"  # Opening Apply did NOT mark submitted

    # "Not submitted yet" keeps pre-submit status
    not_sub = client.post(
        "/api/v1/applications/confirm-submission",
        json={"job_id": "job-direct", "submitted": False, "notes": "Will submit tonight"},
    )
    assert not_sub.status_code == 200
    assert not_sub.json()["status"] == "ready_for_review"

    # Attempting to confirm submission before package approval is blocked (400)
    blocked = client.post(
        "/api/v1/applications/confirm-submission",
        json={"job_id": "job-direct", "submitted": True},
    )
    assert blocked.status_code == 400

    # Approve package, then confirm external submission
    client.post(f"/api/v1/tailoring/packages/{pkg['id']}/approve", json={"decision": "approved"})
    confirmed = client.post(
        "/api/v1/applications/confirm-submission",
        json={
            "job_id": "job-direct",
            "submitted": True,
            "submission_reference": "ACME-2026-881",
            "notes": "Submitted via Acme careers portal",
        },
    )
    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["status"] == "applied_manually"
    assert body["submission_reference"] == "ACME-2026-881"
    assert body["applied_at"] is not None

    # No duplicate application records created
    all_apps = client.get("/api/v1/applications").json()
    assert len([a for a in all_apps if a["job_id"] == "job-direct"]) == 1

    # Timeline event recorded
    tl = client.get(f"/api/v1/applications/{body['id']}/timeline").json()
    assert any(ev["event_type"] == "status_change" and ev["to_status"] == "applied_manually" for ev in tl)

    # Excluded job cannot be confirmed as submitted
    ex = client.post(
        "/api/v1/applications/confirm-submission",
        json={"job_id": "job-excluded", "submitted": True},
    )
    assert ex.status_code == 400
