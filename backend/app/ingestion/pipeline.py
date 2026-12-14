"""Ingestion pipeline orchestrator for M02 (Registry), M03 (Extraction), and M04 (Chunking)."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from backend.app.core.config import PROJECT_ROOT, Settings, get_settings
from backend.app.ingestion.chunker import (
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    DocumentChunk,
    build_chunks_from_sections,
    load_chunks_jsonl,
    save_chunks_jsonl,
)
from backend.app.ingestion.document_registry import (
    DocumentRecord,
    DocumentRegistry,
    save_registry,
    sync_document_registry,
)
from backend.app.ingestion.pdf_extractor import (
    ExtractedDocument,
    extract_pdf_document,
    load_extracted_document,
    save_extracted_document,
)
from backend.app.ingestion.structure_parser import (
    StructuredSection,
    parse_document_structure,
)


class DocumentIngestionSummary(BaseModel):
    """Per-document execution summary and verified counts."""

    document_id: str
    filename: str
    source_path: str
    file_hash: str
    file_size_bytes: int
    file_size_mb: float
    page_count: int
    extracted_pages: int = 0
    empty_pages: int = 0
    ocr_required_pages: int = 0
    ocr_required_page_numbers: list[int] = Field(default_factory=list)
    empty_page_numbers: list[int] = Field(default_factory=list)
    short_text_page_numbers: list[int] = Field(default_factory=list)
    failed_pages: int = 0
    total_characters: int = 0
    sections_detected: int = 0
    classified_sections: int = 0
    unclassified_sections: int = 0
    chunks_generated: int = 0
    processing_status: str = "registered"
    skipped_unchanged: bool = False
    is_duplicate: bool = False
    duplicate_of: str | None = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class IngestionReport(BaseModel):
    """Aggregated Phase 2 ingestion report saved to data/reports/ingestion_report.json."""

    generated_at: str
    force_reprocess: bool
    chunk_size: int
    chunk_overlap: int
    total_source_pdfs: int
    registered_documents: int
    extracted_documents: int
    total_pages: int
    successfully_extracted_pages: int
    empty_pages: int
    pages_requiring_ocr: int
    failed_pages: int
    total_extracted_characters: int
    total_sections_detected: int
    total_classified_sections: int
    total_unclassified_sections: int
    total_chunks_generated: int
    duplicate_documents: list[dict[str, str]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    documents: list[DocumentIngestionSummary] = Field(default_factory=list)


def _validate_outputs(
    doc_record: DocumentRecord,
    extracted: ExtractedDocument,
    chunks: list[DocumentChunk],
    extracted_path: Path,
    chunks_path: Path,
) -> list[str]:
    """Verify persisted extraction and chunk outputs preserve provenance and integrity."""
    errors: list[str] = []
    if not extracted_path.is_file():
        errors.append(f"Missing extracted JSON: {extracted_path}")
    if not chunks_path.is_file():
        errors.append(f"Missing chunks JSONL: {chunks_path}")
    if extracted.total_pages != doc_record.page_count:
        errors.append(
            f"Page count mismatch for {doc_record.filename}: "
            f"registry={doc_record.page_count}, extracted={extracted.total_pages}"
        )
    for chunk in chunks:
        if chunk.document_id != doc_record.document_id:
            errors.append(f"Chunk {chunk.chunk_id} document_id mismatch")
            break
        if not chunk.filename or not chunk.section_title or not chunk.text.strip():
            errors.append(f"Chunk {chunk.chunk_id} missing required provenance or text")
            break
        if chunk.page_start < 1 or chunk.page_end < chunk.page_start:
            errors.append(f"Chunk {chunk.chunk_id} invalid page range")
            break
    return errors


def _format_markdown_summary(report: IngestionReport, registry: DocumentRegistry) -> str:
    """Render human-readable Markdown summary report from actual metrics."""
    lines = [
        "# ICMR Document Ingestion Summary",
        "",
        f"- **Generated At (UTC):** {report.generated_at}",
        f"- **Force Reprocess:** {report.force_reprocess}",
        f"- **Chunk Configuration:** `CHUNK_SIZE={report.chunk_size}`, `CHUNK_OVERLAP={report.chunk_overlap}`",
        "",
        "## Corpus Totals",
        "",
        f"- **Total Source PDFs:** {report.total_source_pdfs}",
        f"- **Registered Documents:** {report.registered_documents}",
        f"- **Extracted Documents:** {report.extracted_documents}",
        f"- **Duplicate Documents:** {len(report.duplicate_documents)}",
        f"- **Total Pages:** {report.total_pages}",
        f"- **Successfully Extracted Pages:** {report.successfully_extracted_pages}",
        f"- **Empty Pages:** {report.empty_pages}",
        f"- **Pages Requiring OCR:** {report.pages_requiring_ocr}",
        f"- **Failed Pages:** {report.failed_pages}",
        f"- **Total Extracted Characters:** {report.total_extracted_characters:,}",
        f"- **Sections Detected:** {report.total_sections_detected} "
        f"(Classified: {report.total_classified_sections}, Unclassified: {report.total_unclassified_sections})",
        f"- **Total Chunks Generated:** {report.total_chunks_generated:,}",
        "",
        "## Source Documents Breakdown",
        "",
        "| Filename | Document ID | Size (MB) | Pages | Extracted | Empty | OCR Req | Failed | Sections | Chunks | Status |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for d in report.documents:
        lines.append(
            f"| {d.filename} | `{d.document_id}` | {d.file_size_mb:.2f} | {d.page_count} | "
            f"{d.extracted_pages} | {d.empty_pages} | {d.ocr_required_pages} | {d.failed_pages} | "
            f"{d.sections_detected} | {d.chunks_generated} | {d.processing_status} |"
        )

    lines.extend(["", "## PDF Metadata", ""])
    for rec in registry.documents:
        lines.append(
            f"- **{rec.filename}** (`{rec.document_id}`): "
            f"title=`{rec.title or 'N/A'}`, author=`{rec.author or 'N/A'}`, "
            f"sha256=`{rec.file_hash[:16]}...`"
        )

    if report.warnings:
        lines.extend(["", "## Warnings", ""])
        for w in report.warnings:
            lines.append(f"- {w}")

    if report.errors:
        lines.extend(["", "## Errors", ""])
        for e in report.errors:
            lines.append(f"- {e}")

    lines.append("")
    return "\n".join(lines)


def run_ingestion_pipeline(
    data_dir: Path | None = None,
    force_reprocess: bool = False,
    enable_ocr: bool = False,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    short_text_threshold: int | None = None,
    project_root: Path = PROJECT_ROOT,
    progress_callback: Callable[[DocumentIngestionSummary], None] | None = None,
) -> IngestionReport:
    """
    Execute the end-to-end Phase 2 ingestion pipeline (M02 -> M03 -> M04).
    """
    settings: Settings = get_settings()
    base_data = data_dir or settings.data_dir
    raw_dir = base_data / "raw" / "icmr_pdfs"
    extracted_dir = base_data / "extracted"
    chunks_dir = base_data / "chunks"
    reports_dir = base_data / "reports"

    registry_path = reports_dir / "document_registry.json"
    report_json_path = reports_dir / "ingestion_report.json"
    report_md_path = reports_dir / "ingestion_summary.md"

    eff_chunk_size = chunk_size if chunk_size is not None else settings.chunk_size or DEFAULT_CHUNK_SIZE
    eff_chunk_overlap = (
        chunk_overlap if chunk_overlap is not None else settings.chunk_overlap
    )
    if eff_chunk_overlap is None:
        eff_chunk_overlap = DEFAULT_CHUNK_OVERLAP
    eff_short_thresh = (
        short_text_threshold if short_text_threshold is not None else settings.short_text_threshold
    )

    # 1-3: Discover PDFs, validate metadata, and sync registry.
    registry, change_status = sync_document_registry(
        source_dir=raw_dir,
        registry_path=registry_path,
        project_root=project_root,
    )

    doc_summaries: list[DocumentIngestionSummary] = []
    duplicate_documents: list[dict[str, str]] = []
    global_warnings: list[str] = []
    global_errors: list[str] = []

    for doc_record in registry.documents:
        pdf_path = raw_dir / doc_record.filename
        extracted_path = extracted_dir / f"{doc_record.document_id}.json"
        chunks_path = chunks_dir / f"{doc_record.document_id}.jsonl"
        doc_change = change_status.get(doc_record.document_id, "new")

        summary = DocumentIngestionSummary(
            document_id=doc_record.document_id,
            filename=doc_record.filename,
            source_path=doc_record.source_path,
            file_hash=doc_record.file_hash,
            file_size_bytes=doc_record.file_size_bytes,
            file_size_mb=doc_record.file_size_mb,
            page_count=doc_record.page_count,
            duplicate_of=doc_record.duplicate_of,
            is_duplicate=doc_record.duplicate_of is not None,
        )

        if doc_record.duplicate_of is not None:
            duplicate_documents.append(
                {
                    "document_id": doc_record.document_id,
                    "filename": doc_record.filename,
                    "duplicate_of": doc_record.duplicate_of,
                    "file_hash": doc_record.file_hash,
                }
            )
            msg = f"Duplicate file detected: {doc_record.filename} matches {doc_record.duplicate_of}"
            summary.warnings.append(msg)
            global_warnings.append(msg)
            doc_record.processing_status = "registered"
            summary.processing_status = "duplicate_skipped"
            doc_summaries.append(summary)
            if progress_callback:
                progress_callback(summary)
            continue

        try:
            # Validate source file readability.
            if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
                raise ValueError(f"Invalid or empty source PDF: {pdf_path}")

            can_skip = (
                not force_reprocess
                and doc_change == "unchanged"
                and doc_record.processing_status == "processed"
                and extracted_path.is_file()
                and chunks_path.is_file()
            )

            if can_skip:
                extracted = load_extracted_document(extracted_path)
                sections = parse_document_structure(extracted)
                chunks = load_chunks_jsonl(chunks_path)
                summary.skipped_unchanged = True
            else:
                # 4: Extract PDF text page-by-page.
                extracted = extract_pdf_document(
                    pdf_path=pdf_path,
                    document_id=doc_record.document_id,
                    source_path=doc_record.source_path,
                    short_text_threshold=eff_short_thresh,
                    enable_ocr=enable_ocr,
                )
                save_extracted_document(extracted, extracted_path)

                # 5: Conservative structure detection.
                sections: list[StructuredSection] = parse_document_structure(extracted)

                # 6: Page- and section-preserving chunking.
                chunks = build_chunks_from_sections(
                    sections=sections,
                    chunk_size=eff_chunk_size,
                    chunk_overlap=eff_chunk_overlap,
                )
                save_chunks_jsonl(chunks, chunks_path)

            # 7: Validate outputs.
            val_errors = _validate_outputs(
                doc_record=doc_record,
                extracted=extracted,
                chunks=chunks,
                extracted_path=extracted_path,
                chunks_path=chunks_path,
            )
            if val_errors:
                summary.errors.extend(val_errors)
                global_errors.extend(val_errors)
                doc_record.processing_status = "failed"
            else:
                doc_record.processing_status = "processed"
                doc_record.ingested_at = datetime.now(timezone.utc).isoformat()

            ocr_pages = [p.page_number for p in extracted.pages if p.requires_ocr]
            empty_pages = [p.page_number for p in extracted.pages if p.extraction_status == "empty"]
            short_pages = [
                p.page_number
                for p in extracted.pages
                if "suspiciously_short_text" in p.warnings
            ]
            classified_count = sum(1 for s in sections if s.section_title != "Unclassified")
            unclassified_count = sum(1 for s in sections if s.section_title == "Unclassified")

            summary.extracted_pages = extracted.extracted_pages
            summary.empty_pages = extracted.empty_pages
            summary.ocr_required_pages = extracted.ocr_required_pages
            summary.ocr_required_page_numbers = ocr_pages
            summary.empty_page_numbers = empty_pages
            summary.short_text_page_numbers = short_pages
            summary.failed_pages = extracted.failed_pages
            summary.total_characters = extracted.total_characters
            summary.sections_detected = len(sections)
            summary.classified_sections = classified_count
            summary.unclassified_sections = unclassified_count
            summary.chunks_generated = len(chunks)
            summary.processing_status = doc_record.processing_status

            warn_counts = Counter(
                w for p in extracted.pages for w in p.warnings
            )
            for w_name, count in sorted(warn_counts.items()):
                summary.warnings.append(f"{w_name} ({count} page(s))")
            for w_doc in extracted.warnings:
                summary.warnings.append(w_doc)

            if ocr_pages:
                global_warnings.append(
                    f"{doc_record.filename}: {len(ocr_pages)} page(s) require OCR ({ocr_pages})"
                )
            if extracted.failed_pages > 0:
                global_errors.append(
                    f"{doc_record.filename}: {extracted.failed_pages} page(s) failed extraction"
                )

        except Exception as exc:
            doc_record.processing_status = "failed"
            err_msg = f"{doc_record.filename}: {type(exc).__name__}: {exc}"
            summary.processing_status = "failed"
            summary.errors.append(err_msg)
            global_errors.append(err_msg)

        doc_summaries.append(summary)
        if progress_callback:
            progress_callback(summary)

    # Persist updated processing statuses in registry.
    save_registry(registry, registry_path)

    report = IngestionReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        force_reprocess=force_reprocess,
        chunk_size=eff_chunk_size,
        chunk_overlap=eff_chunk_overlap,
        total_source_pdfs=len(registry.documents),
        registered_documents=len(registry.documents),
        extracted_documents=sum(1 for d in doc_summaries if d.processing_status == "processed"),
        total_pages=sum(d.page_count for d in doc_summaries),
        successfully_extracted_pages=sum(d.extracted_pages for d in doc_summaries),
        empty_pages=sum(d.empty_pages for d in doc_summaries),
        pages_requiring_ocr=sum(d.ocr_required_pages for d in doc_summaries),
        failed_pages=sum(d.failed_pages for d in doc_summaries),
        total_extracted_characters=sum(d.total_characters for d in doc_summaries),
        total_sections_detected=sum(d.sections_detected for d in doc_summaries),
        total_classified_sections=sum(d.classified_sections for d in doc_summaries),
        total_unclassified_sections=sum(d.unclassified_sections for d in doc_summaries),
        total_chunks_generated=sum(d.chunks_generated for d in doc_summaries),
        duplicate_documents=duplicate_documents,
        warnings=global_warnings,
        errors=global_errors,
        documents=doc_summaries,
    )

    reports_dir.mkdir(parents=True, exist_ok=True)
    report_json_path.write_text(
        json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    report_md_path.write_text(
        _format_markdown_summary(report, registry),
        encoding="utf-8",
    )
    return report
