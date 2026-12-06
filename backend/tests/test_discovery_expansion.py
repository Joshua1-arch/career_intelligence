"""Tests for Phase 5 job discovery expansion, unified extraction, source management, and 5-per-page pagination."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database.session import create_db_engine, create_session_factory
from app.integrations.ats_common import MultiBoardATSAdapter
from app.integrations.base import SourceFetchError
from app.integrations.job_boards import (
    ArbeitnowAdapter,
    HimalayasAdapter,
    JobicyAdapter,
    WeWorkRemotelyAdapter,
)
from app.integrations.myjobmag import MyJobMagAdapter
from app.integrations.social_sources import (
    FacebookAdapter,
    LinkedInAdapter,
    RedditAdapter,
    SourceCredentialError,
    XAdapter,
)
from app.main import create_app
from app.models.job import Base, JobOpportunityModel
from app.models.matching import MatchResultModel
from app.models.profile import CareerProfileModel
from app.schemas.job import RawJobPosting, SearchQuery
from app.services.opportunity_extractor import (
    extract_opportunity_fields,
    is_valid_job_announcement,
)

_FAKE_RESOLVER = lambda host, port: ["93.184.216.34"]  # noqa: E731


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "phase5_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(engine)
    app = create_app(database_url=db_url)
    with TestClient(app) as c:
        yield c
    engine.dispose()


def test_new_job_board_adapters_parse_and_retry() -> None:
    attempts = {"myjobmag": 0}

    def myjobmag_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/jobs":
            attempts["myjobmag"] += 1
            if attempts["myjobmag"] == 1:
                return httpx.Response(429, text="rate limited")
            return httpx.Response(
                200,
                text='<a href="/job/medical-lab-scientist-medlab-ng">Medical Lab Scientist at MedLab Nigeria</a>',
            )
        return httpx.Response(
            200,
            text='<div class="job-details">Full-time Medical Lab Scientist in Lagos, Nigeria. B.Sc MLS required. Salary NGN 350,000/month.</div>',
        )

    mjm = MyJobMagAdapter(
        client=httpx.Client(transport=httpx.MockTransport(myjobmag_handler)),
        resolver=_FAKE_RESOLVER,
        sleep=lambda _: None,
        rand=lambda: 0.0,
    )
    mjm_jobs = mjm.fetch(SearchQuery(limit_per_source=5))
    assert len(mjm_jobs) == 1
    assert attempts["myjobmag"] == 2
    assert mjm_jobs[0].title == "Medical Lab Scientist"
    assert mjm_jobs[0].company_name == "MedLab Nigeria"
    assert "Lagos" in mjm_jobs[0].description_raw

    arb = ArbeitnowAdapter(
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "slug": "py-dev-1",
                                "title": "Python Engineer",
                                "company_name": "BerlinTech",
                                "location": "Berlin",
                                "remote": True,
                                "description": "<p>Build FastAPI services.</p>",
                                "job_types": ["Full Time"],
                                "created_at": 1733443200,
                                "url": "https://www.arbeitnow.com/jobs/py-dev-1",
                            }
                        ]
                    },
                )
            )
        ),
        resolver=_FAKE_RESOLVER,
    )
    assert len(arb.fetch(SearchQuery(limit_per_source=5))) == 1

    jcy = JobicyAdapter(
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    200,
                    json={
                        "jobs": [
                            {
                                "id": 101,
                                "url": "https://jobicy.com/jobs/101",
                                "jobTitle": "Data Analyst",
                                "companyName": "RemoteCo",
                                "jobGeo": "Worldwide",
                                "jobDescription": "<p>Analyze SQL and Python datasets.</p>",
                                "annualSalaryMin": 60000,
                                "annualSalaryMax": 80000,
                                "salaryCurrency": "USD",
                                "jobType": ["full-time"],
                                "jobLevel": "Mid",
                            }
                        ]
                    },
                )
            )
        ),
        resolver=_FAKE_RESOLVER,
    )
    jcy_jobs = jcy.fetch(SearchQuery(limit_per_source=5))
    assert len(jcy_jobs) == 1
    assert jcy_jobs[0].compensation_min == 60000.0

    him = HimalayasAdapter(
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    200,
                    json={
                        "jobs": [
                            {
                                "guid": "https://himalayas.app/jobs/1",
                                "title": "AI Trainer",
                                "companyName": "EvalLab",
                                "locationRestrictions": ["Nigeria", "Kenya"],
                                "description": "<p>Evaluate LLM outputs.</p>",
                                "applicationLink": "https://evallab.example/apply",
                                "employmentType": "Contract",
                            }
                        ]
                    },
                )
            )
        ),
        resolver=_FAKE_RESOLVER,
    )
    assert len(him.fetch(SearchQuery(limit_per_source=5))) == 1

    wwr = WeWorkRemotelyAdapter(
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    200,
                    text="""<?xml version="1.0"?>
                    <rss><channel><item>
                      <title>Acme Corp: Backend Engineer</title>
                      <link>https://weworkremotely.com/remote-jobs/acme-backend</link>
                      <region>Anywhere in the World</region>
                      <type>Full-Time</type>
                      <description>Python and SQL backend role.</description>
                    </item></channel></rss>""",
                )
            )
        ),
        resolver=_FAKE_RESOLVER,
    )
    wwr_jobs = wwr.fetch(SearchQuery(limit_per_source=5))
    assert len(wwr_jobs) == 1
    assert wwr_jobs[0].company_name == "Acme Corp"


def test_multiboard_ats_round_robin_prevents_starvation() -> None:
    class _DummyATS(MultiBoardATSAdapter):
        name = "dummy"

        def _board_url(self, token: str) -> tuple[str, dict | None]:
            return f"https://example.com/{token}", None

        def _parse_board_payload(self, payload, token, company_name, query, fetched_at):
            return [
                RawJobPosting(
                    source="dummy",
                    source_id=f"{token}:{i}",
                    title=f"Role {i}",
                    company_name=company_name,
                    listing_url=f"https://example.com/{token}/{i}",
                    fetched_at=fetched_at,
                )
                for i in range(10)
            ]

    adapter = _DummyATS(
        boards=[{"token": "a", "company_name": "Alpha"}, {"token": "b", "company_name": "Beta"}],
        api_base_url="https://example.com",
        client=httpx.Client(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))
        ),
        resolver=_FAKE_RESOLVER,
    )
    jobs = adapter.fetch(SearchQuery(limit_per_source=6))
    companies = {j.company_name for j in jobs}
    assert companies == {"Alpha", "Beta"}


def test_social_adapters_require_credentials_and_filter_non_jobs() -> None:
    with pytest.raises(SourceCredentialError):
        RedditAdapter().fetch(SearchQuery())
    with pytest.raises(SourceCredentialError):
        XAdapter().fetch(SearchQuery())
    with pytest.raises(SourceCredentialError):
        LinkedInAdapter().fetch(SearchQuery())
    with pytest.raises(SourceCredentialError):
        FacebookAdapter().fetch(SearchQuery())

    assert not is_valid_job_announcement(
        title="[For Hire] Python developer looking for work",
        text="Hire me for React and Python projects.",
        source="reddit",
    )
    assert is_valid_job_announcement(
        title="[Hiring] Remote AI Output Evaluator ($35/hr)",
        text="We are hiring freelance AI trainers. Apply via https://apply.example.com",
        source="reddit",
    )

    def reddit_transport(request: httpx.Request) -> httpx.Response:
        if "access_token" in str(request.url):
            return httpx.Response(200, json={"access_token": "tok"})
        return httpx.Response(
            200,
            json={
                "data": {
                    "children": [
                        {
                            "data": {
                                "id": "p1",
                                "title": "[For Hire] Hire me please",
                                "selftext": "Available for work",
                                "permalink": "/r/forhire/comments/p1",
                                "author": "seeker",
                            }
                        },
                        {
                            "data": {
                                "id": "p2",
                                "title": "[Hiring] Remote Data Annotator",
                                "selftext": "We are hiring data annotators worldwide. Apply at https://jobs.example.com/1",
                                "permalink": "/r/forhire/comments/p2",
                                "url": "https://jobs.example.com/1",
                                "author": "recruiter_1",
                            }
                        },
                    ]
                }
            },
        )

    reddit = RedditAdapter(
        client_id="cid",
        client_secret="csec",
        subreddits=["forhire"],
        client=httpx.Client(transport=httpx.MockTransport(reddit_transport)),
        resolver=_FAKE_RESOLVER,
    )
    r_jobs = reddit.fetch(SearchQuery(limit_per_source=10))
    assert len(r_jobs) == 1
    assert r_jobs[0].source_id == "forhire:p2"

    # XAdapter rate-limit retry + next_token pagination + malformed check
    x_calls = {"n": 0}

    def x_transport(request: httpx.Request) -> httpx.Response:
        x_calls["n"] += 1
        if x_calls["n"] == 1:
            return httpx.Response(429, text="rate limit")
        if "next_token=p2" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "data": [{"id": "t2", "text": "We are hiring AI trainer! Apply now.", "author_id": "u1"}],
                    "includes": {"users": [{"id": "u1", "username": "hire_org"}]},
                },
            )
        return httpx.Response(
            200,
            json={
                "data": [{"id": "t1", "text": "Hiring freelance data annotator! Apply now.", "author_id": "u1"}],
                "includes": {"users": [{"id": "u1", "username": "hire_org"}]},
                "meta": {"next_token": "p2"},
            },
        )

    x_adapter = XAdapter(
        bearer_token="btok",
        client=httpx.Client(transport=httpx.MockTransport(x_transport)),
        resolver=_FAKE_RESOLVER,
        sleep=lambda _: None,
        rand=lambda: 0.0,
    )
    x_jobs = x_adapter.fetch(SearchQuery(limit_per_source=5))
    assert len(x_jobs) == 2
    assert x_calls["n"] == 3

    fb_bad = FacebookAdapter(
        access_token="ftok",
        page_ids=["org1"],
        client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text="not-json"))),
        resolver=_FAKE_RESOLVER,
    )
    with pytest.raises(SourceFetchError):
        fb_bad.fetch(SearchQuery(limit_per_source=5))


def test_unstructured_ingest_quality_flags_and_cross_platform_dedup(client: TestClient) -> None:
    # 1. Incomplete & suspicious post is flagged, not deleted, and worldwide != explicitly_eligible
    resp1 = client.post(
        "/api/v1/discovery/ingest",
        json={
            "source_platform": "reddit",
            "raw_text": "[Hiring] AI Trainer Worldwide! Send CV on WhatsApp only. Registration fee required.",
            "post_url": "https://www.reddit.com/r/forhire/comments/abc123",
            "source_author": "poster_1",
            "title_hint": "AI Trainer Worldwide",
        },
    )
    assert resp1.status_code == 200
    j1 = resp1.json()
    assert j1["country_eligibility_status"] == "source_claimed_global"
    assert j1["application_availability"] == "unverified"
    assert j1["is_incomplete"] is True
    assert "upfront_fee_or_payment_requested" in j1["scam_risk_flags"]
    assert "messaging_only_application" in j1["scam_risk_flags"]

    # 2. Cross-platform duplicate detection: Reddit & LinkedIn sharing application_url
    resp2 = client.post(
        "/api/v1/discovery/ingest",
        json={
            "source_platform": "reddit",
            "raw_text": "We are hiring a Full-Stack Engineer (Contract, Remote). Salary $45/hr. Responsibilities:\n- Build APIs\n- Review PRs",
            "post_url": "https://www.reddit.com/r/RemoteJobs/comments/xyz1",
            "application_url": "https://boards.greenhouse.io/acme/jobs/999",
            "company_name": "Acme Labs",
            "title_hint": "Full-Stack Engineer",
        },
    )
    assert resp2.status_code == 200
    resp3 = client.post(
        "/api/v1/discovery/ingest",
        json={
            "source_platform": "linkedin_manual",
            "raw_text": "We are hiring a Full-Stack Engineer at Acme Labs. Apply directly on Greenhouse.",
            "post_url": "https://www.linkedin.com/posts/acme-999",
            "application_url": "https://boards.greenhouse.io/acme/jobs/999",
            "company_name": "Acme Labs",
            "title_hint": "Full-Stack Engineer",
        },
    )
    assert resp3.status_code == 200
    j3 = resp3.json()
    assert j3["possible_duplicate_of_id"] == resp2.json()["id"]
    assert j3["duplicate_reason"] == "application_url_match"


def test_source_management_toggle_and_5_per_page_pagination(tmp_path: Path) -> None:
    db_file = tmp_path / "page_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(engine)
    sf = create_session_factory(engine)

    now = datetime.now(UTC)
    with sf() as s:
        profile = CareerProfileModel(id="prof-1", full_name="Test User", headline="Engineer")
        s.add(profile)
        s.flush()
        for i in range(12):
            job = JobOpportunityModel(
                id=f"job-{i:02d}",
                source="myjobmag" if i % 2 == 0 else "remotive",
                source_id=f"sid-{i}",
                company_name=f"Company {chr(65 + (11 - i))}",
                title=f"Python Engineer {i:02d}" if i < 7 else f"Lab Analyst {i:02d}",
                location_raw="Nigeria" if i % 2 == 0 else "Remote",
                category="software_and_web" if i < 7 else "medical_life_sciences",
                listing_url=f"https://example.com/jobs/{i}",
                canonical_url=f"https://example.com/jobs/{i}",
                employment_type="full_time" if i < 6 else "contract",
                work_mode="remote" if i % 2 == 1 else "onsite",
                compensation_min=float(1000 * (i + 1)) if i % 3 == 0 else None,
                compensation_currency="USD" if i % 3 == 0 else None,
                experience_level="senior" if i < 4 else "mid",
                posted_at=now - timedelta(days=i),
                discovered_at=now - timedelta(hours=i),
                source_platform="myjobmag" if i % 2 == 0 else "remotive",
            )
            s.add(job)
            s.flush()
            s.add(
                MatchResultModel(
                    job_id=job.id,
                    profile_id="prof-1",
                    overall_score=float(50 + i * 3),
                    match_category="strong_match",
                )
            )
        s.commit()

    app = create_app(database_url=db_url)
    with TestClient(app) as c:
        # Source management: list & toggle without code edits
        cfgs = c.get("/api/v1/sources/configs").json()
        assert any(sc["source_name"] == "myjobmag" and sc["enabled"] is True for sc in cfgs)
        toggled = c.patch("/api/v1/sources/configs/myjobmag", json={"enabled": False}).json()
        assert toggled["enabled"] is False
        assert toggled["api_status"] == "disabled"

        # 5-per-page pagination: 12 records -> 3 pages (5, 5, 2)
        for bad_size in (20, 50, 100):
            assert c.get(f"/api/v1/jobs/search?page=1&page_size={bad_size}").status_code == 422

        # Source management never exposes credential values
        assert "sk-" not in str(cfgs).lower()
        assert all(
            set(sc["credentials_env_vars"]).issubset(
                {"REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "X_BEARER_TOKEN", "LINKEDIN_ACCESS_TOKEN", "META_ACCESS_TOKEN"}
            )
            for sc in cfgs
        )

        p1 = c.get("/api/v1/jobs/search?page=1&page_size=5").json()
        assert p1["total"] == 12
        assert p1["total_pages"] == 3
        assert len(p1["items"]) == 5

        p2 = c.get("/api/v1/jobs/search?page=2&page_size=5").json()
        assert len(p2["items"]) == 5
        assert {x["id"] for x in p1["items"]}.isdisjoint({x["id"] for x in p2["items"]})

        p3 = c.get("/api/v1/jobs/search?page=3&page_size=5").json()
        assert len(p3["items"]) == 2

        # Filtering + sorting
        filtered = c.get(
            "/api/v1/jobs/search?category=software_and_web&sort_by=best_match&page=1&page_size=5"
        ).json()
        assert filtered["total"] == 7
        scores = [item["match_score"] for item in filtered["items"]]
        assert scores == sorted(scores, reverse=True)

        # Empty results
        empty = c.get("/api/v1/jobs/search?q=nonexistent_xyz_999&page=1&page_size=5").json()
        assert empty["total"] == 0
        assert empty["total_pages"] == 1
        assert empty["items"] == []

        # Publication date filter uses posted_at (not discovered_at)
        recent = c.get("/api/v1/jobs/search?posted_within_days=5&page=1&page_size=5").json()
        assert recent["total"] == 5
        assert all(item["id"] in {f"job-{i:02d}" for i in range(5)} for item in recent["items"])

        # Bookmark toggle + saved_only filter
        c.patch("/api/v1/jobs/job-00/bookmark", json={"is_saved": True})
        saved = c.get("/api/v1/jobs/search?saved_only=true&page=1&page_size=5").json()
        assert saved["total"] == 1
        assert saved["items"][0]["id"] == "job-00"

    engine.dispose()
