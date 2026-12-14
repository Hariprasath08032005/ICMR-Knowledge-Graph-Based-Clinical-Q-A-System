"""M06 — Evidence-grounded Clinical Relationship Extraction."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict

from backend.app.ingestion.entity_extractor import (
    _CONTRAINDICATION_CUE_RE,
    _REFERRAL_SECTIONS,
    normalize_ligatures,
    normalize_section_key,
)
from backend.app.models.clinical_entity import (
    ClinicalEntity,
    ClinicalRelationship,
    RelationshipCategory,
)

_SYMPTOM_SECTIONS = {
    "SYMPTOMS",
    "SIGNS AND SYMPTOMS",
    "WHEN TO SUSPECT",
    "SUSPECT",
    "CLINICAL PRESENTATION",
    "CLINICAL FEATURES",
    "CLINICAL PRESENTATION AND COMPLICATIONS",
    "RED FLAGS",
    "RED FLAG SIGNS",
    "HISTORY",
}
_SIGN_SECTIONS = {
    "EXAMINATION",
    "EXAMINATION FINDINGS",
    "HISTORY AND EXAMINATION",
    "PHYSICAL EXAMINATION",
    "CLINICAL FEATURES",
    "CLINICAL PRESENTATION",
    "INDICATORS",
    "SIGNS AND SYMPTOMS",
}
_INVESTIGATION_SECTIONS = {
    "INVESTIGATIONS",
    "BASIC INVESTIGATIONS",
    "DESIRABLE INVESTIGATIONS",
    "OPTIONAL INVESTIGATIONS",
    "LABORATORY INVESTIGATIONS",
    "DIAGNOSIS",
    "DIAGNOSTIC IMAGING",
    "DIAGNOSTIC ALGORITHM",
}
_TREATMENT_SECTIONS = {
    "TREATMENT",
    "MANAGEMENT",
    "MEDICAL MANAGEMENT",
    "SURGICAL MANAGEMENT",
    "PHARMACOLOGICAL TREATMENT",
    "NON-PHARMACOLOGICAL TREATMENT",
    "GENERAL MEASURES",
    "SUPPORTIVE CARE",
}

_STEP_NUM_RE = re.compile(r"^\s*(?:step\s+)?(\d+)[.):\-\s]+", re.IGNORECASE)
_SYMPTOM_PHRASE_RE = re.compile(
    r"\b(?:presents?\s+with|symptoms?\s+include|clinical\s+features?|manifesting\s+with)\b",
    re.IGNORECASE,
)
_INVESTIGATION_PHRASE_RE = re.compile(
    r"\b(?:investigat|confirm\s+diagnosis|diagnostic\s+work\s*up|evaluate\s+with|order\s+)\b",
    re.IGNORECASE,
)
_TREATMENT_PHRASE_RE = re.compile(
    r"\b(?:treat(?:ed|ment)?\s+with|start\s+|administer|give\s+|initiate|first[- ]line|therapy\s+with)\b",
    re.IGNORECASE,
)
_POPULATION_PHRASE_RE = re.compile(
    r"\b(?:in\s+(?:children|paediatric|pediatric|adults|elderly|neonates|infants|pregnancy|pregnant)|for\s+(?:children|adults|paediatric))\b",
    re.IGNORECASE,
)
_SETTING_PHRASE_RE = re.compile(
    r"\b(?:at\s+(?:phc|chc|primary|secondary|tertiary)|in\s+(?:icu|picu|nicu|opd|emergency)|level\s+of\s+care)\b",
    re.IGNORECASE,
)


def make_deterministic_relationship_id(
    source_entity_id: str,
    relationship_type: str,
    target_entity_id: str,
    source_chunk_id: str,
) -> str:
    """Create a deterministic, repeatable relationship ID."""
    digest = hashlib.sha256(
        f"{source_entity_id}|{relationship_type}|{target_entity_id}|{source_chunk_id}".encode(
            "utf-8"
        )
    ).hexdigest()[:14]
    return f"rel_{relationship_type.lower()}_{digest}"


def extract_relationships_from_entities(
    entities: list[ClinicalEntity],
) -> list[ClinicalRelationship]:
    """
    Extract evidence-grounded relationships from extracted entities.

    Does NOT create relationships from arbitrary chunk co-occurrence.
    Every edge requires explicit STW page/workflow anchoring plus section or phrase support.
    """
    by_doc_page: dict[tuple[str, int], list[ClinicalEntity]] = defaultdict(list)
    by_chunk: dict[str, list[ClinicalEntity]] = defaultdict(list)

    for ent in entities:
        by_doc_page[(ent.source_document_id, ent.source_page)].append(ent)
        by_chunk[ent.source_chunk_id].append(ent)

    relationships: list[ClinicalRelationship] = []
    seen_rel_keys: set[tuple[str, str, str, str]] = set()

    def add_rel(
        source_ent: ClinicalEntity,
        target_ent: ClinicalEntity,
        rel_type: RelationshipCategory,
        supporting_ent: ClinicalEntity,
        method: str,
        confidence: float,
    ) -> None:
        if source_ent.entity_id == target_ent.entity_id:
            return
        dedup_key = (
            source_ent.entity_id,
            rel_type,
            target_ent.entity_id,
            supporting_ent.source_chunk_id,
        )
        if dedup_key in seen_rel_keys:
            return
        seen_rel_keys.add(dedup_key)
        rel_id = make_deterministic_relationship_id(
            source_entity_id=source_ent.entity_id,
            relationship_type=rel_type,
            target_entity_id=target_ent.entity_id,
            source_chunk_id=supporting_ent.source_chunk_id,
        )
        relationships.append(
            ClinicalRelationship(
                relationship_id=rel_id,
                source_entity_id=source_ent.entity_id,
                target_entity_id=target_ent.entity_id,
                relationship_type=rel_type,
                source_document_id=supporting_ent.source_document_id,
                source_filename=supporting_ent.source_filename,
                source_page=supporting_ent.source_page,
                source_section=supporting_ent.source_section,
                source_chunk_id=supporting_ent.source_chunk_id,
                supporting_text=supporting_ent.supporting_text,
                extraction_method=method,
                confidence=round(confidence, 3),
                validation_status="PENDING_REVIEW",
            )
        )

    # 1. Page-anchored STW Condition / Workflow relationships (section- & phrase-verified)
    for (doc_id, page_no), page_entities in by_doc_page.items():
        primary_workflows = [
            e
            for e in page_entities
            if e.entity_type == "Workflow" and e.extraction_method == "stw_workflow_header"
        ]
        primary_conditions = [
            e
            for e in page_entities
            if e.entity_type in {"Condition", "Disease"}
            and e.extraction_method == "stw_heading_pattern"
        ]

        if not primary_workflows and not primary_conditions:
            continue

        anchor_workflow = primary_workflows[0] if primary_workflows else None
        anchor_condition = primary_conditions[0] if primary_conditions else None

        for ent in page_entities:
            sec_key = normalize_section_key(ent.source_section)
            norm_support = normalize_ligatures(ent.supporting_text)
            is_negated = bool(_CONTRAINDICATION_CUE_RE.search(norm_support))

            # Workflow -> HAS_WORKFLOW_STEP -> WorkflowStep
            if ent.entity_type == "WorkflowStep" and anchor_workflow is not None:
                add_rel(
                    anchor_workflow,
                    ent,
                    "HAS_WORKFLOW_STEP",
                    ent,
                    method="stw_page_workflow_step",
                    confidence=min(anchor_workflow.confidence, ent.confidence),
                )

            if anchor_condition is None:
                continue

            # Condition/Disease -> HAS_SYMPTOM -> Symptom
            if ent.entity_type == "Symptom":
                if sec_key in _SYMPTOM_SECTIONS or _SYMPTOM_PHRASE_RE.search(norm_support):
                    add_rel(
                        anchor_condition,
                        ent,
                        "HAS_SYMPTOM",
                        ent,
                        method="section_context_symptom",
                        confidence=min(anchor_condition.confidence, ent.confidence),
                    )

            # Condition/Disease -> HAS_CLINICAL_SIGN -> ClinicalSign
            elif ent.entity_type == "ClinicalSign":
                if sec_key in _SIGN_SECTIONS:
                    add_rel(
                        anchor_condition,
                        ent,
                        "HAS_CLINICAL_SIGN",
                        ent,
                        method="section_context_sign",
                        confidence=min(anchor_condition.confidence, ent.confidence),
                    )

            # Condition/Disease -> REQUIRES_INVESTIGATION -> Investigation/Lab/Imaging
            elif ent.entity_type in {"Investigation", "LaboratoryTest", "ImagingStudy"}:
                if (
                    sec_key in _INVESTIGATION_SECTIONS
                    or "IMAGING" in sec_key
                    or _INVESTIGATION_PHRASE_RE.search(norm_support)
                ) and not is_negated:
                    add_rel(
                        anchor_condition,
                        ent,
                        "REQUIRES_INVESTIGATION",
                        ent,
                        method="section_context_investigation",
                        confidence=min(anchor_condition.confidence, ent.confidence),
                    )

            # Condition/Disease -> HAS_TREATMENT -> Medication/Treatment (exclude negated lines)
            elif ent.entity_type in {"Medication", "Treatment"}:
                if (
                    sec_key in _TREATMENT_SECTIONS or _TREATMENT_PHRASE_RE.search(norm_support)
                ) and not is_negated:
                    add_rel(
                        anchor_condition,
                        ent,
                        "HAS_TREATMENT",
                        ent,
                        method="section_context_treatment",
                        confidence=min(anchor_condition.confidence, ent.confidence),
                    )

            # Condition/Disease -> HAS_PROCEDURE -> Procedure (exclude negated lines)
            elif ent.entity_type == "Procedure":
                if (
                    sec_key in _TREATMENT_SECTIONS or _TREATMENT_PHRASE_RE.search(norm_support)
                ) and not is_negated:
                    add_rel(
                        anchor_condition,
                        ent,
                        "HAS_PROCEDURE",
                        ent,
                        method="section_context_procedure",
                        confidence=min(anchor_condition.confidence, ent.confidence),
                    )

            # Condition/Disease -> HAS_CONTRAINDICATION -> Contraindication
            elif ent.entity_type == "Contraindication":
                add_rel(
                    anchor_condition,
                    ent,
                    "HAS_CONTRAINDICATION",
                    ent,
                    method="explicit_contraindication_cue",
                    confidence=min(anchor_condition.confidence, ent.confidence),
                )

            # Condition/Disease -> REQUIRES_REFERRAL -> Referral
            elif ent.entity_type == "Referral":
                if sec_key in _REFERRAL_SECTIONS or "refer" in norm_support.lower():
                    add_rel(
                        anchor_condition,
                        ent,
                        "REQUIRES_REFERRAL",
                        ent,
                        method="explicit_referral_cue",
                        confidence=min(anchor_condition.confidence, ent.confidence),
                    )

            # Condition/Workflow -> APPLIES_TO_POPULATION -> PatientPopulation
            elif ent.entity_type == "PatientPopulation":
                if (
                    ent.canonical_name.lower() in anchor_condition.canonical_name.lower()
                    or _POPULATION_PHRASE_RE.search(norm_support)
                ):
                    target_host = anchor_workflow or anchor_condition
                    add_rel(
                        target_host,
                        ent,
                        "APPLIES_TO_POPULATION",
                        ent,
                        method="explicit_population_scope",
                        confidence=0.84,
                    )

            # Condition/Workflow -> APPLIES_IN_CARE_SETTING -> CareSetting
            elif ent.entity_type == "CareSetting":
                if _SETTING_PHRASE_RE.search(norm_support) or sec_key in {
                    "PRIMARY LEVEL",
                    "SECONDARY LEVEL",
                    "TERTIARY LEVEL",
                }:
                    target_host = anchor_workflow or anchor_condition
                    add_rel(
                        target_host,
                        ent,
                        "APPLIES_IN_CARE_SETTING",
                        ent,
                        method="explicit_care_setting_scope",
                        confidence=0.84,
                    )

    # 2. Explicit sequential workflow order ONLY when explicit step numbers (1 -> 2 -> 3) appear in same chunk
    for chunk_id, chunk_entities in by_chunk.items():
        numbered_steps: list[tuple[int, ClinicalEntity]] = []
        for ent in chunk_entities:
            if ent.entity_type != "WorkflowStep":
                continue
            m = _STEP_NUM_RE.match(ent.source_surface_form)
            if m:
                numbered_steps.append((int(m.group(1)), ent))

        if len(numbered_steps) >= 2:
            numbered_steps.sort(key=lambda pair: pair[0])
            for (n1, s1), (n2, s2) in zip(numbered_steps, numbered_steps[1:]):
                if n2 == n1 + 1:
                    add_rel(
                        s1,
                        s2,
                        "NEXT_WORKFLOW_STEP",
                        s2,
                        method="explicit_numbered_step_sequence",
                        confidence=0.88,
                    )

    return relationships
