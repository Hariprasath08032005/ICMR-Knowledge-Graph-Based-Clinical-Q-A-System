"""Phase 3A orchestrator for M05–M08 (Entity/Relationship Extraction, Normalization, Validation)."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

from backend.app.core.config import Settings, get_settings
from backend.app.ingestion.chunker import DocumentChunk, load_chunks_jsonl
from backend.app.ingestion.clinical_validator import (
    ValidationSummary,
    validate_clinical_graph_data,
)
from backend.app.ingestion.document_registry import DocumentRegistry, load_registry
from backend.app.ingestion.entity_extractor import (
    EntityExtractorBackend,
    extract_entities_from_chunks,
)
from backend.app.ingestion.entity_normalizer import (
    EntityAliasRecord,
    normalize_and_deduplicate_entities,
    remap_and_deduplicate_relationships,
)
from backend.app.ingestion.relationship_extractor import extract_relationships_from_entities
from backend.app.models.clinical_entity import ClinicalEntity, ClinicalRelationship


class ChunkAuditSummary(BaseModel):
    """Task 1 chunk audit metrics."""

    total_chunks: int
    valid_chunks: int
    missing_document_ids: int
    missing_page_references: int
    missing_section_titles: int
    empty_text: int
    duplicate_chunk_ids: int
    chunks_per_document: dict[str, int] = Field(default_factory=dict)


class Phase3AReport(BaseModel):
    """Combined execution report returned by run_knowledge_extraction_pipeline."""

    generated_at: str
    chunk_audit: ChunkAuditSummary
    raw_entities_extracted: int
    unique_entities_after_normalization: int
    duplicate_entity_mentions_merged: int
    entities_by_type: dict[str, int] = Field(default_factory=dict)
    entities_by_document: dict[str, int] = Field(default_factory=dict)
    raw_relationships_extracted: int
    deduplicated_relationships: int
    relationships_by_type: dict[str, int] = Field(default_factory=dict)
    relationships_by_document: dict[str, int] = Field(default_factory=dict)
    validation: ValidationSummary


def audit_and_load_chunks(chunks_dir: Path) -> tuple[list[DocumentChunk], ChunkAuditSummary]:
    """Inspect all chunk JSONL files in chunks_dir without modifying them."""
    all_chunks: list[DocumentChunk] = []
    seen_ids: set[str] = set()
    missing_doc = 0
    missing_page = 0
    missing_sec = 0
    empty_txt = 0
    dup_ids = 0
    valid = 0
    per_doc: dict[str, int] = {}

    for jsonl_path in sorted(chunks_dir.glob("*.jsonl")):
        doc_chunks = load_chunks_jsonl(jsonl_path)
        for ch in doc_chunks:
            all_chunks.append(ch)
            per_doc[ch.document_id] = per_doc.get(ch.document_id, 0) + 1
            if ch.chunk_id in seen_ids:
                dup_ids += 1
            seen_ids.add(ch.chunk_id)

            ok = True
            if not ch.document_id.strip():
                missing_doc += 1
                ok = False
            if ch.page_start < 1 or ch.page_end < ch.page_start:
                missing_page += 1
                ok = False
            if not ch.section_title.strip():
                missing_sec += 1
                ok = False
            if not ch.text.strip():
                empty_txt += 1
                ok = False
            if ok:
                valid += 1

    summary = ChunkAuditSummary(
        total_chunks=len(all_chunks),
        valid_chunks=valid,
        missing_document_ids=missing_doc,
        missing_page_references=missing_page,
        missing_section_titles=missing_sec,
        empty_text=empty_txt,
        duplicate_chunk_ids=dup_ids,
        chunks_per_document=per_doc,
    )
    return all_chunks, summary


def _write_jsonl(path: Path, models: list[ClinicalEntity] | list[ClinicalRelationship]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(m.model_dump(mode="json"), ensure_ascii=False) for m in models]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def run_knowledge_extraction_pipeline(
    data_dir: Path | None = None,
    extractor: EntityExtractorBackend | None = None,
) -> Phase3AReport:
    """Execute M05 -> M06 -> M07 -> M08 and save processed artifacts and reports."""
    settings: Settings = get_settings()
    base_data = data_dir or settings.data_dir
    chunks_dir = base_data / "chunks"
    processed_dir = base_data / "processed"
    reports_dir = base_data / "reports"
    registry_path = reports_dir / "document_registry.json"

    registry: DocumentRegistry | None = load_registry(registry_path)
    if registry is None:
        raise FileNotFoundError(f"Document registry not found: {registry_path}")

    # Task 1: Inspect existing chunks
    chunks, chunk_audit = audit_and_load_chunks(chunks_dir)

    # M05: Extract entity mentions
    raw_entities, _ = extract_entities_from_chunks(chunks, extractor=extractor)

    # M06: Extract evidence-grounded relationships
    raw_relationships = extract_relationships_from_entities(raw_entities)

    # M07: Normalize & deduplicate entities while preserving all provenance mentions & aliases
    norm_entities, id_remap, alias_records, dup_merged = normalize_and_deduplicate_entities(
        raw_entities
    )
    dedup_relationships = remap_and_deduplicate_relationships(raw_relationships, id_remap)

    # M08: Validate entities and relationships
    val_entities, val_relationships, validation_summary = validate_clinical_graph_data(
        entities=norm_entities,
        relationships=dedup_relationships,
        registry=registry,
        chunks=chunks,
    )

    # Save Task 7 processed outputs
    _write_jsonl(processed_dir / "entities.jsonl", val_entities)
    _write_jsonl(processed_dir / "relationships.jsonl", val_relationships)
    (processed_dir / "entity_aliases.json").parent.mkdir(parents=True, exist_ok=True)
    (processed_dir / "entity_aliases.json").write_text(
        json.dumps([a.model_dump(mode="json") for a in alias_records], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    # Compute per-type and per-document distributions (for mentions & unique entities)
    raw_by_doc = Counter(e.source_document_id for e in raw_entities)
    ent_by_type = Counter(e.entity_type for e in val_entities)
    ent_by_doc = Counter(e.source_document_id for e in val_entities)
    rel_by_type = Counter(r.relationship_type for r in val_relationships)
    rel_by_doc = Counter(r.source_document_id for r in val_relationships)

    # Also count provenance mentions per document across normalized entities
    mentions_by_doc: dict[str, int] = defaultdict(int)
    for e in val_entities:
        for m in e.provenance_mentions:
            mentions_by_doc[m.source_document_id] += 1

    generated_at = datetime.now(timezone.utc).isoformat()
    reports_dir.mkdir(parents=True, exist_ok=True)

    entity_report = {
        "generated_at": generated_at,
        "chunks_inspected": chunk_audit.total_chunks,
        "raw_entities_extracted": len(raw_entities),
        "unique_entities_after_normalization": len(val_entities),
        "duplicate_entity_mentions_merged": dup_merged,
        "entities_by_type": dict(sorted(ent_by_type.items())),
        "unique_entities_by_primary_document": dict(sorted(ent_by_doc.items())),
        "raw_entity_mentions_by_document": dict(sorted(raw_by_doc.items())),
        "preserved_provenance_mentions_by_document": dict(sorted(mentions_by_doc.items())),
    }
    (reports_dir / "entity_extraction_report.json").write_text(
        json.dumps(entity_report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    relationship_report = {
        "generated_at": generated_at,
        "raw_relationships_extracted": len(raw_relationships),
        "deduplicated_relationships": len(val_relationships),
        "relationships_by_type": dict(sorted(rel_by_type.items())),
        "relationships_by_document": dict(sorted(rel_by_doc.items())),
        "relationship_candidates_pending_review": validation_summary.relationships_pending_review,
        "structurally_confirmed_relationships": validation_summary.relationships_confirmed,
        "rejected_relationships": validation_summary.relationships_rejected,
    }
    (reports_dir / "relationship_extraction_report.json").write_text(
        json.dumps(relationship_report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    validation_report = {
        "generated_at": generated_at,
        "chunk_audit": chunk_audit.model_dump(mode="json"),
        "validation": validation_summary.model_dump(mode="json"),
    }
    (reports_dir / "validation_report.json").write_text(
        json.dumps(validation_report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return Phase3AReport(
        generated_at=generated_at,
        chunk_audit=chunk_audit,
        raw_entities_extracted=len(raw_entities),
        unique_entities_after_normalization=len(val_entities),
        duplicate_entity_mentions_merged=dup_merged,
        entities_by_type=dict(sorted(ent_by_type.items())),
        entities_by_document=dict(sorted(raw_by_doc.items())),
        raw_relationships_extracted=len(raw_relationships),
        deduplicated_relationships=len(val_relationships),
        relationships_by_type=dict(sorted(rel_by_type.items())),
        relationships_by_document=dict(sorted(rel_by_doc.items())),
        validation=validation_summary,
    )
