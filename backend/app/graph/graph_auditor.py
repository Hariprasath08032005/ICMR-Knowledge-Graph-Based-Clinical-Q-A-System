"""M11 — Neo4j Knowledge Graph Audit and 14,000+ Node Verification."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from neo4j import Driver, GraphDatabase
from pydantic import BaseModel, Field

from backend.app.core.config import Settings, get_settings
from backend.app.models.clinical_entity import ALLOWED_RELATIONSHIP_TYPES, ClinicalEntity, ClinicalRelationship


class GraphAuditReport(BaseModel):
    """Comprehensive read-only Neo4j audit report."""

    generated_at: str
    database: str
    total_nodes: int
    meets_14000_threshold: bool
    node_breakdown: dict[str, int] = Field(default_factory=dict)
    nodes_by_label: dict[str, int] = Field(default_factory=dict)
    clinical_entities_by_category: dict[str, int] = Field(default_factory=dict)
    total_relationships: int
    relationships_by_type: dict[str, int] = Field(default_factory=dict)
    clinical_relationships_by_validation_status: dict[str, int] = Field(default_factory=dict)
    document_count: int
    page_count: int
    chunk_count: int
    provenance_mention_count: int
    orphan_entities: int
    orphan_chunks: int
    missing_provenance_entities: int
    missing_provenance_chunks: int
    missing_provenance_mentions: int
    missing_provenance_relationships: int
    duplicate_canonical_ids: dict[str, int] = Field(default_factory=dict)
    missing_relationship_endpoints: int
    phase3a_cross_check: dict[str, Any] = Field(default_factory=dict)
    ingestion_before_counts: dict[str, int] | None = None
    ingestion_after_counts: dict[str, int] | None = None


def _check_phase3a_correspondence(
    driver: Driver,
    database: str,
    data_dir: Path,
) -> dict[str, Any]:
    """Verify Neo4j entities and relationships correspond strictly to Phase 3A outputs."""
    entities_path = data_dir / "processed" / "entities.jsonl"
    rels_path = data_dir / "processed" / "relationships.jsonl"
    expected_entity_ids: set[str] = set()
    expected_rel_ids: set[str] = set()

    if entities_path.is_file():
        for line in entities_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                ent = ClinicalEntity.model_validate(json.loads(line))
                if ent.validation_status != "REJECTED":
                    expected_entity_ids.add(ent.entity_id)

    if rels_path.is_file():
        for line in rels_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rel = ClinicalRelationship.model_validate(json.loads(line))
                if rel.validation_status != "REJECTED":
                    expected_rel_ids.add(rel.relationship_id)

    with driver.session(database=database) as session:
        db_entity_ids = {
            r["id"]
            for r in session.run("MATCH (e:ClinicalEntity) RETURN e.entity_id AS id")
            if r["id"] is not None
        }
        db_rel_ids = {
            r["id"]
            for r in session.run(
                "MATCH ()-[r]->() WHERE r.relationship_id IS NOT NULL RETURN r.relationship_id AS id"
            )
            if r["id"] is not None
        }

    return {
        "phase3a_expected_entities": len(expected_entity_ids),
        "neo4j_entities": len(db_entity_ids),
        "unexpected_entities_in_neo4j": len(db_entity_ids - expected_entity_ids),
        "missing_phase3a_entities_in_neo4j": len(expected_entity_ids - db_entity_ids),
        "phase3a_expected_relationships": len(expected_rel_ids),
        "neo4j_clinical_relationships": len(db_rel_ids),
        "unexpected_relationships_in_neo4j": len(db_rel_ids - expected_rel_ids),
        "missing_phase3a_relationships_in_neo4j": len(expected_rel_ids - db_rel_ids),
    }


def run_graph_audit(
    driver: Driver | None = None,
    settings: Settings | None = None,
    data_dir: Path | None = None,
    save_report: bool = True,
) -> GraphAuditReport:
    """Execute read-only audit queries against Neo4j and cross-check Phase 3A outputs."""
    eff_settings = settings or get_settings()
    base_data = data_dir or eff_settings.data_dir

    owns_driver = driver is None
    if driver is None:
        if not eff_settings.is_neo4j_configured:
            raise ValueError(
                "Missing Neo4j configuration variables: "
                + ", ".join(eff_settings.missing_neo4j_fields)
            )
        driver = GraphDatabase.driver(
            eff_settings.neo4j_uri,
            auth=(
                eff_settings.neo4j_username,
                eff_settings.neo4j_password.get_secret_value(),
            ),
            connection_timeout=5.0,
        )

    try:
        driver.verify_connectivity()
        with driver.session(database=eff_settings.neo4j_database) as session:
            total_nodes = int(session.run("MATCH (n) RETURN count(n) AS cnt").single()["cnt"])
            total_rels = int(session.run("MATCH ()-[r]->() RETURN count(r) AS cnt").single()["cnt"])

            label_rows = session.run(
                "MATCH (n) UNWIND labels(n) AS label "
                "RETURN label, count(*) AS cnt ORDER BY cnt DESC, label ASC"
            ).data()
            nodes_by_label = {str(r["label"]): int(r["cnt"]) for r in label_rows}

            cat_rows = session.run(
                "MATCH (e:ClinicalEntity) "
                "RETURN coalesce(e.entity_category, 'Unknown') AS cat, count(*) AS cnt "
                "ORDER BY cnt DESC, cat ASC"
            ).data()
            entities_by_cat = {str(r["cat"]): int(r["cnt"]) for r in cat_rows}

            rel_type_rows = session.run(
                "MATCH ()-[r]->() RETURN type(r) AS rel_type, count(*) AS cnt "
                "ORDER BY cnt DESC, rel_type ASC"
            ).data()
            rels_by_type = {str(r["rel_type"]): int(r["cnt"]) for r in rel_type_rows}

            rel_status_rows = session.run(
                "MATCH ()-[r]->() WHERE r.relationship_id IS NOT NULL "
                "RETURN coalesce(r.validation_status, 'UNKNOWN') AS status, count(*) AS cnt "
                "ORDER BY status ASC"
            ).data()
            rel_by_status = {str(r["status"]): int(r["cnt"]) for r in rel_status_rows}

            doc_count = nodes_by_label.get("Document", 0)
            page_count = nodes_by_label.get("Page", 0)
            chunk_count = nodes_by_label.get("Chunk", 0)
            entity_count = nodes_by_label.get("ClinicalEntity", 0)
            mention_count = nodes_by_label.get("EntityMention", 0)

            orphan_entities = int(
                session.run(
                    "MATCH (e:ClinicalEntity) WHERE NOT (e)--() RETURN count(e) AS cnt"
                ).single()["cnt"]
            )
            orphan_chunks = int(
                session.run(
                    "MATCH (c:Chunk) WHERE NOT (:Document)-[:HAS_CHUNK]->(c) RETURN count(c) AS cnt"
                ).single()["cnt"]
            )
            missing_prov_entities = int(
                session.run(
                    "MATCH (e:ClinicalEntity) "
                    "WHERE e.source_document_id IS NULL OR e.source_page IS NULL "
                    "OR e.source_chunk_id IS NULL OR e.supporting_text IS NULL "
                    "RETURN count(e) AS cnt"
                ).single()["cnt"]
            )
            missing_prov_chunks = int(
                session.run(
                    "MATCH (c:Chunk) "
                    "WHERE c.document_id IS NULL OR c.page_start IS NULL "
                    "OR c.section_title IS NULL OR c.text IS NULL "
                    "RETURN count(c) AS cnt"
                ).single()["cnt"]
            )
            missing_prov_mentions = int(
                session.run(
                    "MATCH (m:EntityMention) "
                    "WHERE m.source_document_id IS NULL OR m.source_page IS NULL "
                    "OR m.source_chunk_id IS NULL OR m.supporting_text IS NULL "
                    "RETURN count(m) AS cnt"
                ).single()["cnt"]
            )
            missing_prov_rels = int(
                session.run(
                    "MATCH ()-[r]->() "
                    "WHERE r.relationship_id IS NOT NULL AND ("
                    "  r.source_document_id IS NULL OR r.source_page IS NULL "
                    "  OR r.source_chunk_id IS NULL OR r.supporting_text IS NULL"
                    ") RETURN count(r) AS cnt"
                ).single()["cnt"]
            )

            dup_checks = {
                "Document.document_id": "MATCH (n:Document) WITH n.document_id AS id, count(*) AS c WHERE id IS NULL OR c > 1 RETURN count(*) AS cnt",
                "Page.page_id": "MATCH (n:Page) WITH n.page_id AS id, count(*) AS c WHERE id IS NULL OR c > 1 RETURN count(*) AS cnt",
                "Chunk.chunk_id": "MATCH (n:Chunk) WITH n.chunk_id AS id, count(*) AS c WHERE id IS NULL OR c > 1 RETURN count(*) AS cnt",
                "ClinicalEntity.entity_id": "MATCH (n:ClinicalEntity) WITH n.entity_id AS id, count(*) AS c WHERE id IS NULL OR c > 1 RETURN count(*) AS cnt",
                "EntityMention.mention_id": "MATCH (n:EntityMention) WITH n.mention_id AS id, count(*) AS c WHERE id IS NULL OR c > 1 RETURN count(*) AS cnt",
            }
            duplicate_ids = {
                label_prop: int(session.run(q).single()["cnt"])
                for label_prop, q in dup_checks.items()
            }

            missing_endpoints = int(
                session.run(
                    "MATCH (a)-[r]->(b) "
                    "WHERE r.relationship_id IS NOT NULL "
                    "AND (a.entity_id IS NULL OR b.entity_id IS NULL) "
                    "RETURN count(r) AS cnt"
                ).single()["cnt"]
            )

        cross_check = _check_phase3a_correspondence(driver, eff_settings.neo4j_database, base_data)
    finally:
        if owns_driver and driver is not None:
            driver.close()

    before_counts = None
    after_counts = None
    ingestion_rep_path = base_data / "reports" / "graph_ingestion_report.json"
    if ingestion_rep_path.is_file():
        try:
            ing_data = json.loads(ingestion_rep_path.read_text(encoding="utf-8"))
            before_counts = ing_data.get("before_counts")
            after_counts = ing_data.get("after_counts")
        except (OSError, ValueError):
            pass

    node_breakdown = {
        "unique_canonical_clinical_entities": entity_count,
        "entity_mentions": mention_count,
        "document_nodes": doc_count,
        "page_nodes": page_count,
        "chunk_nodes": chunk_count,
        "provenance_records_total": doc_count + page_count + chunk_count + mention_count,
        "total_graph_nodes": total_nodes,
    }

    report = GraphAuditReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        database=eff_settings.neo4j_database,
        total_nodes=total_nodes,
        meets_14000_threshold=total_nodes > 14000,
        node_breakdown=node_breakdown,
        nodes_by_label=nodes_by_label,
        clinical_entities_by_category=entities_by_cat,
        total_relationships=total_rels,
        relationships_by_type=rels_by_type,
        clinical_relationships_by_validation_status=rel_by_status,
        document_count=doc_count,
        page_count=page_count,
        chunk_count=chunk_count,
        provenance_mention_count=mention_count,
        orphan_entities=orphan_entities,
        orphan_chunks=orphan_chunks,
        missing_provenance_entities=missing_prov_entities,
        missing_provenance_chunks=missing_prov_chunks,
        missing_provenance_mentions=missing_prov_mentions,
        missing_provenance_relationships=missing_prov_rels,
        duplicate_canonical_ids=duplicate_ids,
        missing_relationship_endpoints=missing_endpoints,
        phase3a_cross_check=cross_check,
        ingestion_before_counts=before_counts,
        ingestion_after_counts=after_counts,
    )

    if save_report:
        reports_dir = base_data / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / "graph_audit_report.json").write_text(
            json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        (reports_dir / "graph_audit_summary.md").write_text(
            _format_audit_markdown(report),
            encoding="utf-8",
        )

    return report


def _format_audit_markdown(report: GraphAuditReport) -> str:
    lines = [
        "# Knowledge Graph Audit Report (M11)",
        "",
        f"- **Generated At (UTC):** {report.generated_at}",
        f"- **Neo4j Database:** `{report.database}`",
        f"- **Total Neo4j Graph Nodes:** `{report.total_nodes:,}`",
        f"- **14,000+ Node Threshold Met (`> 14,000`):** `{report.meets_14000_threshold}`",
        f"- **Total Neo4j Relationships:** `{report.total_relationships:,}`",
        "",
        "## Node Count Distinction",
        "",
        "| Metric | Count |",
        "|---|---:|",
        f"| Unique Canonical Clinical Entities (`:ClinicalEntity`) | {report.node_breakdown['unique_canonical_clinical_entities']:,} |",
        f"| Entity Mentions / Provenance Records (`:EntityMention`) | {report.node_breakdown['entity_mentions']:,} |",
        f"| Document Nodes (`:Document`) | {report.document_count:,} |",
        f"| Page Nodes (`:Page`) | {report.page_count:,} |",
        f"| Chunk Nodes (`:Chunk`) | {report.chunk_count:,} |",
        f"| **Total Graph Nodes** | **{report.total_nodes:,}** |",
        "",
        "## Clinical Entities by Category",
        "",
        "| Category | Count |",
        "|---|---:|",
    ]
    for cat, cnt in report.clinical_entities_by_category.items():
        lines.append(f"| {cat} | {cnt:,} |")

    lines.extend(["", "## Relationships by Type", "", "| Type | Count |", "|---|---:|"])
    for rtype, cnt in report.relationships_by_type.items():
        lines.append(f"| `{rtype}` | {cnt:,} |")

    lines.extend(
        [
            "",
            "## Clinical Relationship Validation Status Breakdown",
            "",
        ]
    )
    for status, cnt in report.clinical_relationships_by_validation_status.items():
        lines.append(f"- **{status}:** {cnt:,}")

    lines.extend(
        [
            "",
            "## Integrity & Provenance Checks",
            "",
            f"- **Orphan Entities:** {report.orphan_entities}",
            f"- **Orphan Chunks:** {report.orphan_chunks}",
            f"- **Missing Provenance (Entities / Chunks / Mentions / Relationships):** "
            f"{report.missing_provenance_entities} / {report.missing_provenance_chunks} / "
            f"{report.missing_provenance_mentions} / {report.missing_provenance_relationships}",
            f"- **Duplicate Canonical IDs:** {report.duplicate_canonical_ids}",
            f"- **Missing Relationship Endpoints:** {report.missing_relationship_endpoints}",
            f"- **Phase 3A Cross-Check:** `{report.phase3a_cross_check}`",
            "",
        ]
    )
    return "\n".join(lines)
