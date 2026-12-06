"""SQLAlchemy 2.0 ORM models for the Master Career Profile and evidence-backed claims."""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.job import Base, TimestampMixin, UUIDPKMixin


class CareerProfileModel(UUIDPKMixin, TimestampMixin, Base):
    """Master structured career profile with preferences and versioning."""

    __tablename__ = "career_profiles"

    full_name: Mapped[str] = mapped_column(String(255))
    headline: Mapped[str] = mapped_column(String(500), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    primary_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    source_document: Mapped[str] = mapped_column(String(255), default="")

    # Preferences & unconfirmed availability fields (never silently invented)
    preferred_categories: Mapped[list[str]] = mapped_column(JSON, default=list)
    employment_types: Mapped[list[str]] = mapped_column(JSON, default=list)
    location_preferences: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    work_authorization_countries: Mapped[list[str]] = mapped_column(JSON, default=list)
    willing_to_relocate: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    willing_onsite: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    preferred_working_hours: Mapped[str | None] = mapped_column(String(255), nullable=True)
    salary_expectation: Mapped[str | None] = mapped_column(String(255), nullable=True)
    career_interests: Mapped[list[str]] = mapped_column(JSON, default=list)

    education: Mapped[list[ProfileEducationModel]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    experiences: Mapped[list[ProfileExperienceModel]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    projects: Mapped[list[ProfileProjectModel]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    skills: Mapped[list[ProfileSkillModel]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    languages: Mapped[list[ProfileLanguageModel]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    certifications: Mapped[list[ProfileCertificationModel]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    claims: Mapped[list[ProfileClaimModel]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )


class ProfileEducationModel(UUIDPKMixin, TimestampMixin, Base):
    """Structured education entries with verification status."""

    __tablename__ = "profile_education"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    degree_or_program: Mapped[str] = mapped_column(String(255))
    institution: Mapped[str] = mapped_column(String(255))
    start_year: Mapped[str | None] = mapped_column(String(32), nullable=True)
    end_year: Mapped[str | None] = mapped_column(String(32), nullable=True)
    grade_or_classification: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(255), default="")
    verification_status: Mapped[str] = mapped_column(String(32), default="cv_stated")

    profile: Mapped[CareerProfileModel] = relationship(back_populates="education")


class ProfileExperienceModel(UUIDPKMixin, TimestampMixin, Base):
    """Work experience entries; unspecified dates remain NULL."""

    __tablename__ = "profile_experiences"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    role_title: Mapped[str] = mapped_column(String(255))
    organization: Mapped[str] = mapped_column(String(255))
    start_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str] = mapped_column(Text, default="")
    responsibilities: Mapped[list[str]] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String(255), default="")
    verification_status: Mapped[str] = mapped_column(String(32), default="cv_stated")

    profile: Mapped[CareerProfileModel] = relationship(back_populates="experiences")


class ProfileProjectModel(UUIDPKMixin, TimestampMixin, Base):
    """Freelance / independent / hackathon projects."""

    __tablename__ = "profile_projects"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    technologies: Mapped[list[str]] = mapped_column(JSON, default=list)
    achievements: Mapped[list[str]] = mapped_column(JSON, default=list)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="completed")
    source: Mapped[str] = mapped_column(String(255), default="")
    verification_status: Mapped[str] = mapped_column(String(32), default="cv_stated")

    profile: Mapped[CareerProfileModel] = relationship(back_populates="projects")


class ProfileSkillModel(UUIDPKMixin, TimestampMixin, Base):
    """Structured technical, AI/annotation, domain, tool, or soft skills."""

    __tablename__ = "profile_skills"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255), index=True)
    category: Mapped[str] = mapped_column(String(64), index=True)
    proficiency: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(255), default="")
    source_section: Mapped[str] = mapped_column(String(128), default="")
    verification_status: Mapped[str] = mapped_column(String(32), default="cv_stated")

    profile: Mapped[CareerProfileModel] = relationship(back_populates="skills")


class ProfileLanguageModel(UUIDPKMixin, TimestampMixin, Base):
    """Spoken/written languages with unassumed proficiency when missing."""

    __tablename__ = "profile_languages"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    language: Mapped[str] = mapped_column(String(128))
    proficiency: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(255), default="")
    verification_status: Mapped[str] = mapped_column(String(32), default="cv_stated")

    profile: Mapped[CareerProfileModel] = relationship(back_populates="languages")


class ProfileCertificationModel(UUIDPKMixin, TimestampMixin, Base):
    """Professional licences and certifications (empty unless confirmed)."""

    __tablename__ = "profile_certifications"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    issuer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    credential_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    issued_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(255), default="")
    verification_status: Mapped[str] = mapped_column(String(32), default="needs_confirmation")

    profile: Mapped[CareerProfileModel] = relationship(back_populates="certifications")


class ProfileClaimModel(UUIDPKMixin, TimestampMixin, Base):
    """Traceable, evidence-backed profile claims with audit history."""

    __tablename__ = "profile_claims"

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    claim: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(64), index=True)
    source: Mapped[str] = mapped_column(String(255), default="")
    source_section: Mapped[str] = mapped_column(String(128), default="")
    verification_status: Mapped[str] = mapped_column(
        String(32), default="cv_stated", index=True
    )
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_history: Mapped[list[dict[str, object]]] = mapped_column(JSON, default=list)

    profile: Mapped[CareerProfileModel] = relationship(back_populates="claims")


class LearningPlanItemModel(UUIDPKMixin, TimestampMixin, Base):
    """Lightweight skills-development / learning plan item (never auto-added to CV)."""

    __tablename__ = "learning_plan_items"
    __table_args__ = (
        UniqueConstraint("profile_id", "skill_key", name="uq_learning_plan_profile_skill"),
    )

    profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("career_profiles.id", ondelete="CASCADE"), index=True
    )
    skill_name: Mapped[str] = mapped_column(String(255), index=True)
    skill_key: Mapped[str] = mapped_column(String(255), index=True)
    target_job_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("job_opportunities.id", ondelete="SET NULL"), nullable=True
    )
    context: Mapped[str] = mapped_column(Text, default="")
    # learning -> completed -> acquired
    status: Mapped[str] = mapped_column(String(32), default="learning", index=True)
