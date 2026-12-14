"""M14 — Read-Only Neo4j Graph & Evidence Retrieval with Full Source Provenance."""

from __future__ import annotations

import re
from typing import Any, Literal

from neo4j import Driver, GraphDatabase
from neo4j.exceptions import Neo4jError
from pydantic import BaseModel, Field

from backend.app.core.config import Settings, get_settings
from backend.app.ingestion.entity_extractor import normalize_ligatures, normalize_section_key
from backend.app.qa.guideline_selector import (
    GuidelineSelectionResult,
    SelectedGuideline,
    _INTENT_TO_REL_TYPES,
)
from backend.app.qa.question_understanding import (
    QuestionUnderstandingResult,
    _EDUCATIONAL_NOTICE,
)

# Central deterministic ranking weights (sum = 1.00)
EVIDENCE_RANKING_WEIGHTS: dict[str, float] = {
    "selected_guideline_rank": 0.30,
    "direct_entity_or_rel_match": 0.25,
    "intent_section_compatibility": 0.25,
    "concept_and_term_overlap": 0.15,
    "content_substantiveness": 0.05,
}

MIN_EVIDENCE_SCORE = 0.25
DIRECT_EVIDENCE_THRESHOLD = 0.50

_SKIP_NOISE_SECTIONS = {
    "REFERENCES",
    "BIBLIOGRAPHY",
    "ABBREVIATIONS",
    "ABBREVATIONS",
    "KEEP A HIGH THRESHOLD FOR INVASIVE PROCEDURES",
}

_INTENT_SECTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "SYMPTOM_LOOKUP": ("SYMPTOM", "SUSPECT", "CLINICAL FEATURE", "CLINICAL PRESENTATION", "RED FLAG", "SIGN"),
    "INVESTIGATION_LOOKUP": ("INVESTIGATION", "DIAGNOS", "IMAGING", "LABORATORY", "WORK-UP", "WORKUP", "ECG"),
    "TREATMENT_LOOKUP": ("TREATMENT", "MANAGEMENT", "THERAPY", "GENERAL MEASURE", "REGIMEN", "SURGICAL", "MEDICAL"),
    "MEDICATION_LOOKUP": ("TREATMENT", "MANAGEMENT", "DRUG", "MEDICATION", "PHARMACOL", "DOSAGE", "REGIMEN"),
    "CONTRAINDICATION_LOOKUP": ("CONTRAINDICAT", "AVOID", "DO NOT", "CAUTION", "PRECAUTION"),
    "REFERRAL_LOOKUP": ("REFER", "REFERRAL"),
    "WORKFLOW_LOOKUP": ("WORKFLOW", "ALGORITHM", "MONITORING", "FOLLOW", "TREATMENT", "INVESTIGATION"),
    "DISEASE_INFORMATION": ("DEFINITION", "INTRODUCTION", "SYMPTOM", "DIAGNOS", "TREATMENT", "MANAGEMENT", "COMPLICATION"),
    "GENERAL_CLINICAL_QUERY": ("SYMPTOM", "INVESTIGATION", "TREATMENT", "MANAGEMENT", "REFER", "MONITORING"),
}

_QUERY_STOPWORDS = {
    "what", "which", "when", "where", "how", "is", "are", "was", "were", "the",
    "for", "of", "in", "to", "a", "an", "and", "or", "with", "on", "at", "by",
    "needed", "required", "recommended", "used", "should", "be", "patient",
    "patients", "standard", "treatment", "workflow", "icmr", "guideline",
    "guidelines", "give", "tell", "me", "about", "show", "can", "do",
}


class EvidenceRetrievalDatabaseError(RuntimeError):
    """Raised when Neo4j is unconfigured or fails during evidence retrieval."""


class EvidenceItem(BaseModel):
    """Single source-grounded ICMR evidence chunk preserving exact extracted text."""

    chunk_id: str
    document_id: str
    filename: str
    document_title: str
    page_number: int
    page_end: int
    contributing_pages: list[int] = Field(default_factory=list)
    section_title: str
    workflow_id: str | None = None
    workflow_name: str | None = None
    original_text: str
    relevance_score: float = Field(ge=0.0, le=1.0)
    evidence_type: Literal["DIRECT", "CONTEXTUAL"]
    matched_concepts: list[str] = Field(default_factory=list)
    matching_reasons: list[str] = Field(default_factory=list)
    score_breakdown: dict[str, float] = Field(default_factory=dict)
    relationship_validation_status: dict[str, int] = Field(default_factory=dict)
    relationship_types: list[str] = Field(default_factory=list)
    source_provenance: dict[str, Any] = Field(default_factory=dict)


class EvidenceRetrievalResult(BaseModel):
    """Structured M14 evidence retrieval response."""

    original_question: str
    normalized_question: str
    intent: str
    selection_status: str
    retrieved_evidence: list[EvidenceItem] = Field(default_factory=list)
    evidence_count: int = 0
    retrieval_status: Literal["SUCCESS", "PARTIAL", "NO_EVIDENCE"]
    clarification_required: bool = False
    clarification_reason: str | None = None
    retrieval_limitations: list[str] = Field(default_factory=list)
    source_provenance: list[dict[str, Any]] = Field(default_factory=list)
    safety_notice: str = _EDUCATIONAL_NOTICE


def _extract_query_terms(normalized_question: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9\-]{3,}", normalize_ligatures(normalized_question).lower())
    return list(dict.fromkeys(t for t in tokens if t not in _QUERY_STOPWORDS))


def _fetch_guideline_chunks(
    driver: Driver,
    database: str,
    doc_page_pairs: list[dict[str, Any]],
    entity_ids: list[str],
    workflow_ids: list[str],
) -> list[dict[str, Any]]:
    """
    Read-only Cypher query fetching candidate Chunk nodes for selected guidelines
    along with linked Document metadata, mentioned entities, and clinical relationships.
    """
    cypher = """
    UNWIND $doc_page_pairs AS dp
    MATCH (d:Document {document_id: dp.document_id})-[:HAS_CHUNK]->(c:Chunk)
    WHERE c.page_start = dp.page_number
    OPTIONAL MATCH (c)-[:MENTIONS]->(e:ClinicalEntity)
    WITH d, c,
         collect(DISTINCT {
             entity_id: e.entity_id,
             canonical_name: e.canonical_name,
             entity_category: e.entity_category
         }) AS chunk_entities
    OPTIONAL MATCH (src:ClinicalEntity)-[r]->(tgt:ClinicalEntity)
    WHERE r.relationship_id IS NOT NULL
      AND r.source_chunk_id = c.chunk_id
      AND (
          src.entity_id IN $entity_ids
          OR src.entity_id IN $workflow_ids
          OR tgt.entity_id IN $entity_ids
      )
    RETURN d.document_id AS document_id,
           d.filename AS filename,
           coalesce(d.title, '') AS document_title,
           c.chunk_id AS chunk_id,
           c.page_start AS page_number,
           c.page_end AS page_end,
           coalesce(c.contributing_pages, [c.page_start]) AS contributing_pages,
           c.section_title AS section_title,
           c.source_type AS source_type,
           c.text AS original_text,
           coalesce(c.character_count, size(c.text)) AS character_count,
           chunk_entities AS chunk_entities,
           collect(DISTINCT {
               rel_id: r.relationship_id,
               rel_type: type(r),
               status: coalesce(r.validation_status, 'PENDING_REVIEW'),
               src_id: src.entity_id,
               tgt_id: tgt.entity_id,
               tgt_name: tgt.canonical_name
           }) AS chunk_rels
    """
    with driver.session(database=database) as session:
        return session.execute_read(
            lambda tx: tx.run(
                cypher,
                doc_page_pairs=doc_page_pairs,
                entity_ids=entity_ids,
                workflow_ids=workflow_ids,
            ).data()
        )


def retrieve_evidence(
    selection_result: GuidelineSelectionResult,
    parsed_question: QuestionUnderstandingResult | None = None,
    driver: Driver | None = None,
    settings: Settings | None = None,
    top_k: int = 10,
) -> EvidenceRetrievalResult:
    """
    Retrieve and deterministically rank original ICMR evidence chunks from Neo4j
    for M13 selected guidelines. Never writes to Neo4j or rewrites source text.
    """
    if top_k <= 0:
        raise ValueError("top_k must be positive")

    if (
        selection_result.selection_status == "NO_MATCH"
        or not selection_result.selected_guidelines
    ):
        return EvidenceRetrievalResult(
            original_question=selection_result.original_question,
            normalized_question=selection_result.normalized_question,
            intent=selection_result.intent,
            selection_status=selection_result.selection_status,
            retrieved_evidence=[],
            evidence_count=0,
            retrieval_status="NO_EVIDENCE",
            clarification_required=selection_result.clarification_required,
            clarification_reason=selection_result.clarification_reason,
            retrieval_limitations=[
                *selection_result.selection_limitations,
                "No selected ICMR guidelines available to retrieve evidence from.",
            ],
            source_provenance=[],
        )

    eff_settings = settings or get_settings()
    owns_driver = driver is None
    if driver is None:
        if not eff_settings.is_neo4j_configured:
            raise EvidenceRetrievalDatabaseError(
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

    # Build deduplicated (document_id, page_number) lookup targets from M13 guidelines
    doc_page_map: dict[tuple[str, int], list[tuple[int, SelectedGuideline]]] = {}
    all_entity_ids: list[str] = []
    all_workflow_ids: list[str] = []

    for g_idx, g in enumerate(selection_result.selected_guidelines):
        for eid in g.matched_entity_ids:
            if eid not in all_entity_ids:
                all_entity_ids.append(eid)
        if g.workflow_id and g.workflow_id not in all_workflow_ids:
            all_workflow_ids.append(g.workflow_id)
        for pg in g.source_pages:
            doc_page_map.setdefault((g.document_id, pg), []).append((g_idx, g))

    if parsed_question is not None:
        for eid in parsed_question.candidate_entity_ids:
            if eid not in all_entity_ids:
                all_entity_ids.append(eid)

    doc_page_pairs = [
        {"document_id": doc_id, "page_number": pg}
        for (doc_id, pg) in sorted(doc_page_map.keys())
    ]

    try:
        driver.verify_connectivity()
        raw_rows = _fetch_guideline_chunks(
            driver=driver,
            database=eff_settings.neo4j_database,
            doc_page_pairs=doc_page_pairs,
            entity_ids=all_entity_ids,
            workflow_ids=all_workflow_ids,
        )
    except (Neo4jError, OSError, ValueError) as exc:
        raise EvidenceRetrievalDatabaseError(
            f"Neo4j query failed during evidence retrieval: {type(exc).__name__}"
        ) from exc
    finally:
        if owns_driver and driver is not None:
            driver.close()

    query_terms = _extract_query_terms(selection_result.normalized_question)
    concept_names = (
        [c.canonical_name.lower() for c in parsed_question.detected_concepts]
        if parsed_question is not None
        else []
    )
    intent_rel_types = _INTENT_TO_REL_TYPES.get(selection_result.intent, set())
    intent_sec_keywords = _INTENT_SECTION_KEYWORDS.get(selection_result.intent, ())
    selected_entity_set = set(all_entity_ids)
    selected_workflow_set = set(all_workflow_ids)

    # Deduplicate by chunk_id while retaining provenance & highest-ranked guideline association
    deduped_items: dict[str, EvidenceItem] = {}

    for row in raw_rows:
        chunk_id = str(row.get("chunk_id") or "")
        original_text = str(row.get("original_text") or "")
        section_title = str(row.get("section_title") or "Unclassified")
        if not chunk_id or not original_text.strip():
            continue

        sec_key = normalize_section_key(section_title)
        if sec_key in _SKIP_NOISE_SECTIONS:
            continue

        doc_id = str(row.get("document_id") or "")
        page_num = int(row.get("page_number") or 0)
        assoc_guidelines = doc_page_map.get((doc_id, page_num), [])
        if not assoc_guidelines:
            continue

        # Best-ranked M13 guideline for this (document_id, page_number)
        best_idx, best_guideline = min(assoc_guidelines, key=lambda pair: pair[0])

        # Filter valid chunk entities & relationships
        chunk_entities = [
            ce
            for ce in (row.get("chunk_entities") or [])
            if ce and ce.get("entity_id")
        ]
        chunk_rels = [
            cr
            for cr in (row.get("chunk_rels") or [])
            if cr and cr.get("rel_id")
        ]

        chunk_entity_ids = {str(ce["entity_id"]) for ce in chunk_entities}
        matched_ent_names = [
            str(ce["canonical_name"])
            for ce in chunk_entities
            if str(ce["entity_id"]) in selected_entity_set
            or str(ce["canonical_name"]).lower() in concept_names
        ]

        # Score components
        breakdown: dict[str, float] = {k: 0.0 for k in EVIDENCE_RANKING_WEIGHTS}
        reasons: list[str] = []

        # 1. Selected guideline rank & primary page affinity
        rank_factor = max(0.35, 1.0 - 0.15 * best_idx)
        # Check if chunk sits on the primary workflow's earliest/main page
        is_primary_page = bool(best_guideline.source_pages and page_num == best_guideline.source_pages[0])
        if not is_primary_page:
            rank_factor *= 0.70
        breakdown["selected_guideline_rank"] = round(
            EVIDENCE_RANKING_WEIGHTS["selected_guideline_rank"] * rank_factor, 3
        )
        reasons.append(
            f"From M13 selected guideline '{best_guideline.workflow_name or doc_id}' (rank #{best_idx + 1}, page {page_num})"
        )

        # 2. Direct entity or clinical relationship link
        has_direct_entity = bool(chunk_entity_ids & (selected_entity_set | selected_workflow_set))
        has_direct_rel = len(chunk_rels) > 0
        rel_types_in_chunk = sorted({str(cr["rel_type"]) for cr in chunk_rels})
        has_intent_rel = bool(set(rel_types_in_chunk) & intent_rel_types)

        if (has_direct_entity and has_direct_rel) or has_intent_rel:
            breakdown["direct_entity_or_rel_match"] = EVIDENCE_RANKING_WEIGHTS["direct_entity_or_rel_match"]
            reasons.append("Directly linked to matched clinical entities or intent-compatible graph relationships")
        elif has_direct_entity or has_direct_rel:
            breakdown["direct_entity_or_rel_match"] = round(
                EVIDENCE_RANKING_WEIGHTS["direct_entity_or_rel_match"] * 0.75, 3
            )
            reasons.append("Linked to matched clinical entity or relationship in chunk")

        # 3. Intent & section compatibility
        norm_sec_upper = normalize_ligatures(section_title).upper()
        norm_text_low = normalize_ligatures(original_text).lower()
        has_intent_sec = any(kw in norm_sec_upper for kw in intent_sec_keywords)

        if has_intent_rel and has_intent_sec:
            breakdown["intent_section_compatibility"] = EVIDENCE_RANKING_WEIGHTS["intent_section_compatibility"]
            reasons.append(
                f"Section '{section_title}' and relationships ({', '.join(rel_types_in_chunk)}) match intent {selection_result.intent}"
            )
        elif has_intent_rel or has_intent_sec:
            breakdown["intent_section_compatibility"] = round(
                EVIDENCE_RANKING_WEIGHTS["intent_section_compatibility"] * 0.80, 3
            )
            reasons.append(
                f"Matches {selection_result.intent} via {'relationship' if has_intent_rel else 'section heading'} ('{section_title}')"
            )

        # 4. Concept and query term overlap
        term_hits = [t for t in query_terms if t in norm_text_low or t in norm_sec_upper.lower()]
        concept_hits = [
            cname
            for cname in concept_names
            if cname in norm_text_low or cname in norm_sec_upper.lower()
        ]
        all_matched_concepts = list(dict.fromkeys([*matched_ent_names, *[c.title() for c in concept_hits]]))
        if query_terms or concept_names:
            denom = max(1, len(query_terms))
            overlap_ratio = min(1.0, (len(term_hits) + len(concept_hits)) / denom)
            if overlap_ratio > 0:
                breakdown["concept_and_term_overlap"] = round(
                    EVIDENCE_RANKING_WEIGHTS["concept_and_term_overlap"] * overlap_ratio, 3
                )
                if term_hits:
                    reasons.append(f"Query term overlap ({', '.join(term_hits[:5])})")

        # 5. Content substantiveness (deprioritize tiny heading-only fragments)
        char_len = int(row.get("character_count") or len(original_text))
        if char_len >= 60:
            breakdown["content_substantiveness"] = EVIDENCE_RANKING_WEIGHTS["content_substantiveness"]
        elif char_len >= 25:
            breakdown["content_substantiveness"] = round(
                EVIDENCE_RANKING_WEIGHTS["content_substantiveness"] * 0.5, 3
            )

        relevance_score = round(min(1.0, sum(breakdown.values())), 3)
        if relevance_score < MIN_EVIDENCE_SCORE or char_len < 15:
            continue

        # Count relationship validation statuses strictly without upgrading PENDING_REVIEW
        status_counts: dict[str, int] = {}
        for cr in chunk_rels:
            st = str(cr.get("status") or "PENDING_REVIEW")
            status_counts[st] = status_counts.get(st, 0) + 1

        # Classify DIRECT vs CONTEXTUAL evidence
        is_direct = (
            relevance_score >= DIRECT_EVIDENCE_THRESHOLD
            and (has_direct_entity or has_direct_rel or has_intent_sec)
            and (has_intent_rel or has_intent_sec or has_direct_entity)
        )
        evidence_type: Literal["DIRECT", "CONTEXTUAL"] = "DIRECT" if is_direct else "CONTEXTUAL"

        provenance = {
            "document_id": doc_id,
            "filename": str(row.get("filename") or ""),
            "document_title": str(row.get("document_title") or ""),
            "page_number": page_num,
            "page_end": int(row.get("page_end") or page_num),
            "contributing_pages": [int(p) for p in (row.get("contributing_pages") or [page_num])],
            "section_title": section_title,
            "chunk_id": chunk_id,
            "source_type": str(row.get("source_type") or "ICMR_STW"),
        }

        item = EvidenceItem(
            chunk_id=chunk_id,
            document_id=doc_id,
            filename=str(row.get("filename") or ""),
            document_title=str(row.get("document_title") or ""),
            page_number=page_num,
            page_end=int(row.get("page_end") or page_num),
            contributing_pages=[int(p) for p in (row.get("contributing_pages") or [page_num])],
            section_title=section_title,
            workflow_id=best_guideline.workflow_id,
            workflow_name=best_guideline.workflow_name,
            original_text=original_text,
            relevance_score=relevance_score,
            evidence_type=evidence_type,
            matched_concepts=all_matched_concepts,
            matching_reasons=reasons,
            score_breakdown=breakdown,
            relationship_validation_status=status_counts,
            relationship_types=rel_types_in_chunk,
            source_provenance=provenance,
        )

        prev = deduped_items.get(chunk_id)
        if prev is None:
            deduped_items[chunk_id] = item
        else:
            # Merge concepts/reasons without duplicating chunk or losing provenance
            merged_concepts = list(dict.fromkeys([*prev.matched_concepts, *item.matched_concepts]))
            merged_rels = list(dict.fromkeys([*prev.relationship_types, *item.relationship_types]))
            if item.relevance_score > prev.relevance_score:
                item.matched_concepts = merged_concepts
                item.relationship_types = merged_rels
                deduped_items[chunk_id] = item
            else:
                prev.matched_concepts = merged_concepts
                prev.relationship_types = merged_rels

    # Deterministic ranking: DIRECT before CONTEXTUAL, then relevance_score, then document/page/chunk_id
    ranked = sorted(
        deduped_items.values(),
        key=lambda e: (
            0 if e.evidence_type == "DIRECT" else 1,
            -e.relevance_score,
            e.document_id,
            e.page_number,
            e.chunk_id,
        ),
    )[:top_k]

    limitations = list(selection_result.selection_limitations)
    if not ranked:
        limitations.append(
            "No sufficiently relevant ICMR source chunks met the retrieval threshold for the selected guidelines."
        )
        return EvidenceRetrievalResult(
            original_question=selection_result.original_question,
            normalized_question=selection_result.normalized_question,
            intent=selection_result.intent,
            selection_status=selection_result.selection_status,
            retrieved_evidence=[],
            evidence_count=0,
            retrieval_status="NO_EVIDENCE",
            clarification_required=selection_result.clarification_required,
            clarification_reason=selection_result.clarification_reason,
            retrieval_limitations=limitations,
            source_provenance=[],
        )

    has_direct = any(e.evidence_type == "DIRECT" for e in ranked)
    if not has_direct:
        limitations.append("Only contextual evidence chunks were retrieved; no direct intent-specific match was found.")
    if any("PENDING_REVIEW" in e.relationship_validation_status for e in ranked):
        msg = "Retrieved evidence includes chunks linked to PENDING_REVIEW clinical relationships; verify against original ICMR text."
        if msg not in limitations:
            limitations.append(msg)

    retrieval_status: Literal["SUCCESS", "PARTIAL", "NO_EVIDENCE"]
    if selection_result.clarification_required or not has_direct:
        retrieval_status = "PARTIAL"
    else:
        retrieval_status = "SUCCESS"

    # Unique document/page provenance index across returned evidence
    seen_prov_keys: set[tuple[str, int]] = set()
    source_prov_summary: list[dict[str, Any]] = []
    for e in ranked:
        pkey = (e.document_id, e.page_number)
        if pkey not in seen_prov_keys:
            seen_prov_keys.add(pkey)
            source_prov_summary.append(
                {
                    "document_id": e.document_id,
                    "filename": e.filename,
                    "document_title": e.document_title,
                    "page_number": e.page_number,
                    "workflow_id": e.workflow_id,
                    "workflow_name": e.workflow_name,
                }
            )

    return EvidenceRetrievalResult(
        original_question=selection_result.original_question,
        normalized_question=selection_result.normalized_question,
        intent=selection_result.intent,
        selection_status=selection_result.selection_status,
        retrieved_evidence=ranked,
        evidence_count=len(ranked),
        retrieval_status=retrieval_status,
        clarification_required=selection_result.clarification_required,
        clarification_reason=selection_result.clarification_reason,
        retrieval_limitations=limitations,
        source_provenance=source_prov_summary,
    )
