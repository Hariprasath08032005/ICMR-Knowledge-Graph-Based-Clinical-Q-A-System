"""Phase 3B tests for M09 (Neo4j Schema), M10 (Idempotent Ingestion), and M11 (Graph Audit)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from neo4j import GraphDatabase
from neo4j.exceptions import ConstraintError

from backend.app.core.config import Settings, get_settings
from backend.app.graph.graph_auditor import GraphAuditReport, run_graph_audit
from backend.app.graph.neo4j_ingestor import (
    _merge_relationships_tx,
    load_graph_payload,
    make_mention_id,
    run_neo4j_ingestion,
)
from backend.app.graph.neo4j_schema import SCHEMA_STATEMENTS, initialize_neo4j_schema
from backend.app.ingestion.chunker import DocumentChunk, save_chunks_jsonl
from backend.app.ingestion.document_registry import DocumentRecord, DocumentRegistry, save_registry
from backend.app.ingestion.pdf_extractor import ExtractedDocument, PageRecord, save_extracted_document
from backend.app.models.clinical_entity import ClinicalEntity, ClinicalRelationship, EntityMention


def _build_isolated_phase3a_fixture(base: Path) -> Path:
    """Create minimal Phase 2 + Phase 3A artifacts in tmp_path for offline/mock testing."""
    data_dir = base / "data"
    reg = DocumentRegistry(
        generated_at="2026-12-14T00:00:00+00:00",
        source_directory="data/raw/icmr_pdfs",
        total_documents=1,
        duplicate_count=0,
        documents=[
            DocumentRecord(
                document_id="doc_1",
                filename="doc_1.pdf",
                source_path="data/raw/icmr_pdfs/doc_1.pdf",
                file_hash="a" * 64,
                file_size_bytes=2048,
                file_size_mb=0.01,
                page_count=1,
                processing_status="processed",
                ingested_at="2026-12-14T00:00:00+00:00",
            )
        ],
    )
    save_registry(reg, data_dir / "reports" / "document_registry.json")

    ext = ExtractedDocument(
        document_id="doc_1",
        filename="doc_1.pdf",
        source_path="data/raw/icmr_pdfs/doc_1.pdf",
        total_pages=1,
        extracted_pages=1,
        empty_pages=0,
        ocr_required_pages=0,
        failed_pages=0,
        total_characters=60,
        extraction_status="success",
        ocr_available=False,
        extracted_at="2026-12-14T00:00:00+00:00",
        pages=[
            PageRecord(
                document_id="doc_1",
                filename="doc_1.pdf",
                page_number=1,
                text="SYMPTOMS\nFever",
                text_length=14,
                extraction_status="success",
            )
        ],
    )
    save_extracted_document(ext, data_dir / "extracted" / "doc_1.json")

    c1 = DocumentChunk(
        chunk_id="doc_1:p001:c0001:abcd",
        document_id="doc_1",
        filename="doc_1.pdf",
        page_start=1,
        page_end=1,
        contributing_pages=[1],
        section_title="SYMPTOMS",
        section_kind="clinical_workflow_section",
        heading_level=2,
        text="SYMPTOMS\nFever",
        character_count=14,
        token_estimate=4,
        source_type="ICMR_STW",
    )
    save_chunks_jsonl([c1], data_dir / "chunks" / "doc_1.jsonl")

    m1 = EntityMention(
        source_surface_form="Fever",
        source_document_id="doc_1",
        source_filename="doc_1.pdf",
        source_page=1,
        source_section="SYMPTOMS",
        source_chunk_id=c1.chunk_id,
        supporting_text="Fever",
        extraction_method="clinical_dictionary_match",
        confidence=0.92,
    )
    m2 = EntityMention(
        source_surface_form="fever",
        source_document_id="doc_1",
        source_filename="doc_1.pdf",
        source_page=1,
        source_section="SYMPTOMS",
        source_chunk_id=c1.chunk_id,
        supporting_text="• Persistent fever",
        extraction_method="clinical_dictionary_match",
        confidence=0.90,
    )
    e1 = ClinicalEntity(
        entity_id="disease_tb_1",
        canonical_name="Tuberculosis",
        entity_type="Disease",
        source_surface_form="Tuberculosis",
        source_document_id="doc_1",
        source_filename="doc_1.pdf",
        source_page=1,
        source_section="SYMPTOMS",
        source_chunk_id=c1.chunk_id,
        supporting_text="Tuberculosis",
        extraction_method="stw_heading_pattern",
        confidence=0.92,
        validation_status="PENDING_REVIEW",
        normalized_key="tuberculosis",
        aliases=["Tuberculosis"],
        provenance_mentions=[m1],
    )
    e2 = ClinicalEntity(
        entity_id="symptom_fever_1",
        canonical_name="Fever",
        entity_type="Symptom",
        source_surface_form="Fever",
        source_document_id="doc_1",
        source_filename="doc_1.pdf",
        source_page=1,
        source_section="SYMPTOMS",
        source_chunk_id=c1.chunk_id,
        supporting_text="Fever",
        extraction_method="clinical_dictionary_match",
        confidence=0.92,
        validation_status="PENDING_REVIEW",
        normalized_key="fever",
        aliases=["Fever", "fever"],
        provenance_mentions=[m1, m2],
    )
    e_rej = e2.model_copy(update={"entity_id": "rejected_ent", "validation_status": "REJECTED"})

    (data_dir / "processed").mkdir(parents=True, exist_ok=True)
    (data_dir / "processed" / "entities.jsonl").write_text(
        "\n".join(json.dumps(x.model_dump(mode="json")) for x in [e1, e2, e_rej]) + "\n",
        encoding="utf-8",
    )

    r_pending = ClinicalRelationship(
        relationship_id="rel_pending_1",
        source_entity_id="disease_tb_1",
        target_entity_id="symptom_fever_1",
        relationship_type="HAS_SYMPTOM",
        source_document_id="doc_1",
        source_filename="doc_1.pdf",
        source_page=1,
        source_section="SYMPTOMS",
        source_chunk_id=c1.chunk_id,
        supporting_text="Fever",
        extraction_method="section_context_symptom",
        confidence=0.92,
        validation_status="PENDING_REVIEW",
    )
    r_valid = ClinicalRelationship(
        relationship_id="rel_valid_1",
        source_entity_id="disease_tb_1",
        target_entity_id="symptom_fever_1",
        relationship_type="HAS_WORKFLOW_STEP",
        source_document_id="doc_1",
        source_filename="doc_1.pdf",
        source_page=1,
        source_section="SYMPTOMS",
        source_chunk_id=c1.chunk_id,
        supporting_text="Step 1",
        extraction_method="stw_page_workflow_step",
        confidence=0.92,
        validation_status="VALIDATED",
    )
    r_rej = r_pending.model_copy(
        update={"relationship_id": "rel_rej_1", "validation_status": "REJECTED"}
    )
    (data_dir / "processed" / "relationships.jsonl").write_text(
        "\n".join(json.dumps(x.model_dump(mode="json")) for x in [r_pending, r_valid, r_rej]) + "\n",
        encoding="utf-8",
    )
    return data_dir


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self._rows = rows or []

    def consume(self) -> None:
        return None

    def single(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None

    def data(self) -> list[dict[str, Any]]:
        return self._rows

    def __iter__(self):
        return iter(self._rows)


class _FakeTx:
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state

    def run(self, query: str, **params: Any) -> _FakeResult:
        self.state["queries"].append((query, params))
        rows = params.get("rows") or []
        if "MERGE (d:Document" in query:
            for r in rows:
                self.state["documents"][r["document_id"]] = r
        elif "MERGE (p:Page" in query:
            for r in rows:
                self.state["pages"][r["page_id"]] = r
        elif "MERGE (c:Chunk" in query:
            for r in rows:
                self.state["chunks"][r["chunk_id"]] = r
        elif "MERGE (e:ClinicalEntity" in query:
            for r in rows:
                self.state["entities"][r["entity_id"]] = r
        elif "MERGE (m:EntityMention" in query:
            for r in rows:
                self.state["mentions"][r["mention_id"]] = r
        elif "MERGE (src)-[r:" in query:
            for r in rows:
                if r.get("relationship_id") == "TRIGGER_ROLLBACK":
                    raise RuntimeError("Simulated transaction error")
                self.state["relationships"][r["relationship_id"]] = r
        return _FakeResult()


class _FakeSession:
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state

    def __enter__(self) -> "_FakeSession":
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def run(self, query: str, **params: Any) -> _FakeResult:
        self.state["queries"].append((query, params))
        if "SHOW CONSTRAINTS" in query:
            return _FakeResult([{"name": s.name} for s in SCHEMA_STATEMENTS if s.kind == "constraint"])
        if "SHOW INDEXES" in query:
            return _FakeResult([{"name": s.name} for s in SCHEMA_STATEMENTS if s.kind == "index"])
        if "MATCH (n) RETURN count(n)" in query:
            total = (
                len(self.state["documents"])
                + len(self.state["pages"])
                + len(self.state["chunks"])
                + len(self.state["entities"])
                + len(self.state["mentions"])
            )
            return _FakeResult([{"cnt": total}])
        if "MATCH ()-[r]->() RETURN count(r)" in query:
            return _FakeResult([{"cnt": len(self.state["relationships"])}])
        return _FakeResult([{"cnt": 0}])

    def execute_write(self, fn, *args: Any) -> Any:
        snapshot = {
            k: dict(v) if isinstance(v, dict) else list(v)
            for k, v in self.state.items()
        }
        tx = _FakeTx(self.state)
        try:
            return fn(tx, *args)
        except Exception:
            # Roll back state cleanly on failure
            self.state.clear()
            self.state.update(snapshot)
            raise


class _FakeDriver:
    def __init__(self) -> None:
        self.state: dict[str, Any] = {
            "queries": [],
            "documents": {},
            "pages": {},
            "chunks": {},
            "entities": {},
            "mentions": {},
            "relationships": {},
        }

    def verify_connectivity(self) -> None:
        return None

    def session(self, database: str = "neo4j") -> _FakeSession:
        return _FakeSession(self.state)

    def close(self) -> None:
        return None


def test_neo4j_config_validation_and_dry_run(tmp_path: Path) -> None:
    """Missing Neo4j config fails live ingestion clearly while dry-run works offline."""
    data_dir = _build_isolated_phase3a_fixture(tmp_path)
    empty_settings = Settings(data_dir=data_dir)
    assert empty_settings.is_neo4j_configured is False

    dry = run_neo4j_ingestion(data_dir=data_dir, dry_run=True, settings=empty_settings)
    assert dry.dry_run is True
    assert dry.batches_executed == 0
    assert dry.intended_counts == {
        "document_nodes": 1,
        "page_nodes": 1,
        "chunk_nodes": 1,
        "clinical_entity_nodes": 2,
        "entity_mention_nodes": 3,
        "total_expected_nodes": 8,
        "clinical_relationships": 2,
    }
    assert dry.relationship_validation_breakdown == {"PENDING_REVIEW": 1, "VALIDATED": 1}

    with pytest.raises(ValueError, match="Missing Neo4j configuration"):
        run_neo4j_ingestion(data_dir=data_dir, dry_run=False, settings=empty_settings)


def test_payload_loader_preserves_provenance_and_skips_rejected(tmp_path: Path) -> None:
    """Payload loader skips REJECTED records, keeps all mentions, and preserves statuses."""
    data_dir = _build_isolated_phase3a_fixture(tmp_path)
    bundle = load_graph_payload(data_dir)
    assert bundle.skipped_rejected_entities == 1
    assert bundle.skipped_rejected_relationships == 1
    assert len(bundle.entities) == 2
    assert len(bundle.mentions) == 3
    assert bundle.relationship_status_counts == {"PENDING_REVIEW": 1, "VALIDATED": 1}

    mid1 = make_mention_id("symptom_fever_1", "doc_1:p001:c0001:abcd", "Fever", "Fever")
    mid2 = make_mention_id("symptom_fever_1", "doc_1:p001:c0001:abcd", "fever", "• Persistent fever")
    assert mid1 != mid2


def test_schema_ingestion_idempotency_and_status_preservation(tmp_path: Path) -> None:
    """Ingestion runs idempotently, preserves PENDING_REVIEW status, and deduplicates."""
    data_dir = _build_isolated_phase3a_fixture(tmp_path)
    fake_driver = _FakeDriver()
    settings = Settings(
        neo4j_uri="neo4j://127.0.0.1:7687",
        neo4j_username="neo4j",
        neo4j_password="secret",
        neo4j_database="icmr-clinical-graph",
        data_dir=data_dir,
    )

    r1 = run_neo4j_ingestion(
        data_dir=data_dir, batch_size=2, driver=fake_driver, settings=settings
    )
    assert r1.schema_initialized is True
    assert len(r1.schema_constraints) == 5
    assert r1.before_counts == {"total_nodes": 0, "total_relationships": 0}
    assert r1.after_counts == {"total_nodes": 8, "total_relationships": 2}
    assert fake_driver.state["relationships"]["rel_pending_1"]["validation_status"] == "PENDING_REVIEW"
    assert fake_driver.state["relationships"]["rel_valid_1"]["validation_status"] == "VALIDATED"

    # Second run must produce zero net node or relationship growth
    r2 = run_neo4j_ingestion(
        data_dir=data_dir, batch_size=2, driver=fake_driver, settings=settings
    )
    assert r2.before_counts == {"total_nodes": 8, "total_relationships": 2}
    assert r2.after_counts == {"total_nodes": 8, "total_relationships": 2}


def test_transaction_rollback_and_disallowed_relationship_guard() -> None:
    """Disallowed relationship types are rejected and failed transactions roll back cleanly."""
    fake_driver = _FakeDriver()
    with fake_driver.session() as session:
        with pytest.raises(ValueError, match="Disallowed relationship type"):
            session.execute_write(
                _merge_relationships_tx,
                "INVENTED_RELATIONSHIP",
                [{"relationship_id": "x"}],
            )
        with pytest.raises(RuntimeError, match="Simulated transaction error"):
            session.execute_write(
                _merge_relationships_tx,
                "HAS_SYMPTOM",
                [
                    {"relationship_id": "rel_ok"},
                    {"relationship_id": "TRIGGER_ROLLBACK"},
                ],
            )
        assert "rel_ok" not in fake_driver.state["relationships"]


def test_live_neo4j_schema_constraints_rollback_and_audit() -> None:
    """
    Live integration check against configured local Neo4j database.
    Uses rolled-back transaction to verify unique constraints without mutating DB state.
    """
    settings = get_settings()
    if not settings.is_neo4j_configured:
        pytest.fail("Neo4j credentials are not configured in .env for Phase 3B integration test")

    driver = GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_username, settings.neo4j_password.get_secret_value()),
        connection_timeout=5.0,
    )
    try:
        driver.verify_connectivity()

        # Verify M09 schema initialization is idempotent
        schema_res = initialize_neo4j_schema(driver, settings.neo4j_database)
        assert {
            "uniq_document_id",
            "uniq_page_id",
            "uniq_chunk_id",
            "uniq_clinical_entity_id",
            "uniq_entity_mention_id",
        }.issubset(set(schema_res.constraints))

        # Verify unique constraint rejects duplicate canonical entity_id inside rolled-back tx
        with driver.session(database=settings.neo4j_database) as session:
            tx = session.begin_transaction()
            try:
                tx.run("CREATE (:ClinicalEntity {entity_id: '__constraint_probe__'})").consume()
                with pytest.raises(ConstraintError):
                    tx.run("CREATE (:ClinicalEntity {entity_id: '__constraint_probe__'})").consume()
            finally:
                tx.rollback()

        # Verify M11 audit accuracy against live graph
        audit: GraphAuditReport = run_graph_audit(
            driver=driver,
            settings=settings,
            save_report=False,
        )
        assert audit.total_nodes > 14000
        assert audit.meets_14000_threshold is True
        assert audit.document_count == 4
        assert audit.page_count == 241
        assert audit.chunk_count == 3444
        assert audit.node_breakdown["unique_canonical_clinical_entities"] == 2808
        assert audit.provenance_mention_count == 7692
        assert audit.orphan_entities == 0
        assert audit.orphan_chunks == 0
        assert audit.missing_provenance_entities == 0
        assert audit.missing_provenance_chunks == 0
        assert audit.missing_provenance_mentions == 0
        assert audit.missing_provenance_relationships == 0
        assert all(v == 0 for v in audit.duplicate_canonical_ids.values())
        assert audit.missing_relationship_endpoints == 0
        assert audit.clinical_relationships_by_validation_status == {
            "PENDING_REVIEW": 949,
            "VALIDATED": 888,
        }
        assert audit.phase3a_cross_check["unexpected_entities_in_neo4j"] == 0
        assert audit.phase3a_cross_check["missing_phase3a_entities_in_neo4j"] == 0
        assert audit.phase3a_cross_check["unexpected_relationships_in_neo4j"] == 0
        assert audit.phase3a_cross_check["missing_phase3a_relationships_in_neo4j"] == 0
    finally:
        driver.close()


def test_question_specific_graph_endpoint_live_and_empty() -> None:
    """GET /graph/question-specific returns matching subgraph or honest empty state."""
    from fastapi.testclient import TestClient
    from backend.app.main import create_app

    client = TestClient(create_app())

    # 1. Known entity ID from Atrial Fibrillation
    af = client.get(
        "/graph/question-specific",
        params={
            "question": "What are the investigations for Atrial Fibrillation?",
            "entity_ids": "disease_atrial_fibrillation_51a196f3f6",
            "max_depth": 1,
            "limit": 30,
        },
    )
    assert af.status_code == 200
    af_data = af.json()
    assert af_data["available"] is True
    assert af_data["node_count"] >= 2
    assert af_data["relationship_count"] >= 1
    assert any(n["id"] == "disease_atrial_fibrillation_51a196f3f6" for n in af_data["nodes"])
    assert all(
        r["validation_status"] in {"VALIDATED", "PENDING_REVIEW"}
        for r in af_data["relationships"]
    )

    # 2. Unmatched entity returns honest empty state
    empty = client.get(
        "/graph/question-specific",
        params={"entity_name": "nonexistent_condition_xyz_999"},
    )
    assert empty.status_code == 200
    empty_data = empty.json()
    assert empty_data["available"] is True
    assert empty_data["node_count"] == 0
    assert empty_data["relationship_count"] == 0
