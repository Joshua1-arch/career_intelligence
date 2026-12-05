"""Phase 3 master career profile, matching results, and skills gap tables.

Revision ID: 0003_phase3_profile_and_matching
Revises: 0002_phase2_intelligence
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_phase3_profile_and_matching"
down_revision: str | Sequence[str] | None = "0002_phase2_intelligence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "career_profiles",
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("headline", sa.String(length=500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("primary_location", sa.String(length=255), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source_document", sa.String(length=255), nullable=False),
        sa.Column("preferred_categories", sa.JSON(), nullable=False),
        sa.Column("employment_types", sa.JSON(), nullable=False),
        sa.Column("location_preferences", sa.JSON(), nullable=False),
        sa.Column("work_authorization_countries", sa.JSON(), nullable=False),
        sa.Column("willing_to_relocate", sa.Boolean(), nullable=True),
        sa.Column("willing_onsite", sa.Boolean(), nullable=True),
        sa.Column("preferred_working_hours", sa.String(length=255), nullable=True),
        sa.Column("salary_expectation", sa.String(length=255), nullable=True),
        sa.Column("career_interests", sa.JSON(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "profile_education",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("degree_or_program", sa.String(length=255), nullable=False),
        sa.Column("institution", sa.String(length=255), nullable=False),
        sa.Column("start_year", sa.String(length=32), nullable=True),
        sa.Column("end_year", sa.String(length=32), nullable=True),
        sa.Column("grade_or_classification", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_profile_education_profile_id", "profile_education", ["profile_id"])

    op.create_table(
        "profile_experiences",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("role_title", sa.String(length=255), nullable=False),
        sa.Column("organization", sa.String(length=255), nullable=False),
        sa.Column("start_date", sa.String(length=64), nullable=True),
        sa.Column("end_date", sa.String(length=64), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("responsibilities", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_profile_experiences_profile_id", "profile_experiences", ["profile_id"])

    op.create_table(
        "profile_projects",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("technologies", sa.JSON(), nullable=False),
        sa.Column("achievements", sa.JSON(), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_profile_projects_profile_id", "profile_projects", ["profile_id"])

    op.create_table(
        "profile_skills",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("proficiency", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("source_section", sa.String(length=128), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_profile_skills_category", "profile_skills", ["category"])
    op.create_index("ix_profile_skills_name", "profile_skills", ["name"])
    op.create_index("ix_profile_skills_profile_id", "profile_skills", ["profile_id"])

    op.create_table(
        "profile_languages",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("language", sa.String(length=128), nullable=False),
        sa.Column("proficiency", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_profile_languages_profile_id", "profile_languages", ["profile_id"])

    op.create_table(
        "profile_certifications",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("issuer", sa.String(length=255), nullable=True),
        sa.Column("credential_id", sa.String(length=128), nullable=True),
        sa.Column("issued_date", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_profile_certifications_profile_id", "profile_certifications", ["profile_id"])

    op.create_table(
        "profile_claims",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("claim", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("source_section", sa.String(length=128), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("evidence_history", sa.JSON(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_profile_claims_category", "profile_claims", ["category"])
    op.create_index("ix_profile_claims_profile_id", "profile_claims", ["profile_id"])
    op.create_index("ix_profile_claims_verification_status", "profile_claims", ["verification_status"])

    op.create_table(
        "job_requirement_extractions",
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("job_content_hash", sa.String(length=64), nullable=False),
        sa.Column("extraction_mode", sa.String(length=32), nullable=False),
        sa.Column("required_skills", sa.JSON(), nullable=False),
        sa.Column("preferred_skills", sa.JSON(), nullable=False),
        sa.Column("responsibilities", sa.JSON(), nullable=False),
        sa.Column("required_experience", sa.Text(), nullable=True),
        sa.Column("education_requirements", sa.Text(), nullable=True),
        sa.Column("domain_knowledge", sa.JSON(), nullable=False),
        sa.Column("employment_type", sa.String(length=64), nullable=True),
        sa.Column("working_arrangement", sa.String(length=64), nullable=True),
        sa.Column("seniority_level", sa.String(length=64), nullable=True),
        sa.Column("model_used", sa.String(length=128), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["job_opportunities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "job_content_hash", name="uq_job_req_job_hash"),
    )
    op.create_index("ix_job_requirement_extractions_job_content_hash", "job_requirement_extractions", ["job_content_hash"])
    op.create_index("ix_job_requirement_extractions_job_id", "job_requirement_extractions", ["job_id"])

    op.create_table(
        "matching_runs",
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("total_evaluated", sa.Integer(), nullable=False),
        sa.Column("ai_analyzed", sa.Integer(), nullable=False),
        sa.Column("deterministic_only", sa.Integer(), nullable=False),
        sa.Column("cache_hits", sa.Integer(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_matching_runs_profile_id", "matching_runs", ["profile_id"])

    op.create_table(
        "match_results",
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("profile_id", sa.String(length=36), nullable=False),
        sa.Column("matching_run_id", sa.String(length=36), nullable=True),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("job_content_hash", sa.String(length=64), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=False),
        sa.Column("match_category", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.String(length=16), nullable=False),
        sa.Column("analysis_mode", sa.String(length=32), nullable=False),
        sa.Column("ai_status", sa.String(length=32), nullable=False),
        sa.Column("component_scores", sa.JSON(), nullable=False),
        sa.Column("strengths", sa.JSON(), nullable=False),
        sa.Column("relevant_experience", sa.JSON(), nullable=False),
        sa.Column("relevant_education", sa.JSON(), nullable=False),
        sa.Column("transferable_skills", sa.JSON(), nullable=False),
        sa.Column("missing_required_skills", sa.JSON(), nullable=False),
        sa.Column("missing_preferred_skills", sa.JSON(), nullable=False),
        sa.Column("potential_concerns", sa.JSON(), nullable=False),
        sa.Column("eligibility_summary", sa.JSON(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("model_used", sa.String(length=128), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["job_opportunities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["matching_run_id"], ["matching_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["profile_id"], ["career_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "profile_id", name="uq_match_results_job_profile"),
    )
    op.create_index("ix_match_results_job_id", "match_results", ["job_id"])
    op.create_index("ix_match_results_match_category", "match_results", ["match_category"])
    op.create_index("ix_match_results_overall_score", "match_results", ["overall_score"])
    op.create_index("ix_match_results_profile_id", "match_results", ["profile_id"])
    op.create_index("ix_match_results_review_status", "match_results", ["review_status"])

    op.create_table(
        "skills_gaps",
        sa.Column("match_result_id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("requirement", sa.String(length=255), nullable=False),
        sa.Column("requirement_type", sa.String(length=32), nullable=False),
        sa.Column("classification", sa.String(length=32), nullable=False),
        sa.Column("profile_evidence", sa.Text(), nullable=True),
        sa.Column("why_it_matters", sa.Text(), nullable=False),
        sa.Column("learnable", sa.Boolean(), nullable=False),
        sa.Column("learning_priority", sa.String(length=16), nullable=False),
        sa.Column("is_application_blocker", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["job_opportunities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["match_result_id"], ["match_results.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_skills_gaps_classification", "skills_gaps", ["classification"])
    op.create_index("ix_skills_gaps_job_id", "skills_gaps", ["job_id"])
    op.create_index("ix_skills_gaps_match_result_id", "skills_gaps", ["match_result_id"])


def downgrade() -> None:
    op.drop_index("ix_skills_gaps_match_result_id", table_name="skills_gaps")
    op.drop_index("ix_skills_gaps_job_id", table_name="skills_gaps")
    op.drop_index("ix_skills_gaps_classification", table_name="skills_gaps")
    op.drop_table("skills_gaps")

    op.drop_index("ix_match_results_review_status", table_name="match_results")
    op.drop_index("ix_match_results_profile_id", table_name="match_results")
    op.drop_index("ix_match_results_overall_score", table_name="match_results")
    op.drop_index("ix_match_results_match_category", table_name="match_results")
    op.drop_index("ix_match_results_job_id", table_name="match_results")
    op.drop_table("match_results")

    op.drop_index("ix_matching_runs_profile_id", table_name="matching_runs")
    op.drop_table("matching_runs")

    op.drop_index("ix_job_requirement_extractions_job_id", table_name="job_requirement_extractions")
    op.drop_index("ix_job_requirement_extractions_job_content_hash", table_name="job_requirement_extractions")
    op.drop_table("job_requirement_extractions")

    op.drop_index("ix_profile_claims_verification_status", table_name="profile_claims")
    op.drop_index("ix_profile_claims_profile_id", table_name="profile_claims")
    op.drop_index("ix_profile_claims_category", table_name="profile_claims")
    op.drop_table("profile_claims")

    op.drop_index("ix_profile_certifications_profile_id", table_name="profile_certifications")
    op.drop_table("profile_certifications")

    op.drop_index("ix_profile_languages_profile_id", table_name="profile_languages")
    op.drop_table("profile_languages")

    op.drop_index("ix_profile_skills_profile_id", table_name="profile_skills")
    op.drop_index("ix_profile_skills_name", table_name="profile_skills")
    op.drop_index("ix_profile_skills_category", table_name="profile_skills")
    op.drop_table("profile_skills")

    op.drop_index("ix_profile_projects_profile_id", table_name="profile_projects")
    op.drop_table("profile_projects")

    op.drop_index("ix_profile_experiences_profile_id", table_name="profile_experiences")
    op.drop_table("profile_experiences")

    op.drop_index("ix_profile_education_profile_id", table_name="profile_education")
    op.drop_table("profile_education")

    op.drop_table("career_profiles")
