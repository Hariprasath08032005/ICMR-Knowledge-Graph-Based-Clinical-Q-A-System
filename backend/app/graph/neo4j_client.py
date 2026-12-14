"""Neo4j connectivity and read-only graph statistics helper."""

from __future__ import annotations

from typing import Any

from neo4j import GraphDatabase
from neo4j.exceptions import Neo4jError

from backend.app.core.config import Settings
from backend.app.schemas.system import DatabaseStatus, GraphStatistics


def check_neo4j_status_and_stats(
    settings: Settings,
) -> tuple[DatabaseStatus, GraphStatistics]:
    """Check Neo4j connection and return live node/relationship counts if configured."""
    if not settings.is_neo4j_configured:
        return (
            DatabaseStatus(
                configured=False,
                connected=False,
                status="not_configured",
                database=settings.neo4j_database,
                missing_fields=settings.missing_neo4j_fields,
                detail="Neo4j credentials are not configured.",
            ),
            GraphStatistics(available=False, node_count=None, relationship_count=None),
        )

    driver = None
    try:
        driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_username, settings.neo4j_password.get_secret_value()),
            connection_timeout=3.0,
        )
        driver.verify_connectivity()
        with driver.session(database=settings.neo4j_database) as session:
            node_record = session.run("MATCH (n) RETURN count(n) AS count").single()
            rel_record = session.run("MATCH ()-[r]->() RETURN count(r) AS count").single()
            node_count = int(node_record["count"]) if node_record else 0
            rel_count = int(rel_record["count"]) if rel_record else 0

        return (
            DatabaseStatus(
                configured=True,
                connected=True,
                status="connected",
                database=settings.neo4j_database,
                missing_fields=[],
                detail="Connected to Neo4j.",
            ),
            GraphStatistics(
                available=True,
                node_count=node_count,
                relationship_count=rel_count,
            ),
        )
    except (Neo4jError, OSError, ValueError) as exc:
        return (
            DatabaseStatus(
                configured=True,
                connected=False,
                status="connection_error",
                database=settings.neo4j_database,
                missing_fields=[],
                detail=f"Neo4j connection failed: {type(exc).__name__}",
            ),
            GraphStatistics(available=False, node_count=None, relationship_count=None),
        )
    finally:
        if driver is not None:
            driver.close()


def fetch_graph_visualization(
    settings: Settings,
    limit: int = 50,
    search: str | None = None,
) -> dict[str, Any]:
    """Read-only bounded Neo4j subgraph query for frontend visualization."""
    if not settings.is_neo4j_configured:
        return {
            "available": False,
            "database": settings.neo4j_database,
            "nodes": [],
            "edges": [],
            "node_count": 0,
            "edge_count": 0,
            "detail": "Neo4j credentials are not configured.",
        }

    bounded_limit = max(1, min(int(limit), 100))
    search_term = (search or "").strip().lower()
    driver = None
    try:
        driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_username, settings.neo4j_password.get_secret_value()),
            connection_timeout=4.0,
        )
        driver.verify_connectivity()
        cypher = """
        MATCH (s:ClinicalEntity)-[r]->(t:ClinicalEntity)
        WHERE r.relationship_id IS NOT NULL
          AND (
            $search = ''
            OR toLower(s.canonical_name) CONTAINS $search
            OR toLower(t.canonical_name) CONTAINS $search
          )
        WITH s, r, t
        LIMIT $limit
        RETURN s.entity_id AS src_id,
               s.canonical_name AS src_label,
               coalesce(s.entity_category, 'ClinicalEntity') AS src_cat,
               coalesce(s.validation_status, 'PENDING_REVIEW') AS src_status,
               s.source_document_id AS src_doc,
               s.source_page AS src_page,
               t.entity_id AS tgt_id,
               t.canonical_name AS tgt_label,
               coalesce(t.entity_category, 'ClinicalEntity') AS tgt_cat,
               coalesce(t.validation_status, 'PENDING_REVIEW') AS tgt_status,
               t.source_document_id AS tgt_doc,
               t.source_page AS tgt_page,
               r.relationship_id AS rel_id,
               type(r) AS rel_type,
               coalesce(r.validation_status, 'PENDING_REVIEW') AS rel_status
        """
        with driver.session(database=settings.neo4j_database) as session:
            rows = session.execute_read(
                lambda tx: tx.run(cypher, limit=bounded_limit, search=search_term).data()
            )

        nodes_by_id: dict[str, dict[str, Any]] = {}
        edges: list[dict[str, Any]] = []
        seen_edges: set[str] = set()

        for row in rows:
            for prefix in ("src", "tgt"):
                nid = str(row[f"{prefix}_id"])
                if nid not in nodes_by_id:
                    nodes_by_id[nid] = {
                        "id": nid,
                        "label": str(row[f"{prefix}_label"] or nid),
                        "category": str(row[f"{prefix}_cat"]),
                        "validation_status": str(row[f"{prefix}_status"]),
                        "source_document_id": row[f"{prefix}_doc"],
                        "source_page": row[f"{prefix}_page"],
                    }
            rid = str(row["rel_id"])
            if rid not in seen_edges:
                seen_edges.add(rid)
                edges.append(
                    {
                        "id": rid,
                        "type": str(row["rel_type"]),
                        "source": str(row["src_id"]),
                        "target": str(row["tgt_id"]),
                        "validation_status": str(row["rel_status"]),
                    }
                )

        nodes = list(nodes_by_id.values())[:bounded_limit]
        allowed_ids = {n["id"] for n in nodes}
        filtered_edges = [
            e for e in edges if e["source"] in allowed_ids and e["target"] in allowed_ids
        ]
        return {
            "available": True,
            "database": settings.neo4j_database,
            "nodes": nodes,
            "edges": filtered_edges,
            "node_count": len(nodes),
            "edge_count": len(filtered_edges),
            "detail": "ok" if nodes else "No matching graph data found.",
        }
    except (Neo4jError, OSError, ValueError) as exc:
        return {
            "available": False,
            "database": settings.neo4j_database,
            "nodes": [],
            "edges": [],
            "node_count": 0,
            "edge_count": 0,
            "detail": f"Neo4j query failed: {type(exc).__name__}",
        }
    finally:
        if driver is not None:
            driver.close()
