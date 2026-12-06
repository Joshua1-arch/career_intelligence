"""Repository for the Master Career Profile, sections, and traceable claims."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.profile import (
    CareerProfileModel,
    LearningPlanItemModel,
    ProfileCertificationModel,
    ProfileClaimModel,
    ProfileEducationModel,
    ProfileExperienceModel,
    ProfileLanguageModel,
    ProfileProjectModel,
    ProfileSkillModel,
)
from app.schemas.profile import (
    CertificationIn,
    CertificationUpdate,
    ClaimIn,
    ClaimUpdate,
    LearningPlanItemIn,
    LearningPlanItemUpdate,
    SkillCategory,
    VerificationStatus,
    EducationIn,
    EducationUpdate,
    ExperienceIn,
    ExperienceUpdate,
    LanguageIn,
    LanguageUpdate,
    ProfileCreate,
    ProfileUpdate,
    ProjectIn,
    ProjectUpdate,
    SkillIn,
    SkillUpdate,
)

RowT = TypeVar("RowT")


class ProfileRepository:
    """Data-access layer over the master career profile and related entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_primary_profile(self) -> CareerProfileModel | None:
        """Return the primary career profile with all child collections loaded."""
        stmt = (
            select(CareerProfileModel)
            .options(
                selectinload(CareerProfileModel.education),
                selectinload(CareerProfileModel.experiences),
                selectinload(CareerProfileModel.projects),
                selectinload(CareerProfileModel.skills),
                selectinload(CareerProfileModel.languages),
                selectinload(CareerProfileModel.certifications),
                selectinload(CareerProfileModel.claims),
            )
            .order_by(CareerProfileModel.created_at.asc())
        )
        return self._session.execute(stmt).scalars().first()

    def create_profile(self, payload: ProfileCreate) -> CareerProfileModel:
        profile = CareerProfileModel(**payload.model_dump(), version=1)
        self._session.add(profile)
        self._session.flush()
        return profile

    def update_profile(
        self, profile: CareerProfileModel, payload: ProfileUpdate
    ) -> CareerProfileModel:
        updates = payload.model_dump(exclude_unset=True)
        for key, value in updates.items():
            setattr(profile, key, value)
        if updates:
            profile.version += 1
        self._session.flush()
        return profile

    def _bump_version(self, profile_id: str) -> None:
        profile = self._session.get(CareerProfileModel, profile_id)
        if profile is not None:
            profile.version += 1
            self._session.flush()

    def _add_child(self, model_cls: type[RowT], profile_id: str, data: dict[str, Any]) -> RowT:
        row = model_cls(profile_id=profile_id, **data)  # type: ignore[call-arg]
        self._session.add(row)
        self._bump_version(profile_id)
        self._session.flush()
        return row

    def _update_child(
        self, model_cls: type[RowT], row_id: str, updates: dict[str, Any]
    ) -> RowT | None:
        row = self._session.get(model_cls, row_id)
        if row is None:
            return None
        for key, value in updates.items():
            if hasattr(value, "value"):
                value = value.value
            setattr(row, key, value)
        if updates:
            self._bump_version(getattr(row, "profile_id"))
        self._session.flush()
        return row

    def _delete_child(self, model_cls: type[RowT], row_id: str) -> bool:
        row = self._session.get(model_cls, row_id)
        if row is None:
            return False
        pid = getattr(row, "profile_id")
        self._session.delete(row)
        self._bump_version(pid)
        self._session.flush()
        return True

    # ── Skills ───────────────────────────────────────────────────────────────
    def list_skills(self, profile_id: str) -> list[ProfileSkillModel]:
        return list(
            self._session.execute(
                select(ProfileSkillModel)
                .where(ProfileSkillModel.profile_id == profile_id)
                .order_by(ProfileSkillModel.category, ProfileSkillModel.name)
            )
            .scalars()
            .all()
        )

    def add_skill(self, profile_id: str, payload: SkillIn) -> ProfileSkillModel:
        cleaned_name = payload.name.strip()
        existing = self._session.execute(
            select(ProfileSkillModel).where(
                ProfileSkillModel.profile_id == profile_id,
                func.lower(ProfileSkillModel.name) == cleaned_name.lower(),
            )
        ).scalar_one_or_none()
        if existing is not None:
            if payload.proficiency:
                existing.proficiency = payload.proficiency
            if payload.verification_status == VerificationStatus.USER_CONFIRMED:
                existing.verification_status = VerificationStatus.USER_CONFIRMED.value
            self._bump_version(profile_id)
            self._session.flush()
            return existing

        data = payload.model_dump()
        data["name"] = cleaned_name
        data["category"] = payload.category.value
        data["verification_status"] = payload.verification_status.value
        return self._add_child(ProfileSkillModel, profile_id, data)

    def update_skill(self, skill_id: str, payload: SkillUpdate) -> ProfileSkillModel | None:
        return self._update_child(
            ProfileSkillModel, skill_id, payload.model_dump(exclude_unset=True)
        )

    def delete_skill(self, skill_id: str) -> bool:
        return self._delete_child(ProfileSkillModel, skill_id)

    # ── Education / Experience / Projects / Languages / Certifications ──────
    def add_education(self, profile_id: str, payload: EducationIn) -> ProfileEducationModel:
        data = payload.model_dump()
        data["verification_status"] = payload.verification_status.value
        return self._add_child(ProfileEducationModel, profile_id, data)

    def update_education(self, edu_id: str, payload: EducationUpdate) -> ProfileEducationModel | None:
        return self._update_child(
            ProfileEducationModel, edu_id, payload.model_dump(exclude_unset=True)
        )

    def delete_education(self, edu_id: str) -> bool:
        return self._delete_child(ProfileEducationModel, edu_id)

    def add_experience(self, profile_id: str, payload: ExperienceIn) -> ProfileExperienceModel:
        data = payload.model_dump()
        data["verification_status"] = payload.verification_status.value
        return self._add_child(ProfileExperienceModel, profile_id, data)

    def update_experience(self, exp_id: str, payload: ExperienceUpdate) -> ProfileExperienceModel | None:
        return self._update_child(
            ProfileExperienceModel, exp_id, payload.model_dump(exclude_unset=True)
        )

    def delete_experience(self, exp_id: str) -> bool:
        return self._delete_child(ProfileExperienceModel, exp_id)

    def add_project(self, profile_id: str, payload: ProjectIn) -> ProfileProjectModel:
        data = payload.model_dump()
        data["verification_status"] = payload.verification_status.value
        return self._add_child(ProfileProjectModel, profile_id, data)

    def update_project(self, proj_id: str, payload: ProjectUpdate) -> ProfileProjectModel | None:
        return self._update_child(
            ProfileProjectModel, proj_id, payload.model_dump(exclude_unset=True)
        )

    def delete_project(self, proj_id: str) -> bool:
        return self._delete_child(ProfileProjectModel, proj_id)

    def add_language(self, profile_id: str, payload: LanguageIn) -> ProfileLanguageModel:
        data = payload.model_dump()
        data["verification_status"] = payload.verification_status.value
        return self._add_child(ProfileLanguageModel, profile_id, data)

    def update_language(self, lang_id: str, payload: LanguageUpdate) -> ProfileLanguageModel | None:
        return self._update_child(
            ProfileLanguageModel, lang_id, payload.model_dump(exclude_unset=True)
        )

    def delete_language(self, lang_id: str) -> bool:
        return self._delete_child(ProfileLanguageModel, lang_id)

    def add_certification(self, profile_id: str, payload: CertificationIn) -> ProfileCertificationModel:
        data = payload.model_dump()
        data["verification_status"] = payload.verification_status.value
        return self._add_child(ProfileCertificationModel, profile_id, data)

    def update_certification(self, cert_id: str, payload: CertificationUpdate) -> ProfileCertificationModel | None:
        return self._update_child(
            ProfileCertificationModel, cert_id, payload.model_dump(exclude_unset=True)
        )

    def delete_certification(self, cert_id: str) -> bool:
        return self._delete_child(ProfileCertificationModel, cert_id)

    # ── Claims & Audit History ───────────────────────────────────────────────
    def list_claims(self, profile_id: str) -> list[ProfileClaimModel]:
        return list(
            self._session.execute(
                select(ProfileClaimModel)
                .where(ProfileClaimModel.profile_id == profile_id)
                .order_by(ProfileClaimModel.created_at.asc())
            )
            .scalars()
            .all()
        )

    def add_claim(self, profile_id: str, payload: ClaimIn) -> ProfileClaimModel:
        data = payload.model_dump()
        data["verification_status"] = payload.verification_status.value
        data["evidence_history"] = [
            {
                "at": datetime.now(UTC).isoformat(),
                "action": "created",
                "status": payload.verification_status.value,
                "source": payload.source,
            }
        ]
        return self._add_child(ProfileClaimModel, profile_id, data)

    def update_claim(self, claim_id: str, payload: ClaimUpdate) -> ProfileClaimModel | None:
        row = self._session.get(ProfileClaimModel, claim_id)
        if row is None:
            return None
        updates = payload.model_dump(exclude_unset=True)
        history = list(row.evidence_history or [])
        for key, value in updates.items():
            if hasattr(value, "value"):
                value = value.value
            setattr(row, key, value)
        if updates:
            history.append(
                {
                    "at": datetime.now(UTC).isoformat(),
                    "action": "edited",
                    "status": row.verification_status,
                    "notes": row.reviewer_notes,
                }
            )
            row.evidence_history = history
            self._bump_version(row.profile_id)
        self._session.flush()
        return row

    def set_claim_status(
        self, claim_id: str, status: str, reviewer_notes: str | None = None
    ) -> ProfileClaimModel | None:
        row = self._session.get(ProfileClaimModel, claim_id)
        if row is None:
            return None
        row.verification_status = status
        if reviewer_notes is not None:
            row.reviewer_notes = reviewer_notes
        history = list(row.evidence_history or [])
        history.append(
            {
                "at": datetime.now(UTC).isoformat(),
                "action": f"status_{status}",
                "status": status,
                "notes": reviewer_notes,
            }
        )
        row.evidence_history = history
        self._bump_version(row.profile_id)
        self._session.flush()
        return row

    def delete_claim(self, claim_id: str) -> bool:
        return self._delete_child(ProfileClaimModel, claim_id)

    # ── Learning Plan (never auto-added to CV) ────────────────────────────
    def list_learning_plan(self, profile_id: str) -> list[LearningPlanItemModel]:
        stmt = (
            select(LearningPlanItemModel)
            .where(LearningPlanItemModel.profile_id == profile_id)
            .order_by(LearningPlanItemModel.updated_at.desc())
        )
        return list(self._session.execute(stmt).scalars().all())

    def add_learning_plan_item(
        self, profile_id: str, payload: LearningPlanItemIn
    ) -> LearningPlanItemModel:
        cleaned = payload.skill_name.strip()
        key = cleaned.lower()
        existing = self._session.execute(
            select(LearningPlanItemModel).where(
                LearningPlanItemModel.profile_id == profile_id,
                LearningPlanItemModel.skill_key == key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            if payload.context and payload.context not in (existing.context or ""):
                existing.context = (
                    f"{existing.context}; {payload.context}".strip("; ")
                    if existing.context
                    else payload.context
                )
            if payload.target_job_id and not existing.target_job_id:
                existing.target_job_id = payload.target_job_id
            self._session.flush()
            return existing

        item = LearningPlanItemModel(
            profile_id=profile_id,
            skill_name=cleaned,
            skill_key=key,
            target_job_id=payload.target_job_id,
            context=payload.context.strip(),
            status=payload.status.value,
        )
        self._session.add(item)
        self._session.flush()
        return item

    def update_learning_plan_item(
        self, item_id: str, payload: LearningPlanItemUpdate
    ) -> LearningPlanItemModel | None:
        item = self._session.get(LearningPlanItemModel, item_id)
        if item is None:
            return None
        if payload.status is not None:
            item.status = payload.status.value
        if payload.context is not None:
            item.context = payload.context.strip()
        self._session.flush()
        return item

    def promote_learning_plan_item(
        self,
        item_id: str,
        *,
        proficiency: str | None = None,
        category: SkillCategory = SkillCategory.TECHNICAL_SKILL,
    ) -> tuple[LearningPlanItemModel, ProfileSkillModel] | None:
        item = self._session.get(LearningPlanItemModel, item_id)
        if item is None:
            return None
        skill = self.add_skill(
            item.profile_id,
            SkillIn(
                name=item.skill_name,
                category=category,
                proficiency=proficiency,
                source="learning_plan_acquired",
                source_section="Skills Learning Plan",
                verification_status=VerificationStatus.USER_CONFIRMED,
            ),
        )
        item.status = "acquired"
        self._session.flush()
        return item, skill

    def delete_learning_plan_item(self, item_id: str) -> bool:
        item = self._session.get(LearningPlanItemModel, item_id)
        if item is None:
            return False
        self._session.delete(item)
        self._session.flush()
        return True
