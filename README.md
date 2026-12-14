# Knowledge Graph-Based Clinical Q&A Pipeline

An evidence-grounded Clinical Question Answering pipeline built around official Indian Council of Medical Research (ICMR) Standard Treatment Workflows (STWs) and approved clinical guidelines, powered by a Neo4j Knowledge Graph and FastAPI.

## Technology Stack

- **Language:** Python 3.14.2 (with `.venv` virtual environment)
- **Backend API:** FastAPI + Uvicorn + Pydantic
- **Graph Database:** Neo4j (`neo4j` Python driver)
- **Document Processing:** PyMuPDF (`pymupdf`), pandas, numpy
- **Testing:** pytest, httpx
- **Configuration:** `python-dotenv`

## Project Structure

```text
Knowledge Graph-Based Clinical Q&A Pipeline/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI route handlers
│   │   ├── core/         # Environment & settings configuration
│   │   ├── graph/        # Neo4j connectivity and graph access
│   │   ├── ingestion/    # ICMR PDF parsing & chunking (upcoming)
│   │   ├── models/       # Domain models (upcoming)
│   │   ├── qa/           # Evidence-grounded Q&A pipeline (upcoming)
│   │   ├── schemas/      # Pydantic request/response schemas
│   │   └── services/     # Application service layer
│   ├── tests/            # Automated pytest test suite
│   └── main.py           # Backend entry point
├── data/
│   ├── raw/icmr_pdfs/    # Official ICMR STW PDFs
│   ├── extracted/        # Extracted text artifacts
│   ├── processed/        # Normalized records
│   ├── chunks/           # Structured document chunks
│   ├── graph_data/       # Graph export/import artifacts
│   └── reports/          # Audit & verification reports
├── documentation/
├── frontend/             # Reserved for future UI phases
├── scripts/              # Utility & pipeline scripts
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Installation

Create and activate the virtual environment, then install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Environment Setup

Copy `.env.example` to `.env` and populate your local Neo4j and LLM credentials (do not commit `.env`):

```powershell
Copy-Item .env.example .env
```

Required variables in `.env`:
- `NEO4J_URI`
- `NEO4J_USERNAME`
- `NEO4J_PASSWORD`
- `NEO4J_DATABASE` (defaults to `neo4j`)
- `LLM_PROVIDER`
- `LLM_API_KEY`
- `LLM_MODEL`

Note: The backend starts safely even before Neo4j or LLM credentials are configured.

## Running the Backend

Start the FastAPI server from the project root:

```powershell
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000
```

## API Endpoints & Documentation

- **Root:** `http://127.0.0.1:8000/` (`GET /`)
- **Health Check:** `http://127.0.0.1:8000/health` (`GET /health`)
- **Interactive Swagger Docs:** `http://127.0.0.1:8000/docs`

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe backend/tests -v
```

## Current Implementation Status

- **Phase 1 (Project Initialization & Environment Setup):** Completed
  - Repository structure and Python `.venv` configured
  - Environment configuration and non-fatal missing-credential validation
  - FastAPI baseline (`GET /`, `GET /health`, `/docs`)
- **Phase 2 (M02–M04: Registry, PDF Extraction & Chunking):** Completed
  - `4` official ICMR STW PDFs (`241` total pages, `238` extracted, `3` OCR-required, `3,444` provenance-preserving chunks)
- **Phase 3A (M05–M08: Clinical Entity/Relation Extraction, Normalization & Validation):** Completed
  - `7,692` raw entity mentions → `2,808` unique normalized `:ClinicalEntity` records (`4,884` duplicate mentions merged with provenance preserved)
  - `1,837` deduplicated clinical relationships (`888` structural `VALIDATED`, `949` clinical `PENDING_REVIEW`, `0` rejected)
- **Phase 3B (M09–M11: Neo4j Schema, Idempotent Graph Ingestion & Audit):** Completed
  - Target Neo4j database `icmr-clinical-graph` initialized with `5` uniqueness constraints and `10` property indexes
  - `14,189` total graph nodes (`4` `:Document`, `241` `:Page`, `3,444` `:Chunk`, `2,808` `:ClinicalEntity`, `7,692` `:EntityMention`) and `31,938` relationships ingested idempotently
  - Full audit verified (`0` orphans, `0` missing provenance, `0` duplicate IDs) — see [phase3b_report.md](documentation/phase3b_report.md)
- **Upcoming Phases:** Guideline retrieval, evidence-grounded Q&A endpoints (`M12`–`M17`), evaluation, and UI (`M18`).

## Pipeline Commands (Phases 2–3B)

```powershell
# Phase 2: Document Registry, PDF Extraction, Chunking
.\.venv\Scripts\python.exe scripts/run_ingestion.py

# Phase 3A: Entity & Relationship Extraction, Normalization, Validation
.\.venv\Scripts\python.exe scripts/run_extraction.py

# Phase 3B: Neo4j Dry Run, Live Idempotent Ingestion, and Graph Audit
.\.venv\Scripts\python.exe scripts/run_graph_ingestion.py --dry-run
.\.venv\Scripts\python.exe scripts/run_graph_ingestion.py
.\.venv\Scripts\python.exe scripts/audit_knowledge_graph.py
```
