"""Automated tests for M02 (Document Registry), M03 (PDF Extraction), and M04 (Chunking)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.ingestion.chunker import (
    build_chunks_from_sections,
    load_chunks_jsonl,
)
from backend.app.ingestion.document_registry import (
    compute_sha256,
    discover_pdfs,
    make_document_id,
    sync_document_registry,
)
from backend.app.ingestion.pdf_extractor import PageRecord, extract_pdf_document
from backend.app.ingestion.pipeline import run_ingestion_pipeline
from backend.app.ingestion.structure_parser import parse_page_structure
from backend.app.main import create_app
from backend.app.services.health import get_ingestion_status


def _create_test_pdf(path: Path, pages: list[dict[str, object]]) -> Path:
    """Build a small synthetic PDF using PyMuPDF for isolated unit testing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for spec in pages:
        page = doc.new_page(width=595, height=842)
        text = spec.get("text")
        if isinstance(text, str) and text:
            page.insert_text((72, 72), text, fontsize=11)
        if spec.get("add_image"):
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
            pix.set_rect(pix.irect, (200, 200, 200))
            page.insert_image(pymupdf.Rect(72, 100, 172, 200), pixmap=pix)
    doc.save(path)
    doc.close()
    return path


def test_pdf_discovery_and_document_id_stability(tmp_path: Path) -> None:
    """PDF discovery finds PDFs deterministically and assigns stable IDs."""
    raw_dir = tmp_path / "data" / "raw" / "icmr_pdfs"
    pdf_b = _create_test_pdf(raw_dir / "Beta Guide.pdf", [{"text": "Sample page text."}])
    pdf_a = _create_test_pdf(raw_dir / "Alpha_Guide_v1.pdf", [{"text": "Sample page text."}])
    (raw_dir / "notes.txt").parent.mkdir(parents=True, exist_ok=True)
    (raw_dir / "notes.txt").write_text("ignore me", encoding="utf-8")

    found = discover_pdfs(raw_dir)
    assert [p.name for p in found] == ["Alpha_Guide_v1.pdf", "Beta Guide.pdf"]
    assert make_document_id(pdf_a) == "alpha_guide_v1"
    assert make_document_id(pdf_a) == make_document_id(pdf_a)
    assert make_document_id(pdf_b) == "beta_guide"


def test_sha256_checksum_generation(tmp_path: Path) -> None:
    """compute_sha256 matches Python hashlib sha256 digest exactly."""
    pdf = _create_test_pdf(tmp_path / "sample.pdf", [{"text": "Checksum test content."}])
    expected = hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert compute_sha256(pdf) == expected


def test_pdf_extraction_empty_and_ocr_required_pages(tmp_path: Path, monkeypatch) -> None:
    """Extractor separates extractable pages, blank empty pages, and image-only OCR pages."""
    monkeypatch.setattr(
        "backend.app.ingestion.pdf_extractor.is_tesseract_available",
        lambda: False,
    )
    pdf = _create_test_pdf(
        tmp_path / "mixed.pdf",
        [
            {"text": "Standard Treatment Workflow\nTEST CONDITION\nWHEN TO SUSPECT?\nFever and cough lasting more than two weeks in sample fixture."},
            {"text": ""},  # truly blank page -> empty
            {"text": "", "add_image": True},  # image-only page -> ocr_required
        ],
    )

    extracted = extract_pdf_document(pdf, document_id="mixed", enable_ocr=False)
    assert extracted.total_pages == 3
    assert extracted.extracted_pages == 1
    assert extracted.empty_pages == 1
    assert extracted.ocr_required_pages == 1
    assert extracted.failed_pages == 0
    assert extracted.extraction_status == "partial"

    p1, p2, p3 = extracted.pages
    assert p1.page_number == 1
    assert p1.extraction_status == "success"
    assert p1.text_length > 0

    assert p2.page_number == 2
    assert p2.extraction_status == "empty"
    assert p2.requires_ocr is False
    assert "empty_page" in p2.warnings

    assert p3.page_number == 3
    assert p3.extraction_status == "ocr_required"
    assert p3.requires_ocr is True
    assert p3.text == ""
    assert "no_extractable_text_ocr_required" in p3.warnings


def test_conservative_section_detection() -> None:
    """Structure parser detects known workflow headings and falls back to Unclassified."""
    page = PageRecord(
        document_id="doc_test",
        filename="doc_test.pdf",
        page_number=4,
        text=(
            "Introductory sentence without a heading before structured blocks.\n\n"
            "WHEN TO SUSPECT?\n"
            "• Persistent cough for two weeks.\n"
            "• Unexplained weight loss.\n\n"
            "TREATMENT\n"
            "• Follow standard regimen as documented in source text.\n"
            "red flag signs\n"
            "treatment\n"
            "Ordinary sentence explaining follow-up monitoring without heading cues."
        ),
        text_length=250,
        extraction_status="success",
    )

    sections = parse_page_structure(page)
    titles = [s.section_title for s in sections]
    assert titles == ["Unclassified", "WHEN TO SUSPECT?", "TREATMENT"]
    assert sections[0].heading_level is None
    assert sections[0].uncertainty_indicator == "high"
    assert sections[1].heading_level == 2
    assert sections[1].contains_list is True
    assert sections[2].section_kind == "clinical_workflow_section"


def test_chunk_generation_and_provenance_preservation() -> None:
    """Chunker splits long sections cleanly while preserving page/section metadata."""
    long_sentences = " ".join(
        f"Sentence number {i} describes a structured source passage for testing boundaries."
        for i in range(1, 30)
    )
    page = PageRecord(
        document_id="stw_test",
        filename="stw_test.pdf",
        page_number=7,
        text=f"INVESTIGATIONS\n{long_sentences}",
        text_length=len(long_sentences) + 15,
        extraction_status="success",
    )
    sections = parse_page_structure(page)
    chunks = build_chunks_from_sections(sections, chunk_size=350, chunk_overlap=80)

    assert len(chunks) > 1
    ids = [c.chunk_id for c in chunks]
    assert len(ids) == len(set(ids))
    for chunk in chunks:
        assert chunk.document_id == "stw_test"
        assert chunk.filename == "stw_test.pdf"
        assert chunk.page_start == 7
        assert chunk.page_end == 7
        assert chunk.contributing_pages == [7]
        assert chunk.section_title == "INVESTIGATIONS"
        assert chunk.character_count == len(chunk.text)
        assert chunk.token_estimate >= 1
        assert chunk.source_type == "ICMR_STW"
        assert len(chunk.text) <= 350


def test_duplicate_detection_in_registry(tmp_path: Path) -> None:
    """Registry detects content-identical PDFs under different filenames."""
    raw_dir = tmp_path / "data" / "raw" / "icmr_pdfs"
    registry_path = tmp_path / "data" / "reports" / "document_registry.json"
    _create_test_pdf(raw_dir / "first_copy.pdf", [{"text": "Identical source bytes."}])
    (raw_dir / "second_copy.pdf").write_bytes((raw_dir / "first_copy.pdf").read_bytes())

    registry, status = sync_document_registry(raw_dir, registry_path, project_root=tmp_path)
    assert registry.total_documents == 2
    assert registry.duplicate_count == 1
    assert status["second_copy"] == "duplicate"
    second = next(d for d in registry.documents if d.document_id == "second_copy")
    assert second.duplicate_of == "first_copy"


def test_pipeline_idempotent_rerun_no_duplicate_chunks(tmp_path: Path) -> None:
    """Rerunning the pipeline skips unchanged documents and produces identical chunk counts."""
    data_dir = tmp_path / "data"
    raw_dir = data_dir / "raw" / "icmr_pdfs"
    _create_test_pdf(
        raw_dir / "sample_stw.pdf",
        [
            {"text": "Standard Treatment Workflow\nSAMPLE CONDITION\nTREATMENT\n• Step one.\n• Step two."}
        ],
    )

    first = run_ingestion_pipeline(data_dir=data_dir, project_root=tmp_path)
    assert first.total_source_pdfs == 1
    assert first.extracted_documents == 1
    assert first.total_chunks_generated >= 1
    assert first.documents[0].skipped_unchanged is False

    chunks_file = data_dir / "chunks" / "sample_stw.jsonl"
    first_chunks = load_chunks_jsonl(chunks_file)

    second = run_ingestion_pipeline(data_dir=data_dir, project_root=tmp_path)
    assert second.documents[0].skipped_unchanged is True
    assert second.total_chunks_generated == first.total_chunks_generated
    second_chunks = load_chunks_jsonl(chunks_file)
    assert [c.chunk_id for c in second_chunks] == [c.chunk_id for c in first_chunks]


def test_health_service_reports_not_started_and_completed(tmp_path: Path) -> None:
    """Health ingestion status reports not_started before reports exist and real counts after."""
    data_dir = tmp_path / "data"
    raw_dir = data_dir / "raw" / "icmr_pdfs"
    _create_test_pdf(raw_dir / "one.pdf", [{"text": "TREATMENT\n• Sample item."}])

    settings = Settings(data_dir=data_dir)
    before = get_ingestion_status(settings)
    assert before.status == "not_started"
    assert before.raw_pdf_count == 1
    assert before.total_chunks == 0

    run_ingestion_pipeline(data_dir=data_dir, project_root=tmp_path)
    after = get_ingestion_status(settings)
    assert after.status == "completed"
    assert after.registered_document_count == 1
    assert after.extracted_document_count == 1
    assert after.total_extracted_pages == 1
    assert after.total_chunks >= 1
    assert after.failed_pages == 0
    assert after.ocr_required_pages == 0
