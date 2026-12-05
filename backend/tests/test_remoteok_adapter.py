"""Tests for RemoteOKAdapter: mocked, malformed, duplicates, and retry/failure."""

from __future__ import annotations

import httpx
import pytest

from app.integrations.base import SourceFetchError
from app.integrations.remoteok import RemoteOKAdapter
from app.schemas.job import SearchQuery


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_remoteok_mocked_response_skips_legal_notice_and_preserves_attribution(
    public_resolver,
) -> None:
    payload = [
        {"last_updated": 1700000000, "legal": "Please link back to RemoteOK"},
        {
            "id": "999",
            "slug": "ai-evaluator-999",
            "epoch": 1700000100,
            "company": "EvalLabs",
            "position": "AI Model Evaluator",
            "location": "Remote",
            "description": "<p>Evaluate LLM reasoning outputs.</p>",
            "url": "https://remoteok.com/remote-jobs/ai-evaluator-999",
            "apply_url": "https://remoteok.com/l/999",
        },
    ]
    adapter = RemoteOKAdapter(
        client=_client(lambda _req: httpx.Response(200, json=payload)),
        resolver=public_resolver,
    )
    jobs = adapter.fetch(SearchQuery())
    assert len(jobs) == 1
    job = jobs[0]
    assert job.source == "remoteok"
    assert job.source_id == "999"
    assert job.title == "AI Model Evaluator"
    assert job.listing_url == "https://remoteok.com/remote-jobs/ai-evaluator-999"
    assert job.application_url == "https://remoteok.com/l/999"
    assert job.attribution_required is True
    assert "RemoteOK" in (job.attribution_text or "")


@pytest.mark.parametrize(
    "bad_response",
    [
        httpx.Response(200, json={"error": "not an array"}),
        httpx.Response(200, content=b"not-json"),
    ],
)
def test_remoteok_malformed_response_raises(bad_response, public_resolver) -> None:
    adapter = RemoteOKAdapter(
        client=_client(lambda _req: bad_response),
        resolver=public_resolver,
    )
    with pytest.raises(SourceFetchError):
        adapter.fetch(SearchQuery())


def test_remoteok_retries_429_and_short_circuits_404(public_resolver) -> None:
    calls = {"n": 0}

    def rate_limited(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429)
        return httpx.Response(200, json=[{"legal": "notice"}])

    adapter = RemoteOKAdapter(
        client=_client(rate_limited),
        resolver=public_resolver,
        max_retries=2,
        sleep=lambda _: None,
    )
    assert adapter.fetch(SearchQuery()) == []
    assert calls["n"] == 2

    calls_404 = {"n": 0}

    def not_found(_req: httpx.Request) -> httpx.Response:
        calls_404["n"] += 1
        return httpx.Response(404)

    adapter_404 = RemoteOKAdapter(
        client=_client(not_found),
        resolver=public_resolver,
        max_retries=3,
        sleep=lambda _: None,
    )
    with pytest.raises(SourceFetchError):
        adapter_404.fetch(SearchQuery())
    assert calls_404["n"] == 1
