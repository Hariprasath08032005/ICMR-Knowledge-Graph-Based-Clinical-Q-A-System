"""Unit tests for M15 deterministic extractive answer assembly."""

import pytest

from backend.app.qa.answer_generator import generate_answer
from backend.app.qa.evidence_retriever import EvidenceItem, EvidenceRetrievalResult


SAFETY_NOTICE = (
    "Educational ICMR guideline lookup only; does not diagnose, prescribe, "
    "or replace clinician judgment."
)


def make_item(
    *,
    chunk_id: str = "chunk-001",
    text: str = "The exact source sentence from the ICMR document.",
    evidence_type: str = "DIRECT",
    status: dict | None = None,
) -> EvidenceItem:
    return EvidenceItem(
        chunk_id=chunk_id,
        document_id="stw_doc_001",
        filename="icmr_stw.pdf",
        document_title="ICMR Standard Treatment Workflow",
        page_number=10,
        page_end=10,
        contributing_pages=[10],
        section_title="Investigations",
        workflow_id="workflow-001",
        workflow_name="Example workflow",
        original_text=text,
        relevance_score=0.9,
        evidence_type=evidence_type,
        matched_concepts=["Example condition"],
        matching_reasons=["Test evidence"],
        score_breakdown={},
        relationship_validation_status=status or {},
        relationship_types=[],
        source_provenance={"document_id": "stw_doc_001", "page_number": 10},
    )


def make_result(
    items: list[EvidenceItem],
    *,
    retrieval_status: str = "SUCCESS",
    clarification_required: bool = False,
) -> EvidenceRetrievalResult:
    return EvidenceRetrievalResult(
        original_question="What investigations are listed?",
        normalized_question="what investigations are listed",
        intent="INVESTIGATION_LOOKUP",
        selection_status="SELECTED",
        retrieved_evidence=items,
        evidence_count=len(items),
        retrieval_status=retrieval_status,
        clarification_required=clarification_required,
        clarification_reason="Please specify the subtype." if clarification_required else None,
        retrieval_limitations=[],
        source_provenance=[],
        safety_notice=SAFETY_NOTICE,
    )


def test_generates_verbatim_excerpt_and_page_citation():
    source_text = "ECG and blood investigations are listed in this section."
    result = generate_answer(make_result([make_item(text=source_text)]))

    assert result.generation_status == "EXTRACTIVE_ONLY"
    assert result.generation_method == "DETERMINISTIC_EXTRACTIVE"
    assert result.evidence_count == 1
    assert result.excerpts[0].exact_text == source_text
    assert result.citations[0].page_number == 10
    assert result.citations[0].chunk_id == "chunk-001"
    assert "[C1]" in result.answer_text
    assert result.no_generated_clinical_claims is True


def test_no_evidence_returns_explicit_no_evidence_status():
    result = make_result([], retrieval_status="NO_EVIDENCE")
    answer = generate_answer(result)

    assert answer.generation_status == "NO_EVIDENCE"
    assert answer.evidence_count == 0
    assert answer.citations == []
    assert "cannot be assembled" in answer.answer_text


def test_pending_review_is_never_upgraded_and_adds_warning():
    item = make_item(status={"PENDING_REVIEW": 2})
    answer = generate_answer(make_result([item]))

    assert answer.excerpts[0].relationship_validation_status == {"PENDING_REVIEW": 2}
    assert any("PENDING_REVIEW" in warning for warning in answer.warnings)


def test_contextual_only_evidence_is_flagged():
    answer = generate_answer(
        make_result([make_item(evidence_type="CONTEXTUAL")], retrieval_status="PARTIAL")
    )

    assert answer.generation_status == "PARTIAL_EXTRACTIVE"
    assert any("Only CONTEXTUAL evidence" in warning for warning in answer.warnings)


def test_clarification_status_is_preserved():
    answer = generate_answer(
        make_result(
            [make_item()],
            retrieval_status="PARTIAL",
            clarification_required=True,
        )
    )

    assert answer.generation_status == "CLARIFICATION_REQUIRED"
    assert "Clarification is required" in answer.answer_text


def test_max_evidence_limits_returned_excerpts():
    items = [
        make_item(chunk_id=f"chunk-{i}", text=f"Verbatim source text {i}.")
        for i in range(1, 5)
    ]
    answer = generate_answer(make_result(items), max_evidence=2)

    assert answer.evidence_count == 2
    assert [c.chunk_id for c in answer.citations] == ["chunk-1", "chunk-2"]


@pytest.mark.parametrize("limit", [0, -1, True])
def test_invalid_max_evidence_is_rejected(limit):
    with pytest.raises(ValueError, match="max_evidence"):
        generate_answer(make_result([make_item()]), max_evidence=limit)
