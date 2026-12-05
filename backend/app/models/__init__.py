"""Export all ORM models so Alembic and SQLAlchemy metadata register every table."""

from app.models.job import (
    Base,
    CompanyModel,
    DiscoveryRunModel,
    JobOpportunityModel,
    SourceBoardModel,
)
from app.models.matching import (
    JobRequirementExtractionModel,
    MatchingRunModel,
    MatchResultModel,
    SkillsGapModel,
)
from app.models.profile import (
    CareerProfileModel,
    ProfileCertificationModel,
    ProfileClaimModel,
    ProfileEducationModel,
    ProfileExperienceModel,
    ProfileLanguageModel,
    ProfileProjectModel,
    ProfileSkillModel,
)

__all__ = [
    "Base",
    "CareerProfileModel",
    "CompanyModel",
    "DiscoveryRunModel",
    "JobOpportunityModel",
    "JobRequirementExtractionModel",
    "MatchResultModel",
    "MatchingRunModel",
    "ProfileCertificationModel",
    "ProfileClaimModel",
    "ProfileEducationModel",
    "ProfileExperienceModel",
    "ProfileLanguageModel",
    "ProfileProjectModel",
    "ProfileSkillModel",
    "SkillsGapModel",
    "SourceBoardModel",
]
