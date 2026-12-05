"""Service layer for Master Career Profile management and CV seeding."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.profile import CareerProfileModel
from app.repositories.profile_repo import ProfileRepository
from app.schemas.profile import (
    CareerProfileOut,
    ProfileCompletenessOut,
    ProfileCreate,
    ProfileUpdate,
)
from app.services.profile_seed import seed_initial_cv_profile
from app.services.profile_verification import compute_profile_completeness


class ProfileService:
    """Coordinates Master Career Profile persistence, seeding, and verification."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self.repo = ProfileRepository(session)

    def get_or_seed_profile(self) -> CareerProfileModel:
        """Return existing master profile, or seed it from the supplied CV data."""
        profile = self.repo.get_primary_profile()
        if profile is None:
            seed_initial_cv_profile(self._session)
            profile = self.repo.get_primary_profile()
            assert profile is not None
        return profile

    def create_or_replace_seed(self, payload: ProfileCreate | None = None) -> CareerProfileModel:
        """Create a profile from payload (if none exists) or seed from CV."""
        existing = self.repo.get_primary_profile()
        if existing is not None:
            if payload is not None:
                return self.repo.update_profile(
                    existing, ProfileUpdate(**payload.model_dump())
                )
            return existing
        if payload is not None:
            self.repo.create_profile(payload)
            return self.repo.get_primary_profile()  # type: ignore[return-value]
        return self.get_or_seed_profile()

    def to_out(self, profile: CareerProfileModel) -> CareerProfileOut:
        """Serialize ORM profile together with computed completeness summary."""
        out = CareerProfileOut.model_validate(profile)
        out.completeness = compute_profile_completeness(profile)
        return out

    def get_completeness(self) -> ProfileCompletenessOut:
        """Return verification breakdown and open user confirmation questions."""
        profile = self.get_or_seed_profile()
        return compute_profile_completeness(profile)
