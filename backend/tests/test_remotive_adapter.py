"""Tests for RemotiveAdapter: mocked, malformed, duplicates, and retry/failure."""

from __future__ import annotations

import httpx
import pytest

from app.integrations.base import SourceFetchError
from app.integrations.remotive import RemotiveAdapter
from app.schemas.job import SearchQuery


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_remotive_mocked_response_and_attribution(public_resolver) -> None:
    payload = {
        "jobs": [
            {
                "id": 101,
                "url": "https://remotive.com/remote-jobs/software-dev/python-dev-101",
                "title": "Python Backend Engineer",
                "company_name": "Acme AI",
                "candidate_required_location": "Worldwide",
                "publication_date": "2026-12-01T10:00:00",
                "description": "<p>Build <b>FastAPI</b> services.</p>",
            },
            {
                "id": 102,
                "url": "https://remotive.com/remote-jobs/design/designer-102",
                "title": "Brand Designer",
                "company_name": "DesignCo",
                "candidate_required_location": "USA Only",
                "description": "<p>Figma and brand systems.</p>",
            },
        ]
    }
    adapter = RemotiveAdapter(
        client=_client(lambda _req: httpx.Response(200, json=payload)),
        resolver=public_resolver,
        sleep=lambda _: None,
    )

    jobs = adapter.fetch(SearchQuery(keywords=["python"]))
    assert len(jobs) == 1
    job = jobs[0]
    assert job.source == "remotive"
    assert job.source_id == "101"
    assert job.company_name == "Acme AI"
    assert job.location_raw == "Worldwide"
    assert job.listing_url == "https://remotive.com/remote-jobs/software-dev/python-dev-101"
    assert "<p>" not in job.description_raw
    assert "Build FastAPI services." == job.description_raw
    assert job.attribution_required is True
    assert "Remotive" in (job.attribution_text or "")


@pytest.mark.parametrize(
    "bad_response",
    [
        httpx.Response(200, json=["not-a-dict"]),
        httpx.Response(200, json={"unexpected": []}),
        httpx.Response(200, content=b"{invalid json"),
    ],
)
def test_remotive_malformed_response_raises_source_fetch_error(
    bad_response: httpx.Response, public_resolver
) -> None:
    adapter = RemotiveAdapter(
        client=_client(lambda _req: bad_response),
        resolver=public_resolver,
        sleep=lambda _: None,
    )
    with pytest.raises(SourceFetchError):
        adapter.fetch(SearchQuery())


def test_remotive_preserves_distinct_ids_and_skips_invalid_items(public_resolver) -> None:
    payload = {
        "jobs": [
            {"id": None, "title": "Missing ID", "url": "https://remotive.com/1"},
            {"id": 1, "title": "Valid Job", "url": "https://remotive.com/2"},
            {"id": 2, "title": "Bad URL", "url": "ftp://remotive.com/3"},
        ]
    }
    adapter = RemotiveAdapter(
        client=_client(lambda _req: httpx.Response(200, json=payload)),
        resolver=public_resolver,
    )
    jobs = adapter.fetch(SearchQuery())
    assert [j.source_id for j in jobs] == ["1"]


def test_remotive_retries_5xx_and_does_not_retry_404(public_resolver) -> None:
    calls = {"n": 0}

    def retry_then_ok(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503)
        return httpx.Response(200, json={"jobs": []})

    adapter = RemotiveAdapter(
        client=_client(retry_then_ok),
        resolver=public_resolver,
        max_retries=3,
        sleep=lambda _: None,
    )
    assert adapter.fetch(SearchQuery()) == []
    assert calls["n"] == 3

    calls_404 = {"n": 0}

    def always_404(_req: httpx.Request) -> httpx.Response:
        calls_404["n"] += 1
        return httpx.Response(404)

    adapter_404 = RemotiveAdapter(
        client=_client(always_404),
        resolver=public_resolver,
        max_retries=3,
        sleep=lambda _: None,
    )
    with pytest.raises(SourceFetchError):
        adapter_404.fetch(SearchQuery())
    assert calls_404["n"] == 1
