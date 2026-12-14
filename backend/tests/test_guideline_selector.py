"""Tests for M13 — Clinical Guideline Selection."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.graph.neo4j_client import check_neo4j_status_and_stats
from backend.app.main import create_app
from backend.app.qa.guideline_selector import (
    GuidelineSelectionDatabaseError,
    GuidelineSelectionResult,
    select_guidelines,
)
from backend.app.qa.question_understanding import (
    DetectedConcept,
    QuestionUnderstandingResult,
    understand_question,
)


class _MockReadSession:
    def __init__(self, rows: list[dict[str, Any]], capture: dict[str, Any]) -> None:
        self._rows = rows
        self._capture = capture

    def __enter__(self) -> "_MockReadSession":
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def execute_read(self, fn):
        class _Tx:
            def __init__(self, rows: list[dict[str, Any]], capture: dict[str, Any]) -> None:
                self._rows = rows
                self._capture = capture

            def run(self, query: str, **params: Any):
                self._capture["queries"].append(query)
                self._capture["params"] = params

                class _Res:
                    def __init__(self, r):
                        self._r = r

                    def data(self):
                        return self._r

                return _Res(self._rows)

        return fn(_Tx(self._rows, self._capture))

    def execute_write(self, *args, **kwargs):
        raise AssertionError("M13 must NEVER invoke execute_write")


class _MockDriver:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.capture: dict[str, Any] = {"queries": [], "params": {}}

    def verify_connectivity(self) -> None:
        return None

    def session(self, database: str = "neo4j") -> _MockReadSession:
        return _MockReadSession(self.rows, self.capture)

    def close(self) -> None:
        return None


def _mock_row(
    entity_id: str,
    entity_name: str,
    entity_category: str = "Disease",
    doc_id: str = "stw_manual_v1",
    filename: str = "STW_Manual_v1.pdf",
    doc_title: str = "",
    page: int = 10,
    wf_id: str | None = "workflow_stw_atrial_fibrillation_fdc16d190d",
    wf_name: str | None = "STW: Atrial Fibrillation",
    entity_rels: list[dict[str, Any]] | None = None,
    workflow_rels: list[dict[str, Any]] | None = None,
    doc_specialties: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "entity_id": entity_id,
        "entity_name": entity_name,
        "entity_category": entity_category,
        "entity_key": entity_name.lower(),
        "entity_page": page,
        "document_id": doc_id,
        "filename": filename,
        "document_title": doc_title,
        "chunk_pages": [page],
        "workflow_id": wf_id,
        "workflow_name": wf_name,
        "workflow_page": page if wf_id else None,
        "entity_rels": entity_rels or [],
        "workflow_rels": workflow_rels or [],
        "doc_specialties": doc_specialties or [],
    }


def test_exact_disease_to_workflow_and_entity_id_match_live() -> None:
    """Live Neo4j test: exact disease & entity ID selects Atrial Fibrillation STW."""
    settings = get_settings()
    if not settings.is_neo4j_configured:
        pytest.fail("Neo4j must be configured for live M13 test")

    parsed = understand_question("What investigations are recommended for atrial fibrillation?")
    res = select_guidelines(parsed, settings=settings)

    assert res.selection_status in {"SELECTED", "MULTIPLE_CANDIDATES"}
    assert len(res.selected_guidelines) >= 1
    top = res.selected_guidelines[0]
    assert top.document_id == "stw_manual_v1"
    assert top.filename == "STW_Manual_v1.pdf"
    assert top.workflow_id == "workflow_stw_atrial_fibrillation_fdc16d190d"
    assert top.workflow_name == "STW: Atrial Fibrillation"
    assert "disease_atrial_fibrillation_51a196f3f6" in top.matched_entity_ids
    assert 10 in top.source_pages
    assert top.relevance_score >= 0.70


def test_specialty_match() -> None:
    """Specialty concept boosts matching document specialty cleanly."""
    parsed = QuestionUnderstandingResult(
        original_question="Show dermatology workflows",
        normalized_question="Show dermatology workflows",
        intent="WORKFLOW_LOOKUP",
        detected_concepts=[
            DetectedConcept(
                surface_form="dermatology",
                canonical_name="Dermatology",
                entity_type="ClinicalSpecialty",
                entity_id="clinicalspecialty_dermatology_3ffabf5119",
                match_type="registry_canonical_match",
                confidence=0.9,
            )
        ],
        detected_entity_categories=["ClinicalSpecialty"],
        candidate_entity_ids=["clinicalspecialty_dermatology_3ffabf5119"],
        confidence=0.88,
    )
    driver = _MockDriver(
        [
            _mock_row(
                entity_id="clinicalspecialty_dermatology_3ffabf5119",
                entity_name="Dermatology",
                entity_category="ClinicalSpecialty",
                doc_id="stw_vol_3_2022",
                filename="STW_Vol_3_2022.pdf",
                doc_title="Standard Treatment Workflows of India, Vol. 3, 2022",
                page=8,
                wf_id="workflow_stw_acne_and_rosacea_111",
                wf_name="STW: Acne And Rosacea",
                workflow_rels=[{"type": "HAS_WORKFLOW_STEP", "status": "VALIDATED", "target_cat": "WorkflowStep", "target_name": "Step"}],
                doc_specialties=["dermatology"],
            )
        ]
    )
    res = select_guidelines(parsed, driver=driver, settings=Settings(neo4j_database="icmr-clinical-graph"))
    assert len(res.selected_guidelines) == 1
    assert res.selected_guidelines[0].score_breakdown["specialty_match"] > 0
    assert any("specialty" in r.lower() for r in res.selected_guidelines[0].matching_reasons)


def test_multiple_candidate_guidelines_and_ambiguous_umbrella_live() -> None:
    """Ambiguous umbrella 'tuberculosis' returns multiple candidates and preserves clarification."""
    settings = get_settings()
    parsed = understand_question("What is the treatment for tuberculosis?")
    res = select_guidelines(parsed, settings=settings, top_k=5)

    assert res.clarification_required is True
    assert res.selection_status == "CLARIFICATION_REQUIRED"
    assert len(res.selected_guidelines) >= 2


def test_unmatched_clinical_question() -> None:
    """Unclear or concept-free question returns NO_MATCH with no selected guidelines."""
    parsed = understand_question("What should I do?")
    res = select_guidelines(parsed, driver=_MockDriver([]), settings=Settings())
    assert res.selection_status == "NO_MATCH"
    assert res.selected_guidelines == []
    assert res.clarification_required is True


def test_population_compatibility_and_conflict_exclusion_live() -> None:
    """Paediatric query selects Paediatric Abdominal TB and excludes Adult Abdominal TB."""
    settings = get_settings()
    parsed = understand_question("What is the treatment for abdominal tuberculosis in children?")
    res = select_guidelines(parsed, settings=settings)

    assert len(res.selected_guidelines) >= 1
    assert any(
        "paediatric" in (g.workflow_name or "").lower()
        for g in res.selected_guidelines
    )
    assert all(
        "adult" not in (g.workflow_name or "").lower()
        for g in res.selected_guidelines
    )
    assert any("conflict" in msg.lower() for msg in res.excluded_conflicts)


def test_care_setting_compatibility_and_conflict() -> None:
    """Care setting match scores higher while conflicting care setting is excluded."""
    parsed = QuestionUnderstandingResult(
        original_question="Management of severe condition at PHC",
        normalized_question="Management of severe condition at PHC",
        intent="TREATMENT_LOOKUP",
        detected_concepts=[
            DetectedConcept(
                surface_form="condition",
                canonical_name="Test Condition",
                entity_type="Condition",
                entity_id="cond_1",
                match_type="registry_canonical_match",
                confidence=0.9,
            )
        ],
        detected_entity_categories=["Condition"],
        candidate_entity_ids=["cond_1"],
        care_setting_context="Primary Health Centre",
        confidence=0.9,
    )
    driver = _MockDriver(
        [
            _mock_row(
                entity_id="cond_1",
                entity_name="Test Condition",
                entity_category="Condition",
                doc_id="doc_phc",
                filename="phc.pdf",
                wf_id="wf_phc",
                wf_name="STW: Test Condition",
                workflow_rels=[
                    {"type": "APPLIES_IN_CARE_SETTING", "status": "PENDING_REVIEW", "target_cat": "CareSetting", "target_name": "Primary Health Centre"},
                    {"type": "HAS_TREATMENT", "status": "PENDING_REVIEW", "target_cat": "Medication", "target_name": "ORS"},
                ],
            ),
            _mock_row(
                entity_id="cond_1",
                entity_name="Test Condition",
                entity_category="Condition",
                doc_id="doc_tert",
                filename="tert.pdf",
                wf_id="wf_tert",
                wf_name="STW: Test Condition Tertiary",
                workflow_rels=[
                    {"type": "APPLIES_IN_CARE_SETTING", "status": "PENDING_REVIEW", "target_cat": "CareSetting", "target_name": "Tertiary Care"},
                ],
            ),
        ]
    )
    res = select_guidelines(parsed, driver=driver, settings=Settings())
    assert len(res.selected_guidelines) == 1
    assert res.selected_guidelines[0].document_id == "doc_phc"
    assert res.selected_guidelines[0].care_setting_compatibility == "MATCH"
    assert len(res.excluded_conflicts) == 1


def test_intent_compatibility_and_ranking_order() -> None:
    """Direct entity + workflow + intent match strictly outranks weaker partial match."""
    parsed = QuestionUnderstandingResult(
        original_question="What investigations for atrial fibrillation?",
        normalized_question="What investigations for atrial fibrillation?",
        intent="INVESTIGATION_LOOKUP",
        detected_concepts=[
            DetectedConcept(
                surface_form="atrial fibrillation",
                canonical_name="Atrial Fibrillation",
                entity_type="Disease",
                entity_id="eid_direct",
                match_type="registry_canonical_match",
                confidence=0.9,
            )
        ],
        detected_entity_categories=["Disease"],
        candidate_entity_ids=["eid_direct", "eid_related"],
        confidence=0.9,
    )
    driver = _MockDriver(
        [
            _mock_row(
                entity_id="eid_related",
                entity_name="Related Condition",
                doc_id="doc_weak",
                filename="weak.pdf",
                wf_id="wf_rel",
                wf_name="STW: Related Condition",
                entity_rels=[],
            ),
            _mock_row(
                entity_id="eid_direct",
                entity_name="Atrial Fibrillation",
                doc_id="doc_strong",
                filename="strong.pdf",
                wf_id="wf_af",
                wf_name="STW: Atrial Fibrillation",
                entity_rels=[
                    {"type": "REQUIRES_INVESTIGATION", "status": "PENDING_REVIEW", "target_cat": "Investigation", "target_name": "12-Lead ECG"}
                ],
                workflow_rels=[
                    {"type": "HAS_WORKFLOW_STEP", "status": "VALIDATED", "target_cat": "WorkflowStep", "target_name": "Step 1"}
                ],
            ),
        ]
    )
    res = select_guidelines(parsed, driver=driver, settings=Settings())
    assert len(res.selected_guidelines) == 2
    assert res.selected_guidelines[0].document_id == "doc_strong"
    assert res.selected_guidelines[0].relevance_score > res.selected_guidelines[1].relevance_score
    assert res.selected_guidelines[0].score_breakdown["intent_compatibility"] > 0


def test_no_fabricated_metadata_and_pending_review_safeguards() -> None:
    """Empty PDF title stays empty (not fabricated) and PENDING_REVIEW counts are preserved."""
    settings = get_settings()
    parsed = understand_question("What are the symptoms of atrial fibrillation?")
    res = select_guidelines(parsed, settings=settings)

    top = res.selected_guidelines[0]
    assert top.document_id == "stw_manual_v1"
    assert top.document_title == ""  # actual PDF metadata is empty
    assert top.pending_review_relationship_count > 0
    assert any("PENDING_REVIEW" in lim for lim in res.selection_limitations)


def test_database_unavailable_handling() -> None:
    """Unconfigured Neo4j raises GuidelineSelectionDatabaseError cleanly."""
    parsed = understand_question("What is atrial fibrillation?")
    with pytest.raises(GuidelineSelectionDatabaseError, match="not configured"):
        select_guidelines(parsed, settings=Settings())


def test_no_database_mutations_during_m13() -> None:
    """Running M13 against live Neo4j leaves node and relationship counts untouched."""
    settings = get_settings()
    _, before = check_neo4j_status_and_stats(settings)
    parsed = understand_question("When to refer paediatric abdominal tuberculosis?")
    res = select_guidelines(parsed, settings=settings)
    assert len(res.selected_guidelines) >= 1
    _, after = check_neo4j_status_and_stats(settings)
    assert before.node_count == after.node_count
    assert before.relationship_count == after.relationship_count


def test_select_guidelines_api_endpoint_success_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    """POST /qa/select-guidelines handles raw questions, M12 inputs, 422s, and 503 DB errors."""
    client = TestClient(create_app())

    ok_raw = client.post(
        "/qa/select-guidelines",
        json={"question": "What is the treatment for acute aortic syndrome?"},
    )
    assert ok_raw.status_code == 200
    body = ok_raw.json()
    assert len(body["selected_guidelines"]) >= 1
    assert body["selected_guidelines"][0]["document_id"] == "stw_vol_4_2024"

    parsed = understand_question("What investigations are needed for atrial fibrillation?")
    ok_parsed = client.post(
        "/qa/select-guidelines",
        json={"parsed_question": parsed.model_dump(mode="json")},
    )
    assert ok_parsed.status_code == 200
    assert ok_parsed.json()["selected_guidelines"][0]["document_id"] == "stw_manual_v1"

    bad_empty = client.post("/qa/select-guidelines", json={})
    assert bad_empty.status_code == 422

    bad_q = client.post("/qa/select-guidelines", json={"question": "   "})
    assert bad_q.status_code == 422

    def _raise_db(*args, **kwargs):
        raise GuidelineSelectionDatabaseError("Neo4j unreachable")

    monkeypatch.setattr("backend.app.api.routes.select_guidelines", _raise_db)
    db_err = client.post(
        "/qa/select-guidelines",
        json={"question": "What is atrial fibrillation?"},
    )
    assert db_err.status_code == 503
