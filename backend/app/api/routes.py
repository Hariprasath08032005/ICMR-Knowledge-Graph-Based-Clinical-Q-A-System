"""Core API routes for service metadata and health checks."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.core.config import get_settings
from backend.app.schemas.system import HealthResponse, RootResponse
from backend.app.services.health import get_health_report

router = APIRouter()


@router.get("/", response_model=RootResponse, summary="Application root")
def read_root() -> RootResponse:
    """Return project name, application status, and current version."""
    settings = get_settings()
    return RootResponse(
        project_name=settings.project_name,
        status="running",
        version=settings.app_version,
    )


@router.get("/health", response_model=HealthResponse, summary="System health check")
def read_health() -> HealthResponse:
    """Return backend, Neo4j, document ingestion, and graph statistics status."""
    settings = get_settings()
    return get_health_report(settings)
