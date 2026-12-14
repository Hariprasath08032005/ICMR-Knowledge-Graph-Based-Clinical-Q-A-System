"""M03 — PDF Text and Metadata Extraction using PyMuPDF with optional OCR detection."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import pymupdf
from pydantic import BaseModel, Field

PageExtractionStatus = Literal["success", "empty", "ocr_required", "failed"]
DocExtractionStatus = Literal["success", "partial", "failed"]


class TextBlockMeta(BaseModel):
    """Lightweight block-level layout and typography metadata for structure parsing."""

    text: str
    bbox: list[float]
    max_font_size: float = 0.0
    is_bold: bool = False


class PageRecord(BaseModel):
    """Extracted text and provenance record for a single PDF page."""

    document_id: str
    filename: str
    page_number: int
    text: str
    text_length: int
    extraction_status: PageExtractionStatus
    extraction_method: str = "native_text"
    requires_ocr: bool = False
    warnings: list[str] = Field(default_factory=list)
    page_metadata: dict[str, Any] = Field(default_factory=dict)
    blocks: list[TextBlockMeta] = Field(default_factory=list)


class ExtractedDocument(BaseModel):
    """Full page-by-page extraction output for one source PDF."""

    document_id: str
    filename: str
    source_path: str
    total_pages: int
    extracted_pages: int
    empty_pages: int
    ocr_required_pages: int
    failed_pages: int
    total_characters: int
    extraction_status: DocExtractionStatus
    ocr_available: bool
    extracted_at: str
    warnings: list[str] = Field(default_factory=list)
    pages: list[PageRecord] = Field(default_factory=list)


def is_tesseract_available() -> bool:
    """Return True if the Tesseract OCR binary is available on PATH."""
    return shutil.which("tesseract") is not None


def _clean_page_text(raw_text: str) -> str:
    lines = [line.rstrip() for line in raw_text.replace("\r\n", "\n").split("\n")]
    return "\n".join(lines).strip()


def _extract_blocks_with_typography(page: pymupdf.Page) -> list[TextBlockMeta]:
    """Extract text blocks with bounding box and font size/bold indicators."""
    page_dict = page.get_text("dict", sort=False)
    block_records: list[TextBlockMeta] = []

    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        lines_text: list[str] = []
        max_font = 0.0
        bold_chars = 0
        total_span_chars = 0

        for line in block.get("lines", []):
            span_parts: list[str] = []
            for span in line.get("spans", []):
                stext = span.get("text", "")
                if not stext:
                    continue
                span_parts.append(stext)
                size = float(span.get("size", 0.0))
                if size > max_font:
                    max_font = size
                flags = int(span.get("flags", 0))
                font_name = str(span.get("font", "")).lower()
                is_span_bold = bool(flags & 16) or "bold" in font_name or "black" in font_name
                char_len = len(stext.strip())
                total_span_chars += char_len
                if is_span_bold:
                    bold_chars += char_len
            joined_line = "".join(span_parts).rstrip()
            if joined_line:
                lines_text.append(joined_line)

        block_text = "\n".join(lines_text).strip()
        if not block_text:
            continue

        is_bold = total_span_chars > 0 and (bold_chars / total_span_chars) >= 0.6
        bbox = [round(float(v), 2) for v in block.get("bbox", [0.0, 0.0, 0.0, 0.0])]
        block_records.append(
            TextBlockMeta(
                text=block_text,
                bbox=bbox,
                max_font_size=round(max_font, 2),
                is_bold=is_bold,
            )
        )

    return block_records


def extract_pdf_document(
    pdf_path: Path,
    document_id: str,
    source_path: str | None = None,
    short_text_threshold: int = 60,
    enable_ocr: bool = False,
) -> ExtractedDocument:
    """
    Safely extract text and page metadata from a PDF without modifying the source file.
    """
    ocr_available = is_tesseract_available()
    doc_warnings: list[str] = []
    pages: list[PageRecord] = []

    try:
        doc = pymupdf.open(pdf_path)
    except Exception as exc:  # pragma: no cover - defensive open failure handling
        return ExtractedDocument(
            document_id=document_id,
            filename=pdf_path.name,
            source_path=source_path or pdf_path.as_posix(),
            total_pages=0,
            extracted_pages=0,
            empty_pages=0,
            ocr_required_pages=0,
            failed_pages=0,
            total_characters=0,
            extraction_status="failed",
            ocr_available=ocr_available,
            extracted_at=datetime.now(timezone.utc).isoformat(),
            warnings=[f"failed_to_open_pdf: {type(exc).__name__}: {exc}"],
            pages=[],
        )

    try:
        total_pages = len(doc)
        if doc.is_encrypted:
            doc_warnings.append("pdf_has_encryption_permissions")

        for idx in range(total_pages):
            page_number = idx + 1
            try:
                page = doc[idx]
                raw_text = page.get_text("text", sort=False)
                text = _clean_page_text(raw_text)
                text_length = len(text)
                image_count = len(page.get_images(full=False))
                drawing_count = len(page.get_drawings())
                rect = page.rect
                page_meta = {
                    "width": round(float(rect.width), 2),
                    "height": round(float(rect.height), 2),
                    "image_count": image_count,
                    "drawing_count": drawing_count,
                }
                page_warnings: list[str] = []
                extraction_method = "native_text"
                requires_ocr = False
                blocks: list[TextBlockMeta] = []

                if text_length == 0:
                    if enable_ocr and ocr_available and (image_count > 0 or drawing_count > 0):
                        try:
                            tp = page.get_textpage_ocr(flags=0, full=True)
                            ocr_text = _clean_page_text(page.get_text("text", textpage=tp))
                            if ocr_text:
                                text = ocr_text
                                text_length = len(text)
                                extraction_method = "ocr_tesseract"
                        except Exception as ocr_exc:
                            page_warnings.append(f"ocr_failed: {type(ocr_exc).__name__}")

                    if text_length == 0:
                        if image_count > 0 or drawing_count > 0:
                            status: PageExtractionStatus = "ocr_required"
                            requires_ocr = True
                            extraction_method = "ocr_pending"
                            page_warnings.append("no_extractable_text_ocr_required")
                            if not ocr_available:
                                page_warnings.append("tesseract_unavailable")
                        else:
                            status = "empty"
                            extraction_method = "empty"
                            page_warnings.append("empty_page")
                    else:
                        status = "success"
                        if text_length < short_text_threshold:
                            page_warnings.append("suspiciously_short_text")
                else:
                    status = "success"
                    blocks = _extract_blocks_with_typography(page)
                    if text_length < short_text_threshold:
                        page_warnings.append("suspiciously_short_text")

                pages.append(
                    PageRecord(
                        document_id=document_id,
                        filename=pdf_path.name,
                        page_number=page_number,
                        text=text,
                        text_length=text_length,
                        extraction_status=status,
                        extraction_method=extraction_method,
                        requires_ocr=requires_ocr,
                        warnings=page_warnings,
                        page_metadata=page_meta,
                        blocks=blocks,
                    )
                )
            except Exception as page_exc:
                pages.append(
                    PageRecord(
                        document_id=document_id,
                        filename=pdf_path.name,
                        page_number=page_number,
                        text="",
                        text_length=0,
                        extraction_status="failed",
                        extraction_method="failed",
                        requires_ocr=False,
                        warnings=[f"page_extraction_error: {type(page_exc).__name__}: {page_exc}"],
                        page_metadata={},
                        blocks=[],
                    )
                )
    finally:
        doc.close()

    extracted_pages = sum(1 for p in pages if p.extraction_status == "success")
    empty_pages = sum(1 for p in pages if p.extraction_status == "empty")
    ocr_required_pages = sum(1 for p in pages if p.extraction_status == "ocr_required")
    failed_pages = sum(1 for p in pages if p.extraction_status == "failed")
    total_characters = sum(p.text_length for p in pages)

    if failed_pages == total_pages and total_pages > 0:
        doc_status: DocExtractionStatus = "failed"
    elif failed_pages > 0 or ocr_required_pages > 0:
        doc_status = "partial"
    else:
        doc_status = "success"

    return ExtractedDocument(
        document_id=document_id,
        filename=pdf_path.name,
        source_path=source_path or pdf_path.as_posix(),
        total_pages=total_pages,
        extracted_pages=extracted_pages,
        empty_pages=empty_pages,
        ocr_required_pages=ocr_required_pages,
        failed_pages=failed_pages,
        total_characters=total_characters,
        extraction_status=doc_status,
        ocr_available=ocr_available,
        extracted_at=datetime.now(timezone.utc).isoformat(),
        warnings=doc_warnings,
        pages=pages,
    )


def save_extracted_document(extracted: ExtractedDocument, output_path: Path) -> None:
    """Save extracted document JSON to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(extracted.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def load_extracted_document(extracted_path: Path) -> ExtractedDocument:
    """Load extracted document JSON from disk."""
    data = json.loads(extracted_path.read_text(encoding="utf-8"))
    return ExtractedDocument.model_validate(data)
