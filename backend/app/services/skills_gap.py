"""Dedicated Skills-Gap analysis service comparing job requirements to profile."""

from __future__ import annotations

from app.schemas.matching import ExtractedJobRequirements, GapClassification, SkillsGapItemOut
from app.services.match_scoring import DeterministicMatchEvaluation

_HARD_BLOCKER_TERMS = ("licence", "license", "registration", "phd", "doctorate")


def build_skills_gaps(
    *,
    requirements: ExtractedJobRequirements,
    evaluation: DeterministicMatchEvaluation,
) -> list[SkillsGapItemOut]:
    """Produce structured gap records for every required and preferred requirement."""
    gaps: list[SkillsGapItemOut] = []

    def _add_item(req: str, req_type: str) -> None:
        cls_str, evidence = evaluation.skill_classifications.get(
            req, ("missing_skill", None)
        )
        is_mandatory = req_type == "mandatory"

        if cls_str == GapClassification.CONFIRMED_STRENGTH.value:
            gaps.append(
                SkillsGapItemOut(
                    requirement=req,
                    requirement_type=req_type,
                    classification=GapClassification.CONFIRMED_STRENGTH.value,
                    profile_evidence=evidence,
                    why_it_matters=f"{req} is listed as a {req_type} requirement for this role.",
                    learnable=True,
                    learning_priority="none",
                    is_application_blocker=False,
                )
            )
            return

        if cls_str == GapClassification.TRANSFERABLE_SKILL.value:
            gaps.append(
                SkillsGapItemOut(
                    requirement=req,
                    requirement_type=req_type,
                    classification=GapClassification.TRANSFERABLE_SKILL.value,
                    profile_evidence=evidence,
                    why_it_matters=f"Related profile experience ({evidence}) transfers toward {req}, though exact terminology/context differs.",
                    learnable=True,
                    learning_priority="low" if not is_mandatory else "medium",
                    is_application_blocker=False,
                )
            )
            return

        if cls_str == GapClassification.PARTIALLY_SUPPORTED.value:
            gaps.append(
                SkillsGapItemOut(
                    requirement=req,
                    requirement_type=req_type,
                    classification=GapClassification.PARTIALLY_SUPPORTED.value,
                    profile_evidence=evidence,
                    why_it_matters=f"{req} has partial overlap with {evidence}, but deeper direct evidence is not yet documented.",
                    learnable=True,
                    learning_priority="medium",
                    is_application_blocker=False,
                )
            )
            return

        if cls_str == GapClassification.NEEDS_CONFIRMATION.value:
            is_blocker = is_mandatory and any(t in req.lower() for t in _HARD_BLOCKER_TERMS)
            gaps.append(
                SkillsGapItemOut(
                    requirement=req,
                    requirement_type=req_type,
                    classification=GapClassification.NEEDS_CONFIRMATION.value,
                    profile_evidence=evidence,
                    why_it_matters=f"{req} is required/referenced, and current profile status is unconfirmed.",
                    learnable=False if is_blocker else True,
                    learning_priority="high" if is_mandatory else "low",
                    is_application_blocker=is_blocker,
                )
            )
            return

        # Missing skill — mandatory core blockers vs learnable gaps; preferred gaps never auto-reject
        is_blocker = is_mandatory and (
            any(t in req.lower() for t in _HARD_BLOCKER_TERMS)
            or len(evaluation.missing_required_skills) >= 3
        )
        gaps.append(
            SkillsGapItemOut(
                requirement=req,
                requirement_type=req_type,
                classification=GapClassification.MISSING_SKILL.value,
                profile_evidence=None,
                why_it_matters=(
                    f"{req} is explicitly listed as a {req_type} requirement and is not documented in the master profile."
                ),
                learnable=not any(t in req.lower() for t in ("phd", "doctorate", "licence", "license")),
                learning_priority="high" if is_mandatory else "low",
                is_application_blocker=is_blocker,
            )
        )

    for req in requirements.required_skills:
        _add_item(req, "mandatory")
    for pref in requirements.preferred_skills:
        if pref not in requirements.required_skills:
            _add_item(pref, "preferred")

    return gaps
