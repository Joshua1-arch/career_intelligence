"""Export all ORM models so Alembic and SQLAlchemy metadata register every table."""

from app.models.interview import (
    ApplicationEventModel,
    InterviewBriefModel,
    InterviewSessionModel,
)
from app.models.job import (
    Base,
    CompanyModel,
    DiscoveryRunModel,
    JobOpportunityModel,
    SourceBoardModel,
    SourceConfigModel,
)
from app.models.matching import (
    JobRequirementExtractionModel,
    MatchingRunModel,
    MatchResultModel,
    SkillsGapModel,
)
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
from app.models.tailoring import (
    ApplicationRecordModel,
    TailoredPackageModel,
)

__all__ = [
    "ApplicationEventModel",
    "ApplicationRecordModel",
    "Base",
    "CareerProfileModel",
    "CompanyModel",
    "DiscoveryRunModel",
    "InterviewBriefModel",
    "InterviewSessionModel",
    "JobOpportunityModel",
    "JobRequirementExtractionModel",
    "MatchingRunModel",
    "MatchResultModel",
    "ProfileCertificationModel",
    "ProfileClaimModel",
    "ProfileEducationModel",
    "ProfileExperienceModel",
    "ProfileLanguageModel",
    "ProfileProjectModel",
    "ProfileSkillModel",
    "SkillsGapModel",
    "SourceBoardModel",
    "TailoredPackageModel",
]
