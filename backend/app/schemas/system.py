"""Pydantic schemas for root and health endpoints."""

from __future__ import annotations

from pydantic import BaseModel


class RootResponse(BaseModel):
    """Metadata returned by the root endpoint."""

    project_name: str
    status: str
    version: str


class DatabaseStatus(BaseModel):
    """Neo4j configuration and connectivity status."""

    configured: bool
    connected: bool
    status: str
    database: str
    missing_fields: list[str]
    detail: str | None = None


class IngestionStatus(BaseModel):
    """Current local document ingestion status derived from workspace files and reports."""

    status: str
    raw_pdf_count: int
    extracted_file_count: int
    chunk_file_count: int
    registered_document_count: int = 0
    extracted_document_count: int = 0
    total_extracted_pages: int = 0
    total_chunks: int = 0
    failed_pages: int = 0
    ocr_required_pages: int = 0


class GraphStatistics(BaseModel):
    """Live Neo4j graph statistics when database is reachable."""

    available: bool
    node_count: int | None = None
    relationship_count: int | None = None


class HealthResponse(BaseModel):
    """System health report returned by GET /health."""

    backend_status: str
    database: DatabaseStatus
    document_ingestion: IngestionStatus
    graph_statistics: GraphStatistics
