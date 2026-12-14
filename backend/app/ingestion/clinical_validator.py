"""M08 — Clinical Data Validation and Source Provenance Verification."""

from __future__ import annotations

from collections import Counter
from pydantic import BaseModel, Field

from backend.app.ingestion.chunker import DocumentChunk
from backend.app.ingestion.document_registry import DocumentRecord, DocumentRegistry
from backend.app.models.clinical_entity import (
    ALLOWED_ENTITY_TYPES,
    ALLOWED_RELATIONSHIP_TYPES,
    ClinicalEntity,
    ClinicalRelationship,
)

_STRUCTURAL_RELATIONSHIP_TYPES = {
    "HAS_WORKFLOW_STEP",
    "NEXT_WORKFLOW_STEP",
    "SUPPORTED_BY_EVIDENCE",
}


class ValidationSummary(BaseModel):
    """Summary metrics produced by M08 clinical validation."""

    entities_checked: int
    entities_pending_review: int
    entities_validated: int
    entities_rejected: int
    duplicate_entity_ids_detected: int
    missing_provenance_records: int
    relationships_checked: int
    relationships_confirmed: int
    relationships_pending_review: int
    relationships_rejected: int
    rejection_reasons: dict[str, int] = Field(default_factory=dict)


def validate_entities(
    entities: list[ClinicalEntity],
    registry: DocumentRegistry,
    chunk_index: dict[str, DocumentChunk],
) -> tuple[list[ClinicalEntity], Counter[str], int, int]:
    """
    Validate extracted/normalized entities against schema, registry, and chunk provenance.

    Note: Passing automated checks sets status to PENDING_REVIEW (not VALIDATED),
    preserving the separation between extraction validity and clinical medical review.
    """
    docs_by_id: dict[str, DocumentRecord] = {d.document_id: d for d in registry.documents}
    seen_ids: set[str] = set()
    rejection_reasons: Counter[str] = Counter()
    duplicate_ids = 0
    missing_provenance = 0
    validated_list: list[ClinicalEntity] = []

    for ent in entities:
        notes: list[str] = []
        is_missing_prov = False

        if ent.entity_type not in ALLOWED_ENTITY_TYPES:
            notes.append(f"disallowed_entity_type:{ent.entity_type}")
        if not ent.canonical_name.strip():
            notes.append("empty_canonical_name")
        if not (0.0 <= ent.confidence <= 1.0):
            notes.append("confidence_out_of_range")

        doc = docs_by_id.get(ent.source_document_id)
        if doc is None:
            notes.append("source_document_not_in_registry")
            is_missing_prov = True
        elif ent.source_page < 1 or ent.source_page > doc.page_count:
            notes.append("invalid_page_number")
            is_missing_prov = True

        chunk = chunk_index.get(ent.source_chunk_id)
        if chunk is None:
            notes.append("source_chunk_not_found")
            is_missing_prov = True
        elif chunk.document_id != ent.source_document_id:
            notes.append("chunk_document_mismatch")
            is_missing_prov = True

        if not ent.supporting_text.strip():
            notes.append("missing_supporting_text")
            is_missing_prov = True

        if ent.entity_id in seen_ids:
            notes.append("duplicate_entity_id")
            duplicate_ids += 1
        seen_ids.add(ent.entity_id)

        if is_missing_prov:
            missing_provenance += 1

        if notes:
            for r in notes:
                rejection_reasons[r] += 1
            updated = ent.model_copy(
                update={
                    "validation_status": "REJECTED",
                    "validation_notes": notes,
                }
            )
        else:
            updated = ent.model_copy(
                update={
                    "validation_status": "PENDING_REVIEW",
                    "validation_notes": ["provenance_and_schema_verified; clinical_review_pending"],
                }
            )
        validated_list.append(updated)

    return validated_list, rejection_reasons, duplicate_ids, missing_provenance


def validate_relationships(
    relationships: list[ClinicalRelationship],
    entities: list[ClinicalEntity],
    registry: DocumentRegistry,
    chunk_index: dict[str, DocumentChunk],
) -> tuple[list[ClinicalRelationship], Counter[str], int]:
    """
    Validate extracted relationships against allowed types, valid endpoints, and provenance.
    """
    docs_by_id: dict[str, DocumentRecord] = {d.document_id: d for d in registry.documents}
    active_entities = {
        e.entity_id: e for e in entities if e.validation_status != "REJECTED"
    }
    rejection_reasons: Counter[str] = Counter()
    missing_provenance = 0
    validated_rels: list[ClinicalRelationship] = []

    for rel in relationships:
        notes: list[str] = []
        is_missing_prov = False

        if rel.relationship_type not in ALLOWED_RELATIONSHIP_TYPES:
            notes.append(f"disallowed_relationship_type:{rel.relationship_type}")
        if not (0.0 <= rel.confidence <= 1.0):
            notes.append("confidence_out_of_range")

        if rel.source_entity_id not in active_entities:
            notes.append("missing_or_rejected_source_entity")
        if rel.target_entity_id not in active_entities:
            notes.append("missing_or_rejected_target_entity")

        doc = docs_by_id.get(rel.source_document_id)
        if doc is None:
            notes.append("source_document_not_in_registry")
            is_missing_prov = True
        elif rel.source_page < 1 or rel.source_page > doc.page_count:
            notes.append("invalid_page_number")
            is_missing_prov = True

        chunk = chunk_index.get(rel.source_chunk_id)
        if chunk is None:
            notes.append("source_chunk_not_found")
            is_missing_prov = True
        elif chunk.document_id != rel.source_document_id:
            notes.append("chunk_document_mismatch")
            is_missing_prov = True

        if not rel.supporting_text.strip():
            notes.append("missing_supporting_text")
            is_missing_prov = True

        if is_missing_prov:
            missing_provenance += 1

        if notes:
            for r in notes:
                rejection_reasons[r] += 1
            updated = rel.model_copy(
                update={
                    "validation_status": "REJECTED",
                    "validation_notes": notes,
                }
            )
        elif (
            rel.relationship_type in _STRUCTURAL_RELATIONSHIP_TYPES
            and rel.confidence >= 0.85
        ):
            updated = rel.model_copy(
                update={
                    "validation_status": "VALIDATED",
                    "validation_notes": ["structurally_validated_from_stw_layout"],
                }
            )
        else:
            updated = rel.model_copy(
                update={
                    "validation_status": "PENDING_REVIEW",
                    "validation_notes": ["evidence_grounded_candidate; clinical_review_pending"],
                }
            )
        validated_rels.append(updated)

    return validated_rels, rejection_reasons, missing_provenance


def validate_clinical_graph_data(
    entities: list[ClinicalEntity],
    relationships: list[ClinicalRelationship],
    registry: DocumentRegistry,
    chunks: list[DocumentChunk],
) -> tuple[list[ClinicalEntity], list[ClinicalRelationship], ValidationSummary]:
    """Run full M08 validation on entities and relationships."""
    chunk_index = {c.chunk_id: c for c in chunks}

    val_entities, ent_rejects, dup_ids, ent_missing_prov = validate_entities(
        entities=entities,
        registry=registry,
        chunk_index=chunk_index,
    )
    val_rels, rel_rejects, rel_missing_prov = validate_relationships(
        relationships=relationships,
        entities=val_entities,
        registry=registry,
        chunk_index=chunk_index,
    )

    combined_rejects = ent_rejects + rel_rejects
    summary = ValidationSummary(
        entities_checked=len(val_entities),
        entities_pending_review=sum(1 for e in val_entities if e.validation_status == "PENDING_REVIEW"),
        entities_validated=sum(1 for e in val_entities if e.validation_status == "VALIDATED"),
        entities_rejected=sum(1 for e in val_entities if e.validation_status == "REJECTED"),
        duplicate_entity_ids_detected=dup_ids,
        missing_provenance_records=ent_missing_prov + rel_missing_prov,
        relationships_checked=len(val_rels),
        relationships_confirmed=sum(1 for r in val_rels if r.validation_status == "VALIDATED"),
        relationships_pending_review=sum(1 for r in val_rels if r.validation_status == "PENDING_REVIEW"),
        relationships_rejected=sum(1 for r in val_rels if r.validation_status == "REJECTED"),
        rejection_reasons=dict(combined_rejects),
    )
    return val_entities, val_rels, summary
