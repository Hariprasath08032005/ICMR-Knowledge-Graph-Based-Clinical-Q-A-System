"""M04 — Page- and Section-Preserving Document Chunking."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel, Field

from backend.app.ingestion.structure_parser import StructuredSection

DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 150

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")


class DocumentChunk(BaseModel):
    """A provenance-preserving chunk derived from a clinical document section."""

    chunk_id: str
    document_id: str
    filename: str
    page_start: int
    page_end: int
    contributing_pages: list[int] = Field(default_factory=list)
    section_title: str
    section_kind: str = "unclassified"
    heading_level: int | None = None
    text: str
    character_count: int
    token_estimate: int
    source_type: str = "ICMR_STW"


def estimate_tokens(text: str) -> int:
    """Estimate token count conservatively (~4 characters per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _split_oversized_unit(unit: str, chunk_size: int) -> list[str]:
    """Split an oversized paragraph at sentence/line boundaries, falling back to words."""
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(unit) if p.strip()]
    if not parts:
        return []

    grouped: list[str] = []
    current = ""
    for part in parts:
        if len(part) > chunk_size:
            if current:
                grouped.append(current)
                current = ""
            # Last resort: split at word boundaries so sentences aren't torn mid-word.
            words = part.split()
            word_buf = ""
            for w in words:
                candidate = f"{word_buf} {w}".strip() if word_buf else w
                if len(candidate) <= chunk_size:
                    word_buf = candidate
                else:
                    if word_buf:
                        grouped.append(word_buf)
                    word_buf = w if len(w) <= chunk_size else w[:chunk_size]
            if word_buf:
                grouped.append(word_buf)
            continue

        candidate = f"{current}\n{part}".strip() if current else part
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current:
                grouped.append(current)
            current = part

    if current:
        grouped.append(current)
    return grouped


def _split_section_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[str]:
    """Split section text preferring paragraph and sentence boundaries with overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    if chunk_overlap >= chunk_size:
        chunk_overlap = max(0, chunk_size // 4)

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        if len(para) <= chunk_size:
            units.append(para)
        else:
            units.extend(_split_oversized_unit(para, chunk_size))

    chunks: list[str] = []
    current_units: list[str] = []
    current_len = 0

    for unit in units:
        sep_len = 2 if current_units else 0
        if current_len + sep_len + len(unit) <= chunk_size:
            current_units.append(unit)
            current_len += sep_len + len(unit)
            continue

        if current_units:
            chunk_text = "\n\n".join(current_units).strip()
            chunks.append(chunk_text)

            # Build overlap tail from trailing units/sentences without exceeding chunk_overlap.
            overlap_units: list[str] = []
            overlap_len = 0
            if chunk_overlap > 0:
                for prev_u in reversed(current_units):
                    add_len = len(prev_u) + (2 if overlap_units else 0)
                    if overlap_len + add_len <= chunk_overlap:
                        overlap_units.insert(0, prev_u)
                        overlap_len += add_len
                    else:
                        if not overlap_units:
                            # Take trailing sentences within overlap budget.
                            sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(prev_u) if s.strip()]
                            tail_sents: list[str] = []
                            tail_len = 0
                            for s in reversed(sentences):
                                slen = len(s) + (1 if tail_sents else 0)
                                if tail_len + slen <= chunk_overlap:
                                    tail_sents.insert(0, s)
                                    tail_len += slen
                                else:
                                    break
                            if tail_sents:
                                overlap_units.append(" ".join(tail_sents))
                        break

            # Ensure new unit actually fits with overlap; otherwise drop overlap to make progress.
            overlap_text_len = sum(len(u) for u in overlap_units) + max(0, len(overlap_units) - 1) * 2
            if overlap_units and overlap_text_len + 2 + len(unit) <= chunk_size:
                current_units = overlap_units + [unit]
                current_len = overlap_text_len + 2 + len(unit)
            else:
                current_units = [unit]
                current_len = len(unit)
        else:
            chunks.append(unit)
            current_units = []
            current_len = 0

    if current_units:
        chunks.append("\n\n".join(current_units).strip())

    return chunks


def _stable_chunk_id(
    document_id: str,
    page_start: int,
    page_end: int,
    section_title: str,
    text: str,
    sequence_index: int,
) -> str:
    digest = hashlib.sha256(
        f"{document_id}|{page_start}|{page_end}|{section_title}|{text}".encode("utf-8")
    ).hexdigest()[:8]
    return f"{document_id}:p{page_start:03d}:c{sequence_index:04d}:{digest}"


def build_chunks_from_sections(
    sections: list[StructuredSection],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    source_type: str = "ICMR_STW",
) -> list[DocumentChunk]:
    """
    Generate deduplicated, provenance-preserving chunks from structured sections.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0:
        raise ValueError("chunk_overlap must be non-negative")

    chunks: list[DocumentChunk] = []
    seen_keys: set[tuple[str, int, int, str, str]] = set()
    seq = 0

    for sec in sections:
        pieces = _split_section_text(
            sec.text,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        for piece in pieces:
            dedup_key = (
                sec.document_id,
                sec.page_number,
                sec.page_number,
                sec.section_title,
                piece,
            )
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            seq += 1
            chunk_id = _stable_chunk_id(
                document_id=sec.document_id,
                page_start=sec.page_number,
                page_end=sec.page_number,
                section_title=sec.section_title,
                text=piece,
                sequence_index=seq,
            )
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=sec.document_id,
                    filename=sec.filename,
                    page_start=sec.page_number,
                    page_end=sec.page_number,
                    contributing_pages=[sec.page_number],
                    section_title=sec.section_title,
                    section_kind=sec.section_kind,
                    heading_level=sec.heading_level,
                    text=piece,
                    character_count=len(piece),
                    token_estimate=estimate_tokens(piece),
                    source_type=source_type,
                )
            )

    return chunks


def save_chunks_jsonl(chunks: list[DocumentChunk], output_path: Path) -> None:
    """Persist chunks to a UTF-8 JSONL file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(c.model_dump(mode="json"), ensure_ascii=False) for c in chunks]
    content = "\n".join(lines) + ("\n" if lines else "")
    output_path.write_text(content, encoding="utf-8")


def load_chunks_jsonl(chunks_path: Path) -> list[DocumentChunk]:
    """Read chunks from a JSONL file."""
    if not chunks_path.is_file():
        return []
    chunks: list[DocumentChunk] = []
    for line in chunks_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            chunks.append(DocumentChunk.model_validate(json.loads(line)))
    return chunks
