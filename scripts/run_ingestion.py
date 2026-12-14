"""CLI entry point for running the Phase 2 ICMR document ingestion pipeline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.ingestion.pipeline import (  # noqa: E402
    DocumentIngestionSummary,
    run_ingestion_pipeline,
)


def _print_document_progress(summary: DocumentIngestionSummary) -> None:
    mode = "skipped (unchanged)" if summary.skipped_unchanged else summary.processing_status
    print(f"\n[Document] {summary.filename} (id={summary.document_id}, {summary.file_size_mb:.2f} MB) -> {mode}")
    print(
        f"  Pages: total={summary.page_count}, extracted={summary.extracted_pages}, "
        f"empty={summary.empty_pages}, ocr_required={summary.ocr_required_pages}, failed={summary.failed_pages}"
    )
    print(
        f"  Structure & Chunks: sections={summary.sections_detected} "
        f"(classified={summary.classified_sections}, unclassified={summary.unclassified_sections}), "
        f"chunks={summary.chunks_generated}"
    )
    if summary.ocr_required_page_numbers:
        print(f"  OCR-required pages: {summary.ocr_required_page_numbers}")
    if summary.warnings:
        print(f"  Warnings: {', '.join(summary.warnings)}")
    if summary.errors:
        print(f"  Errors: {', '.join(summary.errors)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run ICMR STW PDF registry, extraction, structure detection, and chunking."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force reprocessing of all PDFs even when checksums are unchanged.",
    )
    parser.add_argument(
        "--enable-ocr",
        action="store_true",
        help="Use Tesseract OCR fallback for image-only pages if Tesseract is installed.",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=None,
        help="Maximum target chunk size in characters (default: 1000).",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=None,
        help="Character overlap between consecutive chunks (default: 150).",
    )
    args = parser.parse_args(argv)

    print("Starting Phase 2 ICMR Document Ingestion Pipeline...")
    report = run_ingestion_pipeline(
        force_reprocess=args.force,
        enable_ocr=args.enable_ocr,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        progress_callback=_print_document_progress,
    )

    print("\n=== Ingestion Run Complete ===")
    print(f"Source PDFs discovered: {report.total_source_pdfs}")
    print(f"Total pages:            {report.total_pages}")
    print(f"Extracted pages:        {report.successfully_extracted_pages}")
    print(f"Empty pages:            {report.empty_pages}")
    print(f"OCR-required pages:     {report.pages_requiring_ocr}")
    print(f"Failed pages:           {report.failed_pages}")
    print(f"Sections detected:      {report.total_sections_detected}")
    print(f"Total chunks generated: {report.total_chunks_generated}")
    print(f"Duplicates detected:    {len(report.duplicate_documents)}")
    if report.errors:
        print(f"Errors ({len(report.errors)}): {report.errors}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
