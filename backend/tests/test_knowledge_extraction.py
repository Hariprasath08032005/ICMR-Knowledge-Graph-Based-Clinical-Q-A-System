"""Automated tests for Phase 3A (M05–M08): Entity/Relationship Extraction, Normalization & Validation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.app.core.config import PROJECT_ROOT
from backend.app.ingestion.chunker import DocumentChunk, save_chunks_jsonl
from backend.app.ingestion.clinical_validator import validate_clinical_graph_data
from backend.app.ingestion.document_registry import DocumentRecord, DocumentRegistry, save_registry
from backend.app.ingestion.entity_extractor import (
    DeterministicClinicalExtractor,
    extract_entities_from_chunks,
    make_deterministic_entity_id,
)
from backend.app.ingestion.entity_normalizer import (
    normalize_and_deduplicate_entities,
    remap_and_deduplicate_relationships,
)
from backend.app.ingestion.knowledge_pipeline import run_knowledge_extraction_pipeline
from backend.app.ingestion.relationship_extractor import extract_relationships_from_entities
from backend.app.models.clinical_entity import ClinicalEntity, ClinicalRelationship


def _sample_chunk(
    chunk_id: str = "icmr_test:p008:c0001:abcd1234",
    doc_id: str = "icmr_test",
    filename: str = "icmr_test.pdf",
    page: int = 8,
    section: str = "TREATMENT",
    heading_level: int | None = 2,
    text: str = "• Start rifampicin and isoniazid.",
) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        document_id=doc_id,
        filename=filename,
        page_start=page,
        page_end=page,
        contributing_pages=[page],
        section_title=section,
        section_kind="clinical_workflow_section",
        heading_level=heading_level,
        text=text,
        character_count=len(text),
        token_estimate=max(1, len(text) // 4),
        source_type="ICMR_STW",
    )


def _sample_registry(doc_id: str = "icmr_test", page_count: int = 12) -> DocumentRegistry:
    return DocumentRegistry(
        generated_at="2026-12-14T00:00:00+00:00",
        source_directory="data/raw/icmr_pdfs",
        total_documents=1,
        duplicate_count=0,
        documents=[
            DocumentRecord(
                document_id=doc_id,
                filename=f"{doc_id}.pdf",
                source_path=f"data/raw/icmr_pdfs/{doc_id}.pdf",
                file_hash="a" * 64,
                file_size_bytes=1024,
                file_size_mb=0.01,
                page_count=page_count,
                processing_status="processed",
                ingested_at="2026-12-14T00:00:00+00:00",
            )
        ],
    )


def test_entity_and_relationship_schema_validation() -> None:
    """ClinicalEntity and ClinicalRelationship enforce required fields and bounds."""
    ent = ClinicalEntity(
        entity_id="symptom_fever_1234567890",
        canonical_name="Fever",
        entity_type="Symptom",
        source_surface_form="Fever",
        source_document_id="icmr_test",
        source_filename="icmr_test.pdf",
        source_page=8,
        source_section="SYMPTOMS",
        source_chunk_id="icmr_test:p008:c0001:abcd1234",
        supporting_text="• Presence of Fever >2 weeks",
        extraction_method="clinical_dictionary_match",
        confidence=0.92,
    )
    assert ent.validation_status == "PENDING_REVIEW"

    with pytest.raises(ValueError):
        ClinicalEntity(
            entity_id="bad",
            canonical_name="Fever",
            entity_type="UnsupportedType",  # type: ignore[arg-type]
            source_surface_form="Fever",
            source_document_id="icmr_test",
            source_filename="icmr_test.pdf",
            source_page=8,
            source_section="SYMPTOMS",
            source_chunk_id="c1",
            supporting_text="Fever",
            extraction_method="test",
            confidence=0.9,
        )

    rel = ClinicalRelationship(
        relationship_id="rel_has_symptom_123",
        source_entity_id="disease_tb_111",
        target_entity_id=ent.entity_id,
        relationship_type="HAS_SYMPTOM",
        source_document_id="icmr_test",
        source_filename="icmr_test.pdf",
        source_page=8,
        source_section="SYMPTOMS",
        source_chunk_id=ent.source_chunk_id,
        supporting_text=ent.supporting_text,
        extraction_method="section_context_symptom",
        confidence=0.88,
    )
    assert rel.validation_status == "PENDING_REVIEW"


def test_deterministic_ids_and_non_generic_filtering() -> None:
    """Entity IDs are deterministic across calls and generic stopwords are not promoted."""
    id1 = make_deterministic_entity_id("Symptom", "Fever")
    id2 = make_deterministic_entity_id("Symptom", "fever")
    assert id1 == id2

    extractor = DeterministicClinicalExtractor()
    chunk = _sample_chunk(
        section="Unclassified",
        heading_level=None,
        text="The patient and doctor visited the hospital for treatment.",
    )
    assert extractor.extract_from_chunk(chunk) == []


def test_entity_extraction_from_real_project_chunks() -> None:
    """Extractor produces source-grounded entities from actual Phase 2 ICMR chunks."""
    chunk_file = PROJECT_ROOT / "data" / "chunks" / "icmr_stw_ptb_eptb.jsonl"
    assert chunk_file.is_file(), "Phase 2 chunk file must exist"

    sample_chunks = [
        DocumentChunk.model_validate(json.loads(line))
        for line in chunk_file.read_text(encoding="utf-8").splitlines()[:80]
        if line.strip()
    ]
    entities, _ = extract_entities_from_chunks(sample_chunks)
    assert len(entities) > 0
    for ent in entities:
        assert ent.source_document_id == "icmr_stw_ptb_eptb"
        assert ent.source_page >= 1
        assert ent.supporting_text.strip() != ""


def test_relationship_requires_section_or_phrase_support_not_cooccurrence() -> None:
    """Two entities in an Unclassified chunk without STW/section cues must NOT be linked."""
    unanchored = _sample_chunk(
        section="Unclassified",
        heading_level=None,
        text="Fever and rifampicin are mentioned in passing without workflow structure.",
    )
    entities, _ = extract_entities_from_chunks([unanchored])
    assert any(e.canonical_name == "Fever" for e in entities)
    assert any(e.canonical_name == "Rifampicin" for e in entities)
    rels = extract_relationships_from_entities(entities)
    assert rels == []


def test_relationship_provenance_on_anchored_stw_page() -> None:
    """Anchored STW page extracts grounded relationships with preserved provenance."""
    c_head = _sample_chunk(
        chunk_id="icmr_test:p008:c0001:h1",
        section="PAEDIATRIC ABDOMINAL TUBERCULOSIS",
        heading_level=1,
        text="PAEDIATRIC ABDOMINAL TUBERCULOSIS\nICD-10-A18.31",
    )
    c_sym = _sample_chunk(
        chunk_id="icmr_test:p008:c0002:s1",
        section="SYMPTOMS",
        heading_level=2,
        text="SYMPTOMS\n• Presence of Fever >2 weeks and abdominal pain",
    )
    c_tx = _sample_chunk(
        chunk_id="icmr_test:p008:c0003:t1",
        section="TREATMENT",
        heading_level=2,
        text="TREATMENT\n• Start rifampicin and pyridoxine\n• DO NOT start Empirical ATT with isolated pain",
    )
    entities, _ = extract_entities_from_chunks([c_head, c_sym, c_tx])
    rels = extract_relationships_from_entities(entities)
    rel_types = {r.relationship_type for r in rels}
    assert "HAS_SYMPTOM" in rel_types
    assert "HAS_TREATMENT" in rel_types
    assert "HAS_WORKFLOW_STEP" in rel_types
    assert "HAS_CONTRAINDICATION" in rel_types
    for r in rels:
        assert r.source_document_id == "icmr_test"
        assert r.source_page == 8
        assert r.supporting_text.strip() != ""


def test_duplicate_normalization_preserves_mentions_and_distinct_conditions() -> None:
    """Duplicate mentions merge safely while distinct diseases stay separate."""
    c1 = _sample_chunk(
        chunk_id="icmr_test:p001:c0001:1",
        page=1,
        section="SYMPTOMS",
        text="SYMPTOMS\n• Dyspnoea on exertion",
    )
    c2 = _sample_chunk(
        chunk_id="icmr_test:p002:c0001:2",
        page=2,
        section="SYMPTOMS",
        text="SYMPTOMS\n• Shortness of breath at rest",
    )
    c3 = _sample_chunk(
        chunk_id="icmr_test:p003:c0001:3",
        page=3,
        section="PULMONARY TUBERCULOSIS",
        heading_level=1,
        text="PULMONARY TUBERCULOSIS\nICD-10-A15",
    )
    c4 = _sample_chunk(
        chunk_id="icmr_test:p004:c0001:4",
        page=4,
        section="ABDOMINAL TUBERCULOSIS",
        heading_level=1,
        text="ABDOMINAL TUBERCULOSIS\nICD-10-A18.31",
    )
    raw, _ = extract_entities_from_chunks([c1, c2, c3, c4])
    norm, _, alias_records, dup_merged = normalize_and_deduplicate_entities(raw)

    assert dup_merged >= 1
    dyspnea_ents = [e for e in norm if e.entity_type == "Symptom" and e.canonical_name == "Dyspnea"]
    assert len(dyspnea_ents) == 1
    assert len(dyspnea_ents[0].provenance_mentions) == 2
    assert set(dyspnea_ents[0].aliases) >= {"Dyspnoea", "Shortness of breath"}

    # Distinct TB conditions must NOT be merged
    tb_names = {e.canonical_name for e in norm if e.entity_type == "Disease"}
    assert "Pulmonary Tuberculosis" in tb_names
    assert "Abdominal Tuberculosis" in tb_names
    assert any(a.entity_id == dyspnea_ents[0].entity_id and a.mention_count == 2 for a in alias_records)


def test_validation_rejects_bad_document_page_and_missing_relationship_target() -> None:
    """Validator catches unknown documents, out-of-range pages, and dangling relationship targets."""
    chunk = _sample_chunk(page=2)
    registry = _sample_registry(doc_id="icmr_test", page_count=5)

    valid_ent = ClinicalEntity(
        entity_id="symptom_fever_valid",
        canonical_name="Fever",
        entity_type="Symptom",
        source_surface_form="Fever",
        source_document_id="icmr_test",
        source_filename="icmr_test.pdf",
        source_page=2,
        source_section="SYMPTOMS",
        source_chunk_id=chunk.chunk_id,
        supporting_text="Fever >2 weeks",
        extraction_method="test",
        confidence=0.9,
    )
    bad_doc_ent = valid_ent.model_copy(
        update={"entity_id": "bad_doc", "source_document_id": "unknown_doc"}
    )
    bad_page_ent = valid_ent.model_copy(
        update={"entity_id": "bad_page", "source_page": 99}
    )

    dangling_rel = ClinicalRelationship(
        relationship_id="rel_dangling",
        source_entity_id="symptom_fever_valid",
        target_entity_id="nonexistent_target",
        relationship_type="HAS_SYMPTOM",
        source_document_id="icmr_test",
        source_filename="icmr_test.pdf",
        source_page=2,
        source_section="SYMPTOMS",
        source_chunk_id=chunk.chunk_id,
        supporting_text="Fever >2 weeks",
        extraction_method="test",
        confidence=0.9,
    )

    val_ents, val_rels, summary = validate_clinical_graph_data(
        entities=[valid_ent, bad_doc_ent, bad_page_ent],
        relationships=[dangling_rel],
        registry=registry,
        chunks=[chunk],
    )

    status_by_id = {e.entity_id: e.validation_status for e in val_ents}
    assert status_by_id["symptom_fever_valid"] == "PENDING_REVIEW"
    assert status_by_id["bad_doc"] == "REJECTED"
    assert status_by_id["bad_page"] == "REJECTED"
    assert val_rels[0].validation_status == "REJECTED"
    assert summary.missing_provenance_records >= 2
    assert summary.relationships_rejected == 1


def test_idempotent_pipeline_reruns(tmp_path: Path) -> None:
    """Running Phase 3A pipeline twice produces identical deterministic outputs."""
    data_dir = tmp_path / "data"
    registry = _sample_registry(doc_id="icmr_test", page_count=10)
    save_registry(registry, data_dir / "reports" / "document_registry.json")

    chunks = [
        _sample_chunk(
            chunk_id="icmr_test:p005:c0001:h1",
            page=5,
            section="ATRIAL FIBRILLATION",
            heading_level=1,
            text="ATRIAL FIBRILLATION\nICD-10-I48.91",
        ),
        _sample_chunk(
            chunk_id="icmr_test:p005:c0002:s1",
            page=5,
            section="SYMPTOMS",
            heading_level=2,
            text="SYMPTOMS\n• Palpitations and shortness of breath",
        ),
        _sample_chunk(
            chunk_id="icmr_test:p005:c0003:t1",
            page=5,
            section="TREATMENT",
            heading_level=2,
            text="TREATMENT\n• Initiate oral anticoagulation with warfarin or apixaban",
        ),
    ]
    save_chunks_jsonl(chunks, data_dir / "chunks" / "icmr_test.jsonl")

    r1 = run_knowledge_extraction_pipeline(data_dir=data_dir)
    e1 = (data_dir / "processed" / "entities.jsonl").read_text(encoding="utf-8")
    rel1 = (data_dir / "processed" / "relationships.jsonl").read_text(encoding="utf-8")

    r2 = run_knowledge_extraction_pipeline(data_dir=data_dir)
    e2 = (data_dir / "processed" / "entities.jsonl").read_text(encoding="utf-8")
    rel2 = (data_dir / "processed" / "relationships.jsonl").read_text(encoding="utf-8")

    assert r1.unique_entities_after_normalization == r2.unique_entities_after_normalization
    assert r1.deduplicated_relationships == r2.deduplicated_relationships
    assert e1 == e2
    assert rel1 == rel2
