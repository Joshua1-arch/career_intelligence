"""End-to-end FastAPI and Alembic migration tests for Milestone 1."""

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


def test_alembic_upgrade_head_creates_schema(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "alembic_test.db"
    backend_dir = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")

    from app.core.config import get_settings

    get_settings.cache_clear()
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(cfg, "head")
    get_settings.cache_clear()

    assert db_path.exists()


def test_fastapi_discovery_and_jobs_endpoints(tmp_path: Path) -> None:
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
                    description_raw="Evaluate medical and Python coding responses.",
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
                    title="Python Engineer",
                    company_name="RemoteTech",
                    location_raw="Remote",
                    listing_url="https://remoteok.com/jobs/ok-2",
                    application_url="https://remoteok.com/l/ok-2",
                    description_raw="Build Python APIs.",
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
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "database": "ok"}

        sources_resp = client.get("/api/v1/sources")
        assert sources_resp.status_code == 200
        assert "remotive" in sources_resp.json()["sources"]

        run_resp = client.post(
            "/api/v1/discovery/run",
            json={"sources": ["remotive", "remoteok"], "keywords": []},
        )
        assert run_resp.status_code == 200
        run_data = run_resp.json()
        assert run_data["total_fetched"] == 2
        assert run_data["new_stored"] == 2
        assert run_data["exact_duplicates"] == 0

        # Re-running the same discovery prevents duplicate storage
        rerun = client.post(
            "/api/v1/discovery/run",
            json={"sources": ["remotive", "remoteok"]},
        )
        assert rerun.status_code == 200
        assert rerun.json()["new_stored"] == 0
        assert rerun.json()["exact_duplicates"] == 2

        jobs_resp = client.get("/api/v1/jobs")
        assert jobs_resp.status_code == 200
        jobs = jobs_resp.json()
        assert len(jobs) == 2

        eligible = client.get(
            "/api/v1/jobs", params={"eligibility_status": "verified_eligible"}
        ).json()
        assert len(eligible) == 1
        assert eligible[0]["source"] == "remotive"
        assert eligible[0]["attribution_required"] is True

        job_id = eligible[0]["id"]
        detail = client.get(f"/api/v1/jobs/{job_id}")
        assert detail.status_code == 200
        assert detail.json()["title"] == "AI Data Annotator"

        missing = client.get("/api/v1/jobs/nonexistent-id")
        assert missing.status_code == 404

    app.state.engine.dispose()
