"""CLI runner for M09/M10 Neo4j schema initialization and idempotent graph ingestion."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.graph.neo4j_ingestor import run_neo4j_ingestion  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Initialize Neo4j schema and ingest ICMR Knowledge Graph data idempotently."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute and display intended ingestion counts without writing to Neo4j.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Batch size for UNWIND MERGE transactions (default: 500).",
    )
    parser.add_argument(
        "--skip-schema",
        action="store_true",
        help="Skip Neo4j constraint and index initialization.",
    )
    args = parser.parse_args(argv)

    mode = "DRY RUN" if args.dry_run else "LIVE INGESTION"
    print(f"Starting M10 Neo4j Graph Ingestion ({mode}, batch_size={args.batch_size})...")
    report = run_neo4j_ingestion(
        batch_size=args.batch_size,
        dry_run=args.dry_run,
        skip_schema=args.skip_schema,
    )

    print(f"Target database:            {report.database}")
    print("Intended node/edge counts:")
    for k, v in report.intended_counts.items():
        print(f"  {k}: {v}")
    print(f"Entity validation statuses: {report.entity_validation_breakdown}")
    print(f"Rel validation statuses:    {report.relationship_validation_breakdown}")
    if not report.dry_run:
        print(f"Batches executed:           {report.batches_executed}")
        print(f"Before counts:              {report.before_counts}")
        print(f"After counts:               {report.after_counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
