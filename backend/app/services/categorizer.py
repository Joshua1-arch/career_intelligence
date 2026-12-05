"""Deterministic job categorization and normalized skill taxonomy extraction."""

from __future__ import annotations

import re

_CATEGORY_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "ai_evaluation_training",
        re.compile(
            r"\b(ai\s+evaluat\w*|llm\s+evaluat\w*|rlhf|model\s+trainer|ai\s+trainer|"
            r"data\s+annotat\w*|annotation|prompt\s+engineer\w*|red\s+team\w*|aligner|rubric\w*|human\s+feedback)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "medical_life_sciences",
        re.compile(
            r"\b(medical\s+lab\w*|clinical\s+research|biomedical|pathology|hematology|"
            r"microbiology|healthcare|life\s+sciences|pharmacology|diagnostics)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "research_and_data",
        re.compile(
            r"\b(research\s+engineer|research\s+scientist|machine\s+learning|data\s+scientist|"
            r"data\s+analyst|nlp|computer\s+vision|quantitative\s+research)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "software_and_web",
        re.compile(
            r"\b(software\s+engineer|backend\s+engineer|frontend\s+engineer|full[- ]?stack|"
            r"web\s+developer|python\s+developer|fastapi|devops|platform\s+engineer|site\s+reliability)\b",
            re.IGNORECASE,
        ),
    ),
]

_SKILL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Python", re.compile(r"\bpython\b", re.IGNORECASE)),
    ("FastAPI", re.compile(r"\bfastapi\b", re.IGNORECASE)),
    ("TypeScript", re.compile(r"\btypescript\b", re.IGNORECASE)),
    ("JavaScript", re.compile(r"\bjavascript\b", re.IGNORECASE)),
    ("Next.js", re.compile(r"\bnext\.?js\b", re.IGNORECASE)),
    ("React", re.compile(r"\breact(?:\.js)?\b", re.IGNORECASE)),
    ("SQL", re.compile(r"\bsql\b", re.IGNORECASE)),
    ("PostgreSQL", re.compile(r"\bpostgres(?:ql)?\b", re.IGNORECASE)),
    ("SQLite", re.compile(r"\bsqlite\b", re.IGNORECASE)),
    ("Playwright", re.compile(r"\bplaywright\b", re.IGNORECASE)),
    ("Docker", re.compile(r"\bdocker\b", re.IGNORECASE)),
    ("Kubernetes", re.compile(r"\bkubernetes\b|\bk8s\b", re.IGNORECASE)),
    ("AWS", re.compile(r"\baws\b|\bamazon\s+web\s+services\b", re.IGNORECASE)),
    ("Machine Learning", re.compile(r"\bmachine\s+learning\b", re.IGNORECASE)),
    ("LLM Evaluation", re.compile(r"\b(llm\s+evaluat\w*|ai\s+evaluat\w*|model\s+evaluat\w*)\b", re.IGNORECASE)),
    ("RLHF", re.compile(r"\brlhf\b|\breinforcement\s+learning\s+from\s+human\s+feedback\b", re.IGNORECASE)),
    ("Data Annotation", re.compile(r"\b(data\s+annotat\w*|data\s+labeling)\b", re.IGNORECASE)),
    ("Prompt Engineering", re.compile(r"\bprompt\s+engineer\w*\b", re.IGNORECASE)),
    ("Medical Laboratory Science", re.compile(r"\bmedical\s+laborator\w*\b", re.IGNORECASE)),
    ("Clinical Research", re.compile(r"\bclinical\s+research\b", re.IGNORECASE)),
    ("Technical Writing", re.compile(r"\btechnical\s+writing\b", re.IGNORECASE)),
]


def classify_job(
    title: str,
    description: str = "",
    *,
    category_hint: str | None = None,
) -> tuple[str, list[str]]:
    """Return ``(category, sorted_unique_normalized_skills)``."""
    title_str = title or ""
    combined = f"{title_str}\n{(description or '')[:5000]}"

    category = "other"
    # Check title first for higher precision, then combined text.
    for cat_name, pattern in _CATEGORY_RULES:
        if pattern.search(title_str):
            category = cat_name
            break
    if category == "other":
        for cat_name, pattern in _CATEGORY_RULES:
            if pattern.search(combined):
                category = cat_name
                break
    if category == "other" and category_hint == "ai_evaluation_training":
        if not re.search(
            r"\b(accountant|accounts\s+payable|payroll|recruiter|legal|counsel|hr|people\s+ops)\b",
            title_str,
            re.IGNORECASE,
        ):
            category = category_hint

    skills = [label for label, pattern in _SKILL_PATTERNS if pattern.search(combined)]
    return category, skills
