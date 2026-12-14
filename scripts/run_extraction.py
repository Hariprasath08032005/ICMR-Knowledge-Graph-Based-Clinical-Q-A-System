"""CLI runner for Phase 3A clinical entity/relationship extraction, normalization, and validation."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.ingestion.knowledge_pipeline import run_knowledge_extraction_pipeline  # noqa: E402


def main() -> int:
    print("Starting Phase 3A Clinical Extraction, Normalization & Validation (M05-M08)...")
    report = run_knowledge_extraction_pipeline()
    print(f"Chunks inspected:                 {report.chunk_audit.total_chunks} (valid={report.chunk_audit.valid_chunks})")
    print(f"Raw entities extracted:           {report.raw_entities_extracted}")
    print(f"Unique entities after normalize:  {report.unique_entities_after_normalization}")
    print(f"Duplicate mentions merged:        {report.duplicate_entity_mentions_merged}")
    print(f"Relationships (deduped):          {report.deduplicated_relationships}")
    print(
        f"  Confirmed (structural):         {report.validation.relationships_confirmed}\n"
        f"  Candidates (pending review):    {report.validation.relationships_pending_review}\n"
        f"  Rejected:                       {report.validation.relationships_rejected}"
    )
    print(f"Entities pending review:          {report.validation.entities_pending_review}")
    print(f"Entities rejected:                {report.validation.entities_rejected}")
    print(f"Missing provenance records:       {report.validation.missing_provenance_records}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
