from backend.app.qa.answer_validator import validate_answer


def make_payload():
    source_text = (
        "BASIC INVESTIGATIONS:\\n• Hemograms\\n• Blood sugar, Creatinine"
    )
    retrieval = {
        "original_question": "What investigations are recommended?",
        "intent": "INVESTIGATION_LOOKUP",
        "retrieval_status": "SUCCESS",
        "safety_notice": "Educational ICMR guideline lookup only.",
        "retrieved_evidence": [{
            "chunk_id": "chunk-1",
            "document_id": "doc-1",
            "filename": "source.pdf",
            "page_number": 10,
            "page_end": 10,
            "section_title": "BASIC INVESTIGATIONS",
            "original_text": source_text,
            "evidence_type": "DIRECT",
            "relationship_validation_status": {"PENDING_REVIEW": 1},
        }],
    }
    answer = {
        "original_question": "What investigations are recommended?",
        "answer_text": "[C1] " + source_text,
        "generation_status": "EXTRACTIVE_ONLY",
        "excerpts": [{
            "citation_id": "C1",
            "exact_text": source_text,
            "evidence_type": "DIRECT",
            "relevance_score": 0.9,
            "relationship_validation_status": {"PENDING_REVIEW": 1},
        }],
        "citations": [{
            "citation_id": "C1",
            "chunk_id": "chunk-1",
            "document_id": "doc-1",
            "filename": "source.pdf",
            "page_number": 10,
            "page_end": 10,
            "section_title": "BASIC INVESTIGATIONS",
            "evidence_type": "DIRECT",
        }],
    }
    return retrieval, answer


def test_valid_exact_excerpt_and_citation():
    retrieval, answer = make_payload()
    result = validate_answer(retrieval, answer)
    assert result.is_valid is True
    assert result.citation_coverage == 1.0
    assert result.evidence_match_count == 1
    assert result.validation_status == "VALID_WITH_WARNINGS"
    assert result.pending_review_citation_ids == ["C1"]


def test_rejects_excerpt_not_found_in_source():
    retrieval, answer = make_payload()
    answer["excerpts"][0]["exact_text"] = "Invented investigation"
    result = validate_answer(retrieval, answer)
    assert result.is_valid is False
    assert any(i.code == "EXCERPT_NOT_IN_SOURCE" for i in result.issues)


def test_rejects_wrong_page_metadata():
    retrieval, answer = make_payload()
    answer["citations"][0]["page_number"] = 99
    result = validate_answer(retrieval, answer)
    assert result.is_valid is False
    assert any(i.code == "CITATION_METADATA_MISMATCH" for i in result.issues)


def test_rejects_missing_citation_marker():
    retrieval, answer = make_payload()
    answer["answer_text"] = "Here is an excerpt with no citation marker."
    result = validate_answer(retrieval, answer)
    assert result.is_valid is False
    assert any(i.code == "CITATION_MARKER_MISSING" for i in result.issues)


def test_flags_possible_off_topic_section_without_rewriting():
    retrieval, answer = make_payload()
    retrieval["intent"] = "INVESTIGATION_LOOKUP"
    answer["excerpts"][0]["exact_text"] += (
        "\\nMEASURES TO REDUCE BLEEDING RISK\\n• Example source text"
    )
    retrieval["retrieved_evidence"][0]["original_text"] = answer["excerpts"][0]["exact_text"]
    answer["citations"][0]["section_title"] = "DESIRABLE INVESTIGATIONS"
    result = validate_answer(retrieval, answer)
    assert "C1" in result.scope_review_citation_ids
    assert any(i.code == "POSSIBLE_SCOPE_MISMATCH" for i in result.issues)


def test_rejects_unknown_citation_marker():
    retrieval, answer = make_payload()
    answer["answer_text"] += "\\n[C9]"
    result = validate_answer(retrieval, answer)
    assert result.is_valid is False
    assert any(i.code == "UNKNOWN_CITATION_MARKER" for i in result.issues)
