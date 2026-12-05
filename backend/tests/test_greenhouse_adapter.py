"""Tests for GreenhouseAdapter: mocked, malformed, board isolation, retry & circuit breaker."""

from __future__ import annotations

import httpx
import pytest

from app.integrations.greenhouse import GreenhouseAdapter
from app.schemas.job import SearchQuery


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_greenhouse_mocked_multi_board_response(public_resolver) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "/gitlab/jobs" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 5001,
                            "title": "Python Research Engineer",
                            "location": {"name": "Remote, Global"},
                            "absolute_url": "https://boards.greenhouse.io/gitlab/jobs/5001",
                            "content": "&lt;p&gt;Python &amp; ML evaluation&lt;/p&gt;",
                            "updated_at": "2026-12-01T12:00:00Z",
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"jobs": []})

    adapter = GreenhouseAdapter(
        boards=[{"token": "gitlab", "company_name": "GitLab"}, "canonical"],
        client=_client(handler),
        resolver=public_resolver,
    )
    jobs = adapter.fetch(SearchQuery())
    assert len(jobs) == 1
    assert jobs[0].source == "greenhouse"
    assert jobs[0].source_id == "gitlab:5001"
    assert jobs[0].company_name == "GitLab"
    assert "Python & ML evaluation" in jobs[0].description_raw


def test_greenhouse_malformed_board_isolated_and_circuit_breaker_trips(
    public_resolver,
) -> None:
    visited: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        board = request.url.path.split("/")[3]
        visited.append(board)
        if board == "bad1":
            return httpx.Response(200, json={"wrong": "shape"})
        if board in {"bad2", "bad3", "bad4"}:
            return httpx.Response(404)
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 7,
                        "title": "Healthy Job",
                        "location": {"name": "Remote"},
                        "absolute_url": "https://boards.greenhouse.io/good/jobs/7",
                    }
                ]
            },
        )

    adapter = GreenhouseAdapter(
        boards=["bad1", "good", "bad2", "bad3", "bad4", "never_called"],
        client=_client(handler),
        resolver=public_resolver,
        circuit_breaker_threshold=3,
        max_retries=2,
        sleep=lambda _: None,
    )
    jobs = adapter.fetch(SearchQuery())
    assert [j.title for j in jobs] == ["Healthy Job"]
    assert "never_called" not in visited
    assert len(adapter.last_errors) == 4


def test_greenhouse_retries_500_before_succeeding(public_resolver) -> None:
    attempts = {"n": 0}

    def handler(_req: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] < 2:
            return httpx.Response(500)
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 99,
                        "title": "Backend Engineer",
                        "location": {"name": "Remote"},
                        "absolute_url": "https://boards.greenhouse.io/acme/jobs/99",
                    }
                ]
            },
        )

    adapter = GreenhouseAdapter(
        boards=["acme"],
        client=_client(handler),
        resolver=public_resolver,
        max_retries=3,
        sleep=lambda _: None,
    )
    jobs = adapter.fetch(SearchQuery())
    assert len(jobs) == 1
    assert attempts["n"] == 2
