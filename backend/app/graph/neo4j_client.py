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


def fetch_question_specific_graph(
    settings: Settings,
    entity_ids: list[str] | None = None,
    entity_name: str | None = None,
    question: str | None = None,
    max_depth: int = 1,
    limit: int = 30,
) -> dict[str, Any]:
    """Read-only question-specific Neo4j subgraph centered on M12 matched entities."""
    clean_ids = [eid.strip() for eid in (entity_ids or []) if eid and eid.strip()]
    clean_name = (entity_name or "").strip().lower()
    query_text = (question or entity_name or "").strip()

    if not clean_ids and not clean_name:
        return {
            "available": True,
            "query": query_text,
            "matched_entities": [],
            "nodes": [],
            "relationships": [],
            "node_count": 0,
            "relationship_count": 0,
            "message": "No clinical entities provided for question-specific graph lookup.",
        }

    if not settings.is_neo4j_configured:
        return {
            "available": False,
            "query": query_text,
            "matched_entities": [],
            "nodes": [],
            "relationships": [],
            "node_count": 0,
            "relationship_count": 0,
            "message": "Neo4j credentials are not configured.",
        }

    depth = max(1, min(int(max_depth), 2))
    max_nodes = max(1, min(int(limit), 30))
    max_rels = 50
    driver = None
    try:
        driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_username, settings.neo4j_password.get_secret_value()),
            connection_timeout=4.0,
        )
        driver.verify_connectivity()

        seed_cypher = """
        MATCH (seed:ClinicalEntity)
        WHERE (size($entity_ids) > 0 AND seed.entity_id IN $entity_ids)
           OR (size($entity_ids) = 0 AND $entity_name <> '' AND toLower(seed.canonical_name) CONTAINS $entity_name)
        RETURN seed.entity_id AS id,
               seed.canonical_name AS label,
               coalesce(seed.entity_category, 'ClinicalEntity') AS category,
               coalesce(seed.validation_status, 'PENDING_REVIEW') AS validation_status,
               seed.source_document_id AS source_document_id,
               seed.source_page AS source_page
        LIMIT 10
        """
        rel_cypher = f"""
        MATCH (seed:ClinicalEntity)
        WHERE seed.entity_id IN $seed_ids
        MATCH p = (seed)-[*1..{depth}]-(other:ClinicalEntity)
        WITH relationships(p) AS rel_list
        UNWIND rel_list AS rel
        WITH DISTINCT rel
        WHERE rel.relationship_id IS NOT NULL
        WITH startNode(rel) AS s, rel, endNode(rel) AS t
        LIMIT $max_rels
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
               rel.relationship_id AS rel_id,
               type(rel) AS rel_type,
               coalesce(rel.validation_status, 'PENDING_REVIEW') AS rel_status,
               rel.source_document_id AS rel_doc,
               rel.source_page AS rel_page,
               rel.source_section AS rel_section
        """

        with driver.session(database=settings.neo4j_database) as session:
            seed_rows = session.execute_read(
                lambda tx: tx.run(
                    seed_cypher,
                    entity_ids=clean_ids,
                    entity_name=clean_name,
                ).data()
            )
            if not seed_rows:
                return {
                    "available": True,
                    "query": query_text,
                    "matched_entities": [],
                    "nodes": [],
                    "relationships": [],
                    "node_count": 0,
                    "relationship_count": 0,
                    "message": "No matching clinical entity was found in the Neo4j graph.",
                }

            seed_ids = [str(r["id"]) for r in seed_rows]
            rel_rows = session.execute_read(
                lambda tx: tx.run(
                    rel_cypher,
                    seed_ids=seed_ids,
                    max_rels=max_rels,
                ).data()
            )

        nodes_by_id: dict[str, dict[str, Any]] = {}
        for sr in seed_rows:
            nid = str(sr["id"])
            nodes_by_id[nid] = {
                "id": nid,
                "label": str(sr["label"] or nid),
                "category": str(sr["category"]),
                "validation_status": str(sr["validation_status"]),
                "source_document_id": sr["source_document_id"],
                "source_page": sr["source_page"],
                "is_seed": True,
            }

        rels_out: list[dict[str, Any]] = []
        seen_rels: set[str] = set()
        for row in rel_rows:
            for prefix in ("src", "tgt"):
                nid = str(row[f"{prefix}_id"])
                if nid not in nodes_by_id and len(nodes_by_id) < max_nodes:
                    nodes_by_id[nid] = {
                        "id": nid,
                        "label": str(row[f"{prefix}_label"] or nid),
                        "category": str(row[f"{prefix}_cat"]),
                        "validation_status": str(row[f"{prefix}_status"]),
                        "source_document_id": row[f"{prefix}_doc"],
                        "source_page": row[f"{prefix}_page"],
                        "is_seed": nid in seed_ids,
                    }
            rid = str(row["rel_id"])
            src_id = str(row["src_id"])
            tgt_id = str(row["tgt_id"])
            if rid not in seen_rels and src_id in nodes_by_id and tgt_id in nodes_by_id:
                seen_rels.add(rid)
                rels_out.append(
                    {
                        "id": rid,
                        "type": str(row["rel_type"]),
                        "source": src_id,
                        "target": tgt_id,
                        "validation_status": str(row["rel_status"]),
                        "source_document_id": row.get("rel_doc"),
                        "source_page": row.get("rel_page"),
                        "source_section": row.get("rel_section"),
                    }
                )

        nodes = list(nodes_by_id.values())[:max_nodes]
        return {
            "available": True,
            "query": query_text,
            "matched_entities": seed_rows,
            "nodes": nodes,
            "relationships": rels_out,
            "node_count": len(nodes),
            "relationship_count": len(rels_out),
            "message": "Question-specific graph retrieved successfully.",
        }
    except (Neo4jError, OSError, ValueError) as exc:
        return {
            "available": False,
            "query": query_text,
            "matched_entities": [],
            "nodes": [],
            "relationships": [],
            "node_count": 0,
            "relationship_count": 0,
            "message": f"Neo4j query failed: {type(exc).__name__}",
        }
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


def fetch_question_specific_graph(
    settings: Settings,
    entity_ids: list[str] | None = None,
    entity_name: str | None = None,
    question: str | None = None,
    max_depth: int = 1,
    limit: int = 30,
) -> dict[str, Any]:
    """Read-only question-specific Neo4j subgraph centered on M12 matched entities."""
    clean_ids = [eid.strip() for eid in (entity_ids or []) if eid and eid.strip()]
    clean_name = (entity_name or "").strip().lower()
    query_text = (question or entity_name or "").strip()

    if not clean_ids and not clean_name:
        return {
            "available": True,
            "query": query_text,
            "matched_entities": [],
            "nodes": [],
            "relationships": [],
            "node_count": 0,
            "relationship_count": 0,
            "message": "No clinical entities provided for question-specific graph lookup.",
        }

    if not settings.is_neo4j_configured:
        return {
            "available": False,
            "query": query_text,
            "matched_entities": [],
            "nodes": [],
            "relationships": [],
            "node_count": 0,
            "relationship_count": 0,
            "message": "Neo4j credentials are not configured.",
        }

    depth = max(1, min(int(max_depth), 2))
    max_nodes = max(1, min(int(limit), 30))
    max_rels = 50
    driver = None
    try:
        driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_username, settings.neo4j_password.get_secret_value()),
            connection_timeout=4.0,
        )
        driver.verify_connectivity()

        seed_cypher = """
        MATCH (seed:ClinicalEntity)
        WHERE (size($entity_ids) > 0 AND seed.entity_id IN $entity_ids)
           OR (size($entity_ids) = 0 AND $entity_name <> '' AND toLower(seed.canonical_name) CONTAINS $entity_name)
        RETURN seed.entity_id AS id,
               seed.canonical_name AS label,
               coalesce(seed.entity_category, 'ClinicalEntity') AS category,
               coalesce(seed.validation_status, 'PENDING_REVIEW') AS validation_status,
               seed.source_document_id AS source_document_id,
               seed.source_page AS source_page
        LIMIT 10
        """
        rel_cypher = f"""
        MATCH (seed:ClinicalEntity)
        WHERE seed.entity_id IN $seed_ids
        MATCH p = (seed)-[*1..{depth}]-(other:ClinicalEntity)
        WITH relationships(p) AS rel_list
        UNWIND rel_list AS rel
        WITH DISTINCT rel
        WHERE rel.relationship_id IS NOT NULL
        WITH startNode(rel) AS s, rel, endNode(rel) AS t
        LIMIT $max_rels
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
               rel.relationship_id AS rel_id,
               type(rel) AS rel_type,
               coalesce(rel.validation_status, 'PENDING_REVIEW') AS rel_status,
               rel.source_document_id AS rel_doc,
               rel.source_page AS rel_page,
               rel.source_section AS rel_section
        """

        with driver.session(database=settings.neo4j_database) as session:
            seed_rows = session.execute_read(
                lambda tx: tx.run(
                    seed_cypher,
                    entity_ids=clean_ids,
                    entity_name=clean_name,
                ).data()
            )
            if not seed_rows:
                return {
                    "available": True,
                    "query": query_text,
                    "matched_entities": [],
                    "nodes": [],
                    "relationships": [],
                    "node_count": 0,
                    "relationship_count": 0,
                    "message": "No matching clinical entity was found in the Neo4j graph.",
                }

            seed_ids = [str(r["id"]) for r in seed_rows]
            rel_rows = session.execute_read(
                lambda tx: tx.run(
                    rel_cypher,
                    seed_ids=seed_ids,
                    max_rels=max_rels,
                ).data()
            )

        nodes_by_id: dict[str, dict[str, Any]] = {}
        for sr in seed_rows:
            nid = str(sr["id"])
            nodes_by_id[nid] = {
                "id": nid,
                "label": str(sr["label"] or nid),
                "category": str(sr["category"]),
                "validation_status": str(sr["validation_status"]),
                "source_document_id": sr["source_document_id"],
                "source_page": sr["source_page"],
                "is_seed": True,
            }

        rels_out: list[dict[str, Any]] = []
        seen_rels: set[str] = set()
        for row in rel_rows:
            for prefix in ("src", "tgt"):
                nid = str(row[f"{prefix}_id"])
                if nid not in nodes_by_id and len(nodes_by_id) < max_nodes:
                    nodes_by_id[nid] = {
                        "id": nid,
                        "label": str(row[f"{prefix}_label"] or nid),
                        "category": str(row[f"{prefix}_cat"]),
                        "validation_status": str(row[f"{prefix}_status"]),
                        "source_document_id": row[f"{prefix}_doc"],
                        "source_page": row[f"{prefix}_page"],
                        "is_seed": nid in seed_ids,
                    }
            rid = str(row["rel_id"])
            src_id = str(row["src_id"])
            tgt_id = str(row["tgt_id"])
            if rid not in seen_rels and src_id in nodes_by_id and tgt_id in nodes_by_id:
                seen_rels.add(rid)
                rels_out.append(
                    {
                        "id": rid,
                        "type": str(row["rel_type"]),
                        "source": src_id,
                        "target": tgt_id,
                        "validation_status": str(row["rel_status"]),
                        "source_document_id": row.get("rel_doc"),
                        "source_page": row.get("rel_page"),
                        "source_section": row.get("rel_section"),
                    }
                )

        nodes = list(nodes_by_id.values())[:max_nodes]
        return {
            "available": True,
            "query": query_text,
            "matched_entities": seed_rows,
            "nodes": nodes,
            "relationships": rels_out,
            "node_count": len(nodes),
            "relationship_count": len(rels_out),
            "message": "Question-specific graph retrieved successfully.",
        }
    except (Neo4jError, OSError, ValueError) as exc:
        return {
            "available": False,
            "query": query_text,
            "matched_entities": [],
            "nodes": [],
            "relationships": [],
            "node_count": 0,
            "relationship_count": 0,
            "message": f"Neo4j query failed: {type(exc).__name__}",
        }
    finally:
        if driver is not None:
            driver.close()
