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
  - Automated tests for startup, endpoints, and unconfigured Neo4j handling
- **Upcoming Phases:** ICMR STW PDF ingestion, Knowledge Graph schema & 14,000+ node construction in Neo4j, guideline retrieval, and citation-backed Q&A.
