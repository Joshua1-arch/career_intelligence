"""Profile completeness and missing-information confirmation workflow."""

from __future__ import annotations

from collections import Counter

from app.models.profile import CareerProfileModel
from app.schemas.profile import ConfirmationPromptItem, ProfileCompletenessOut


def compute_profile_completeness(profile: CareerProfileModel) -> ProfileCompletenessOut:
    """Compute verification status counts and open confirmation questions.

    Completeness reflects how much profile information has been reviewed or
    supplied, never suitability for any specific job.
    """
    statuses: list[str] = []
    for item in (
        *profile.education,
        *profile.experiences,
        *profile.projects,
        *profile.skills,
        *profile.languages,
        *profile.certifications,
        *profile.claims,
    ):
        statuses.append(item.verification_status)

    counts = Counter(statuses)
    breakdown = {
        "user_confirmed": counts.get("user_confirmed", 0),
        "cv_stated": counts.get("cv_stated", 0),
        "needs_confirmation": counts.get("needs_confirmation", 0),
        "unverified": counts.get("unverified", 0),
        "rejected": counts.get("rejected", 0),
    }

    pending_questions: list[ConfirmationPromptItem] = []
    missing_fields: list[str] = []

    french = next((l for l in profile.languages if l.language.lower() == "french"), None)
    if french is None or not french.proficiency:
        missing_fields.append("french_proficiency")
        pending_questions.append(
            ConfirmationPromptItem(
                field_key="french_proficiency",
                question="What is your French proficiency level?",
                current_value=french.proficiency if french else None,
                status="needs_confirmation",
                section="languages",
            )
        )

    if not profile.certifications:
        missing_fields.append("mls_registration_or_certifications")
        pending_questions.append(
            ConfirmationPromptItem(
                field_key="mls_registration_or_certifications",
                question=(
                    "Do you have a professional Medical Laboratory Scientist registration "
                    "or licence, or additional certifications not listed in the CV?"
                ),
                current_value=None,
                status="needs_confirmation",
                section="certifications",
            )
        )

    if not profile.employment_types:
        missing_fields.append("employment_types")
        pending_questions.append(
            ConfirmationPromptItem(
                field_key="employment_types",
                question="What employment types do you prefer (full-time, part-time, contract)?",
                current_value=profile.employment_types,
                status="needs_confirmation",
                section="preferences",
            )
        )

    if profile.willing_to_relocate is None:
        missing_fields.append("willing_to_relocate")
        pending_questions.append(
            ConfirmationPromptItem(
                field_key="willing_to_relocate",
                question="Are you open to international relocation?",
                current_value=profile.willing_to_relocate,
                status="needs_confirmation",
                section="eligibility",
            )
        )

    if not profile.preferred_working_hours:
        missing_fields.append("preferred_working_hours")
        pending_questions.append(
            ConfirmationPromptItem(
                field_key="preferred_working_hours",
                question="What working hours or timezones can you accommodate?",
                current_value=profile.preferred_working_hours,
                status="needs_confirmation",
                section="preferences",
            )
        )

    if not profile.work_authorization_countries:
        missing_fields.append("work_authorization_countries")
        pending_questions.append(
            ConfirmationPromptItem(
                field_key="work_authorization_countries",
                question="Which countries are you legally authorized to work in?",
                current_value=profile.work_authorization_countries,
                status="needs_confirmation",
                section="eligibility",
            )
        )

    undated = [
        exp.role_title
        for exp in profile.experiences
        if exp.start_date is None and exp.verification_status != "user_confirmed"
    ]
    if undated:
        missing_fields.append("undated_employment_dates")
        pending_questions.append(
            ConfirmationPromptItem(
                field_key="undated_employment_dates",
                question=(
                    f"Can you confirm employment dates for: {', '.join(undated)}?"
                ),
                current_value=undated,
                status="needs_confirmation",
                section="experiences",
            )
        )

    # Completeness score across 10 core profile dimensions
    checks = [
        bool(profile.full_name and profile.headline and profile.summary),
        bool(profile.education),
        bool(profile.experiences) and not undated,
        bool(profile.projects),
        bool(profile.skills),
        bool(profile.languages) and (french is not None and bool(french.proficiency)),
        bool(profile.employment_types),
        profile.willing_to_relocate is not None,
        bool(profile.preferred_working_hours),
        bool(profile.work_authorization_countries),
    ]
    pct = round((sum(1 for c in checks if c) / len(checks)) * 100.0, 1)

    return ProfileCompletenessOut(
        profile_id=profile.id,
        profile_version=profile.version,
        completeness_percentage=pct,
        completeness_note=(
            "Profile completeness reflects how many fields and unconfirmed details have "
            "been reviewed, not suitability for any specific role."
        ),
        verification_breakdown=breakdown,
        missing_or_unconfirmed_fields=missing_fields,
        pending_questions=pending_questions,
    )
