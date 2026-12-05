"""Shared pytest fixtures for Milestone 1 tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.core.http_guard import ResolverFn
from app.database.session import create_db_engine, create_session_factory
from app.models.job import Base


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
