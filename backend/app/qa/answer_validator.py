"""M16: deterministic citation and answer validation.

This module validates M15 output against the original M14 retrieval payload.
It does not generate, rewrite, or clinically interpret recommendations.
"""
from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field


class ValidationCheck(BaseModel):
    check_name: str
    passed: bool
    details: str


class ValidationIssue(BaseModel):
    code: str
    severity: str
    message: str
    citation_id: str | None = None


class CitationValidationResult(BaseModel):
    validation_status: str
    is_valid: bool
    citation_coverage: float = Field(ge=0.0, le=1.0)
    evidence_match_count: int = 0
    citation_count: int = 0
    checks: list[ValidationCheck] = Field(default_factory=list)
    issues: list[ValidationIssue] = Field(default_factory=list)
    scope_review_citation_ids: list[str] = Field(default_factory=list)
    pending_review_citation_ids: list[str] = Field(default_factory=list)
    safety_notice: str = (
        "Educational ICMR guideline lookup only; does not diagnose, prescribe, "
        "or replace clinician judgment."
    )


_CITATION_MARKER = re.compile(r"\[(C[0-9]+)\]")
_NON_INVESTIGATION_HEADINGS = (
    "MEASURES TO REDUCE",
    "TREATMENT",
    "MANAGEMENT",
    "MEDICATION",
    "DRUG",
    "FOLLOW UP",
    "FOLLOW-UP",
    "REFERRAL",
    "PREVENTION",
)


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, dict):
        return value
    return {}


def _normalise_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _check(
    checks: list[ValidationCheck],
    issues: list[ValidationIssue],
    name: str,
    passed: bool,
    success_details: str,
    failure_code: str,
    failure_message: str,
    severity: str = "ERROR",
    citation_id: str | None = None,
) -> None:
    checks.append(ValidationCheck(
        check_name=name,
        passed=passed,
        details=success_details if passed else failure_message,
    ))
    if not passed:
        issues.append(ValidationIssue(
            code=failure_code,
            severity=severity,
            message=failure_message,
            citation_id=citation_id,
        ))


def validate_answer(
    retrieval_result: dict[str, Any] | BaseModel,
    answer_result: dict[str, Any] | BaseModel,
) -> CitationValidationResult:
    """Validate M15 excerpts and citations against the M14 retrieval payload.

    The two arguments are the complete JSON objects returned by M14 and M15.
    """
    retrieval = _as_dict(retrieval_result)
    answer = _as_dict(answer_result)
    checks: list[ValidationCheck] = []
    issues: list[ValidationIssue] = []
    scope_review_ids: list[str] = []
    pending_ids: list[str] = []

    evidence_items = [
        _as_dict(item) for item in retrieval.get("retrieved_evidence", [])
    ]
    answer_excerpts = [
        _as_dict(item) for item in answer.get("excerpts", [])
    ]
    answer_citations = [
        _as_dict(item) for item in answer.get("citations", [])
    ]

    evidence_by_chunk = {
        str(item.get("chunk_id")): item
        for item in evidence_items
        if item.get("chunk_id")
    }
    citation_by_id = {
        str(item.get("citation_id")): item
        for item in answer_citations
        if item.get("citation_id")
    }

    excerpt_ids = [
        str(item.get("citation_id"))
        for item in answer_excerpts
        if item.get("citation_id")
    ]
    duplicate_excerpt_ids = len(excerpt_ids) != len(set(excerpt_ids))
    _check(
        checks, issues, "unique_citation_ids",
        not duplicate_excerpt_ids,
        "Each answer excerpt has a unique citation ID.",
        "DUPLICATE_CITATION_ID",
        "The answer contains duplicate citation IDs.",
    )

    evidence_match_count = 0
    excerpt_source_matches: dict[str, bool] = {}
    for excerpt in answer_excerpts:
        citation_id = str(excerpt.get("citation_id") or "")
        citation = citation_by_id.get(citation_id)
        chunk_id = str((citation or {}).get("chunk_id") or "")
        source = evidence_by_chunk.get(chunk_id)
        exact_text = _normalise_text(excerpt.get("exact_text"))
        source_text = _normalise_text((source or {}).get("original_text"))

        matched = bool(source and exact_text and exact_text in source_text)
        excerpt_source_matches[citation_id] = matched
        if matched:
            evidence_match_count += 1
        _check(
            checks, issues,
            f"source_text_match_{citation_id or 'unknown'}",
            matched,
            f"{citation_id} excerpt is an exact text segment of its M14 source chunk.",
            "EXCERPT_NOT_IN_SOURCE",
            f"{citation_id or 'An excerpt'} does not exactly match the original_text "
            "of the M14 chunk referenced by its citation.",
            citation_id=citation_id or None,
        )

        citation_exists = citation is not None
        _check(
            checks, issues,
            f"citation_record_exists_{citation_id or 'unknown'}",
            citation_exists,
            f"Citation record {citation_id} exists.",
            "CITATION_RECORD_MISSING",
            f"No citation metadata record exists for {citation_id or 'an excerpt'}.",
            citation_id=citation_id or None,
        )

        if source and citation:
            metadata_fields = (
                "document_id", "filename", "page_number", "page_end",
                "section_title", "evidence_type",
            )
            mismatches = [
                field for field in metadata_fields
                if citation.get(field) != source.get(field)
            ]
            _check(
                checks, issues,
                f"citation_metadata_match_{citation_id or 'unknown'}",
                not mismatches,
                f"{citation_id} citation metadata matches its M14 evidence.",
                "CITATION_METADATA_MISMATCH",
                f"{citation_id} citation metadata differs from M14 evidence: "
                + ", ".join(mismatches),
                citation_id=citation_id or None,
            )

        relationship_status = (excerpt.get("relationship_validation_status") or {})
        if isinstance(relationship_status, dict) and relationship_status.get("PENDING_REVIEW", 0):
            pending_ids.append(citation_id)

        # Heuristic only: flag a likely off-topic heading; never remove source text.
        intent = str(retrieval.get("intent") or "").upper()
        section = str((citation or {}).get("section_title") or "").upper()
        excerpt_text = str(excerpt.get("exact_text") or "").upper()
        if intent == "INVESTIGATION_LOOKUP":
            if any(term in section or term in excerpt_text for term in _NON_INVESTIGATION_HEADINGS):
                scope_review_ids.append(citation_id)
                issues.append(ValidationIssue(
                    code="POSSIBLE_SCOPE_MISMATCH",
                    severity="WARNING",
                    message=(
                        f"{citation_id} includes a heading or content that may be "
                        "outside an investigation lookup. Review the original page; "
                        "the validator has not removed or reinterpreted it."
                    ),
                    citation_id=citation_id,
                ))

    # Ensure the rendered answer references every excerpt and no unknown IDs.
    answer_text = str(answer.get("answer_text") or "")
    markers = _CITATION_MARKER.findall(answer_text)
    marker_set = set(markers)
    excerpt_id_set = set(excerpt_ids)
    missing_markers = sorted(excerpt_id_set - marker_set)
    unknown_markers = sorted(marker_set - set(citation_by_id))

    _check(
        checks, issues, "answer_contains_citation_markers",
        not missing_markers,
        "Every excerpt citation ID appears in the answer text.",
        "CITATION_MARKER_MISSING",
        "Citation IDs missing from answer text: " + ", ".join(missing_markers),
    )
    _check(
        checks, issues, "no_unknown_citation_markers",
        not unknown_markers,
        "Every citation marker in answer text has a citation record.",
        "UNKNOWN_CITATION_MARKER",
        "Unknown citation markers in answer text: " + ", ".join(unknown_markers),
    )

    # M15 may return EXTRACTIVE_ONLY / PARTIAL_EXTRACTIVE / NO_EVIDENCE.
    # Only excerpts that match M14 count as supported citations.
    citation_count = len(answer_excerpts)
    coverage = (evidence_match_count / citation_count) if citation_count else (
        1.0 if answer.get("generation_status") == "NO_EVIDENCE" else 0.0
    )

    _check(
        checks, issues, "all_excerpts_grounded",
        evidence_match_count == citation_count,
        "Every displayed excerpt is grounded in its referenced M14 chunk.",
        "UNGROUNDED_EXCERPT",
        "One or more displayed excerpts are not verified against M14 source text.",
    )

    # Preserve the M14/M15 warning about pending graph relationships.
    if pending_ids:
        issues.append(ValidationIssue(
            code="PENDING_REVIEW_RELATIONSHIP",
            severity="WARNING",
            message=(
                "Some excerpts are linked to PENDING_REVIEW graph relationships. "
                "Source-text matching does not clinically validate those relationships."
            ),
        ))

    has_errors = any(issue.severity == "ERROR" for issue in issues)
    has_warnings = any(issue.severity == "WARNING" for issue in issues)
    if has_errors:
        status = "INVALID"
    elif has_warnings:
        status = "VALID_WITH_WARNINGS"
    else:
        status = "VALID"

    return CitationValidationResult(
        validation_status=status,
        is_valid=not has_errors,
        citation_coverage=round(coverage, 4),
        evidence_match_count=evidence_match_count,
        citation_count=citation_count,
        checks=checks,
        issues=issues,
        scope_review_citation_ids=sorted(set(scope_review_ids)),
        pending_review_citation_ids=sorted(set(pending_ids)),
        safety_notice=str(
            retrieval.get("safety_notice")
            or answer.get("safety_notice")
            or CitationValidationResult.model_fields["safety_notice"].default
        ),
    )
