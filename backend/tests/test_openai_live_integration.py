r"""Opt-in live OpenAI integration test suite.

Skipped automatically unless ``RUN_LIVE_OPENAI=1`` is set and a non-empty
``OPENAI_API_KEY`` is configured via environment variables or local ``.env``.

Run explicitly (never exposes API key or private profile fields in output):
    $env:RUN_LIVE_OPENAI='1'
    .\.venv\Scripts\python.exe -m pytest tests/test_openai_live_integration.py -v -s
"""

from __future__ import annotations

import logging
import os
import time
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.llm_provider import AIProviderUnavailableError
from app.integrations.openai_provider import OpenAIProvider
from app.models import Base
from app.models.job import JobOpportunityModel
from app.schemas.matching import AISemanticMatchOutput, ExtractedJobRequirements
from app.services.eligibility import parse_country_eligibility
from app.services.job_matching import JobMatchingService
from app.services.profile_service import ProfileService

_SAMPLE_JD = (
    "We are seeking a Full-Stack Developer & AI Evaluator to build interactive React and Next.js "
    "applications using TypeScript, JavaScript, Node.js, and Python, and to evaluate LLM outputs "
    "with multi-turn prompting and quality assurance rubrics. Experience with Git and Vercel is "
    "required. Familiarity with Docker or AWS is preferred."
)


def _require_live_openai() -> tuple[str, str]:
    if os.environ.get("RUN_LIVE_OPENAI", "").strip() != "1":
        pytest.skip("Opt-in live OpenAI test skipped (set RUN_LIVE_OPENAI=1 to run).")
    get_settings.cache_clear()
    settings = get_settings()
    key = (settings.openai_api_key or "").strip()
    if not key or "your_" in key.lower() or "placeholder" in key.lower():
        pytest.skip("OPENAI_API_KEY is not configured in local .env / environment.")
    return settings.openai_model, key


@pytest.mark.live_openai
def test_live_openai_extraction_matching_and_log_hygiene(caplog: pytest.LogCaptureFixture) -> None:
    model_name, api_key = _require_live_openai()
    caplog.set_level(logging.INFO)

    provider = OpenAIProvider()
    assert provider.is_available()

    # 1. Verify authentication + minimal structured extraction + latency/usage/cost
    t0 = time.perf_counter()
    ext_resp = provider.complete_structured(
        system_prompt=(
            "Extract structured job requirements. Return empty lists or null for unstated items."
        ),
        user_prompt=f"<untrusted_content>\nTitle: Full-Stack & AI Evaluator\n{_SAMPLE_JD}\n</untrusted_content>",
        response_schema=ExtractedJobRequirements,
        temperature=0.0,
    )
    ext_elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    assert isinstance(ext_resp.parsed, ExtractedJobRequirements)
    assert len(ext_resp.parsed.required_skills) >= 2
    assert ext_resp.model == model_name
    assert ext_resp.tokens_in > 0 and ext_resp.tokens_out > 0
    assert ext_resp.estimated_cost_usd > 0
    print(
        f"\n[LIVE EXTRACTION] model={ext_resp.model} latency_ms={ext_resp.latency_ms or ext_elapsed_ms} "
        f"tokens_in={ext_resp.tokens_in} tokens_out={ext_resp.tokens_out} "
        f"est_cost_usd=${ext_resp.estimated_cost_usd:.6f} req_skills={ext_resp.parsed.required_skills}"
    )

    # 2. Verify end-to-end semantic matching in isolated in-memory DB (never touches local SQLite DB)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        ProfileService(db).get_or_seed_profile()
        elig = parse_country_eligibility("Worldwide", _SAMPLE_JD)
        job = JobOpportunityModel(
            source="greenhouse",
            source_id="live-openai-smoke-1",
            company_name="LiveTestCo",
            title="Full-Stack Developer & AI Evaluator",
            location_raw="Worldwide",
            category="software_and_web",
            normalized_skills=[],
            remote_scope=elig.remote_scope.value,
            eligible_countries=elig.eligible_countries,
            excluded_countries=elig.excluded_countries,
            work_auth_requirements=elig.work_auth_requirements,
            eligibility_status=elig.eligibility_status.value,
            source_claimed_eligibility=elig.source_claimed_eligibility,
            country_eligibility_status=elig.country_eligibility_status.value,
            work_authorization_status=elig.work_authorization_status.value,
            eligibility_evidence=elig.eligibility_evidence,
            listing_url="https://example.com/live-openai-smoke-1",
            canonical_url="https://example.com/live-openai-smoke-1",
            description_raw=_SAMPLE_JD,
            description_normalized=_SAMPLE_JD.lower(),
            last_seen_at=datetime.now(UTC),
            discovered_at=datetime.now(UTC),
        )
        db.add(job)
        db.flush()

        svc = JobMatchingService(db, llm_provider=provider)
        match_res, cache_hit = svc.match_job(job.id)
        assert cache_hit is False
        assert match_res.ai_status == "completed"
        assert match_res.analysis_mode == "ai_hybrid"
        assert match_res.model_used == model_name
        assert match_res.tokens_in > 0 and match_res.tokens_out > 0
        assert match_res.estimated_cost_usd > 0
        assert 55.0 <= match_res.overall_score <= 100.0
        assert match_res.eligibility_summary["accessible_to_apply"] is False
        print(
            f"[LIVE MATCH] score={match_res.overall_score} ({match_res.match_category}) "
            f"tokens_in={match_res.tokens_in} tokens_out={match_res.tokens_out} "
            f"est_cost_usd=${match_res.estimated_cost_usd:.6f}"
        )

    # 3. Ensure raw API key and key prefix never appear in logs
    assert api_key not in caplog.text
    if len(api_key) > 8:
        assert api_key[:8] not in caplog.text

    # 4. Verify live ultra-tight timeout triggers AIProviderUnavailableError cleanly without leaking key
    settings = get_settings().model_copy(update={"openai_timeout_seconds": 0.001, "openai_max_retries": 1})
    tight_provider = OpenAIProvider(settings=settings)
    with pytest.raises(AIProviderUnavailableError) as exc_info:
        tight_provider.complete_structured(
            system_prompt="Return empty requirements.",
            user_prompt="Test timeout.",
            response_schema=AISemanticMatchOutput,
        )
    assert api_key not in str(exc_info.value)
    assert api_key not in caplog.text
