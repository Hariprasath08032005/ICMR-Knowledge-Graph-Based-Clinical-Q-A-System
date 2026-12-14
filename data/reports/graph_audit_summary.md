# Knowledge Graph Audit Report (M11)

- **Generated At (UTC):** 2026-12-14T05:54:19.745805+00:00
- **Neo4j Database:** `icmr-clinical-graph`
- **Total Neo4j Graph Nodes:** `14,189`
- **14,000+ Node Threshold Met (`> 14,000`):** `True`
- **Total Neo4j Relationships:** `31,938`

## Node Count Distinction

| Metric | Count |
|---|---:|
| Unique Canonical Clinical Entities (`:ClinicalEntity`) | 2,808 |
| Entity Mentions / Provenance Records (`:EntityMention`) | 7,692 |
| Document Nodes (`:Document`) | 4 |
| Page Nodes (`:Page`) | 241 |
| Chunk Nodes (`:Chunk`) | 3,444 |
| **Total Graph Nodes** | **14,189** |

## Clinical Entities by Category

| Category | Count |
|---|---:|
| WorkflowStep | 1,007 |
| Workflow | 473 |
| Condition | 388 |
| Referral | 314 |
| Contraindication | 147 |
| Disease | 141 |
| Medication | 89 |
| Symptom | 39 |
| LaboratoryTest | 38 |
| ClinicalSign | 35 |
| Procedure | 28 |
| ClinicalSpecialty | 22 |
| Treatment | 21 |
| Investigation | 20 |
| CareSetting | 17 |
| ImagingStudy | 15 |
| PatientPopulation | 14 |

## Relationships by Type

| Type | Count |
|---|---:|
| `HAS_MENTION` | 7,692 |
| `REFERS_TO` | 7,692 |
| `MENTIONS` | 7,588 |
| `HAS_CHUNK` | 6,888 |
| `HAS_WORKFLOW_STEP` | 874 |
| `HAS_PAGE` | 241 |
| `REQUIRES_REFERRAL` | 234 |
| `REQUIRES_INVESTIGATION` | 146 |
| `HAS_SYMPTOM` | 131 |
| `APPLIES_TO_POPULATION` | 127 |
| `HAS_TREATMENT` | 117 |
| `HAS_CONTRAINDICATION` | 115 |
| `APPLIES_IN_CARE_SETTING` | 44 |
| `HAS_CLINICAL_SIGN` | 20 |
| `HAS_PROCEDURE` | 15 |
| `NEXT_WORKFLOW_STEP` | 14 |

## Clinical Relationship Validation Status Breakdown

- **PENDING_REVIEW:** 949
- **VALIDATED:** 888

## Integrity & Provenance Checks

- **Orphan Entities:** 0
- **Orphan Chunks:** 0
- **Missing Provenance (Entities / Chunks / Mentions / Relationships):** 0 / 0 / 0 / 0
- **Duplicate Canonical IDs:** {'Document.document_id': 0, 'Page.page_id': 0, 'Chunk.chunk_id': 0, 'ClinicalEntity.entity_id': 0, 'EntityMention.mention_id': 0}
- **Missing Relationship Endpoints:** 0
- **Phase 3A Cross-Check:** `{'phase3a_expected_entities': 2808, 'neo4j_entities': 2808, 'unexpected_entities_in_neo4j': 0, 'missing_phase3a_entities_in_neo4j': 0, 'phase3a_expected_relationships': 1837, 'neo4j_clinical_relationships': 1837, 'unexpected_relationships_in_neo4j': 0, 'missing_phase3a_relationships_in_neo4j': 0}`
