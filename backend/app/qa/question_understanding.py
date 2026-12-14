"""M12 — Deterministic Clinical Question Understanding, Intent Classification & Concept Extraction."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from backend.app.core.config import PROJECT_ROOT
from backend.app.ingestion.entity_extractor import (
    _TERM_DICTIONARIES,
    make_canonical_key,
    normalize_ligatures,
)
from backend.app.ingestion.entity_normalizer import SAFE_ALIAS_MAP, resolve_canonical_name

MAX_QUESTION_LENGTH = 500

QuestionIntent = Literal[
    "DISEASE_INFORMATION",
    "SYMPTOM_LOOKUP",
    "INVESTIGATION_LOOKUP",
    "TREATMENT_LOOKUP",
    "MEDICATION_LOOKUP",
    "CONTRAINDICATION_LOOKUP",
    "REFERRAL_LOOKUP",
    "WORKFLOW_LOOKUP",
    "GENERAL_CLINICAL_QUERY",
    "UNSUPPORTED_OR_UNCLEAR",
]

_CONCEPT_SEARCH_CATEGORIES = {
    "Disease",
    "Condition",
    "Symptom",
    "ClinicalSign",
    "Investigation",
    "LaboratoryTest",
    "ImagingStudy",
    "Medication",
    "Treatment",
    "Procedure",
    "PatientPopulation",
    "CareSetting",
    "ClinicalSpecialty",
    "Workflow",
}

_PRIMARY_CONDITION_CATEGORIES = {"Disease", "Condition"}

_EDUCATIONAL_NOTICE = (
    "Educational ICMR guideline lookup only; does not diagnose, prescribe, or replace clinician judgment."
)


class QuestionValidationError(ValueError):
    """Raised when a clinical question fails input validation."""


class QuestionInput(BaseModel):
    """Validated incoming natural-language clinical question."""

    question: str

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise QuestionValidationError("Question cannot be empty or whitespace-only.")
        if len(value) > MAX_QUESTION_LENGTH:
            raise QuestionValidationError(
                f"Question exceeds maximum length of {MAX_QUESTION_LENGTH} characters."
            )
        return value


class DetectedConcept(BaseModel):
    """Candidate clinical concept matched from question text (never auto-confirmed)."""

    surface_form: str
    canonical_name: str
    entity_type: str
    entity_id: str | None = None
    match_type: str
    confidence: float = Field(ge=0.0, le=1.0)
    confirmed: Literal[False] = False


class QuestionUnderstandingResult(BaseModel):
    """Structured M12 representation of a clinical question."""

    original_question: str
    normalized_question: str
    intent: QuestionIntent
    secondary_intents: list[QuestionIntent] = Field(default_factory=list)
    detected_concepts: list[DetectedConcept] = Field(default_factory=list)
    detected_entity_categories: list[str] = Field(default_factory=list)
    candidate_entity_ids: list[str] = Field(default_factory=list)
    population_context: str | None = None
    care_setting_context: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_rationale: str = ""
    clarification_required: bool = False
    clarification_reason: str | None = None
    safety_notice: str = _EDUCATIONAL_NOTICE


class RegistryConceptEntry(BaseModel):
    """Lightweight in-memory concept index entry loaded from entity_aliases.json."""

    entity_id: str
    canonical_name: str
    entity_type: str
    normalized_key: str
    mention_count: int = 1
    clean_aliases: list[str] = Field(default_factory=list)


_INTENT_RULES: list[tuple[QuestionIntent, float, tuple[re.Pattern[str], ...]]] = [
    (
        "CONTRAINDICATION_LOOKUP",
        0.95,
        (
            re.compile(r"\bcontraindicat\w*\b", re.IGNORECASE),
            re.compile(r"\bwhen\s+not\s+to\b", re.IGNORECASE),
            re.compile(r"\bavoid(?:ed|ing)?\b", re.IGNORECASE),
            re.compile(r"\bdo\s+not\s+(?:start|give|use|prescribe)\b", re.IGNORECASE),
            re.compile(r"\bnot\s+recommended\b", re.IGNORECASE),
        ),
    ),
    (
        "REFERRAL_LOOKUP",
        0.95,
        (
            re.compile(r"\bwhen\s+to\s+refer\b", re.IGNORECASE),
            re.compile(r"\breferral\b|\brefer\b", re.IGNORECASE),
            re.compile(r"\bhigher\s+centre\b|\btertiary\s+(?:centre|care|level)\b", re.IGNORECASE),
            re.compile(r"\bspecialist\s+(?:care|opinion|referral)\b", re.IGNORECASE),
        ),
    ),
    (
        "WORKFLOW_LOOKUP",
        0.92,
        (
            re.compile(r"\bstandard\s+treatment\s+workflow\b|\bstw\b", re.IGNORECASE),
            re.compile(r"\bworkflow\b|\bprotocol\b|\balgorithm\b", re.IGNORECASE),
            re.compile(r"\bstep[\s\-]+by[\s\-]+step\b|\bsteps?\s+(?:for|to)\b", re.IGNORECASE),
            re.compile(r"\bfollow[\s\-]?up\b|\bmonitoring\b", re.IGNORECASE),
        ),
    ),
    (
        "MEDICATION_LOOKUP",
        0.92,
        (
            re.compile(r"\bmedications?\b|\bmedicines?\b|\bdrugs?\b", re.IGNORECASE),
            re.compile(r"\bwhich\s+(?:drug|drugs|medicine|medicines|antibiotic|antibiotics)\b", re.IGNORECASE),
            re.compile(r"\bdosage\b|\bdosing\b|\bregimen\b", re.IGNORECASE),
        ),
    ),
    (
        "INVESTIGATION_LOOKUP",
        0.90,
        (
            re.compile(r"\binvestigations?\b|\bwork[\s\-]?up\b", re.IGNORECASE),
            re.compile(r"\blab(?:oratory)?\s+tests?\b|\bblood\s+tests?\b", re.IGNORECASE),
            re.compile(r"\bdiagnostic\s+(?:test|tests|criteria|imaging|evaluation)\b", re.IGNORECASE),
            re.compile(r"\bhow\s+(?:is|to)\s+diagnos\w*\b|\bimaging\b|\btests?\s+(?:needed|required|recommended|for)\b", re.IGNORECASE),
        ),
    ),
    (
        "SYMPTOM_LOOKUP",
        0.90,
        (
            re.compile(r"\bsymptoms?\b|\bclinical\s+features?\b", re.IGNORECASE),
            re.compile(r"\bclinical\s+presentation\b|\bpresents?\s+with\b", re.IGNORECASE),
            re.compile(r"\bwhen\s+to\s+suspect\b|\bred\s+flags?\b|\bsigns?\s+and\s+symptoms?\b", re.IGNORECASE),
        ),
    ),
    (
        "TREATMENT_LOOKUP",
        0.88,
        (
            re.compile(r"\btreatment\b|\btreat\b|\btreated\b", re.IGNORECASE),
            re.compile(r"\bmanagement\b|\bmanage\b|\bmanaged\b", re.IGNORECASE),
            re.compile(r"\btherapy\b|\btherapeutic\b|\bfirst[\s\-]+line\b", re.IGNORECASE),
        ),
    ),
    (
        "DISEASE_INFORMATION",
        0.82,
        (
            re.compile(r"\bwhat\s+is\b|\bexplain\b|\boverview\b|\bdefinition\b", re.IGNORECASE),
            re.compile(r"\btell\s+me\s+about\b|\binformation\s+(?:on|about)\b", re.IGNORECASE),
            re.compile(r"\bcauses?\b|\bcomplications?\b|\bclassification\b|\btypes?\s+of\b", re.IGNORECASE),
        ),
    ),
]

_PERSONAL_ADVICE_RE = re.compile(
    r"\b(?:diagnose\s+me|prescribe\s+(?:me|for\s+me)|my\s+(?:symptoms?|report|dose)|should\s+i\s+take)\b",
    re.IGNORECASE,
)

_NON_CLINICAL_OR_VAGUE_PRONOUN_RE = re.compile(
    r"^\s*(?:what\s+should\s+i\s+do|how\s+to\s+treat\s+(?:it|this)|tell\s+me\s+more|help|hi|hello)\s*[?.!]*\s*$",
    re.IGNORECASE,
)


def _is_clean_alias(alias: str) -> bool:
    if not alias or "\n" in alias or "\r" in alias:
        return False
    stripped = alias.strip()
    if len(stripped) < 3 or len(stripped) > 80:
        return False
    if not any(ch.isalpha() for ch in stripped):
        return False
    # Reject noisy partial substrings that start mid-word when lowercased vs canonical
    return True


def _load_registry_entries(aliases_path: Path) -> list[RegistryConceptEntry]:
    if not aliases_path.is_file():
        return []
    raw_list = json.loads(aliases_path.read_text(encoding="utf-8"))
    entries: list[RegistryConceptEntry] = []
    for item in raw_list:
        etype = item.get("entity_type", "")
        if etype not in _CONCEPT_SEARCH_CATEGORIES:
            continue
        cname = str(item.get("canonical_name", "")).strip()
        nkey = str(item.get("normalized_key", "")).strip()
        if not cname or not nkey or len(nkey) < 2:
            continue
        # Filter out noisy partial substrings by keeping canonical_name and aliases of similar length
        clean_aliases: list[str] = []
        for al in item.get("aliases", []):
            if not _is_clean_alias(al):
                continue
            al_norm = make_canonical_key(al)
            if len(al_norm) >= max(2, int(len(nkey) * 0.7)) or al_norm in dict(SAFE_ALIAS_MAP.keys()):
                clean_aliases.append(al.strip())
        entries.append(
            RegistryConceptEntry(
                entity_id=str(item["entity_id"]),
                canonical_name=cname,
                entity_type=etype,
                normalized_key=nkey,
                mention_count=int(item.get("mention_count", 1)),
                clean_aliases=clean_aliases,
            )
        )
    return entries


@lru_cache(maxsize=4)
def _get_cached_registry(aliases_path_str: str) -> tuple[RegistryConceptEntry, ...]:
    return tuple(_load_registry_entries(Path(aliases_path_str)))


def normalize_question_text(question: str) -> str:
    """Normalize whitespace and PDF ligatures while preserving clinical wording."""
    cleaned = normalize_ligatures(question)
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_concepts(
    normalized_question: str,
    registry_entries: tuple[RegistryConceptEntry, ...],
) -> tuple[list[DetectedConcept], list[str], list[str]]:
    """
    Extract candidate concepts using existing normalization rules and the canonical registry.

    Longest-span matches take precedence so overlapping substrings do not create false ambiguity.
    """
    q_low = normalized_question.lower()

    # Build lookup maps from normalized_key -> matching RegistryConceptEntry list
    by_type_and_key: dict[tuple[str, str], RegistryConceptEntry] = {}
    by_key: dict[str, list[RegistryConceptEntry]] = {}
    for entry in registry_entries:
        by_type_and_key[(entry.entity_type, entry.normalized_key)] = entry
        by_key.setdefault(entry.normalized_key, []).append(entry)

    # Candidate surface patterns: (phrase, canonical_name, entity_type, entity_id, match_type, confidence)
    candidates: list[tuple[str, str, str, str | None, str, float]] = []

    for entry in registry_entries:
        # Skip raw "STW: ..." prefix during phrase matching; match underlying condition/concept
        if entry.entity_type == "Workflow" and entry.normalized_key.startswith("stw "):
            continue
        candidates.append(
            (
                entry.normalized_key,
                entry.canonical_name,
                entry.entity_type,
                entry.entity_id,
                "registry_canonical_match",
                0.90,
            )
        )
        for al in entry.clean_aliases:
            al_key = make_canonical_key(al)
            if al_key and al_key != entry.normalized_key:
                candidates.append(
                    (
                        al_key,
                        entry.canonical_name,
                        entry.entity_type,
                        entry.entity_id,
                        "registry_alias_match",
                        0.85,
                    )
                )

    for (etype, alias_key), canonical_display in SAFE_ALIAS_MAP.items():
        if etype not in _CONCEPT_SEARCH_CATEGORIES:
            continue
        canon_key = make_canonical_key(canonical_display)
        reg = by_type_and_key.get((etype, canon_key))
        candidates.append(
            (
                alias_key,
                canonical_display,
                etype,
                reg.entity_id if reg else None,
                "safe_alias_map",
                0.86,
            )
        )

    for etype, terms in _TERM_DICTIONARIES.items():
        if etype not in _CONCEPT_SEARCH_CATEGORIES:
            continue
        for term in terms:
            canon_name, canon_key = resolve_canonical_name(etype, term)
            reg = by_type_and_key.get((etype, canon_key))
            candidates.append(
                (
                    term.lower(),
                    canon_name,
                    etype,
                    reg.entity_id if reg else None,
                    "clinical_dictionary_match",
                    0.82,
                )
            )

    # Deduplicate candidate phrases by (phrase, entity_type) keeping highest confidence / entity_id
    best_by_phrase_type: dict[tuple[str, str], tuple[str, str, str, str | None, str, float]] = {}
    for item in candidates:
        key = (item[0], item[2])
        prev = best_by_phrase_type.get(key)
        if prev is None or (item[3] is not None and prev[3] is None) or item[5] > prev[5]:
            best_by_phrase_type[key] = item

    # Sort longest phrase first so specific concepts (e.g., "paediatric abdominal tuberculosis")
    # win spans before shorter substrings ("tuberculosis", "paediatric").
    sorted_candidates = sorted(
        best_by_phrase_type.values(),
        key=lambda x: (len(x[0]), x[5]),
        reverse=True,
    )

    matched_spans: list[tuple[int, int, str]] = []
    detected: list[DetectedConcept] = []
    seen_concepts: set[tuple[str, str]] = set()

    for phrase, cname, etype, eid, mtype, conf in sorted_candidates:
        if len(phrase) < 2:
            continue
        pattern = re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.IGNORECASE)
        m = pattern.search(normalized_question)
        if not m:
            continue

        span = (m.start(), m.end())
        # Allow a sub-span ONLY for a distinct non-condition category (e.g., Population inside Condition name)
        # while preventing overlapping duplicate Disease/Condition matches on the exact same phrase.
        overlaps_same_group = any(
            not (span[1] <= s_start or span[0] >= s_end)
            and (
                s_type == etype
                or (s_type in _PRIMARY_CONDITION_CATEGORIES and etype in _PRIMARY_CONDITION_CATEGORIES)
                or (s_type in {"Investigation", "LaboratoryTest", "ImagingStudy"} and etype in {"Investigation", "LaboratoryTest", "ImagingStudy"})
                or (s_type in {"Medication", "Treatment", "Procedure"} and etype in {"Medication", "Treatment", "Procedure"})
            )
            for s_start, s_end, s_type in matched_spans
        )
        if overlaps_same_group:
            continue

        matched_spans.append((span[0], span[1], etype))
        concept_key = (etype, make_canonical_key(cname))
        if concept_key in seen_concepts:
            continue
        seen_concepts.add(concept_key)

        surface = normalized_question[m.start() : m.end()]
        detected.append(
            DetectedConcept(
                surface_form=surface,
                canonical_name=cname,
                entity_type=etype,
                entity_id=eid,
                match_type=mtype,
                confidence=conf,
                confirmed=False,
            )
        )

    # Also collect broader candidate_entity_ids when an umbrella condition has subtype workflows
    candidate_ids: list[str] = []
    for c in detected:
        if c.entity_id and c.entity_id not in candidate_ids:
            candidate_ids.append(c.entity_id)

    ambiguous_umbrella_candidates: list[str] = []
    for c in detected:
        if c.entity_type in _PRIMARY_CONDITION_CATEGORIES:
            ckey = make_canonical_key(c.canonical_name)
            # Find related workflow or subtype entities containing this condition key
            subtype_matches = [
                e
                for e in registry_entries
                if e.entity_type in {"Disease", "Condition", "Workflow"}
                and ckey in e.normalized_key
                and e.entity_id != c.entity_id
            ]
            subtype_matches.sort(key=lambda e: e.mention_count, reverse=True)
            for sub in subtype_matches[:5]:
                if sub.entity_id not in candidate_ids:
                    candidate_ids.append(sub.entity_id)
                if sub.entity_type in {"Disease", "Condition"} and sub.canonical_name not in ambiguous_umbrella_candidates:
                    ambiguous_umbrella_candidates.append(sub.canonical_name)

    categories = list(dict.fromkeys(c.entity_type for c in detected))
    return detected, categories, candidate_ids


def _classify_intent(
    normalized_question: str,
    detected_concepts: list[DetectedConcept],
) -> tuple[QuestionIntent, list[QuestionIntent], float]:
    """Classify clinical intent deterministically with secondary-intent tracking."""
    if _NON_CLINICAL_OR_VAGUE_PRONOUN_RE.match(normalized_question):
        return "UNSUPPORTED_OR_UNCLEAR", [], 0.25

    scores: list[tuple[QuestionIntent, float]] = []
    for intent_name, weight, patterns in _INTENT_RULES:
        hits = sum(1 for p in patterns if p.search(normalized_question))
        if hits > 0:
            score = min(0.98, weight + 0.02 * (hits - 1))
            scores.append((intent_name, score))

    if scores:
        scores.sort(key=lambda x: x[1], reverse=True)
        primary_intent, primary_score = scores[0]
        secondary = [name for name, sc in scores[1:] if sc >= 0.80]
        return primary_intent, secondary, primary_score

    # No explicit intent phrase matched: infer safely from concepts or mark unclear
    if detected_concepts:
        has_condition = any(
            c.entity_type in _PRIMARY_CONDITION_CATEGORIES for c in detected_concepts
        )
        if has_condition and len(normalized_question.split()) <= 5:
            return "DISEASE_INFORMATION", [], 0.65
        return "GENERAL_CLINICAL_QUERY", [], 0.60

    return "UNSUPPORTED_OR_UNCLEAR", [], 0.20


def understand_question(
    question: str,
    aliases_path: Path | None = None,
    max_length: int = MAX_QUESTION_LENGTH,
) -> QuestionUnderstandingResult:
    """
    Validate, normalize, classify, and extract candidate clinical concepts from a question.

    Performs zero database writes and requires no external LLM API.
    """
    if not isinstance(question, str) or not question.strip():
        raise QuestionValidationError("Question cannot be empty or whitespace-only.")
    if len(question) > max_length:
        raise QuestionValidationError(
            f"Question exceeds maximum length of {max_length} characters."
        )

    normalized_q = normalize_question_text(question)
    effective_aliases = aliases_path or (PROJECT_ROOT / "data" / "processed" / "entity_aliases.json")
    registry_entries = _get_cached_registry(str(effective_aliases.resolve()))

    detected, categories, candidate_ids = _extract_concepts(normalized_q, registry_entries)
    intent, secondary_intents, intent_score = _classify_intent(normalized_q, detected)

    population_ctx = next(
        (c.canonical_name for c in detected if c.entity_type == "PatientPopulation"),
        None,
    )
    setting_ctx = next(
        (c.canonical_name for c in detected if c.entity_type == "CareSetting"),
        None,
    )

    clarification_reasons: list[str] = []
    if _PERSONAL_ADVICE_RE.search(normalized_q):
        clarification_reasons.append(
            "This prototype provides educational ICMR guideline lookup only and cannot diagnose patients or prescribe doses."
        )

    if intent == "UNSUPPORTED_OR_UNCLEAR":
        clarification_reasons.append(
            "Question is unclear or lacks identifiable clinical concepts in the indexed ICMR corpus."
        )
    elif not detected:
        clarification_reasons.append(
            "No indexed clinical condition, symptom, investigation, medication, or procedure was recognized in the question."
        )

    primary_conditions = [
        c for c in detected if c.entity_type in _PRIMARY_CONDITION_CATEGORIES
    ]
    if len(primary_conditions) > 1:
        names = ", ".join(c.canonical_name for c in primary_conditions)
        clarification_reasons.append(
            f"Multiple clinical conditions detected ({names}); please specify which condition to focus on."
        )
    elif len(primary_conditions) == 1:
        # Flag umbrella condition names when multiple specific STW subtypes exist
        cond = primary_conditions[0]
        ckey = make_canonical_key(cond.canonical_name)
        subtypes = [
            e.canonical_name
            for e in registry_entries
            if e.entity_type in _PRIMARY_CONDITION_CATEGORIES
            and e.normalized_key != ckey
            and re.search(rf"(?<!\w){re.escape(ckey)}(?!\w)", e.normalized_key)
        ]
        if len(subtypes) >= 2 and intent in {
            "TREATMENT_LOOKUP",
            "MEDICATION_LOOKUP",
            "WORKFLOW_LOOKUP",
            "DISEASE_INFORMATION",
            "GENERAL_CLINICAL_QUERY",
        }:
            sample = ", ".join(subtypes[:4])
            clarification_reasons.append(
                f"'{cond.canonical_name}' matches multiple specific ICMR conditions/workflows (e.g., {sample}); clarify specific subtype or population if needed."
            )

    if len(secondary_intents) >= 1 and intent != "UNSUPPORTED_OR_UNCLEAR":
        # Multi-part questions are valid, but note if multiple distinct intents compete
        all_intents = [intent, *secondary_intents]
        if len(all_intents) >= 3:
            clarification_reasons.append(
                f"Multiple clinical intents detected ({', '.join(all_intents)}); clarify primary focus."
            )

    clarification_required = len(clarification_reasons) > 0
    clarification_reason = " ".join(clarification_reasons) if clarification_reasons else None

    # Compute bounded, explainable confidence score
    if intent == "UNSUPPORTED_OR_UNCLEAR" or not detected:
        confidence = round(min(0.40, intent_score), 3)
        rationale = "Low confidence because clinical intent or indexed concepts could not be clearly identified."
    else:
        concept_conf = max(c.confidence for c in detected)
        raw_conf = 0.55 * intent_score + 0.45 * concept_conf
        if clarification_required:
            raw_conf -= 0.15
        confidence = round(max(0.0, min(1.0, raw_conf)), 3)
        rationale = (
            f"intent_score={intent_score:.2f}, top_concept_conf={concept_conf:.2f}, "
            f"concepts_matched={len(detected)}, clarification_required={clarification_required}"
        )

    return QuestionUnderstandingResult(
        original_question=question,
        normalized_question=normalized_q,
        intent=intent,
        secondary_intents=secondary_intents,
        detected_concepts=detected,
        detected_entity_categories=categories,
        candidate_entity_ids=candidate_ids,
        population_context=population_ctx,
        care_setting_context=setting_ctx,
        confidence=confidence,
        confidence_rationale=rationale,
        clarification_required=clarification_required,
        clarification_reason=clarification_reason,
    )
