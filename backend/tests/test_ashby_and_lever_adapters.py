"""Tests for AshbyAdapter and LeverAdapter: mocked, malformed, IDs, and retry/failure."""

from __future__ import annotations

import httpx
import pytest

from app.integrations.ashby import AshbyAdapter
from app.integrations.lever import LeverAdapter
from app.schemas.job import SearchQuery


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_ashby_mocked_response_and_is_remote_normalization(public_resolver) -> None:
    payload = {
        "jobs": [
            {
                "id": "ash-1",
                "title": "AI Model Evaluator (Medical)",
                "location": "Worldwide",
                "isRemote": True,
                "jobUrl": "https://jobs.ashbyhq.com/mercor/ash-1",
                "applyUrl": "https://jobs.ashbyhq.com/mercor/ash-1/application",
                "descriptionPlain": "Evaluate LLM reasoning in clinical research.",
                "publishedAt": "2026-12-02T09:00:00Z",
            }
        ]
    }
    adapter = AshbyAdapter(
        boards=[{"token": "mercor", "company_name": "Mercor"}],
        client=_client(lambda _req: httpx.Response(200, json=payload)),
        resolver=public_resolver,
    )
    jobs = adapter.fetch(SearchQuery())
    assert len(jobs) == 1
    assert jobs[0].source == "ashby"
    assert jobs[0].source_id == "mercor:ash-1"
    assert jobs[0].company_name == "Mercor"
    assert "Remote" in jobs[0].location_raw
    assert jobs[0].application_url == "https://jobs.ashbyhq.com/mercor/ash-1/application"


def test_ashby_malformed_and_retry(public_resolver) -> None:
    bad_adapter = AshbyAdapter(
        boards=["mercor"],
        client=_client(lambda _req: httpx.Response(200, json=["not-a-dict"])),
        resolver=public_resolver,
        sleep=lambda _: None,
    )
    assert bad_adapter.fetch(SearchQuery()) == []
    assert len(bad_adapter.last_errors) == 1

    attempts = {"n": 0}

    def retry_ok(_req: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] < 2:
            return httpx.Response(502)
        return httpx.Response(200, json={"jobs": []})

    ok_adapter = AshbyAdapter(
        boards=["mercor"],
        client=_client(retry_ok),
        resolver=public_resolver,
        sleep=lambda _: None,
    )
    assert ok_adapter.fetch(SearchQuery()) == []
    assert attempts["n"] == 2


def test_lever_mocked_response_and_workplace_type(public_resolver) -> None:
    payload = [
        {
            "id": "lev-10",
            "text": "Python FastAPI Engineer",
            "categories": {"location": "Canada"},
            "workplaceType": "remote",
            "hostedUrl": "https://jobs.lever.co/acme/lev-10",
            "applyUrl": "https://jobs.lever.co/acme/lev-10/apply",
            "descriptionPlain": "Build Python and SQLite backend services.",
            "createdAt": 1700000000000,
        }
    ]
    adapter = LeverAdapter(
        boards=[{"token": "acme", "company_name": "Acme"}],
        client=_client(lambda _req: httpx.Response(200, json=payload)),
        resolver=public_resolver,
    )
    jobs = adapter.fetch(SearchQuery())
    assert len(jobs) == 1
    assert jobs[0].source == "lever"
    assert jobs[0].source_id == "acme:lev-10"
    assert jobs[0].location_raw == "Remote - Canada"
    assert jobs[0].posted_at is not None


def test_lever_malformed_and_404_no_retry(public_resolver) -> None:
    calls = {"n": 0}

    def not_found(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(404)

    adapter_404 = LeverAdapter(
        boards=["missing"],
        client=_client(not_found),
        resolver=public_resolver,
        max_retries=3,
        sleep=lambda _: None,
    )
    assert adapter_404.fetch(SearchQuery()) == []
    assert calls["n"] == 1
    assert len(adapter_404.last_errors) == 1

    bad_adapter = LeverAdapter(
        boards=["acme"],
        client=_client(lambda _req: httpx.Response(200, json={"not": "a list"})),
        resolver=public_resolver,
    )
    assert bad_adapter.fetch(SearchQuery()) == []
    assert len(bad_adapter.last_errors) == 1
