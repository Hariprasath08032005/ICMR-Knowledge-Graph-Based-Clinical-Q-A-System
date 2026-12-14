"""Neo4j connectivity and read-only graph statistics helper."""

from __future__ import annotations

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
