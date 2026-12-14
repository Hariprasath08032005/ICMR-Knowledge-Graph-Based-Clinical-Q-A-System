"""FastAPI application entry point."""

from __future__ import annotations

from fastapi import FastAPI

from backend.app.api.routes import router
from backend.app.core.config import get_settings


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    application = FastAPI(
        title=settings.project_name,
        version=settings.app_version,
        description="Evidence-grounded Clinical Q&A Pipeline powered by ICMR STW Knowledge Graph.",
    )
    application.include_router(router)
    return application


app = create_app()
