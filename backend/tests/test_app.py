"""Phase 1 baseline tests for FastAPI startup, endpoints, and configuration handling."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.main import app, create_app


@pytest.fixture()
def clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear Neo4j and LLM environment variables for isolated tests."""
    for var in (
        "NEO4J_URI",
        "NEO4J_USERNAME",
        "NEO4J_PASSWORD",
        "NEO4J_DATABASE",
        "LLM_PROVIDER",
        "LLM_API_KEY",
        "LLM_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)


def test_application_startup(clear_env: None) -> None:
    """Application factory creates a runnable FastAPI instance without DB credentials."""
    test_app = create_app()
    assert test_app.title == "Knowledge Graph-Based Clinical Q&A Pipeline"
    assert test_app.version == "0.1.0"
    assert app is not None


def test_root_endpoint(clear_env: None) -> None:
    """GET / returns project name, running status, and version."""
    client = TestClient(create_app())
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "project_name": "Knowledge Graph-Based Clinical Q&A Pipeline",
        "status": "running",
        "version": "0.1.0",
    }


def test_health_endpoint_without_database_config(clear_env: None) -> None:
    """GET /health succeeds and accurately reports unconfigured Neo4j and zero ingestion."""
    client = TestClient(create_app())
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()

    assert payload["backend_status"] == "ok"
    assert payload["database"]["configured"] is False
    assert payload["database"]["connected"] is False
    assert payload["database"]["status"] == "not_configured"
    assert payload["database"]["database"] == "neo4j"
    assert set(payload["database"]["missing_fields"]) == {
        "NEO4J_URI",
        "NEO4J_USERNAME",
        "NEO4J_PASSWORD",
    }
    assert payload["document_ingestion"]["raw_pdf_count"] >= 0
    assert payload["graph_statistics"]["available"] is False
    assert payload["graph_statistics"]["node_count"] is None
    assert payload["graph_statistics"]["relationship_count"] is None


def test_missing_database_configuration_does_not_crash_settings(clear_env: None) -> None:
    """Settings validates missing credentials gracefully without raising."""
    settings = get_settings()
    assert isinstance(settings, Settings)
    assert settings.is_neo4j_configured is False
    assert settings.is_llm_configured is False
    assert settings.missing_neo4j_fields == [
        "NEO4J_URI",
        "NEO4J_USERNAME",
        "NEO4J_PASSWORD",
    ]
    assert settings.missing_llm_fields == [
        "LLM_PROVIDER",
        "LLM_API_KEY",
        "LLM_MODEL",
    ]
