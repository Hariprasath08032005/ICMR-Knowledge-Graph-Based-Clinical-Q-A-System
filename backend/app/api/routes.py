"""Core API routes for service metadata and health checks."""


from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.app.core.config import get_settings
from backend.app.graph.neo4j_client import (
    fetch_graph_visualization,
    fetch_question_specific_graph,
)

from backend.app.qa.evidence_retriever import (
    EvidenceRetrievalDatabaseError,
    EvidenceRetrievalResult,
    retrieve_evidence,
)
from backend.app.qa.guideline_selector import (
    GuidelineSelectionDatabaseError,
    GuidelineSelectionResult,
    select_guidelines,
)
from backend.app.qa.question_understanding import (
    QuestionUnderstandingResult,
    QuestionValidationError,
    understand_question,
)
from backend.app.qa.answer_generator import (
    AnswerGenerationResult,
    generate_answer,
)
from backend.app.qa.answer_validator import (
    CitationValidationResult,
    validate_answer,
)

from backend.app.schemas.system import HealthResponse, RootResponse
from backend.app.services.health import get_health_report

router = APIRouter()


class UnderstandQuestionRequest(BaseModel):
    """Request payload for M12 clinical question understanding."""

    question: str


class SelectGuidelinesRequest(BaseModel):
    """Request payload for M13 guideline selection (raw question or M12 output)."""

    question: str | None = None
    parsed_question: QuestionUnderstandingResult | None = None
    top_k: int = 5


class RetrieveEvidenceRequest(BaseModel):
    """Request payload for M14 evidence retrieval (M13 output, M12 output, or raw question)."""

    selection_result: GuidelineSelectionResult | None = None
    parsed_question: QuestionUnderstandingResult | None = None
    question: str | None = None
    top_k: int = 10


class ValidateAnswerRequest(BaseModel):
    """Request payload for M16 citation and answer validation."""

    retrieval_result: dict[str, Any]
    answer_result: dict[str, Any]

class GenerateAnswerRequest(BaseModel):
    """Request payload for M15 extractive answer generation."""

    retrieval_result: EvidenceRetrievalResult
    max_evidence: int = 5


@router.get("/", response_model=RootResponse, summary="Application root")
def read_root() -> RootResponse:
    """Return project name, application status, and current version."""
    settings = get_settings()
    return RootResponse(
        project_name=settings.project_name,
        status="running",
        version=settings.app_version,
    )


@router.get("/health", response_model=HealthResponse, summary="System health check")
def read_health() -> HealthResponse:
    """Return backend, Neo4j, document ingestion, and graph statistics status."""
    settings = get_settings()
    return get_health_report(settings)


@router.get("/graph/visualization", summary="Read-only bounded Neo4j subgraph")
def get_graph_visualization(limit: int = 50, search: str | None = None) -> dict[str, Any]:
    """Return a bounded read-only Neo4j subgraph for interactive visualization."""
    settings = get_settings()
    return fetch_graph_visualization(settings=settings, limit=limit, search=search)


@router.get("/graph/question-specific", summary="Read-only question-specific Neo4j subgraph")
def get_question_specific_graph(
    question: str | None = None,
    entity_ids: str | None = None,
    entity_name: str | None = None,
    max_depth: int = 1,
    limit: int = 30,
) -> dict[str, Any]:
    """Return a bounded read-only Neo4j subgraph for M12 matched entities."""
    settings = get_settings()
    parsed_ids = [e.strip() for e in (entity_ids or "").split(",") if e.strip()]
    return fetch_question_specific_graph(
        settings=settings,
        entity_ids=parsed_ids,
        entity_name=entity_name,
        question=question,
        max_depth=max_depth,
        limit=limit,
    )


@router.post(
    "/qa/understand",
    response_model=QuestionUnderstandingResult,
    summary="M12 clinical question understanding",
)
def parse_clinical_question(req: UnderstandQuestionRequest) -> QuestionUnderstandingResult:
    """Parse and classify a clinical question without querying or modifying Neo4j."""
    try:
        return understand_question(req.question)
    except QuestionValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/qa/select-guidelines",
    response_model=GuidelineSelectionResult,
    summary="M13 clinical guideline selection",
)
def select_clinical_guidelines(req: SelectGuidelinesRequest) -> GuidelineSelectionResult:
    """Select and rank relevant ICMR guidelines from Neo4j using M12 output."""
    if req.parsed_question is not None:
        parsed = req.parsed_question
    elif req.question is not None:
        try:
            parsed = understand_question(req.question)
        except QuestionValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        raise HTTPException(
            status_code=422,
            detail="Either 'question' or 'parsed_question' must be provided.",
        )

    try:
        return select_guidelines(parsed_question=parsed, top_k=max(1, min(req.top_k, 20)))
    except GuidelineSelectionDatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post(
    "/qa/retrieve-evidence",
    response_model=EvidenceRetrievalResult,
    summary="M14 graph & evidence retrieval",
)
def retrieve_guideline_evidence(req: RetrieveEvidenceRequest) -> EvidenceRetrievalResult:
    """Retrieve original ICMR evidence chunks from Neo4j for M13 selected guidelines."""
    if req.top_k <= 0:
        raise HTTPException(status_code=422, detail="top_k must be a positive integer.")

    parsed = req.parsed_question
    selection = req.selection_result

    if selection is None:
        if parsed is None:
            if req.question is None:
                raise HTTPException(
                    status_code=422,
                    detail="Provide 'selection_result', 'parsed_question', or 'question'.",
                )
            try:
                parsed = understand_question(req.question)
            except QuestionValidationError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            selection = select_guidelines(parsed_question=parsed)
        except GuidelineSelectionDatabaseError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        return retrieve_evidence(
            selection_result=selection,
            parsed_question=parsed,
            top_k=min(req.top_k, 50),
        )
    except EvidenceRetrievalDatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc



@router.post(
    "/qa/generate-answer",
    response_model=AnswerGenerationResult,
    summary="M15 evidence-grounded answer generation",
)
def generate_clinical_answer(
    req: GenerateAnswerRequest,
) -> AnswerGenerationResult:
    """Assemble verbatim ICMR evidence excerpts with source citations."""

    if req.max_evidence <= 0 or req.max_evidence > 20:
        raise HTTPException(
            status_code=422,
            detail="max_evidence must be between 1 and 20.",
        )

    return generate_answer(
        retrieval_result=req.retrieval_result,
        max_evidence=req.max_evidence,
    )



@router.post(
    "/qa/validate-answer",
    response_model=CitationValidationResult,
    summary="M16 citation and answer validation",
)
def validate_clinical_answer(
    req: ValidateAnswerRequest,
) -> CitationValidationResult:
    """Validate M15 answer excerpts and citations against M14 evidence."""

    return validate_answer(
        retrieval_result=req.retrieval_result,
        answer_result=req.answer_result,
    )