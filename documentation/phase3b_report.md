# Phase 3B Report — M09, M10 & M11 (Neo4j Schema, Idempotent Ingestion & Graph Audit)

## 1. Environment & Target Database
- **Neo4j Server:** `Neo4j/2026.11.0` (protocol `6.1`)
- **Database:** `icmr-clinical-graph`
- **Python Neo4j Driver:** `neo4j==6.4.1`
- **Configuration Variables (values kept secret in `.env`):** `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`

---

## 2. M09 — Neo4j Graph Schema (`backend/app/graph/neo4j_schema.py`)

Idempotent `IF NOT EXISTS` uniqueness constraints and property indexes:

### Node Labels & Uniqueness Constraints
- `:Document` (`uniq_document_id` on `d.document_id`)
- `:Page` (`uniq_page_id` on `p.page_id`)
- `:Chunk` (`uniq_chunk_id` on `c.chunk_id`)
- `:ClinicalEntity` (`uniq_clinical_entity_id` on `e.entity_id`, with `entity_category` property instead of dynamic labels)
- `:EntityMention` (`uniq_entity_mention_id` on `m.mention_id`)

### Structural & Clinical Relationships
- `(:Document)-[:HAS_PAGE]->(:Page)`
- `(:Document)-[:HAS_CHUNK]->(:Chunk)`
- `(:Page)-[:HAS_CHUNK]->(:Chunk)`
- `(:Chunk)-[:HAS_MENTION]->(:EntityMention)-[:REFERS_TO]->(:ClinicalEntity)`
- `(:Chunk)-[:MENTIONS]->(:ClinicalEntity)`
- Clinical edges between `(:ClinicalEntity)` nodes constrained to `ALLOWED_RELATIONSHIP_TYPES`:
  `HAS_WORKFLOW_STEP`, `REQUIRES_REFERRAL`, `REQUIRES_INVESTIGATION`, `HAS_SYMPTOM`, `APPLIES_TO_POPULATION`, `HAS_TREATMENT`, `HAS_CONTRAINDICATION`, `APPLIES_IN_CARE_SETTING`, `HAS_CLINICAL_SIGN`, `HAS_PROCEDURE`, `NEXT_WORKFLOW_STEP`, `SUPPORTED_BY_EVIDENCE`

### Property Indexes
- `idx_entity_category`, `idx_entity_normalized_key`, `idx_entity_canonical_name`, `idx_entity_validation_status`
- `idx_document_filename`, `idx_page_document_id`, `idx_chunk_document_id`, `idx_chunk_page_start`, `idx_mention_document_id`, `idx_mention_chunk_id`

---

## 3. M10 — Idempotent Ingestion Workflow (`backend/app/graph/neo4j_ingestor.py`)

- Reads Phase 2 (`document_registry.json`, `data/extracted/*.json`, `data/chunks/*.jsonl`) and Phase 3A (`entities.jsonl`, `relationships.jsonl`) outputs.
- Filters out `REJECTED` records; preserves `PENDING_REVIEW` and `VALIDATED` statuses without auto-upgrading clinical assertions.
- Uses batched `UNWIND $rows AS row` + `MERGE` inside `session.execute_write(...)` transactions (default `batch_size=500`, `43` batches executed).
- Supports `--dry-run` to preview intended counts without writing to Neo4j.
- Second live ingestion run verified `before_counts == after_counts` (`14,189` nodes, `31,938` relationships).

---

## 4. M11 — Actual Neo4j Audit Results (`data/reports/graph_audit_report.json`)

### Node Count Breakdown (14,000+ Verification)
| Node Category | Count |
|---|---:|
| Unique Canonical Clinical Entities (`:ClinicalEntity`) | 2,808 |
| Entity Mentions / Source Provenance Records (`:EntityMention`) | 7,692 |
| Document Nodes (`:Document`) | 4 |
| Page Nodes (`:Page`) | 241 |
| Chunk Nodes (`:Chunk`) | 3,444 |
| **Total Neo4j Graph Nodes** | **14,189** |

- **Meets `> 14,000` Total Graph Nodes:** `True` (`14,189` total nodes, zero fabricated records).

### Relationships & Validation Status Breakdown
- **Total Neo4j Relationships:** `31,938` (`30,101` structural/provenance edges + `1,837` clinical edges)
- **Clinical Relationships by Validation Status:**
  - `PENDING_REVIEW`: `949`
  - `VALIDATED` (structural STW workflow steps/order): `888`
  - `REJECTED`: `0`

### Integrity Checks
- **Orphan Entities / Orphan Chunks:** `0 / 0`
- **Missing Provenance (Entities / Chunks / Mentions / Relationships):** `0 / 0 / 0 / 0`
- **Duplicate Canonical IDs across all 5 labels:** `0`
- **Missing Relationship Endpoints:** `0`
- **Phase 3A Cross-Check:** `2,808/2,808` entities matched (`0` unexpected, `0` missing); `1,837/1,837` clinical relationships matched (`0` unexpected, `0` missing)

---

## 5. Verification Commands

```powershell
# M10 Dry Run
.\.venv\Scripts\python.exe scripts/run_graph_ingestion.py --dry-run

# M09 + M10 Live Idempotent Ingestion
.\.venv\Scripts\python.exe scripts/run_graph_ingestion.py

# M11 Graph Audit
.\.venv\Scripts\python.exe scripts/audit_knowledge_graph.py

# Automated Test Suite
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```

---

## 6. Known Limitations
1. Canonical unique clinical concepts total `2,808`; the `14,189` total node count combines canonical entities with legitimate source-derived `Document` (`4`), `Page` (`241`), `Chunk` (`3,444`), and `EntityMention` (`7,692`) provenance nodes.
2. `949` clinical relationships and all `2,808` clinical entities remain `PENDING_REVIEW` pending domain-expert validation.
3. Three pages (`3, 5, 6`) in `STW_Manual_v1.pdf` remain `ocr_required` because Tesseract is not installed.
4. Q&A retrieval (`M12`–`M16`) and UI (`M18`) are not yet implemented in Phase 3B.
