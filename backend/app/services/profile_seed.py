"""Initial Master Career Profile seed from Adekunle_Joshua_CV_Corrected.pdf.

Strictly preserves only CV-stated facts and marks missing/ambiguous items as
``needs_confirmation`` with ``None`` values rather than inventing dates,
proficiency levels, licences, or foreign work authorization.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import (
    CareerProfileModel,
    ProfileClaimModel,
    ProfileEducationModel,
    ProfileExperienceModel,
    ProfileLanguageModel,
    ProfileProjectModel,
    ProfileSkillModel,
)

CV_SOURCE_DOC = "Adekunle_Joshua_CV_Corrected.pdf"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def seed_initial_cv_profile(session: Session) -> CareerProfileModel:
    """Return existing master profile or seed from the CV source data."""
    existing = session.execute(select(CareerProfileModel)).scalars().first()
    if existing is not None:
        return existing

    profile = CareerProfileModel(
        full_name="Adekunle Joshua",
        headline=(
            "AI Evaluator | Annotator | Tutor | Medical Laboratory Scientist | "
            "Web Developer | Data Analyst"
        ),
        summary=(
            "Medical Laboratory Scientist and Data Analyst combining clinical research with "
            "technical development. As a tutor, Technical Lead and CEO I teach, train and "
            "mentor others. I work with AI assistants by writing realistic prompts, steering "
            "multi-turn conversations, correcting wrong answers, and rating results against "
            "a professional standard with short, clear notes. Skilled in statistical analysis "
            "using SPSS and GraphPad and web engineering using React and Next.js."
        ),
        primary_location=None,
        version=1,
        source_document=CV_SOURCE_DOC,
        preferred_categories=[
            "ai_evaluation_training",
            "software_and_web",
            "medical_life_sciences",
            "research_and_data",
        ],
        employment_types=[],
        location_preferences={},
        work_authorization_countries=[],
        willing_to_relocate=None,
        willing_onsite=None,
        preferred_working_hours=None,
        salary_expectation=None,
        career_interests=[
            "AI evaluation & annotation",
            "Full-stack React/Next.js & Python web engineering",
            "Medical laboratory & clinical research analytics",
        ],
    )
    session.add(profile)
    session.flush()

    # Education (no assumed grade classification or licence)
    session.add_all(
        [
            ProfileEducationModel(
                profile_id=profile.id,
                degree_or_program="Medical Laboratory Science",
                institution="Ladoke Akintola University of Technology (LAUTECH)",
                start_year="2020",
                end_year="2025",
                grade_or_classification=None,
                notes="Degree classification and professional registration/licence not stated in CV.",
                source=CV_SOURCE_DOC,
                verification_status="cv_stated",
            ),
            ProfileEducationModel(
                profile_id=profile.id,
                degree_or_program="Web Developer",
                institution="SQI College of ICT",
                start_year="2020",
                end_year="2023",
                grade_or_classification=None,
                notes=None,
                source=CV_SOURCE_DOC,
                verification_status="cv_stated",
            ),
        ]
    )

    # Work Experience (undated entries keep None and verification_status="needs_confirmation")
    session.add_all(
        [
            ProfileExperienceModel(
                profile_id=profile.id,
                role_title="Tutor",
                organization="Praise Chapel Model School",
                start_date=None,
                end_date=None,
                is_current=False,
                description="Taught and tutored students and prepared lessons, exercises and feedback.",
                responsibilities=[
                    "Taught and tutored students",
                    "Prepared lessons, exercises, and feedback",
                ],
                source=CV_SOURCE_DOC,
                verification_status="needs_confirmation",
            ),
            ProfileExperienceModel(
                profile_id=profile.id,
                role_title="CEO & Developer",
                organization="reachpoint.online",
                start_date=None,
                end_date=None,
                is_current=False,
                description="Lead the business and its technical development, from build to launch.",
                responsibilities=[
                    "Led business operations and technical development from build to launch",
                ],
                source=CV_SOURCE_DOC,
                verification_status="needs_confirmation",
            ),
            ProfileExperienceModel(
                profile_id=profile.id,
                role_title="Developer",
                organization="beyondrealmsltd.com",
                start_date="July 2023",
                end_date=None,
                is_current=True,
                description="Develop and maintain the company's web presence.",
                responsibilities=["Develop and maintain the company's web presence"],
                source=CV_SOURCE_DOC,
                verification_status="cv_stated",
            ),
            ProfileExperienceModel(
                profile_id=profile.id,
                role_title="Technical Lead",
                organization="Organization not specified in CV",
                start_date="January 2022",
                end_date=None,
                is_current=True,
                description="Technical leadership, custom web solution architecture, and team mentoring.",
                responsibilities=[
                    "Spearheaded the end-to-end development of a custom web solution",
                    "Led technical architecture decisions for the project",
                    "Trained and mentored junior agents on tools and workflows",
                ],
                source=CV_SOURCE_DOC,
                verification_status="needs_confirmation",
            ),
            ProfileExperienceModel(
                profile_id=profile.id,
                role_title="Freelance Web Developer",
                organization="Freelance / Independent",
                start_date=None,
                end_date=None,
                is_current=False,
                description="Full-stack web applications, AI-agent & blockchain projects, and technical documentation.",
                responsibilities=[
                    "Built and deployed full-stack web applications using TypeScript, React and Next.js, with Git and Vercel",
                    "Built AI-agent and blockchain hackathon projects",
                    "Developed a voice-controlled wallet agent that converts plain-English commands into on-chain payments",
                    "Created NFTs for hackathon projects",
                    "Worked with Python, JavaScript and TypeScript",
                    "Documented and explained technical decisions in READMEs and project write-ups",
                ],
                source=CV_SOURCE_DOC,
                verification_status="needs_confirmation",
            ),
        ]
    )

    # Projects
    session.add_all(
        [
            ProfileProjectModel(
                profile_id=profile.id,
                name="Voice-Controlled Wallet Agent",
                description="Voice-controlled wallet agent that converts plain-English commands into on-chain payments.",
                technologies=["Python", "TypeScript", "viem", "EVM wallets", "AI agents"],
                achievements=["Converted plain-English voice commands into on-chain EVM transactions"],
                source=CV_SOURCE_DOC,
                verification_status="cv_stated",
            ),
            ProfileProjectModel(
                profile_id=profile.id,
                name="Blockchain & AI-Agent Hackathon Projects",
                description="Built AI-agent, NFT, and full-stack TypeScript/React/Next.js applications with README technical documentation.",
                technologies=["React", "Next.js", "TypeScript", "Web3", "NFTs", "Git", "Vercel"],
                achievements=[
                    "Created NFTs for hackathon projects",
                    "Documented technical decisions through READMEs and project write-ups",
                ],
                source=CV_SOURCE_DOC,
                verification_status="cv_stated",
            ),
        ]
    )

    # Skills
    skills_spec: list[tuple[str, str, str]] = [
        # AI & Annotation skills
        ("Prompt writing", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Multi-turn prompting", "ai_annotation_skill", "AI Training & Evaluation"),
        ("AI output evaluation and rating", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Image data annotation", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Video caption review", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Audio annotation", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Data labelling", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Webpage relevance evaluation", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Quality assurance", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Fact-checking", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Written feedback", "ai_annotation_skill", "AI Training & Evaluation"),
        ("Documentation", "ai_annotation_skill", "AI Training & Evaluation"),
        # Tools & Technologies
        ("Label Studio", "tool_technology", "Annotation Tools"),
        ("CVAT", "tool_technology", "Annotation Tools"),
        ("Labelbox", "tool_technology", "Annotation Tools"),
        ("Audacity", "tool_technology", "Annotation Tools"),
        ("SPSS", "tool_technology", "Data Analysis Tools"),
        ("GraphPad", "tool_technology", "Data Analysis Tools"),
        ("Git", "tool_technology", "Software Tools"),
        ("GitHub", "tool_technology", "Software Tools"),
        ("Terminal", "tool_technology", "Software Tools"),
        ("npm", "tool_technology", "Software Tools"),
        ("Cursor", "tool_technology", "Software Tools"),
        ("Vercel", "tool_technology", "Software Tools"),
        # Software development skills
        ("Python", "technical_skill", "Software Development"),
        ("JavaScript", "technical_skill", "Software Development"),
        ("TypeScript", "technical_skill", "Software Development"),
        ("React", "technical_skill", "Software Development"),
        ("Next.js", "technical_skill", "Software Development"),
        ("Node.js", "technical_skill", "Software Development"),
        ("Web3", "technical_skill", "Software Development"),
        ("NFTs", "technical_skill", "Software Development"),
        ("viem", "technical_skill", "Software Development"),
        ("EVM wallets", "technical_skill", "Software Development"),
        ("Full-stack web development", "technical_skill", "Software Development"),
        # Domain expertise
        ("Medical laboratory science", "domain_expertise", "Areas of Expertise"),
        ("Clinical research", "domain_expertise", "Summary"),
        ("Web3 and AI agents", "domain_expertise", "Areas of Expertise"),
        ("Privacy and digital security", "domain_expertise", "Areas of Expertise"),
        # Other / research / teaching skills
        ("Statistical analysis (SPSS)", "soft_or_research_skill", "Other Skills"),
        ("Statistical analysis (GraphPad)", "soft_or_research_skill", "Other Skills"),
        ("Written communication", "soft_or_research_skill", "Other Skills"),
        ("Verbal communication", "soft_or_research_skill", "Other Skills"),
        ("Remote collaboration", "soft_or_research_skill", "Other Skills"),
        ("Tutoring", "soft_or_research_skill", "Other Skills"),
        ("Training", "soft_or_research_skill", "Other Skills"),
        ("Mentoring", "soft_or_research_skill", "Other Skills"),
        ("Attention to detail", "soft_or_research_skill", "Other Skills"),
        ("Consistency", "soft_or_research_skill", "Other Skills"),
        ("Adaptability", "soft_or_research_skill", "Other Skills"),
        ("Time management", "soft_or_research_skill", "Other Skills"),
        ("Problem-solving", "soft_or_research_skill", "Other Skills"),
    ]
    for skill_name, category, section in skills_spec:
        session.add(
            ProfileSkillModel(
                profile_id=profile.id,
                name=skill_name,
                category=category,
                proficiency=None,
                source=CV_SOURCE_DOC,
                source_section=section,
                verification_status="cv_stated",
            )
        )

    # Languages (proficiency explicitly left None / needs_confirmation)
    for lang in ("English", "French"):
        session.add(
            ProfileLanguageModel(
                profile_id=profile.id,
                language=lang,
                proficiency=None,
                source=CV_SOURCE_DOC,
                verification_status="needs_confirmation",
            )
        )

    # Traceable claims & confirmation items
    ts = _now_iso()
    initial_claims: list[tuple[str, str, str, str, float]] = [
        ("Medical Laboratory Science study at LAUTECH (2020-2025)", "education", "Education", "cv_stated", 1.0),
        ("Web Developer training at SQI College of ICT (2020-2023)", "education", "Education", "cv_stated", 1.0),
        ("Multi-turn prompting, steering AI assistants, and rating AI outputs", "ai_evaluation", "AI Training & Evaluation", "cv_stated", 1.0),
        ("Image, audio, and egocentric video caption annotation/review (Label Studio, CVAT, Labelbox, Audacity)", "ai_evaluation", "AI Training & Evaluation", "cv_stated", 1.0),
        ("Webpage relevance evaluation, fact-checking, and concise QA feedback", "ai_evaluation", "AI Training & Evaluation", "cv_stated", 1.0),
        ("Python, JavaScript, TypeScript, React, Next.js, Node.js, and Git/Vercel deployment", "technical_skill", "Software Development", "cv_stated", 1.0),
        ("Statistical analysis with SPSS and GraphPad", "research_skill", "Summary & Skills", "cv_stated", 1.0),
        ("Developer at beyondrealmsltd.com (July 2023 - Present)", "experience", "Work Experience", "cv_stated", 1.0),
        ("Technical Lead (January 2022 - Present); organization name not specified in CV", "experience", "Work Experience", "needs_confirmation", 0.8),
        ("Employment dates for Tutor (Praise Chapel Model School), CEO & Developer (reachpoint.online), and Freelance Web Developer", "experience", "Work Experience", "needs_confirmation", 0.5),
        ("French language proficiency level not specified in CV", "language", "Languages", "needs_confirmation", 0.5),
        ("Medical Laboratory Scientist registration/licence status and degree classification", "certification", "Education", "needs_confirmation", 0.0),
        ("Foreign work authorization, visa status, relocation, onsite availability, and preferred working hours", "eligibility", "Preferences", "needs_confirmation", 0.0),
    ]
    for claim_text, cat, sec, status, conf in initial_claims:
        session.add(
            ProfileClaimModel(
                profile_id=profile.id,
                claim=claim_text,
                category=cat,
                source=CV_SOURCE_DOC,
                source_section=sec,
                verification_status=status,
                confidence=conf,
                evidence_history=[
                    {
                        "at": ts,
                        "action": "seeded_from_cv",
                        "status": status,
                        "source": CV_SOURCE_DOC,
                    }
                ],
            )
        )

    session.flush()
    return profile
