"""M15 — Deterministic, extractive answer assembly from M14 ICMR evidence.

This module does not call an LLM and does not paraphrase clinical source text.
It assembles verbatim evidence excerpts with traceable citations.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from backend.app.qa.evidence_retriever import EvidenceRetrievalResult


class AnswerCitation(BaseModel):
    """Citation metadata for one retrieved M14 evidence chunk."""

    citation_id: str
    chunk_id: str
    document_id: str
    filename: str
    document_title: str
    page_number: int
    page_end: int
    contributing_pages: list[int] = Field(default_factory=list)
    section_title: str
    workflow_name: str | None = None
    evidence_type: Literal["DIRECT", "CONTEXTUAL"]
    relevance_score: float = Field(ge=0.0, le=1.0)


class AnswerExcerpt(BaseModel):
    """Verbatim source text displayed as an answer excerpt."""

    citation_id: str
    exact_text: str
    evidence_type: Literal["DIRECT", "CONTEXTUAL"]
    relevance_score: float = Field(ge=0.0, le=1.0)
    relationship_validation_status: dict[str, int] = Field(default_factory=dict)


class AnswerGenerationResult(BaseModel):
    """M15 output; explicitly identifies extractive rather than generated content."""

    original_question: str
    answer_text: str
    generation_status: Literal[
        "EXTRACTIVE_ONLY",
        "PARTIAL_EXTRACTIVE",
        "CLARIFICATION_REQUIRED",
        "NO_EVIDENCE",
    ]
    generation_method: Literal["DETERMINISTIC_EXTRACTIVE"] = "DETERMINISTIC_EXTRACTIVE"
    excerpts: list[AnswerExcerpt] = Field(default_factory=list)
    citations: list[AnswerCitation] = Field(default_factory=list)
    evidence_count: int = 0
    warnings: list[str] = Field(default_factory=list)
    safety_notice: str
    no_generated_clinical_claims: Literal[True] = True


def generate_answer(
    retrieval_result: EvidenceRetrievalResult,
    max_evidence: int = 5,
) -> AnswerGenerationResult:
    """Assemble exact M14 source excerpts and citations without clinical paraphrasing.

    Args:
        retrieval_result: Validated result returned by M14.
        max_evidence: Maximum number of highest-ranked M14 evidence chunks to include.

    Returns:
        A structured extractive answer. If M14 found no evidence, the function
        explicitly reports that no supported answer can be assembled.

    Raises:
        ValueError: If max_evidence is not a positive integer.
    """
    if isinstance(max_evidence, bool) or max_evidence <= 0:
        raise ValueError("max_evidence must be a positive integer.")

    warnings = list(retrieval_result.retrieval_limitations)

    if retrieval_result.retrieval_status == "NO_EVIDENCE" or not retrieval_result.retrieved_evidence:
        return AnswerGenerationResult(
            original_question=retrieval_result.original_question,
            answer_text=(
                "No sufficiently relevant ICMR source evidence was retrieved. "
                "A supported answer cannot be assembled from the available evidence."
            ),
            generation_status="NO_EVIDENCE",
            excerpts=[],
            citations=[],
            evidence_count=0,
            warnings=warnings,
            safety_notice=retrieval_result.safety_notice,
        )

    selected_items = retrieval_result.retrieved_evidence[:max_evidence]
    excerpts: list[AnswerExcerpt] = []
    citations: list[AnswerCitation] = []

    for index, item in enumerate(selected_items, start=1):
        citation_id = f"C{index}"
        exact_text = item.original_text.strip()

        # Empty chunks are not expected from M14, but never emit an empty citation.
        if not exact_text:
            continue

        excerpts.append(
            AnswerExcerpt(
                citation_id=citation_id,
                exact_text=exact_text,
                evidence_type=item.evidence_type,
                relevance_score=item.relevance_score,
                relationship_validation_status=item.relationship_validation_status,
            )
        )
        citations.append(
            AnswerCitation(
                citation_id=citation_id,
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                filename=item.filename,
                document_title=item.document_title,
                page_number=item.page_number,
                page_end=item.page_end,
                contributing_pages=item.contributing_pages,
                section_title=item.section_title,
                workflow_name=item.workflow_name,
                evidence_type=item.evidence_type,
                relevance_score=item.relevance_score,
            )
        )

        if "PENDING_REVIEW" in item.relationship_validation_status:
            warning = (
                "At least one displayed evidence chunk is linked to PENDING_REVIEW "
                "graph relationships. The excerpt is source text; the graph relationship "
                "has not been clinically validated."
            )
            if warning not in warnings:
                warnings.append(warning)

    if not excerpts:
        return AnswerGenerationResult(
            original_question=retrieval_result.original_question,
            answer_text=(
                "No non-empty source excerpts were available. "
                "A supported answer cannot be assembled."
            ),
            generation_status="NO_EVIDENCE",
            excerpts=[],
            citations=[],
            evidence_count=0,
            warnings=warnings,
            safety_notice=retrieval_result.safety_notice,
        )

    if all(excerpt.evidence_type == "CONTEXTUAL" for excerpt in excerpts):
        warning = (
            "Only CONTEXTUAL evidence is available. These excerpts may provide background "
            "but do not establish a direct answer to the question."
        )
        if warning not in warnings:
            warnings.append(warning)

    lines = [
        "The following are verbatim excerpts retrieved from ICMR source documents. "
        "They are not an independently generated or clinically interpreted recommendation."
    ]

    if retrieval_result.clarification_required:
        lines.append(
            "Clarification is required before treating these excerpts as an answer to "
            "the intended clinical question."
        )

    for excerpt, citation in zip(excerpts, citations):
        lines.extend(
            [
                "",
                f"[{excerpt.citation_id}] {citation.section_title}",
                excerpt.exact_text,
                (
                    f"Source: {citation.document_title or citation.filename}; "
                    f"page {citation.page_number}"
                    + (
                        f"–{citation.page_end}"
                        if citation.page_end != citation.page_number
                        else ""
                    )
                    + f"; evidence type: {citation.evidence_type}."
                ),
            ]
        )

    if retrieval_result.clarification_required:
        status = "CLARIFICATION_REQUIRED"
    elif retrieval_result.retrieval_status == "PARTIAL":
        status = "PARTIAL_EXTRACTIVE"
    else:
        status = "EXTRACTIVE_ONLY"

    return AnswerGenerationResult(
        original_question=retrieval_result.original_question,
        answer_text="\n".join(lines),
        generation_status=status,
        excerpts=excerpts,
        citations=citations,
        evidence_count=len(excerpts),
        warnings=warnings,
        safety_notice=retrieval_result.safety_notice,
    )


__all__ = [
    "AnswerCitation",
    "AnswerExcerpt",
    "AnswerGenerationResult",
    "generate_answer",
]
