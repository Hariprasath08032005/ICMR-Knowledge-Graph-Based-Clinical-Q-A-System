# Knowledge Graph-Based Clinical Q&A Pipeline

An evidence-grounded Clinical Question Answering pipeline built around official **Indian Council of Medical Research (ICMR) Standard Treatment Workflows (STWs)**, powered by a **Neo4j Knowledge Graph**, **FastAPI** backend, and **React + Vite + Tailwind CSS** frontend.

> **Educational-Use Disclaimer:** This system is an educational ICMR guideline lookup prototype only. It does **not** diagnose patients, prescribe medications, or replace qualified clinician judgment.

---

## 1. Problem Statement

Clinicians and medical trainees frequently need to consult lengthy, multi-volume ICMR Standard Treatment Workflow PDFs to verify investigations, treatment steps, contraindications, and referral criteria. Keyword search alone lacks clinical structure and provenance, while ungrounded generative AI risks fabricating medical recommendations.

## 2. Project Objectives

1. Ingest official ICMR STW PDFs while preserving document, page, and section provenance.
2. Construct a verifiable Neo4j Clinical Knowledge Graph with **14,000+ genuine, unique nodes** and clinically meaningful relationships.
3. Implement a modular, deterministic **M12–M16** Clinical Q&A pipeline with strict citation and validation checks.
4. Provide an interactive conversational UI and question-specific Neo4j Knowledge Graph explorer.

## 3. Technologies Used

- **Backend:** Python 3.14.2, FastAPI, Uvicorn, Pydantic, `python-dotenv`, PyMuPDF (`pymupdf`), pandas, numpy
- **Graph Database:** Neo4j (`2026.11.0`, database `icmr-clinical-graph`, `neo4j` Python driver `6.4.1`)
- **Frontend:** React, Vite, Tailwind CSS, Lucide React, Fetch API
- **Testing:** `pytest`, `httpx`

## 4. System Architecture

1. **Ingestion & Graph Layer (Phases 2–3B):** PDF registration, text/structure extraction, page- and section-preserving chunking, deterministic clinical entity/relationship extraction, normalization, validation, and idempotent Neo4j ingestion.
2. **Q&A Pipeline Layer (M12–M16):** Sequential, read-only clinical question understanding, guideline selection, graph-backed evidence retrieval, **deterministic extractive** answer generation, and citation validation.
3. **Presentation Layer (Frontend):** ChatGPT-style conversational interface with three response tabs (**Quick Answer**, **Guideline Evidence**, **Detailed Clinical Explanation**), Light/Dark theme, and an interactive question-specific Knowledge Graph explorer.

## 5. Module Descriptions (M12–M16)

- **M12 — Clinical Question Understanding (`POST /qa/understand`):** Validates input, classifies clinical intent (`INVESTIGATION_LOOKUP`, `SYMPTOM_LOOKUP`, `TREATMENT_LOOKUP`, etc.), and extracts candidate entity IDs and concepts without modifying Neo4j.
- **M13 — Clinical Guideline Selection (`POST /qa/select-guidelines`):** Ranks relevant ICMR STW documents and workflows using deterministic entity, workflow, specialty, population, and care-setting signals.
- **M14 — Graph & Evidence Retrieval (`POST /qa/retrieve-evidence`):** Executes read-only, parameterized Cypher queries to retrieve exact ICMR `Chunk` passages with `DIRECT` / `CONTEXTUAL` classification and provenance.
- **M15 — Evidence-Grounded Answer Generation (`POST /qa/generate-answer`):** Uses **deterministic extractive** generation (`EXTRACTIVE_ONLY` / `DETERMINISTIC_EXTRACTIVE`) to return exact source excerpts and structured citations without fabricating clinical text.
- **M16 — Citation & Answer Validation (`POST /qa/validate-answer`):** Verifies citation coverage, source-text matching, and preserves `VALIDATED` vs `PENDING_REVIEW` warnings (`VALID`, `VALID_WITH_WARNINGS`, `INVALID`).

## 6. Neo4j Knowledge Graph

- **Database:** `icmr-clinical-graph` (`14,189` nodes and `31,938` relationships)
- **Node Labels:** `Document`, `Chunk`, `ClinicalEntity` (with `entity_category`), `EntityMention`
- **Relationships:** `HAS_CHUNK`, `MENTIONS`, and clinical relationships (`HAS_SYMPTOM`, `REQUIRES_INVESTIGATION`, `HAS_TREATMENT`, `HAS_WORKFLOW_STEP`, `REQUIRES_REFERRAL`, etc.)
- **Safety:** `VALIDATED` and `PENDING_REVIEW` statuses are strictly separated; all runtime Q&A and graph visualization queries are read-only.

## 7. Clinical PDF Ingestion Workflow

4 official ICMR STW PDFs (`241` total pages, `238` text-extracted pages, `3` OCR-required pages) were processed into `3,069` detected sections, `3,444` provenance-preserving chunks, `2,808` canonical clinical entities, and `1,837` deduplicated relationships.

## 8. API Endpoints

- `GET /` — Application metadata
- `GET /health` — Backend, Neo4j connection, and graph statistics
- `GET /graph/visualization` — Bounded general Neo4j subgraph
- `GET /graph/question-specific` — Question-specific Neo4j subgraph (`entity_ids`, `max_depth`, `limit`)
- `POST /qa/understand` — M12 Question Understanding
- `POST /qa/select-guidelines` — M13 Guideline Selection
- `POST /qa/retrieve-evidence` — M14 Evidence Retrieval
- `POST /qa/generate-answer` — M15 Deterministic Extractive Answer Generation
- `POST /qa/validate-answer` — M16 Citation & Answer Validation

## 9. Installation & Execution

### Backend
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

## 10. Testing Instructions

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

Frontend production build:
```powershell
cd frontend
npm run build
```

## 11. Current Limitations & Future Enhancements

- **Deterministic Extractive Answers:** Current answers are strictly extractive (`DETERMINISTIC_EXTRACTIVE`) from ICMR source chunks rather than LLM-synthesized prose.
- **Future Enhancement:** Semantic vector embeddings (`sentence-transformers/all-MiniLM-L6-v2`) and configurable LLM-based RAG explanations (e.g., Gemini 2.5 Flash) are planned as a future enhancement.
