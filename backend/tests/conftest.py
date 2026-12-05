"""Shared pytest fixtures for Milestone 1 tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.http_guard import ResolverFn
from app.database.session import create_db_engine, create_session_factory
from app.models.job import Base


@pytest.fixture(autouse=True)
def _isolate_offline_tests_from_live_env(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Prevent offline tests from accidentally calling a live LLM API key in local .env."""
    if request.node.get_closest_marker("live_openai") is None:
        monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def db_session(tmp_path: Path) -> Iterator[Session]:
    """Yield a clean SQLAlchemy Session backed by a temporary SQLite database."""
    db_file = tmp_path / "test_career.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.commit()
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def public_resolver() -> ResolverFn:
    """Deterministic DNS resolver returning a public IP for safe test hosts."""

    def _resolve(host: str, _port: int) -> list[str]:
        if host in {"evil.internal", "localhost"}:
            return ["127.0.0.1"]
        if host == "metadata.evil":
            return ["169.254.169.254"]
        return ["93.184.216.34"]

    return _resolve
