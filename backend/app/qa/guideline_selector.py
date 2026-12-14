"""M13 — Deterministic Neo4j-Backed Clinical Guideline Selection."""

from __future__ import annotations

import re
from typing import Any, Literal

from neo4j import Driver, GraphDatabase
from neo4j.exceptions import Neo4jError
from pydantic import BaseModel, Field

from backend.app.core.config import Settings, get_settings
from backend.app.qa.question_understanding import (
    QuestionUnderstandingResult,
    _EDUCATIONAL_NOTICE,
)

# Transparent deterministic ranking weights (sum of positive components = 1.00)
RANKING_WEIGHTS: dict[str, float] = {
    "exact_entity_match": 0.35,
    "workflow_match": 0.25,
    "intent_compatibility": 0.15,
    "specialty_match": 0.10,
    "population_compatibility": 0.10,
    "care_setting_compatibility": 0.05,
}

MIN_SELECTION_SCORE = 0.25

_INTENT_TO_REL_TYPES: dict[str, set[str]] = {
    "SYMPTOM_LOOKUP": {"HAS_SYMPTOM", "HAS_CLINICAL_SIGN"},
    "INVESTIGATION_LOOKUP": {"REQUIRES_INVESTIGATION"},
    "TREATMENT_LOOKUP": {"HAS_TREATMENT", "HAS_PROCEDURE", "HAS_WORKFLOW_STEP"},
    "MEDICATION_LOOKUP": {"HAS_TREATMENT"},
    "CONTRAINDICATION_LOOKUP": {"HAS_CONTRAINDICATION"},
    "REFERRAL_LOOKUP": {"REQUIRES_REFERRAL"},
    "WORKFLOW_LOOKUP": {"HAS_WORKFLOW_STEP", "NEXT_WORKFLOW_STEP"},
    "DISEASE_INFORMATION": {
        "HAS_SYMPTOM",
        "HAS_CLINICAL_SIGN",
        "REQUIRES_INVESTIGATION",
        "HAS_TREATMENT",
        "HAS_WORKFLOW_STEP",
    },
    "GENERAL_CLINICAL_QUERY": {
        "HAS_SYMPTOM",
        "REQUIRES_INVESTIGATION",
        "HAS_TREATMENT",
        "HAS_WORKFLOW_STEP",
        "REQUIRES_REFERRAL",
    },
}

_PAEDIATRIC_TERMS = {"paediatric", "pediatric", "children", "child", "neonates", "newborns", "infants"}
_ADULT_TERMS = {"adult", "adults"}


class GuidelineSelectionDatabaseError(RuntimeError):
    """Raised when Neo4j is unconfigured or unreachable during guideline selection."""


class SelectedGuideline(BaseModel):
    """Ranked ICMR STW guideline candidate backed by Neo4j provenance."""

    document_id: str
    filename: str
    document_title: str
    workflow_id: str | None = None
    workflow_name: str | None = None
    source_pages: list[int] = Field(default_factory=list)
    matched_entity_ids: list[str] = Field(default_factory=list)
    matching_reasons: list[str] = Field(default_factory=list)
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    relevance_score: float = Field(ge=0.0, le=1.0)
    population_compatibility: Literal["MATCH", "UNSPECIFIED", "CONFLICT"] = "UNSPECIFIED"
    care_setting_compatibility: Literal["MATCH", "UNSPECIFIED", "CONFLICT"] = "UNSPECIFIED"
    validated_relationship_count: int = 0
    pending_review_relationship_count: int = 0


class GuidelineSelectionResult(BaseModel):
    """Structured M13 output selecting relevant ICMR guidelines without generating answers."""

    original_question: str
    normalized_question: str
    intent: str
    selected_guidelines: list[SelectedGuideline] = Field(default_factory=list)
    excluded_conflicts: list[str] = Field(default_factory=list)
    selection_status: Literal[
        "SELECTED",
        "MULTIPLE_CANDIDATES",
        "CLARIFICATION_REQUIRED",
        "NO_MATCH",
    ]
    clarification_required: bool = False
    clarification_reason: str | None = None
    selection_limitations: list[str] = Field(default_factory=list)
    safety_notice: str = _EDUCATIONAL_NOTICE


def _normalize_pop_group(text: str | None) -> str | None:
    if not text:
        return None
    low = text.lower()
    if any(t in low for t in _PAEDIATRIC_TERMS):
        return "PAEDIATRIC"
    if any(t in low for t in _ADULT_TERMS):
        return "ADULT"
    if "pregnan" in low:
        return "PREGNANCY"
    return low.strip().upper()


def _fetch_candidate_records(
    driver: Driver,
    database: str,
    entity_ids: list[str],
    concept_keys: list[str],
) -> list[dict[str, Any]]:
    """
    Read-only Neo4j query retrieving candidate ClinicalEntities, Workflows, Documents,
    linked relationship statuses, populations, care settings, and specialties.
    """
    cypher = """
    MATCH (e:ClinicalEntity)
    WHERE e.entity_id IN $entity_ids
       OR (
           e.entity_category IN ['Disease', 'Condition', 'Workflow', 'ClinicalSpecialty']
           AND e.normalized_key IN $concept_keys
       )
    OPTIONAL MATCH (c:Chunk)-[:MENTIONS]->(e)
    OPTIONAL MATCH (d:Document)-[:HAS_CHUNK]->(c)
    WITH e,
         coalesce(d.document_id, e.source_document_id) AS doc_id,
         coalesce(d.filename, e.source_filename) AS doc_filename,
         coalesce(d.title, '') AS doc_title,
         collect(DISTINCT c.page_start) AS chunk_pages
    OPTIONAL MATCH (w:ClinicalEntity {
        entity_category: 'Workflow',
        source_document_id: doc_id,
        source_page: e.source_page
    })
    WITH e, doc_id, doc_filename, doc_title, chunk_pages,
         CASE WHEN e.entity_category = 'Workflow' THEN e ELSE w END AS wf
    OPTIONAL MATCH (e)-[rel_e]->(tgt_e:ClinicalEntity)
    WHERE rel_e.relationship_id IS NOT NULL
    WITH e, doc_id, doc_filename, doc_title, chunk_pages, wf,
         collect(DISTINCT {
             type: type(rel_e),
             status: coalesce(rel_e.validation_status, 'PENDING_REVIEW'),
             target_cat: tgt_e.entity_category,
             target_name: tgt_e.canonical_name
         }) AS e_rels
    OPTIONAL MATCH (wf)-[rel_w]->(tgt_w:ClinicalEntity)
    WHERE wf IS NOT NULL AND rel_w.relationship_id IS NOT NULL
    WITH e, doc_id, doc_filename, doc_title, chunk_pages, wf, e_rels,
         collect(DISTINCT {
             type: type(rel_w),
             status: coalesce(rel_w.validation_status, 'PENDING_REVIEW'),
             target_cat: tgt_w.entity_category,
             target_name: tgt_w.canonical_name
         }) AS wf_rels
    OPTIONAL MATCH (sp:ClinicalEntity {entity_category: 'ClinicalSpecialty', source_document_id: doc_id})
    RETURN e.entity_id AS entity_id,
           e.canonical_name AS entity_name,
           e.entity_category AS entity_category,
           e.normalized_key AS entity_key,
           e.source_page AS entity_page,
           doc_id AS document_id,
           doc_filename AS filename,
           doc_title AS document_title,
           chunk_pages AS chunk_pages,
           wf.entity_id AS workflow_id,
           wf.canonical_name AS workflow_name,
           wf.source_page AS workflow_page,
           e_rels AS entity_rels,
           wf_rels AS workflow_rels,
           collect(DISTINCT sp.normalized_key) AS doc_specialties
    """
    with driver.session(database=database) as session:
        return session.execute_read(
            lambda tx: tx.run(
                cypher,
                entity_ids=entity_ids,
                concept_keys=concept_keys,
            ).data()
        )


def _evaluate_population_compatibility(
    question_pop: str | None,
    workflow_name: str | None,
    entity_name: str | None,
    rels: list[dict[str, Any]],
) -> Literal["MATCH", "UNSPECIFIED", "CONFLICT"]:
    if not question_pop:
        return "UNSPECIFIED"

    q_group = _normalize_pop_group(question_pop)
    cand_groups: set[str] = set()
    for text in (workflow_name, entity_name):
        g = _normalize_pop_group(text)
        if g:
            cand_groups.add(g)
    for rel in rels:
        if rel.get("type") == "APPLIES_TO_POPULATION" or rel.get("target_cat") == "PatientPopulation":
            g = _normalize_pop_group(rel.get("target_name"))
            if g:
                cand_groups.add(g)

    if not cand_groups:
        return "UNSPECIFIED"
    if q_group in cand_groups:
        return "MATCH"
    # Explicit conflict between mutually exclusive Paediatric vs Adult STWs
    if q_group in {"PAEDIATRIC", "ADULT"} and (
        {"PAEDIATRIC", "ADULT"} & cand_groups
    ):
        return "CONFLICT"
    return "UNSPECIFIED"


def _evaluate_setting_compatibility(
    question_setting: str | None,
    rels: list[dict[str, Any]],
) -> Literal["MATCH", "UNSPECIFIED", "CONFLICT"]:
    if not question_setting:
        return "UNSPECIFIED"
    q_low = question_setting.lower()
    settings_found = [
        str(rel.get("target_name", "")).lower()
        for rel in rels
        if rel.get("type") == "APPLIES_IN_CARE_SETTING" or rel.get("target_cat") == "CareSetting"
    ]
    if not settings_found:
        return "UNSPECIFIED"
    if any(q_low in s or s in q_low for s in settings_found):
        return "MATCH"
    # Flag explicit care-level mismatch (e.g. PHC vs Tertiary)
    tiers = {"primary", "secondary", "tertiary"}
    q_tiers = {t for t in tiers if t in q_low}
    s_tiers = {t for s in settings_found for t in tiers if t in s}
    if q_tiers and s_tiers and not (q_tiers & s_tiers):
        return "CONFLICT"
    return "UNSPECIFIED"


def select_guidelines(
    parsed_question: QuestionUnderstandingResult,
    driver: Driver | None = None,
    settings: Settings | None = None,
    top_k: int = 5,
) -> GuidelineSelectionResult:
    """
    Select and rank ICMR STW documents and workflows from Neo4j using M12 output.

    Does NOT generate clinical answers and NEVER modifies Neo4j data.
    """
    if parsed_question.intent == "UNSUPPORTED_OR_UNCLEAR" or not parsed_question.detected_concepts:
        return GuidelineSelectionResult(
            original_question=parsed_question.original_question,
            normalized_question=parsed_question.normalized_question,
            intent=parsed_question.intent,
            selected_guidelines=[],
            selection_status="NO_MATCH",
            clarification_required=True,
            clarification_reason=(
                parsed_question.clarification_reason
                or "No indexed clinical concepts were identified for guideline selection."
            ),
            selection_limitations=[
                "Selection skipped or returned no match because the question lacks clear clinical concepts."
            ],
        )

    eff_settings = settings or get_settings()
    owns_driver = driver is None
    if driver is None:
        if not eff_settings.is_neo4j_configured:
            raise GuidelineSelectionDatabaseError(
                "Neo4j is not configured: missing "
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

    concept_keys = list(
        dict.fromkeys(c.canonical_name.lower() for c in parsed_question.detected_concepts)
    )
    entity_ids = list(parsed_question.candidate_entity_ids)

    try:
        driver.verify_connectivity()
        rows = _fetch_candidate_records(
            driver=driver,
            database=eff_settings.neo4j_database,
            entity_ids=entity_ids,
            concept_keys=concept_keys,
        )
    except (Neo4jError, OSError, ValueError) as exc:
        raise GuidelineSelectionDatabaseError(
            f"Neo4j query failed during guideline selection: {type(exc).__name__}"
        ) from exc
    finally:
        if owns_driver and driver is not None:
            driver.close()

    # Group raw Neo4j rows by (document_id, workflow_id or entity_id)
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    primary_concept_names = {
        c.canonical_name.lower()
        for c in parsed_question.detected_concepts
        if c.entity_type in {"Disease", "Condition"}
    }
    specialty_names = {
        c.canonical_name.lower()
        for c in parsed_question.detected_concepts
        if c.entity_type == "ClinicalSpecialty"
    }
    candidate_id_set = set(entity_ids)
    # Direct IDs (the first matched concepts in M12) vs umbrella-expanded IDs
    direct_matched_ids = {
        c.entity_id for c in parsed_question.detected_concepts if c.entity_id
    }

    for row in rows:
        doc_id = row.get("document_id")
        if not doc_id:
            continue
        wf_id = row.get("workflow_id")
        eid = row.get("entity_id")
        group_key = (str(doc_id), str(wf_id or eid))

        bucket = grouped.setdefault(
            group_key,
            {
                "document_id": str(doc_id),
                "filename": str(row.get("filename") or ""),
                "document_title": str(row.get("document_title") or ""),
                "workflow_id": str(wf_id) if wf_id else None,
                "workflow_name": str(row.get("workflow_name")) if row.get("workflow_name") else None,
                "pages": set(),
                "matched_entity_ids": set(),
                "entity_names": set(),
                "entity_categories": set(),
                "rels": [],
                "doc_specialties": set(str(s).lower() for s in (row.get("doc_specialties") or []) if s),
            },
        )
        for pg in row.get("chunk_pages") or []:
            if pg is not None:
                bucket["pages"].add(int(pg))
        if row.get("workflow_page"):
            bucket["pages"].add(int(row["workflow_page"]))
        if row.get("entity_page"):
            bucket["pages"].add(int(row["entity_page"]))
        if eid:
            bucket["matched_entity_ids"].add(str(eid))
        if row.get("entity_name"):
            bucket["entity_names"].add(str(row["entity_name"]))
        if row.get("entity_category"):
            bucket["entity_categories"].add(str(row["entity_category"]))
        for rel in (row.get("entity_rels") or []) + (row.get("workflow_rels") or []):
            if rel and rel.get("type"):
                bucket["rels"].append(rel)

    selected: list[SelectedGuideline] = []
    excluded_conflicts: list[str] = []
    limitations: list[str] = []
    desired_rel_types = _INTENT_TO_REL_TYPES.get(parsed_question.intent, set())

    for bucket in grouped.values():
        rels = bucket["rels"]
        pop_compat = _evaluate_population_compatibility(
            parsed_question.population_context,
            bucket["workflow_name"],
            " ".join(bucket["entity_names"]),
            rels,
        )
        setting_compat = _evaluate_setting_compatibility(
            parsed_question.care_setting_context,
            rels,
        )

        if pop_compat == "CONFLICT":
            excluded_conflicts.append(
                f"Excluded '{bucket['workflow_name'] or bucket['document_id']}' due to patient population conflict (requested: {parsed_question.population_context})."
            )
            continue
        if setting_compat == "CONFLICT":
            excluded_conflicts.append(
                f"Excluded '{bucket['workflow_name'] or bucket['document_id']}' due to care setting conflict (requested: {parsed_question.care_setting_context})."
            )
            continue

        reasons: list[str] = []
        breakdown: dict[str, float] = {k: 0.0 for k in RANKING_WEIGHTS}

        # 1. Exact canonical entity match (direct matched ID beats umbrella-expanded or generic keyword)
        matched_ids = bucket["matched_entity_ids"]
        if matched_ids & direct_matched_ids:
            breakdown["exact_entity_match"] = RANKING_WEIGHTS["exact_entity_match"]
            reasons.append("Exact canonical clinical entity ID match")
        elif matched_ids & candidate_id_set:
            # Umbrella subtype match: strictly lower than direct match
            breakdown["exact_entity_match"] = round(
                RANKING_WEIGHTS["exact_entity_match"] * 0.65, 3
            )
            reasons.append("Candidate subtype/related entity ID match")

        # 2. Workflow match (real STW workflow anchored on page, bonus if workflow has steps)
        wf_name = bucket["workflow_name"] or ""
        if bucket["workflow_id"]:
            wf_clean = re.sub(r"^STW:\s*", "", wf_name, flags=re.IGNORECASE).strip().lower()
            has_steps = any(r.get("type") == "HAS_WORKFLOW_STEP" for r in rels)
            if wf_clean in primary_concept_names:
                breakdown["workflow_match"] = RANKING_WEIGHTS["workflow_match"]
                reasons.append(f"Direct STW workflow match ({wf_name})")
            elif has_steps:
                breakdown["workflow_match"] = round(RANKING_WEIGHTS["workflow_match"] * 0.75, 3)
                reasons.append(f"Anchored STW workflow with steps ({wf_name})")
            else:
                breakdown["workflow_match"] = round(RANKING_WEIGHTS["workflow_match"] * 0.40, 3)
                reasons.append(f"Associated workflow header ({wf_name})")

        # 3. Intent compatibility (counting VALIDATED and PENDING_REVIEW separately)
        rel_types_present = {r.get("type") for r in rels if r.get("type")}
        if desired_rel_types and (rel_types_present & desired_rel_types):
            breakdown["intent_compatibility"] = RANKING_WEIGHTS["intent_compatibility"]
            matched_rel_names = sorted(rel_types_present & desired_rel_types)
            reasons.append(
                f"Graph has intent-compatible relationships ({', '.join(matched_rel_names)})"
            )

        # 4. Specialty match
        if specialty_names and (specialty_names & bucket["doc_specialties"] or specialty_names & {n.lower() for n in bucket["entity_names"]}):
            breakdown["specialty_match"] = RANKING_WEIGHTS["specialty_match"]
            reasons.append("Matches clinical specialty in document")

        # 5. Population & care setting compatibility
        if pop_compat == "MATCH":
            breakdown["population_compatibility"] = RANKING_WEIGHTS["population_compatibility"]
            reasons.append(f"Compatible with patient population ({parsed_question.population_context})")
        if setting_compat == "MATCH":
            breakdown["care_setting_compatibility"] = RANKING_WEIGHTS["care_setting_compatibility"]
            reasons.append(f"Compatible with care setting ({parsed_question.care_setting_context})")

        total_score = round(min(1.0, sum(breakdown.values())), 3)
        if total_score < MIN_SELECTION_SCORE:
            continue

        # Count distinct relationship records by validation status without upgrading PENDING_REVIEW
        unique_rels = {
            (r.get("type"), r.get("target_name"), r.get("status"))
            for r in rels
            if r.get("type")
        }
        validated_cnt = sum(1 for _, _, st in unique_rels if st == "VALIDATED")
        pending_cnt = sum(1 for _, _, st in unique_rels if st == "PENDING_REVIEW")

        selected.append(
            SelectedGuideline(
                document_id=bucket["document_id"],
                filename=bucket["filename"],
                document_title=bucket["document_title"],
                workflow_id=bucket["workflow_id"],
                workflow_name=bucket["workflow_name"],
                source_pages=sorted(bucket["pages"]),
                matched_entity_ids=sorted(matched_ids),
                matching_reasons=reasons,
                score_breakdown=breakdown,
                relevance_score=total_score,
                population_compatibility=pop_compat,
                care_setting_compatibility=setting_compat,
                validated_relationship_count=validated_cnt,
                pending_review_relationship_count=pending_cnt,
            )
        )

    # Sort deterministically: highest relevance_score, then direct workflow, then document/workflow ID
    selected.sort(
        key=lambda g: (
            -g.relevance_score,
            0 if g.workflow_id else 1,
            -len(g.matched_entity_ids),
            g.document_id,
            g.workflow_id or "",
        )
    )
    selected = selected[:top_k]

    if not selected:
        if excluded_conflicts:
            limitations.append(
                "Candidate guidelines were excluded due to patient population or care-setting conflicts."
            )
        else:
            limitations.append(
                "No Neo4j ICMR guideline matched the detected concepts above the relevance threshold."
            )
        return GuidelineSelectionResult(
            original_question=parsed_question.original_question,
            normalized_question=parsed_question.normalized_question,
            intent=parsed_question.intent,
            selected_guidelines=[],
            excluded_conflicts=excluded_conflicts,
            selection_status="NO_MATCH",
            clarification_required=True,
            clarification_reason=(
                parsed_question.clarification_reason
                or "No compatible ICMR guideline found for the given clinical question and constraints."
            ),
            selection_limitations=limitations,
        )

    if any(g.pending_review_relationship_count > 0 for g in selected):
        limitations.append(
            "Selected guidelines include PENDING_REVIEW clinical relationships that require evidence verification in M14–M16."
        )
    if any(not g.document_title for g in selected):
        limitations.append(
            "Some source ICMR PDFs have empty embedded PDF title metadata; filename and document_id identify the source."
        )
    if excluded_conflicts:
        limitations.extend(excluded_conflicts)

    clarification_required = parsed_question.clarification_required
    clarification_reason = parsed_question.clarification_reason
    if parsed_question.clarification_required:
        status: Literal[
            "SELECTED", "MULTIPLE_CANDIDATES", "CLARIFICATION_REQUIRED", "NO_MATCH"
        ] = "CLARIFICATION_REQUIRED"
    elif len(selected) > 1 and (selected[0].relevance_score - selected[1].relevance_score) <= 0.10:
        status = "MULTIPLE_CANDIDATES"
    else:
        status = "SELECTED"

    return GuidelineSelectionResult(
        original_question=parsed_question.original_question,
        normalized_question=parsed_question.normalized_question,
        intent=parsed_question.intent,
        selected_guidelines=selected,
        excluded_conflicts=excluded_conflicts,
        selection_status=status,
        clarification_required=clarification_required,
        clarification_reason=clarification_reason,
        selection_limitations=limitations,
    )
