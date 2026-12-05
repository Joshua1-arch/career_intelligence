"""End-to-end FastAPI, configurable boards, stats, and Alembic migration tests."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.integrations.base import JobSourceAdapter
from app.main import create_app
from app.models.job import Base
from app.schemas.job import RawJobPosting, SearchQuery


class _MockAdapter:
    def __init__(self, name: str, postings: list[RawJobPosting]) -> None:
        self.name = name
        self._postings = postings

    def fetch(self, _query: SearchQuery) -> list[RawJobPosting]:
        return self._postings


def test_alembic_upgrade_head_creates_phase2_schema(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "alembic_test.db"
    backend_dir = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")

    from sqlalchemy import create_engine, inspect

    from app.core.config import get_settings

    get_settings.cache_clear()
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(cfg, "head")
    get_settings.cache_clear()

    assert db_path.exists()
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    tables = set(inspect(engine).get_table_names())
    engine.dispose()
    for expected in {
        "companies",
        "job_opportunities",
        "source_boards",
        "career_profiles",
        "profile_claims",
        "job_requirement_extractions",
        "matching_runs",
        "match_results",
        "skills_gaps",
        "tailored_packages",
        "application_records",
    }:
        assert expected in tables


def test_fastapi_discovery_boards_stats_and_jobs_endpoints(tmp_path: Path) -> None:
    db_path = tmp_path / "api_test.db"
    db_url = f"sqlite:///{db_path.as_posix()}"

    now = datetime.now(UTC)
    adapters: dict[str, JobSourceAdapter] = {
        "remotive": _MockAdapter(
            "remotive",
            [
                RawJobPosting(
                    source="remotive",
                    source_id="r-1",
                    title="AI Data Annotator",
                    company_name="EvalCorp",
                    location_raw="Worldwide",
                    listing_url="https://remotive.com/jobs/r-1",
                    application_url="https://remotive.com/jobs/r-1",
                    description_raw="Evaluate LLM evaluation rubrics and Python scripts.",
                    fetched_at=now,
                    attribution_required=True,
                    attribution_text="Sourced via Remotive",
                )
            ],
        ),
        "remoteok": _MockAdapter(
            "remoteok",
            [
                RawJobPosting(
                    source="remoteok",
                    source_id="ok-2",
                    title="Python FastAPI Engineer",
                    company_name="RemoteTech",
                    location_raw="Remote",
                    listing_url="https://remoteok.com/jobs/ok-2",
                    application_url="https://remoteok.com/l/ok-2",
                    description_raw="Build Python and FastAPI APIs with SQLite.",
                    fetched_at=now,
                    attribution_required=True,
                    attribution_text="Sourced via RemoteOK",
                )
            ],
        ),
    }

    app = create_app(database_url=db_url, adapters=adapters)
    Base.metadata.create_all(bind=app.state.engine)

    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok", "database": "ok"}

        # Configurable board registry endpoints
        boards = client.get("/api/v1/sources/boards").json()
        mercor = next(b for b in boards if b["board_token"] == "mercor" and b["provider"] == "ashby")
        assert mercor["source_url"] == "https://jobs.ashbyhq.com/mercor"

        created = client.post(
            "/api/v1/sources/boards",
            json={
                "provider": "lever",
                "board_token": "exampleco",
                "company_name": "Example Co",
                "category_hint": "software_and_web",
            },
        )
        assert created.status_code == 200
        assert created.json()["source_url"] == "https://jobs.lever.co/exampleco"
        board_id = created.json()["id"]

        patched = client.patch(
            f"/api/v1/sources/boards/{board_id}", json={"enabled": False}
        )
        assert patched.status_code == 200
        assert patched.json()["enabled"] is False

        # Discovery run + dedup
        run_resp = client.post(
            "/api/v1/discovery/run",
            json={"sources": ["remotive", "remoteok"], "keywords": []},
        )
        assert run_resp.status_code == 200
        assert run_resp.json()["new_stored"] == 2

        rerun = client.post(
            "/api/v1/discovery/run",
            json={"sources": ["remotive", "remoteok"]},
        )
        assert rerun.status_code == 200
        assert rerun.json()["new_stored"] == 0
        assert rerun.json()["exact_duplicates"] == 2

        # Stats + Phase 2 filters
        stats = client.get("/api/v1/jobs/stats").json()
        assert stats["total_jobs"] == 2
        assert stats["active_jobs"] == 2
        assert stats["by_category"]["ai_evaluation_training"] == 1

        ai_jobs = client.get(
            "/api/v1/jobs", params={"category": "ai_evaluation_training"}
        ).json()
        assert len(ai_jobs) == 1
        assert ai_jobs[0]["country_eligibility_status"] == "source_claimed_global"
        assert "Python" in ai_jobs[0]["normalized_skills"]

        fastapi_jobs = client.get("/api/v1/jobs", params={"skill": "FastAPI"}).json()
        assert len(fastapi_jobs) == 1
        assert fastapi_jobs[0]["source"] == "remoteok"

        job_id = ai_jobs[0]["id"]
        assert client.get(f"/api/v1/jobs/{job_id}").status_code == 200
        assert client.get("/api/v1/jobs/nonexistent-id").status_code == 404

    app.state.engine.dispose()
