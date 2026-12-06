"""FastAPI endpoints for Master Career Profile, sections, claims, and confirmation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.routes import get_db
from app.schemas.profile import (
    CareerProfileOut,
    CertificationIn,
    CertificationOut,
    CertificationUpdate,
    ClaimActionRequest,
    ClaimIn,
    ClaimOut,
    ClaimUpdate,
    EducationIn,
    EducationOut,
    EducationUpdate,
    ExperienceIn,
    ExperienceOut,
    ExperienceUpdate,
    LanguageIn,
    LanguageOut,
    LanguageUpdate,
    LearningPlanItemIn,
    LearningPlanItemOut,
    LearningPlanItemUpdate,
    ProfileCompletenessOut,
    ProfileCreate,
    ProfileUpdate,
    ProjectIn,
    ProjectOut,
    ProjectUpdate,
    SkillIn,
    SkillOut,
    SkillUpdate,
)
from app.services.profile_service import ProfileService

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


@router.get("", response_model=CareerProfileOut)
def get_profile(db: Session = Depends(get_db)) -> CareerProfileOut:
    """Return the master career profile (seeding from CV on first access)."""
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return svc.to_out(profile)


@router.post("", response_model=CareerProfileOut)
def create_or_seed_profile(
    payload: ProfileCreate | None = None,
    db: Session = Depends(get_db),
) -> CareerProfileOut:
    """Create or seed the master career profile."""
    svc = ProfileService(db)
    profile = svc.create_or_replace_seed(payload)
    return svc.to_out(profile)


@router.patch("", response_model=CareerProfileOut)
def update_profile(
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
) -> CareerProfileOut:
    """Update top-level identity, summary, preferences, or work authorization."""
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    updated = svc.repo.update_profile(profile, payload)
    refreshed = svc.repo.get_primary_profile()
    assert refreshed is not None
    return svc.to_out(refreshed if updated else profile)


@router.get("/completeness", response_model=ProfileCompletenessOut)
def get_profile_completeness(db: Session = Depends(get_db)) -> ProfileCompletenessOut:
    """Return verification status breakdown and unconfirmed profile prompts."""
    return ProfileService(db).get_completeness()


# ── Skills ───────────────────────────────────────────────────────────────────


@router.get("/skills", response_model=list[SkillOut])
def list_skills(db: Session = Depends(get_db)) -> list[SkillOut]:
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return [SkillOut.model_validate(s) for s in svc.repo.list_skills(profile.id)]


@router.post("/skills", response_model=SkillOut)
def add_skill(payload: SkillIn, db: Session = Depends(get_db)) -> SkillOut:
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return SkillOut.model_validate(svc.repo.add_skill(profile.id, payload))


@router.patch("/skills/{skill_id}", response_model=SkillOut)
def update_skill(
    skill_id: str, payload: SkillUpdate, db: Session = Depends(get_db)
) -> SkillOut:
    updated = ProfileService(db).repo.update_skill(skill_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Skill not found")
    return SkillOut.model_validate(updated)


@router.delete("/skills/{skill_id}")
def delete_skill(skill_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    if not ProfileService(db).repo.delete_skill(skill_id):
        raise HTTPException(status_code=404, detail="Skill not found")
    return {"deleted": True}


# ── Education / Experience / Projects / Languages / Certifications ───────────


@router.post("/education", response_model=EducationOut)
def add_education(payload: EducationIn, db: Session = Depends(get_db)) -> EducationOut:
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return EducationOut.model_validate(svc.repo.add_education(profile.id, payload))


@router.patch("/education/{edu_id}", response_model=EducationOut)
def update_education(
    edu_id: str, payload: EducationUpdate, db: Session = Depends(get_db)
) -> EducationOut:
    updated = ProfileService(db).repo.update_education(edu_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Education entry not found")
    return EducationOut.model_validate(updated)


@router.delete("/education/{edu_id}")
def delete_education(edu_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    if not ProfileService(db).repo.delete_education(edu_id):
        raise HTTPException(status_code=404, detail="Education entry not found")
    return {"deleted": True}


@router.post("/experiences", response_model=ExperienceOut)
def add_experience(payload: ExperienceIn, db: Session = Depends(get_db)) -> ExperienceOut:
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return ExperienceOut.model_validate(svc.repo.add_experience(profile.id, payload))


@router.patch("/experiences/{exp_id}", response_model=ExperienceOut)
def update_experience(
    exp_id: str, payload: ExperienceUpdate, db: Session = Depends(get_db)
) -> ExperienceOut:
    updated = ProfileService(db).repo.update_experience(exp_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Experience entry not found")
    return ExperienceOut.model_validate(updated)


@router.delete("/experiences/{exp_id}")
def delete_experience(exp_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    if not ProfileService(db).repo.delete_experience(exp_id):
        raise HTTPException(status_code=404, detail="Experience entry not found")
    return {"deleted": True}


@router.post("/projects", response_model=ProjectOut)
def add_project(payload: ProjectIn, db: Session = Depends(get_db)) -> ProjectOut:
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return ProjectOut.model_validate(svc.repo.add_project(profile.id, payload))


@router.patch("/projects/{proj_id}", response_model=ProjectOut)
def update_project(
    proj_id: str, payload: ProjectUpdate, db: Session = Depends(get_db)
) -> ProjectOut:
    updated = ProfileService(db).repo.update_project(proj_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectOut.model_validate(updated)


@router.delete("/projects/{proj_id}")
def delete_project(proj_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    if not ProfileService(db).repo.delete_project(proj_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return {"deleted": True}


@router.post("/languages", response_model=LanguageOut)
def add_language(payload: LanguageIn, db: Session = Depends(get_db)) -> LanguageOut:
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return LanguageOut.model_validate(svc.repo.add_language(profile.id, payload))


@router.patch("/languages/{lang_id}", response_model=LanguageOut)
def update_language(
    lang_id: str, payload: LanguageUpdate, db: Session = Depends(get_db)
) -> LanguageOut:
    updated = ProfileService(db).repo.update_language(lang_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Language not found")
    return LanguageOut.model_validate(updated)


@router.delete("/languages/{lang_id}")
def delete_language(lang_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    if not ProfileService(db).repo.delete_language(lang_id):
        raise HTTPException(status_code=404, detail="Language not found")
    return {"deleted": True}


@router.post("/certifications", response_model=CertificationOut)
def add_certification(
    payload: CertificationIn, db: Session = Depends(get_db)
) -> CertificationOut:
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return CertificationOut.model_validate(svc.repo.add_certification(profile.id, payload))


@router.patch("/certifications/{cert_id}", response_model=CertificationOut)
def update_certification(
    cert_id: str, payload: CertificationUpdate, db: Session = Depends(get_db)
) -> CertificationOut:
    updated = ProfileService(db).repo.update_certification(cert_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Certification not found")
    return CertificationOut.model_validate(updated)


@router.delete("/certifications/{cert_id}")
def delete_certification(cert_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    if not ProfileService(db).repo.delete_certification(cert_id):
        raise HTTPException(status_code=404, detail="Certification not found")
    return {"deleted": True}


# ── Claims & Verification ────────────────────────────────────────────────────


@router.get("/claims", response_model=list[ClaimOut])
def list_claims(db: Session = Depends(get_db)) -> list[ClaimOut]:
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return [ClaimOut.model_validate(c) for c in svc.repo.list_claims(profile.id)]


@router.post("/claims", response_model=ClaimOut)
def add_claim(payload: ClaimIn, db: Session = Depends(get_db)) -> ClaimOut:
    svc = ProfileService(db)
    profile = svc.get_or_seed_profile()
    return ClaimOut.model_validate(svc.repo.add_claim(profile.id, payload))


@router.patch("/claims/{claim_id}", response_model=ClaimOut)
def update_claim(
    claim_id: str, payload: ClaimUpdate, db: Session = Depends(get_db)
) -> ClaimOut:
    updated = ProfileService(db).repo.update_claim(claim_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    return ClaimOut.model_validate(updated)


@router.post("/claims/{claim_id}/confirm", response_model=ClaimOut)
def confirm_claim(
    claim_id: str,
    payload: ClaimActionRequest | None = None,
    db: Session = Depends(get_db),
) -> ClaimOut:
    updated = ProfileService(db).repo.set_claim_status(
        claim_id,
        "user_confirmed",
        payload.reviewer_notes if payload else None,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    return ClaimOut.model_validate(updated)


@router.post("/claims/{claim_id}/reject", response_model=ClaimOut)
def reject_claim(
    claim_id: str,
    payload: ClaimActionRequest | None = None,
    db: Session = Depends(get_db),
) -> ClaimOut:
    updated = ProfileService(db).repo.set_claim_status(
        claim_id,
        "rejected",
        payload.reviewer_notes if payload else None,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    return ClaimOut.model_validate(updated)


@router.delete("/claims/{claim_id}")
def delete_claim(claim_id: str, db: Session = Depends(get_db)) -> dict[str, bool]:
    if not ProfileService(db).repo.delete_claim(claim_id):
        raise HTTPException(status_code=404, detail="Claim not found")
    return {"deleted": True}


# ── Learning Plan (skills to develop; separate from CV skills) ────────────────


@router.get("/learning-plan", response_model=list[LearningPlanItemOut])
def list_learning_plan(db: Session = Depends(get_db)) -> list[LearningPlanItemOut]:
    service = ProfileService(db)
    profile = service.get_or_seed_profile()
    return [
        LearningPlanItemOut.model_validate(item)
        for item in service.repo.list_learning_plan(profile.id)
    ]


@router.post("/learning-plan", response_model=LearningPlanItemOut)
def add_learning_plan_item(
    payload: LearningPlanItemIn,
    db: Session = Depends(get_db),
) -> LearningPlanItemOut:
    service = ProfileService(db)
    profile = service.get_or_seed_profile()
    item = service.repo.add_learning_plan_item(profile.id, payload)
    return LearningPlanItemOut.model_validate(item)


@router.patch("/learning-plan/{item_id}", response_model=LearningPlanItemOut)
def update_learning_plan_item(
    item_id: str,
    payload: LearningPlanItemUpdate,
    db: Session = Depends(get_db),
) -> LearningPlanItemOut:
    updated = ProfileService(db).repo.update_learning_plan_item(item_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Learning plan item not found")
    return LearningPlanItemOut.model_validate(updated)


@router.post("/learning-plan/{item_id}/promote")
def promote_learning_plan_item(
    item_id: str,
    proficiency: str | None = None,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    res = ProfileService(db).repo.promote_learning_plan_item(
        item_id, proficiency=proficiency
    )
    if res is None:
        raise HTTPException(status_code=404, detail="Learning plan item not found")
    item, skill = res
    return {
        "learning_item": LearningPlanItemOut.model_validate(item),
        "verified_skill": SkillOut.model_validate(skill),
    }


@router.delete("/learning-plan/{item_id}")
def delete_learning_plan_item(
    item_id: str, db: Session = Depends(get_db)
) -> dict[str, bool]:
    if not ProfileService(db).repo.delete_learning_plan_item(item_id):
        raise HTTPException(status_code=404, detail="Learning plan item not found")
    return {"deleted": True}
