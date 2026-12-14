"""Tests for M14 — Graph & Evidence Retrieval."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.graph.neo4j_client import check_neo4j_status_and_stats
from backend.app.main import create_app
from backend.app.qa.evidence_retriever import (
    EvidenceRetrievalDatabaseError,
    retrieve_evidence,
)
from backend.app.qa.guideline_selector import (
    GuidelineSelectionResult,
    SelectedGuideline,
    select_guidelines,
)
from backend.app.qa.question_understanding import understand_question


class _MockReadSession:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def __enter__(self) -> "_MockReadSession":
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def execute_read(self, fn):
        class _Tx:
            def __init__(self, rows: list[dict[str, Any]]) -> None:
                self._rows = rows

            def run(self, query: str, **params: Any):
                assert "CREATE " not in query.upper()
                assert "MERGE " not in query.upper()
                assert "DELETE " not in query.upper()

                class _Res:
                    def __init__(self, r):
                        self._r = r

                    def data(self):
                        return self._r

                return _Res(self._rows)

        return fn(_Tx(self._rows))

    def execute_write(self, *args, **kwargs):
        raise AssertionError("M14 must NEVER invoke execute_write")


class _MockDriver:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def verify_connectivity(self) -> None:
        return None

    def session(self, database: str = "neo4j") -> _MockReadSession:
        return _MockReadSession(self._rows)

    def close(self) -> None:
        return None


def _mock_chunk_row(
    chunk_id: str,
    doc_id: str = "doc_1",
    filename: str = "doc_1.pdf",
    doc_title: str = "Test ICMR STW",
    page: int = 10,
    section_title: str = "BASIC INVESTIGATIONS",
    text: str = "BASIC INVESTIGATIONS:\n• 12 lead ECG\n• Blood sugar, Creatinine",
    chunk_entities: list[dict[str, Any]] | None = None,
    chunk_rels: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "document_id": doc_id,
        "filename": filename,
        "document_title": doc_title,
        "chunk_id": chunk_id,
        "page_number": page,
        "page_end": page,
        "contributing_pages": [page],
        "section_title": section_title,
        "source_type": "ICMR_STW",
        "original_text": text,
        "character_count": len(text),
        "chunk_entities": chunk_entities or [],
        "chunk_rels": chunk_rels or [],
    }


def _sample_selection(
    guidelines: list[SelectedGuideline],
    question: str = "What investigations are needed for atrial fibrillation?",
    intent: str = "INVESTIGATION_LOOKUP",
    selection_status: str = "SELECTED",
    clarification_required: bool = False,
    clarification_reason: str | None = None,
) -> GuidelineSelectionResult:
    return GuidelineSelectionResult(
        original_question=question,
        normalized_question=question,
        intent=intent,
        selected_guidelines=guidelines,
        selection_status=selection_status,  # type: ignore[arg-type]
        clarification_required=clarification_required,
        clarification_reason=clarification_reason,
    )


def test_exact_entity_and_workflow_evidence_retrieval_live() -> None:
    """Live Neo4j test retrieves exact original chunks for Atrial Fibrillation investigations."""
    settings = get_settings()
    parsed = understand_question("What investigations are recommended for atrial fibrillation?")
    selection = select_guidelines(parsed, settings=settings, top_k=3)
    res = retrieve_evidence(selection, parsed_question=parsed, settings=settings, top_k=6)

    assert res.retrieval_status == "SUCCESS"
    assert res.evidence_count >= 1
    top = res.retrieved_evidence[0]
    assert top.document_id == "stw_manual_v1"
    assert top.filename == "STW_Manual_v1.pdf"
    assert top.page_number == 10
    assert top.workflow_id == "workflow_stw_atrial_fibrillation_fdc16d190d"
    assert top.evidence_type == "DIRECT"
    assert "INVESTIGATION" in top.section_title.upper() or "REQUIRES_INVESTIGATION" in top.relationship_types
    assert len(top.original_text) > 0


def test_multiple_selected_guidelines_and_duplicate_chunk_handling() -> None:
    """Chunks across multiple selected guidelines deduplicate cleanly without losing concepts."""
    g1 = SelectedGuideline(
        document_id="doc_1",
        filename="doc_1.pdf",
        document_title="Doc 1",
        workflow_id="wf_1",
        workflow_name="STW: Condition A",
        source_pages=[5],
        matched_entity_ids=["eid_1"],
        relevance_score=0.80,
    )
    g2 = SelectedGuideline(
        document_id="doc_1",
        filename="doc_1.pdf",
        document_title="Doc 1",
        workflow_id="wf_2",
        workflow_name="STW: Condition B",
        source_pages=[5],
        matched_entity_ids=["eid_2"],
        relevance_score=0.60,
    )
    sel = _sample_selection([g1, g2], selection_status="MULTIPLE_CANDIDATES")
    # Simulate Neo4j returning the same chunk twice from join paths
    row1 = _mock_chunk_row(
        chunk_id="doc_1:p005:c0001",
        page=5,
        chunk_entities=[{"entity_id": "eid_1", "canonical_name": "12-Lead ECG", "entity_category": "Investigation"}],
        chunk_rels=[{"rel_id": "r1", "rel_type": "REQUIRES_INVESTIGATION", "status": "PENDING_REVIEW", "src_id": "eid_1", "tgt_id": "t1", "tgt_name": "12-Lead ECG"}],
    )
    row2 = _mock_chunk_row(
        chunk_id="doc_1:p005:c0001",
        page=5,
        chunk_entities=[{"entity_id": "eid_2", "canonical_name": "Chest X-Ray", "entity_category": "ImagingStudy"}],
    )
    res = retrieve_evidence(sel, driver=_MockDriver([row1, row2]), settings=Settings())
    assert res.evidence_count == 1
    assert set(res.retrieved_evidence[0].matched_concepts) >= {"12-Lead ECG", "Chest X-Ray"}


def test_correct_provenance_and_original_text_preservation_live() -> None:
    """Retrieved original_text matches the exact Chunk text stored in Neo4j verbatim."""
    settings = get_settings()
    parsed = understand_question("When to refer a patient with paediatric abdominal tuberculosis?")
    selection = select_guidelines(parsed, settings=settings, top_k=2)
    res = retrieve_evidence(selection, parsed_question=parsed, settings=settings, top_k=5)

    assert res.evidence_count >= 1
    first = res.retrieved_evidence[0]
    assert first.document_id == "icmr_stw_ptb_eptb"
    assert first.page_number == 8
    assert first.source_provenance["chunk_id"] == first.chunk_id
    assert first.source_provenance["document_id"] == "icmr_stw_ptb_eptb"
    assert first.source_provenance["page_number"] == 8
    assert len(res.source_provenance) >= 1


def test_direct_vs_contextual_and_deterministic_ranking() -> None:
    """Direct intent/entity evidence ranks strictly above contextual evidence."""
    g1 = SelectedGuideline(
        document_id="doc_1",
        filename="doc_1.pdf",
        document_title="Doc 1",
        workflow_id="wf_1",
        workflow_name="STW: Test",
        source_pages=[10],
        matched_entity_ids=["eid_main"],
        relevance_score=0.80,
    )
    sel = _sample_selection([g1])
    direct_row = _mock_chunk_row(
        chunk_id="c_direct",
        page=10,
        section_title="BASIC INVESTIGATIONS",
        text="BASIC INVESTIGATIONS: 12 lead ECG and Troponins for atrial fibrillation.",
        chunk_entities=[{"entity_id": "eid_main", "canonical_name": "Atrial Fibrillation", "entity_category": "Disease"}],
        chunk_rels=[{"rel_id": "r1", "rel_type": "REQUIRES_INVESTIGATION", "status": "PENDING_REVIEW", "src_id": "eid_main", "tgt_id": "t1", "tgt_name": "12-Lead ECG"}],
    )
    ctx_row = _mock_chunk_row(
        chunk_id="c_context",
        page=10,
        section_title="CATEGORIZE AF",
        text="Paroxysmal episodes lasting less than 7 days with general classification notes.",
        chunk_entities=[],
        chunk_rels=[],
    )
    # Pass contextual row first to verify deterministic ranking puts DIRECT first
    res = retrieve_evidence(sel, driver=_MockDriver([ctx_row, direct_row]), settings=Settings())
    assert res.evidence_count == 2
    assert res.retrieved_evidence[0].chunk_id == "c_direct"
    assert res.retrieved_evidence[0].evidence_type == "DIRECT"
    assert res.retrieved_evidence[1].chunk_id == "c_context"
    assert res.retrieved_evidence[1].evidence_type == "CONTEXTUAL"
    assert res.retrieved_evidence[0].relevance_score > res.retrieved_evidence[1].relevance_score


def test_no_evidence_found() -> None:
    """NO_MATCH selection or empty Neo4j chunk result returns NO_EVIDENCE safely."""
    empty_sel = _sample_selection([], selection_status="NO_MATCH", clarification_required=True)
    res1 = retrieve_evidence(empty_sel, driver=_MockDriver([]), settings=Settings())
    assert res1.retrieval_status == "NO_EVIDENCE"
    assert res1.evidence_count == 0

    g1 = SelectedGuideline(
        document_id="doc_1",
        filename="doc_1.pdf",
        document_title="",
        workflow_id="wf_1",
        workflow_name="STW: Test",
        source_pages=[1],
        matched_entity_ids=["eid_1"],
        relevance_score=0.5,
    )
    res2 = retrieve_evidence(_sample_selection([g1]), driver=_MockDriver([]), settings=Settings())
    assert res2.retrieval_status == "NO_EVIDENCE"
    assert res2.evidence_count == 0


def test_ambiguous_input_returns_partial_status() -> None:
    """Ambiguous/clarification-required selections return PARTIAL rather than pretending certainty."""
    g1 = SelectedGuideline(
        document_id="doc_1",
        filename="doc_1.pdf",
        document_title="",
        workflow_id="wf_1",
        workflow_name="STW: Pulmonary Tuberculosis",
        source_pages=[9],
        matched_entity_ids=["eid_1"],
        relevance_score=0.70,
    )
    sel = _sample_selection(
        [g1],
        question="What is the treatment for tuberculosis?",
        intent="TREATMENT_LOOKUP",
        selection_status="CLARIFICATION_REQUIRED",
        clarification_required=True,
        clarification_reason="Multiple TB subtypes exist.",
    )
    row = _mock_chunk_row(
        chunk_id="c_tb",
        page=9,
        section_title="TREATMENT",
        text="TREATMENT: Follow NTEP regimen for pulmonary tuberculosis.",
        chunk_entities=[{"entity_id": "eid_1", "canonical_name": "Pulmonary Tuberculosis", "entity_category": "Disease"}],
        chunk_rels=[{"rel_id": "r_tx", "rel_type": "HAS_TREATMENT", "status": "PENDING_REVIEW", "src_id": "eid_1", "tgt_id": "m1", "tgt_name": "Rifampicin"}],
    )
    res = retrieve_evidence(sel, driver=_MockDriver([row]), settings=Settings())
    assert res.retrieval_status == "PARTIAL"
    assert res.clarification_required is True


def test_pending_vs_validated_relationship_status_preserved() -> None:
    """PENDING_REVIEW and VALIDATED relationship counts are tracked separately without upgrading."""
    g1 = SelectedGuideline(
        document_id="doc_1",
        filename="doc_1.pdf",
        document_title="",
        workflow_id="wf_1",
        workflow_name="STW: Test",
        source_pages=[10],
        matched_entity_ids=["eid_1"],
        relevance_score=0.75,
    )
    row = _mock_chunk_row(
        chunk_id="c1",
        page=10,
        section_title="BASIC INVESTIGATIONS",
        chunk_rels=[
            {"rel_id": "r_val", "rel_type": "HAS_WORKFLOW_STEP", "status": "VALIDATED", "src_id": "wf_1", "tgt_id": "s1", "tgt_name": "Step 1"},
            {"rel_id": "r_pen", "rel_type": "REQUIRES_INVESTIGATION", "status": "PENDING_REVIEW", "src_id": "eid_1", "tgt_id": "t1", "tgt_name": "ECG"},
        ],
    )
    res = retrieve_evidence(_sample_selection([g1]), driver=_MockDriver([row]), settings=Settings())
    assert res.retrieved_evidence[0].relationship_validation_status == {
        "VALIDATED": 1,
        "PENDING_REVIEW": 1,
    }


def test_database_failure_and_read_only_neo4j_behavior() -> None:
    """Missing DB config raises EvidenceRetrievalDatabaseError and live retrieval makes 0 writes."""
    g1 = SelectedGuideline(
        document_id="doc_1",
        filename="doc_1.pdf",
        document_title="",
        workflow_id="wf_1",
        workflow_name="STW: Test",
        source_pages=[10],
        matched_entity_ids=["eid_1"],
        relevance_score=0.75,
    )
    with pytest.raises(EvidenceRetrievalDatabaseError, match="not configured"):
        retrieve_evidence(_sample_selection([g1]), settings=Settings())

    settings = get_settings()
    _, before = check_neo4j_status_and_stats(settings)
    parsed = understand_question("What investigations are recommended for atrial fibrillation?")
    sel = select_guidelines(parsed, settings=settings, top_k=2)
    res = retrieve_evidence(sel, parsed_question=parsed, settings=settings, top_k=5)
    assert res.evidence_count >= 1
    _, after = check_neo4j_status_and_stats(settings)
    assert before.node_count == after.node_count
    assert before.relationship_count == after.relationship_count


def test_retrieve_evidence_api_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    """POST /qa/retrieve-evidence handles raw question, M13 input, 422s, and 503 errors."""
    client = TestClient(create_app())

    ok = client.post(
        "/qa/retrieve-evidence",
        json={"question": "What investigations are recommended for atrial fibrillation?", "top_k": 5},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["retrieval_status"] == "SUCCESS"
    assert body["evidence_count"] >= 1
    assert len(body["source_provenance"]) >= 1

    bad_empty = client.post("/qa/retrieve-evidence", json={})
    assert bad_empty.status_code == 422

    bad_k = client.post("/qa/retrieve-evidence", json={"question": "What is atrial fibrillation?", "top_k": 0})
    assert bad_k.status_code == 422

    def _raise_db(*args, **kwargs):
        raise EvidenceRetrievalDatabaseError("Neo4j unreachable")

    monkeypatch.setattr("backend.app.api.routes.retrieve_evidence", _raise_db)
    db_err = client.post(
        "/qa/retrieve-evidence",
        json={"question": "What investigations are recommended for atrial fibrillation?"},
    )
    assert db_err.status_code == 503
