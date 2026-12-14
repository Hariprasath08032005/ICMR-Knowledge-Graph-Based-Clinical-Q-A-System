"""M02 — ICMR Source Document Registry with deterministic IDs and SHA-256 tracking."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import pymupdf
from pydantic import BaseModel, Field

from backend.app.core.config import PROJECT_ROOT

ProcessingStatus = Literal[
    "registered",
    "extracted",
    "chunked",
    "processed",
    "failed",
]


class DocumentRecord(BaseModel):
    """Metadata record for a registered ICMR source PDF."""

    document_id: str
    filename: str
    source_path: str
    file_hash: str
    file_size_bytes: int
    file_size_mb: float
    page_count: int
    title: str = ""
    author: str = ""
    subject: str = ""
    creation_date: str = ""
    modified_date: str = ""
    processing_status: ProcessingStatus = "registered"
    ingested_at: str = ""
    duplicate_of: str | None = None


class DocumentRegistry(BaseModel):
    """Persistent registry of discovered ICMR source documents."""

    generated_at: str
    source_directory: str
    total_documents: int
    duplicate_count: int = 0
    documents: list[DocumentRecord] = Field(default_factory=list)


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest of a file without modifying it."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def make_document_id(file_path: Path) -> str:
    """Generate a deterministic, filesystem-safe document ID from a PDF filename."""
    stem = file_path.stem.lower()
    slug = re.sub(r"[^a-z0-9]+", "_", stem).strip("_")
    return slug or f"doc_{compute_sha256(file_path)[:12]}"


def discover_pdfs(source_dir: Path) -> list[Path]:
    """Discover PDF files in the source directory sorted deterministically by name."""
    if not source_dir.is_dir():
        return []
    return sorted(
        (p for p in source_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"),
        key=lambda p: p.name.lower(),
    )


def _format_source_path(file_path: Path, project_root: Path = PROJECT_ROOT) -> str:
    try:
        return file_path.resolve().relative_to(project_root.resolve()).as_posix()
    except ValueError:
        return file_path.resolve().as_posix()


def inspect_pdf_metadata(file_path: Path, project_root: Path = PROJECT_ROOT) -> DocumentRecord:
    """Read file properties, SHA-256 hash, page count, and PDF metadata."""
    file_hash = compute_sha256(file_path)
    size_bytes = file_path.stat().st_size
    size_mb = round(size_bytes / (1024 * 1024), 2)
    document_id = make_document_id(file_path)

    doc = pymupdf.open(file_path)
    try:
        meta = doc.metadata or {}
        page_count = len(doc)
        title = (meta.get("title") or "").strip()
        author = (meta.get("author") or "").strip()
        subject = (meta.get("subject") or "").strip()
        creation_date = (meta.get("creationDate") or "").strip()
        modified_date = (meta.get("modDate") or "").strip()
    finally:
        doc.close()

    return DocumentRecord(
        document_id=document_id,
        filename=file_path.name,
        source_path=_format_source_path(file_path, project_root=project_root),
        file_hash=file_hash,
        file_size_bytes=size_bytes,
        file_size_mb=size_mb,
        page_count=page_count,
        title=title,
        author=author,
        subject=subject,
        creation_date=creation_date,
        modified_date=modified_date,
        processing_status="registered",
        ingested_at=datetime.now(timezone.utc).isoformat(),
    )


def load_registry(registry_path: Path) -> DocumentRegistry | None:
    """Load an existing document registry JSON file if present."""
    if not registry_path.is_file():
        return None
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    return DocumentRegistry.model_validate(data)


def save_registry(registry: DocumentRegistry, registry_path: Path) -> None:
    """Persist the document registry to JSON."""
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(
        json.dumps(registry.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def sync_document_registry(
    source_dir: Path,
    registry_path: Path,
    project_root: Path = PROJECT_ROOT,
) -> tuple[DocumentRegistry, dict[str, str]]:
    """
    Discover source PDFs, detect new/changed/unchanged/duplicate documents, and update registry.

    Returns:
        Tuple of (updated DocumentRegistry, change_status_by_document_id) where status is
        one of: "new", "changed", "unchanged", "duplicate".
    """
    existing = load_registry(registry_path)
    existing_by_id: dict[str, DocumentRecord] = (
        {doc.document_id: doc for doc in existing.documents} if existing else {}
    )

    discovered = discover_pdfs(source_dir)
    records: list[DocumentRecord] = []
    seen_hashes: dict[str, str] = {}
    change_status: dict[str, str] = {}
    duplicate_count = 0

    for pdf_path in discovered:
        fresh = inspect_pdf_metadata(pdf_path, project_root=project_root)

        # Detect content-identical duplicate files under different filenames.
        if fresh.file_hash in seen_hashes:
            duplicate_count += 1
            fresh.duplicate_of = seen_hashes[fresh.file_hash]
            change_status[fresh.document_id] = "duplicate"
        else:
            seen_hashes[fresh.file_hash] = fresh.document_id

        prev = existing_by_id.get(fresh.document_id)
        if prev is not None and prev.file_hash == fresh.file_hash:
            # Preserve existing status and timestamp if file is unchanged.
            fresh.processing_status = prev.processing_status
            fresh.ingested_at = prev.ingested_at
            if fresh.document_id not in change_status:
                change_status[fresh.document_id] = "unchanged"
        elif prev is not None and prev.file_hash != fresh.file_hash:
            if fresh.document_id not in change_status:
                change_status[fresh.document_id] = "changed"
        else:
            if fresh.document_id not in change_status:
                change_status[fresh.document_id] = "new"

        records.append(fresh)

    registry = DocumentRegistry(
        generated_at=datetime.now(timezone.utc).isoformat(),
        source_directory=_format_source_path(source_dir, project_root=project_root),
        total_documents=len(records),
        duplicate_count=duplicate_count,
        documents=records,
    )
    save_registry(registry, registry_path)
    return registry, change_status
