"""M09 — Idempotent Neo4j Graph Schema (Constraints & Indexes)."""

from __future__ import annotations

from dataclasses import dataclass

from neo4j import Driver
from pydantic import BaseModel, Field


@dataclass(frozen=True)
class SchemaStatement:
    """Named Cypher DDL statement for constraints or indexes."""

    name: str
    kind: str  # "constraint" or "index"
    cypher: str


SCHEMA_STATEMENTS: tuple[SchemaStatement, ...] = (
    # Uniqueness constraints (idempotent with IF NOT EXISTS)
    SchemaStatement(
        name="uniq_document_id",
        kind="constraint",
        cypher=(
            "CREATE CONSTRAINT uniq_document_id IF NOT EXISTS "
            "FOR (d:Document) REQUIRE d.document_id IS UNIQUE"
        ),
    ),
    SchemaStatement(
        name="uniq_page_id",
        kind="constraint",
        cypher=(
            "CREATE CONSTRAINT uniq_page_id IF NOT EXISTS "
            "FOR (p:Page) REQUIRE p.page_id IS UNIQUE"
        ),
    ),
    SchemaStatement(
        name="uniq_chunk_id",
        kind="constraint",
        cypher=(
            "CREATE CONSTRAINT uniq_chunk_id IF NOT EXISTS "
            "FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE"
        ),
    ),
    SchemaStatement(
        name="uniq_clinical_entity_id",
        kind="constraint",
        cypher=(
            "CREATE CONSTRAINT uniq_clinical_entity_id IF NOT EXISTS "
            "FOR (e:ClinicalEntity) REQUIRE e.entity_id IS UNIQUE"
        ),
    ),
    SchemaStatement(
        name="uniq_entity_mention_id",
        kind="constraint",
        cypher=(
            "CREATE CONSTRAINT uniq_entity_mention_id IF NOT EXISTS "
            "FOR (m:EntityMention) REQUIRE m.mention_id IS UNIQUE"
        ),
    ),
    # Lookup & retrieval indexes
    SchemaStatement(
        name="idx_entity_category",
        kind="index",
        cypher=(
            "CREATE INDEX idx_entity_category IF NOT EXISTS "
            "FOR (e:ClinicalEntity) ON (e.entity_category)"
        ),
    ),
    SchemaStatement(
        name="idx_entity_normalized_key",
        kind="index",
        cypher=(
            "CREATE INDEX idx_entity_normalized_key IF NOT EXISTS "
            "FOR (e:ClinicalEntity) ON (e.normalized_key)"
        ),
    ),
    SchemaStatement(
        name="idx_entity_canonical_name",
        kind="index",
        cypher=(
            "CREATE INDEX idx_entity_canonical_name IF NOT EXISTS "
            "FOR (e:ClinicalEntity) ON (e.canonical_name)"
        ),
    ),
    SchemaStatement(
        name="idx_entity_validation_status",
        kind="index",
        cypher=(
            "CREATE INDEX idx_entity_validation_status IF NOT EXISTS "
            "FOR (e:ClinicalEntity) ON (e.validation_status)"
        ),
    ),
    SchemaStatement(
        name="idx_document_filename",
        kind="index",
        cypher=(
            "CREATE INDEX idx_document_filename IF NOT EXISTS "
            "FOR (d:Document) ON (d.filename)"
        ),
    ),
    SchemaStatement(
        name="idx_page_document_id",
        kind="index",
        cypher=(
            "CREATE INDEX idx_page_document_id IF NOT EXISTS "
            "FOR (p:Page) ON (p.document_id)"
        ),
    ),
    SchemaStatement(
        name="idx_chunk_document_id",
        kind="index",
        cypher=(
            "CREATE INDEX idx_chunk_document_id IF NOT EXISTS "
            "FOR (c:Chunk) ON (c.document_id)"
        ),
    ),
    SchemaStatement(
        name="idx_chunk_page_start",
        kind="index",
        cypher=(
            "CREATE INDEX idx_chunk_page_start IF NOT EXISTS "
            "FOR (c:Chunk) ON (c.page_start)"
        ),
    ),
    SchemaStatement(
        name="idx_mention_document_id",
        kind="index",
        cypher=(
            "CREATE INDEX idx_mention_document_id IF NOT EXISTS "
            "FOR (m:EntityMention) ON (m.source_document_id)"
        ),
    ),
    SchemaStatement(
        name="idx_mention_chunk_id",
        kind="index",
        cypher=(
            "CREATE INDEX idx_mention_chunk_id IF NOT EXISTS "
            "FOR (m:EntityMention) ON (m.source_chunk_id)"
        ),
    ),
)


class SchemaInitResult(BaseModel):
    """Summary of Neo4j schema initialization and existing constraints/indexes."""

    database: str
    statements_executed: int
    constraints: list[str] = Field(default_factory=list)
    indexes: list[str] = Field(default_factory=list)


def initialize_neo4j_schema(driver: Driver, database: str) -> SchemaInitResult:
    """Apply all Neo4j constraints and indexes idempotently."""
    with driver.session(database=database) as session:
        for stmt in SCHEMA_STATEMENTS:
            session.run(stmt.cypher).consume()

        constraint_rows = session.run("SHOW CONSTRAINTS YIELD name RETURN name ORDER BY name").data()
        index_rows = session.run(
            "SHOW INDEXES YIELD name, type WHERE type <> 'LOOKUP' RETURN name ORDER BY name"
        ).data()

    return SchemaInitResult(
        database=database,
        statements_executed=len(SCHEMA_STATEMENTS),
        constraints=[str(r["name"]) for r in constraint_rows],
        indexes=[str(r["name"]) for r in index_rows],
    )
