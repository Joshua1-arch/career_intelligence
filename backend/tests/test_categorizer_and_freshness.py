"""Tests for categorization, normalized skills, freshness, and liveness checks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx

from app.schemas.job import ApplicationAvailability, FreshnessStatus
from app.services.categorizer import classify_job
from app.services.freshness import check_url_liveness, compute_freshness


def test_categorizer_and_skills_extraction() -> None:
    cat_ai, skills_ai = classify_job(
        "AI Model Evaluator - Python & RLHF",
        "Work on LLM evaluation, RLHF rubrics, Python, and FastAPI harnesses.",
    )
    assert cat_ai == "ai_evaluation_training"
    assert "Python" in skills_ai
    assert "FastAPI" in skills_ai
    assert "RLHF" in skills_ai
    assert "LLM Evaluation" in skills_ai

    cat_med, skills_med = classify_job(
        "Clinical Research & Medical Laboratory Specialist",
        "Review diagnostic pathology and biomedical datasets.",
    )
    assert cat_med == "medical_life_sciences"
    assert "Clinical Research" in skills_med
    assert "Medical Laboratory Science" in skills_med

    cat_sw, skills_sw = classify_job(
        "Full-Stack Engineer",
        "TypeScript, Next.js, React, PostgreSQL, and SQLite.",
    )
    assert cat_sw == "software_and_web"
    assert {"TypeScript", "Next.js", "React", "PostgreSQL", "SQLite"}.issubset(
        set(skills_sw)
    )

    cat_acct, _ = classify_job(
        "Accountant",
        "Manage accounts payable and monthly reconciliation.",
        category_hint="ai_evaluation_training",
    )
    assert cat_acct == "other"


def test_freshness_aging_and_phrase_expiration() -> None:
    now = datetime(2026, 12, 5, tzinfo=UTC)
    f1, av1, a1, r1 = compute_freshness(
        posted_at=now - timedelta(days=3), last_seen_at=now, now=now
    )
    assert (f1, av1, a1, r1) == (
        FreshnessStatus.FRESH,
        ApplicationAvailability.UNVERIFIED,
        True,
        None,
    )

    f2, av2, a2, _ = compute_freshness(
        posted_at=now - timedelta(days=25), last_seen_at=now, now=now
    )
    assert (f2, av2, a2) == (
        FreshnessStatus.AGING,
        ApplicationAvailability.UNVERIFIED,
        True,
    )

    f3, av3, a3, _ = compute_freshness(
        posted_at=now - timedelta(days=60), last_seen_at=now, now=now
    )
    assert (f3, av3, a3) == (
        FreshnessStatus.STALE,
        ApplicationAvailability.UNVERIFIED,
        True,
    )

    f4, av4, a4, r4 = compute_freshness(
        posted_at=now,
        last_seen_at=now,
        text="Sorry, this job is no longer available.",
        now=now,
    )
    assert f4 == FreshnessStatus.FRESH
    assert av4 == ApplicationAvailability.CLOSED_VERIFIED
    assert a4 is False
    assert r4 is not None


def test_check_url_liveness_handles_404_closed_phrase_and_ssrf(public_resolver) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "gone" in str(request.url):
            return httpx.Response(410)
        if "closed" in str(request.url):
            return httpx.Response(200, text="This position has been filled.")
        return httpx.Response(200, text="Apply now for Python Engineer.")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    ok_gone, status_gone, _ = check_url_liveness(
        "https://public.example/gone", client=client, resolver=public_resolver
    )
    assert ok_gone is False and status_gone == ApplicationAvailability.CLOSED_VERIFIED

    ok_closed, status_closed, _ = check_url_liveness(
        "https://public.example/closed", client=client, resolver=public_resolver
    )
    assert ok_closed is False and status_closed == ApplicationAvailability.CLOSED_VERIFIED

    ok_open, status_open, _ = check_url_liveness(
        "https://public.example/open", client=client, resolver=public_resolver
    )
    assert ok_open is True and status_open == ApplicationAvailability.OPEN_VERIFIED

    ok_ssrf, status_ssrf, reason = check_url_liveness(
        "https://evil.internal/job", client=client, resolver=public_resolver
    )
    assert ok_ssrf is False and status_ssrf == ApplicationAvailability.CLOSED_VERIFIED
    assert "SSRF" in (reason or "")
