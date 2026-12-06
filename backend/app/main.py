"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as discovery_router
from app.api.routes_interview import router as interview_router
from app.api.routes_matching import router as matching_router
from app.api.routes_profile import router as profile_router
from app.api.routes_tailoring import router as tailoring_router
from app.core.config import get_settings
from app.database.session import create_db_engine, create_session_factory
from app.integrations.base import JobSourceAdapter
from app.integrations.llm_provider import LLMProvider


def create_app(
    *,
    database_url: str | None = None,
    adapters: dict[str, JobSourceAdapter] | None = None,
    llm_provider: LLMProvider | None = None,
) -> FastAPI:
    """Construct the FastAPI app with configurable DB URL, adapters, and LLM provider."""
    settings = get_settings()
    db_url = database_url or settings.database_url
    engine = create_db_engine(db_url)
    session_factory = create_session_factory(engine)

    application = FastAPI(
        title=settings.app_name,
        version="0.3.0",
        description="Modular career intelligence, master profile, and AI opportunity matching API",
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
    application.state.llm_provider = llm_provider
    application.include_router(discovery_router)
    application.include_router(profile_router)
    application.include_router(matching_router)
    application.include_router(tailoring_router)
    application.include_router(interview_router)
    return application


app = create_app()
