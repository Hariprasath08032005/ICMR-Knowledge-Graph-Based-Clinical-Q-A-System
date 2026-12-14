"""M10 — Idempotent, Batched Neo4j Knowledge Graph Ingestion."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from neo4j import Driver, GraphDatabase, ManagedTransaction
from pydantic import BaseModel, Field

from backend.app.core.config import Settings, get_settings
from backend.app.graph.neo4j_schema import SchemaInitResult, initialize_neo4j_schema
from backend.app.ingestion.chunker import DocumentChunk, load_chunks_jsonl
from backend.app.ingestion.document_registry import DocumentRegistry, load_registry
from backend.app.ingestion.pdf_extractor import ExtractedDocument, load_extracted_document
from backend.app.models.clinical_entity import (
    ALLOWED_RELATIONSHIP_TYPES,
    ClinicalEntity,
    ClinicalRelationship,
)


class GraphPayloadBundle(BaseModel):
    """Validated, deterministic payload prepared from Phase 2 and Phase 3A outputs."""

    documents: list[dict[str, Any]] = Field(default_factory=list)
    pages: list[dict[str, Any]] = Field(default_factory=list)
    chunks: list[dict[str, Any]] = Field(default_factory=list)
    entities: list[dict[str, Any]] = Field(default_factory=list)
    mentions: list[dict[str, Any]] = Field(default_factory=list)
    relationships_by_type: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    skipped_rejected_entities: int = 0
    skipped_rejected_relationships: int = 0
    relationship_status_counts: dict[str, int] = Field(default_factory=dict)
    entity_status_counts: dict[str, int] = Field(default_factory=dict)


class GraphIngestionReport(BaseModel):
    """Execution summary for M10 Neo4j ingestion (or dry-run)."""

    generated_at: str
    database: str
    dry_run: bool
    batch_size: int
    schema_initialized: bool
    schema_constraints: list[str] = Field(default_factory=list)
    intended_counts: dict[str, int] = Field(default_factory=dict)
    entity_validation_breakdown: dict[str, int] = Field(default_factory=dict)
    relationship_validation_breakdown: dict[str, int] = Field(default_factory=dict)
    before_counts: dict[str, int] | None = None
    after_counts: dict[str, int] | None = None
    batches_executed: int = 0


def _batched(items: list[dict[str, Any]], batch_size: int) -> Iterator[list[dict[str, Any]]]:
    for idx in range(0, len(items), batch_size):
        yield items[idx : idx + batch_size]


def make_mention_id(
    entity_id: str,
    source_chunk_id: str,
    source_surface_form: str,
    supporting_text: str,
) -> str:
    """Create a deterministic, collision-free EntityMention ID."""
    digest = hashlib.sha256(
        f"{entity_id}|{source_chunk_id}|{source_surface_form}|{supporting_text}".encode("utf-8")
    ).hexdigest()[:16]
    return f"mention_{digest}"


def load_graph_payload(data_dir: Path) -> GraphPayloadBundle:
    """Load Phase 2 & Phase 3A artifacts into deterministic Neo4j row batches."""
    registry_path = data_dir / "reports" / "document_registry.json"
    registry: DocumentRegistry | None = load_registry(registry_path)
    if registry is None:
        raise FileNotFoundError(f"Document registry not found: {registry_path}")

    doc_rows = [
        {
            "document_id": d.document_id,
            "filename": d.filename,
            "source_path": d.source_path,
            "file_hash": d.file_hash,
            "file_size_bytes": d.file_size_bytes,
            "file_size_mb": d.file_size_mb,
            "page_count": d.page_count,
            "title": d.title,
            "author": d.author,
            "subject": d.subject,
            "creation_date": d.creation_date,
            "modified_date": d.modified_date,
            "processing_status": d.processing_status,
            "ingested_at": d.ingested_at,
        }
        for d in registry.documents
    ]

    page_rows: list[dict[str, Any]] = []
    extracted_dir = data_dir / "extracted"
    if extracted_dir.is_dir():
        for ext_path in sorted(extracted_dir.glob("*.json")):
            ext_doc: ExtractedDocument = load_extracted_document(ext_path)
            for pg in ext_doc.pages:
                page_rows.append(
                    {
                        "page_id": f"{ext_doc.document_id}:p{pg.page_number:03d}",
                        "document_id": ext_doc.document_id,
                        "filename": ext_doc.filename,
                        "page_number": pg.page_number,
                        "text_length": pg.text_length,
                        "extraction_status": pg.extraction_status,
                        "extraction_method": pg.extraction_method,
                        "requires_ocr": pg.requires_ocr,
                        "warnings": pg.warnings,
                    }
                )

    chunk_rows: list[dict[str, Any]] = []
    chunks_dir = data_dir / "chunks"
    if chunks_dir.is_dir():
        for chunk_path in sorted(chunks_dir.glob("*.jsonl")):
            chunks: list[DocumentChunk] = load_chunks_jsonl(chunk_path)
            for c in chunks:
                chunk_rows.append(
                    {
                        "chunk_id": c.chunk_id,
                        "document_id": c.document_id,
                        "page_id": f"{c.document_id}:p{c.page_start:03d}",
                        "filename": c.filename,
                        "page_start": c.page_start,
                        "page_end": c.page_end,
                        "contributing_pages": c.contributing_pages,
                        "section_title": c.section_title,
                        "section_kind": c.section_kind,
                        "heading_level": c.heading_level,
                        "text": c.text,
                        "character_count": c.character_count,
                        "token_estimate": c.token_estimate,
                        "source_type": c.source_type,
                    }
                )

    entities_path = data_dir / "processed" / "entities.jsonl"
    if not entities_path.is_file():
        raise FileNotFoundError(f"Processed entities file not found: {entities_path}")

    entity_rows: list[dict[str, Any]] = []
    mention_rows: list[dict[str, Any]] = []
    seen_mention_ids: set[str] = set()
    ent_status_counts: Counter[str] = Counter()
    skipped_ent = 0

    for line in entities_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        ent = ClinicalEntity.model_validate(json.loads(line))
        if ent.validation_status == "REJECTED":
            skipped_ent += 1
            continue
        ent_status_counts[ent.validation_status] += 1
        entity_rows.append(
            {
                "entity_id": ent.entity_id,
                "canonical_name": ent.canonical_name,
                "entity_category": ent.entity_type,
                "normalized_key": ent.normalized_key,
                "aliases": ent.aliases,
                "icd10_code": ent.icd10_code,
                "source_surface_form": ent.source_surface_form,
                "source_document_id": ent.source_document_id,
                "source_filename": ent.source_filename,
                "source_page": ent.source_page,
                "source_section": ent.source_section,
                "source_chunk_id": ent.source_chunk_id,
                "supporting_text": ent.supporting_text,
                "extraction_method": ent.extraction_method,
                "confidence": ent.confidence,
                "validation_status": ent.validation_status,
                "mention_count": len(ent.provenance_mentions),
            }
        )
        for m in ent.provenance_mentions:
            mid = make_mention_id(
                entity_id=ent.entity_id,
                source_chunk_id=m.source_chunk_id,
                source_surface_form=m.source_surface_form,
                supporting_text=m.supporting_text,
            )
            if mid in seen_mention_ids:
                continue
            seen_mention_ids.add(mid)
            mention_rows.append(
                {
                    "mention_id": mid,
                    "entity_id": ent.entity_id,
                    "source_surface_form": m.source_surface_form,
                    "source_document_id": m.source_document_id,
                    "source_filename": m.source_filename,
                    "source_page": m.source_page,
                    "source_section": m.source_section,
                    "source_chunk_id": m.source_chunk_id,
                    "supporting_text": m.supporting_text,
                    "extraction_method": m.extraction_method,
                    "confidence": m.confidence,
                }
            )

    rel_path = data_dir / "processed" / "relationships.jsonl"
    if not rel_path.is_file():
        raise FileNotFoundError(f"Processed relationships file not found: {rel_path}")

    rels_by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rel_status_counts: Counter[str] = Counter()
    skipped_rel = 0

    for line in rel_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rel = ClinicalRelationship.model_validate(json.loads(line))
        if rel.validation_status == "REJECTED":
            skipped_rel += 1
            continue
        if rel.relationship_type not in ALLOWED_RELATIONSHIP_TYPES:
            raise ValueError(f"Disallowed relationship type: {rel.relationship_type}")
        rel_status_counts[rel.validation_status] += 1
        rels_by_type[rel.relationship_type].append(
            {
                "relationship_id": rel.relationship_id,
                "source_entity_id": rel.source_entity_id,
                "target_entity_id": rel.target_entity_id,
                "relationship_type": rel.relationship_type,
                "source_document_id": rel.source_document_id,
                "source_filename": rel.source_filename,
                "source_page": rel.source_page,
                "source_section": rel.source_section,
                "source_chunk_id": rel.source_chunk_id,
                "supporting_text": rel.supporting_text,
                "extraction_method": rel.extraction_method,
                "confidence": rel.confidence,
                "validation_status": rel.validation_status,
            }
        )

    return GraphPayloadBundle(
        documents=doc_rows,
        pages=page_rows,
        chunks=chunk_rows,
        entities=entity_rows,
        mentions=mention_rows,
        relationships_by_type=dict(rels_by_type),
        skipped_rejected_entities=skipped_ent,
        skipped_rejected_relationships=skipped_rel,
        relationship_status_counts=dict(rel_status_counts),
        entity_status_counts=dict(ent_status_counts),
    )


def _merge_documents_tx(tx: ManagedTransaction, rows: list[dict[str, Any]]) -> None:
    tx.run(
        """
        UNWIND $rows AS row
        MERGE (d:Document {document_id: row.document_id})
        SET d.filename = row.filename,
            d.source_path = row.source_path,
            d.file_hash = row.file_hash,
            d.file_size_bytes = row.file_size_bytes,
            d.file_size_mb = row.file_size_mb,
            d.page_count = row.page_count,
            d.title = row.title,
            d.author = row.author,
            d.subject = row.subject,
            d.creation_date = row.creation_date,
            d.modified_date = row.modified_date,
            d.processing_status = row.processing_status,
            d.ingested_at = row.ingested_at
        """,
        rows=rows,
    ).consume()


def _merge_pages_tx(tx: ManagedTransaction, rows: list[dict[str, Any]]) -> None:
    tx.run(
        """
        UNWIND $rows AS row
        MERGE (p:Page {page_id: row.page_id})
        SET p.document_id = row.document_id,
            p.filename = row.filename,
            p.page_number = row.page_number,
            p.text_length = row.text_length,
            p.extraction_status = row.extraction_status,
            p.extraction_method = row.extraction_method,
            p.requires_ocr = row.requires_ocr,
            p.warnings = row.warnings
        WITH p, row
        MATCH (d:Document {document_id: row.document_id})
        MERGE (d)-[:HAS_PAGE]->(p)
        """,
        rows=rows,
    ).consume()


def _merge_chunks_tx(tx: ManagedTransaction, rows: list[dict[str, Any]]) -> None:
    tx.run(
        """
        UNWIND $rows AS row
        MERGE (c:Chunk {chunk_id: row.chunk_id})
        SET c.document_id = row.document_id,
            c.filename = row.filename,
            c.page_start = row.page_start,
            c.page_end = row.page_end,
            c.contributing_pages = row.contributing_pages,
            c.section_title = row.section_title,
            c.section_kind = row.section_kind,
            c.heading_level = row.heading_level,
            c.text = row.text,
            c.character_count = row.character_count,
            c.token_estimate = row.token_estimate,
            c.source_type = row.source_type
        WITH c, row
        MATCH (d:Document {document_id: row.document_id})
        MERGE (d)-[:HAS_CHUNK]->(c)
        WITH c, row
        OPTIONAL MATCH (p:Page {page_id: row.page_id})
        FOREACH (_ IN CASE WHEN p IS NOT NULL THEN [1] ELSE [] END |
            MERGE (p)-[:HAS_CHUNK]->(c)
        )
        """,
        rows=rows,
    ).consume()


def _merge_entities_tx(tx: ManagedTransaction, rows: list[dict[str, Any]]) -> None:
    tx.run(
        """
        UNWIND $rows AS row
        MERGE (e:ClinicalEntity {entity_id: row.entity_id})
        SET e.canonical_name = row.canonical_name,
            e.entity_category = row.entity_category,
            e.normalized_key = row.normalized_key,
            e.aliases = row.aliases,
            e.icd10_code = row.icd10_code,
            e.source_surface_form = row.source_surface_form,
            e.source_document_id = row.source_document_id,
            e.source_filename = row.source_filename,
            e.source_page = row.source_page,
            e.source_section = row.source_section,
            e.source_chunk_id = row.source_chunk_id,
            e.supporting_text = row.supporting_text,
            e.extraction_method = row.extraction_method,
            e.confidence = row.confidence,
            e.validation_status = row.validation_status,
            e.mention_count = row.mention_count
        """,
        rows=rows,
    ).consume()


def _merge_mentions_tx(tx: ManagedTransaction, rows: list[dict[str, Any]]) -> None:
    tx.run(
        """
        UNWIND $rows AS row
        MERGE (m:EntityMention {mention_id: row.mention_id})
        SET m.entity_id = row.entity_id,
            m.source_surface_form = row.source_surface_form,
            m.source_document_id = row.source_document_id,
            m.source_filename = row.source_filename,
            m.source_page = row.source_page,
            m.source_section = row.source_section,
            m.source_chunk_id = row.source_chunk_id,
            m.supporting_text = row.supporting_text,
            m.extraction_method = row.extraction_method,
            m.confidence = row.confidence
        WITH m, row
        MATCH (c:Chunk {chunk_id: row.source_chunk_id})
        MATCH (e:ClinicalEntity {entity_id: row.entity_id})
        MERGE (c)-[:HAS_MENTION]->(m)
        MERGE (m)-[:REFERS_TO]->(e)
        MERGE (c)-[:MENTIONS]->(e)
        """,
        rows=rows,
    ).consume()


def _merge_relationships_tx(
    tx: ManagedTransaction, rel_type: str, rows: list[dict[str, Any]]
) -> None:
    if rel_type not in ALLOWED_RELATIONSHIP_TYPES:
        raise ValueError(f"Disallowed relationship type: {rel_type}")
    cypher = f"""
        UNWIND $rows AS row
        MATCH (src:ClinicalEntity {{entity_id: row.source_entity_id}})
        MATCH (tgt:ClinicalEntity {{entity_id: row.target_entity_id}})
        MERGE (src)-[r:{rel_type} {{relationship_id: row.relationship_id}}]->(tgt)
        SET r.source_document_id = row.source_document_id,
            r.source_filename = row.source_filename,
            r.source_page = row.source_page,
            r.source_section = row.source_section,
            r.source_chunk_id = row.source_chunk_id,
            r.supporting_text = row.supporting_text,
            r.extraction_method = row.extraction_method,
            r.confidence = row.confidence,
            r.validation_status = row.validation_status
    """
    tx.run(cypher, rows=rows).consume()


def _query_counts(driver: Driver, database: str) -> dict[str, int]:
    with driver.session(database=database) as session:
        node_rec = session.run("MATCH (n) RETURN count(n) AS cnt").single()
        rel_rec = session.run("MATCH ()-[r]->() RETURN count(r) AS cnt").single()
        return {
            "total_nodes": int(node_rec["cnt"]) if node_rec else 0,
            "total_relationships": int(rel_rec["cnt"]) if rel_rec else 0,
        }


def run_neo4j_ingestion(
    data_dir: Path | None = None,
    batch_size: int = 500,
    dry_run: bool = False,
    skip_schema: bool = False,
    driver: Driver | None = None,
    settings: Settings | None = None,
    save_report: bool = True,
) -> GraphIngestionReport:
    """
    Idempotently load Documents, Pages, Chunks, ClinicalEntities, EntityMentions, and Relationships into Neo4j.
    """
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")

    eff_settings = settings or get_settings()
    base_data = data_dir or eff_settings.data_dir
    payload = load_graph_payload(base_data)

    total_clinical_rels = sum(len(v) for v in payload.relationships_by_type.values())
    intended_counts = {
        "document_nodes": len(payload.documents),
        "page_nodes": len(payload.pages),
        "chunk_nodes": len(payload.chunks),
        "clinical_entity_nodes": len(payload.entities),
        "entity_mention_nodes": len(payload.mentions),
        "total_expected_nodes": (
            len(payload.documents)
            + len(payload.pages)
            + len(payload.chunks)
            + len(payload.entities)
            + len(payload.mentions)
        ),
        "clinical_relationships": total_clinical_rels,
    }

    if dry_run:
        report = GraphIngestionReport(
            generated_at=datetime.now(timezone.utc).isoformat(),
            database=eff_settings.neo4j_database,
            dry_run=True,
            batch_size=batch_size,
            schema_initialized=False,
            intended_counts=intended_counts,
            entity_validation_breakdown=payload.entity_status_counts,
            relationship_validation_breakdown=payload.relationship_status_counts,
            before_counts=None,
            after_counts=None,
            batches_executed=0,
        )
        if save_report:
            report_path = base_data / "reports" / "graph_ingestion_report.json"
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(
                json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        return report

    owns_driver = driver is None
    if driver is None:
        if not eff_settings.is_neo4j_configured:
            raise ValueError(
                "Missing Neo4j configuration variables: "
                + ", ".join(eff_settings.missing_neo4j_fields)
            )
        driver = GraphDatabase.driver(
            eff_settings.neo4j_uri,
            auth=(
                eff_settings.neo4j_username,
                eff_settings.neo4j_password.get_secret_value(),
            ),
            connection_timeout=5.0,
        )

    batches_executed = 0
    schema_constraints: list[str] = []
    schema_init = False

    try:
        driver.verify_connectivity()
        before_counts = _query_counts(driver, eff_settings.neo4j_database)

        if not skip_schema:
            schema_res: SchemaInitResult = initialize_neo4j_schema(
                driver, eff_settings.neo4j_database
            )
            schema_constraints = schema_res.constraints
            schema_init = True

        with driver.session(database=eff_settings.neo4j_database) as session:
            for batch in _batched(payload.documents, batch_size):
                session.execute_write(_merge_documents_tx, batch)
                batches_executed += 1

            for batch in _batched(payload.pages, batch_size):
                session.execute_write(_merge_pages_tx, batch)
                batches_executed += 1

            for batch in _batched(payload.chunks, batch_size):
                session.execute_write(_merge_chunks_tx, batch)
                batches_executed += 1

            for batch in _batched(payload.entities, batch_size):
                session.execute_write(_merge_entities_tx, batch)
                batches_executed += 1

            for batch in _batched(payload.mentions, batch_size):
                session.execute_write(_merge_mentions_tx, batch)
                batches_executed += 1

            for rel_type, rel_rows in sorted(payload.relationships_by_type.items()):
                for batch in _batched(rel_rows, batch_size):
                    session.execute_write(_merge_relationships_tx, rel_type, batch)
                    batches_executed += 1

        after_counts = _query_counts(driver, eff_settings.neo4j_database)
    finally:
        if owns_driver and driver is not None:
            driver.close()

    report = GraphIngestionReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        database=eff_settings.neo4j_database,
        dry_run=False,
        batch_size=batch_size,
        schema_initialized=schema_init,
        schema_constraints=schema_constraints,
        intended_counts=intended_counts,
        entity_validation_breakdown=payload.entity_status_counts,
        relationship_validation_breakdown=payload.relationship_status_counts,
        before_counts=before_counts,
        after_counts=after_counts,
        batches_executed=batches_executed,
    )
    if save_report:
        report_path = base_data / "reports" / "graph_ingestion_report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    return report
