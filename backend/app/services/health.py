"""System health inspection service."""

from __future__ import annotations

import json
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.graph.neo4j_client import check_neo4j_status_and_stats
from backend.app.schemas.system import HealthResponse, IngestionStatus


def _count_files(directory: Path, pattern: str = "*") -> int:
    if not directory.is_dir():
        return 0
    return sum(1 for item in directory.glob(pattern) if item.is_file())


def get_ingestion_status(settings: Settings) -> IngestionStatus:
    """Inspect local data directories and ingestion reports for real pipeline status."""
    raw_pdf_count = _count_files(settings.data_dir / "raw" / "icmr_pdfs", "*.pdf")
    extracted_file_count = _count_files(settings.data_dir / "extracted", "*.json")
    chunk_file_count = _count_files(settings.data_dir / "chunks", "*.jsonl")

    registry_path = settings.data_dir / "reports" / "document_registry.json"
    report_path = settings.data_dir / "reports" / "ingestion_report.json"

    registered_count = 0
    if registry_path.is_file():
        try:
            reg_data = json.loads(registry_path.read_text(encoding="utf-8"))
            registered_count = int(reg_data.get("total_documents", 0))
        except (OSError, ValueError, TypeError):
            registered_count = 0

    if not report_path.is_file():
        return IngestionStatus(
            status="not_started",
            raw_pdf_count=raw_pdf_count,
            extracted_file_count=extracted_file_count,
            chunk_file_count=chunk_file_count,
            registered_document_count=registered_count,
            extracted_document_count=0,
            total_extracted_pages=0,
            total_chunks=0,
            failed_pages=0,
            ocr_required_pages=0,
        )

    try:
        rep_data = json.loads(report_path.read_text(encoding="utf-8"))
        extracted_doc_count = int(rep_data.get("extracted_documents", 0))
        total_extracted_pages = int(rep_data.get("successfully_extracted_pages", 0))
        total_chunks = int(rep_data.get("total_chunks_generated", 0))
        failed_pages = int(rep_data.get("failed_pages", 0))
        ocr_required_pages = int(rep_data.get("pages_requiring_ocr", 0))
        registered_doc_count = int(rep_data.get("registered_documents", registered_count))
        status = "partial" if failed_pages > 0 else ("completed" if extracted_doc_count > 0 else "not_started")
    except (OSError, ValueError, TypeError):
        return IngestionStatus(
            status="not_started",
            raw_pdf_count=raw_pdf_count,
            extracted_file_count=extracted_file_count,
            chunk_file_count=chunk_file_count,
            registered_document_count=registered_count,
        )

    return IngestionStatus(
        status=status,
        raw_pdf_count=raw_pdf_count,
        extracted_file_count=extracted_file_count,
        chunk_file_count=chunk_file_count,
        registered_document_count=registered_doc_count,
        extracted_document_count=extracted_doc_count,
        total_extracted_pages=total_extracted_pages,
        total_chunks=total_chunks,
        failed_pages=failed_pages,
        ocr_required_pages=ocr_required_pages,
    )


def get_health_report(settings: Settings) -> HealthResponse:
    """Build complete backend, database, ingestion, and graph health status."""
    db_status, graph_stats = check_neo4j_status_and_stats(settings)
    ingestion_status = get_ingestion_status(settings)
    return HealthResponse(
        backend_status="ok",
        database=db_status,
        document_ingestion=ingestion_status,
        graph_statistics=graph_stats,
    )
