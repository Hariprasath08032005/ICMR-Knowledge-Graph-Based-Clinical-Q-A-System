"""Tests for M12 — Clinical Question Understanding."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.graph.neo4j_client import check_neo4j_status_and_stats
from backend.app.main import create_app
from backend.app.qa.question_understanding import (
    MAX_QUESTION_LENGTH,
    QuestionValidationError,
    understand_question,
)


def test_empty_and_whitespace_question_rejection() -> None:
    """Empty, whitespace-only, and over-length questions are rejected cleanly."""
    with pytest.raises(QuestionValidationError):
        understand_question("")

    with pytest.raises(QuestionValidationError):
        understand_question("   \n\t  ")

    with pytest.raises(QuestionValidationError):
        understand_question("a" * (MAX_QUESTION_LENGTH + 1))


def test_disease_information_intent() -> None:
    """Disease overview question classifies as DISEASE_INFORMATION."""
    res = understand_question("What is atrial fibrillation?")
    assert res.intent == "DISEASE_INFORMATION"
    assert any(c.canonical_name == "Atrial Fibrillation" for c in res.detected_concepts)
    assert "Disease" in res.detected_entity_categories
    assert len(res.candidate_entity_ids) >= 1
    assert 0.0 <= res.confidence <= 1.0


def test_symptom_and_contraindication_intents() -> None:
    """Symptom and contraindication questions classify accurately."""
    sym = understand_question("What are the symptoms of acute aortic syndrome?")
    assert sym.intent == "SYMPTOM_LOOKUP"
    assert any(c.canonical_name == "Acute Aortic Syndrome" for c in sym.detected_concepts)

    contra = understand_question("When should steroids be avoided in paediatric abdominal tuberculosis?")
    assert contra.intent == "CONTRAINDICATION_LOOKUP"
    assert any(c.canonical_name == "Corticosteroids" for c in contra.detected_concepts)
    assert any(c.canonical_name == "Paediatric Abdominal Tuberculosis" for c in contra.detected_concepts)


def test_investigation_lookup_intent() -> None:
    """Investigation question classifies as INVESTIGATION_LOOKUP and extracts condition."""
    res = understand_question("What investigations are recommended for atrial fibrillation?")
    assert res.intent == "INVESTIGATION_LOOKUP"
    assert any(c.canonical_name == "Atrial Fibrillation" for c in res.detected_concepts)
    assert 0.5 <= res.confidence <= 1.0


def test_treatment_lookup_intent() -> None:
    """Treatment question classifies as TREATMENT_LOOKUP."""
    res = understand_question("What is the standard treatment for acne and rosacea?")
    assert res.intent == "TREATMENT_LOOKUP"
    assert any("Acne" in c.canonical_name for c in res.detected_concepts)


def test_medication_lookup_intent() -> None:
    """Medication question classifies as MEDICATION_LOOKUP."""
    res = understand_question("Which drugs are used in paediatric abdominal tuberculosis?")
    assert res.intent == "MEDICATION_LOOKUP"
    assert any(c.canonical_name == "Paediatric Abdominal Tuberculosis" for c in res.detected_concepts)


def test_referral_lookup_intent() -> None:
    """Referral question classifies as REFERRAL_LOOKUP."""
    res = understand_question("When to refer a patient with acute aortic syndrome?")
    assert res.intent == "REFERRAL_LOOKUP"
    assert any(c.canonical_name == "Acute Aortic Syndrome" for c in res.detected_concepts)


def test_workflow_lookup_intent() -> None:
    """STW / workflow question classifies as WORKFLOW_LOOKUP."""
    res = understand_question("Show the ICMR standard treatment workflow for atrial fibrillation.")
    assert res.intent == "WORKFLOW_LOOKUP"
    assert any(c.canonical_name == "Atrial Fibrillation" for c in res.detected_concepts)


def test_unclear_question_handling() -> None:
    """Unclear or non-clinical questions classify as UNSUPPORTED_OR_UNCLEAR with clarification."""
    res = understand_question("What should I do?")
    assert res.intent == "UNSUPPORTED_OR_UNCLEAR"
    assert res.clarification_required is True
    assert res.clarification_reason is not None
    assert 0.0 <= res.confidence <= 0.5


def test_clinical_concept_extraction_and_unconfirmed_flag() -> None:
    """Extracted concepts include normalized aliases, categories, IDs, and confirmed=False."""
    res = understand_question("Is CXR or ECG needed for shortness of breath in children?")
    names = {c.canonical_name for c in res.detected_concepts}
    assert "Chest X-Ray" in names
    assert "12-Lead ECG" in names
    assert "Dyspnea" in names
    assert "Children" in names
    assert res.population_context == "Children"
    assert all(c.confirmed is False for c in res.detected_concepts)
    assert len(res.candidate_entity_ids) >= 3


def test_preservation_of_original_question_and_meaning() -> None:
    """Original question string is preserved verbatim while whitespace is normalized."""
    raw = "  What   are  the   symptoms of\n  atrial fibrillation?  "
    res = understand_question(raw)
    assert res.original_question == raw
    assert res.normalized_question == "What are the symptoms of atrial fibrillation?"


def test_confidence_range_validation() -> None:
    """Confidence is always bounded between 0.0 and 1.0 across diverse queries."""
    for q in (
        "hello",
        "Atrial fibrillation",
        "What is the treatment for paediatric abdominal tuberculosis?",
        "What are the contraindications and referral criteria for hypertension?",
    ):
        res = understand_question(q)
        assert 0.0 <= res.confidence <= 1.0


def test_ambiguous_concept_handling() -> None:
    """Ambiguous umbrella terms or multi-condition queries trigger clarification_required."""
    umbrella = understand_question("What is the treatment for tuberculosis?")
    assert umbrella.clarification_required is True
    assert umbrella.clarification_reason is not None
    assert len(umbrella.candidate_entity_ids) >= 2

    multi = understand_question("Compare management of asthma and hypertension.")
    assert multi.clarification_required is True
    assert "Multiple clinical conditions" in (multi.clarification_reason or "")


def test_no_database_writes_during_m12(monkeypatch: pytest.MonkeyPatch) -> None:
    """M12 never opens a Neo4j driver or mutates graph counts."""
    def _fail_driver(*args, **kwargs):
        raise AssertionError("M12 must not call GraphDatabase.driver")

    monkeypatch.setattr("neo4j.GraphDatabase.driver", _fail_driver)
    res = understand_question("What investigations are needed for atrial fibrillation?")
    assert res.intent == "INVESTIGATION_LOOKUP"

    # Also verify live Neo4j counts remain identical when driver is unpatched
    monkeypatch.undo()
    settings = get_settings()
    if settings.is_neo4j_configured:
        _, stats_before = check_neo4j_status_and_stats(settings)
        understand_question("When to refer paediatric abdominal tuberculosis?")
        _, stats_after = check_neo4j_status_and_stats(settings)
        assert stats_before.node_count == stats_after.node_count
        assert stats_before.relationship_count == stats_after.relationship_count


def test_understand_api_endpoint() -> None:
    """POST /qa/understand returns structured M12 output and 422 on invalid input."""
    client = TestClient(create_app())
    ok = client.post(
        "/qa/understand",
        json={"question": "What is the treatment for atrial fibrillation?"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["intent"] == "TREATMENT_LOOKUP"
    assert len(body["candidate_entity_ids"]) >= 1

    bad = client.post("/qa/understand", json={"question": "   "})
    assert bad.status_code == 422
