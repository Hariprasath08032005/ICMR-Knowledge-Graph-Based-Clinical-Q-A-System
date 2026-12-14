"""CLI runner for M11 Neo4j Knowledge Graph audit."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.graph.graph_auditor import run_graph_audit  # noqa: E402


def main() -> int:
    print("Running M11 Knowledge Graph Audit...")
    report = run_graph_audit()
    print(f"Database:                    {report.database}")
    print(f"Total Neo4j nodes:           {report.total_nodes:,}")
    print(f"Meets >14,000 threshold:     {report.meets_14000_threshold}")
    print("Nodes by label:")
    for label, cnt in report.nodes_by_label.items():
        print(f"  {label}: {cnt:,}")
    print(f"Total Neo4j relationships:   {report.total_relationships:,}")
    print(f"Rel validation statuses:     {report.clinical_relationships_by_validation_status}")
    print(f"Orphan entities / chunks:    {report.orphan_entities} / {report.orphan_chunks}")
    print(f"Duplicate canonical IDs:     {report.duplicate_canonical_ids}")
    print(f"Missing rel endpoints:       {report.missing_relationship_endpoints}")
    print(f"Phase 3A cross-check:        {report.phase3a_cross_check}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
