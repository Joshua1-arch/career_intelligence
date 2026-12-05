"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.database.session import create_db_engine, create_session_factory
from app.integrations.base import JobSourceAdapter


def create_app(
    *,
    database_url: str | None = None,
    adapters: dict[str, JobSourceAdapter] | None = None,
) -> FastAPI:
    """Construct the FastAPI app with configurable DB URL and source adapters."""
    settings = get_settings()
    db_url = database_url or settings.database_url
    engine = create_db_engine(db_url)
    session_factory = create_session_factory(engine)

    application = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description="Modular career intelligence & multi-source job discovery API",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.state.engine = engine
    application.state.session_factory = session_factory
    application.state.adapters = adapters
    application.include_router(router)
    return application


app = create_app()
