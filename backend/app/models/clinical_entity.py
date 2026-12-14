"""Pydantic schemas for clinical entities, mentions, relationships, and validation statuses."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

EntityCategory = Literal[
    "Condition",
    "Disease",
    "Symptom",
    "ClinicalSign",
    "Investigation",
    "LaboratoryTest",
    "ImagingStudy",
    "Medication",
    "Treatment",
    "Procedure",
    "Workflow",
    "WorkflowStep",
    "PatientPopulation",
    "CareSetting",
    "Contraindication",
    "Referral",
    "ClinicalSpecialty",
]

ALLOWED_ENTITY_TYPES: tuple[str, ...] = (
    "Condition",
    "Disease",
    "Symptom",
    "ClinicalSign",
    "Investigation",
    "LaboratoryTest",
    "ImagingStudy",
    "Medication",
    "Treatment",
    "Procedure",
    "Workflow",
    "WorkflowStep",
    "PatientPopulation",
    "CareSetting",
    "Contraindication",
    "Referral",
    "ClinicalSpecialty",
)

RelationshipCategory = Literal[
    "HAS_SYMPTOM",
    "HAS_CLINICAL_SIGN",
    "REQUIRES_INVESTIGATION",
    "HAS_TREATMENT",
    "HAS_PROCEDURE",
    "HAS_WORKFLOW_STEP",
    "APPLIES_TO_POPULATION",
    "APPLIES_IN_CARE_SETTING",
    "HAS_CONTRAINDICATION",
    "REQUIRES_REFERRAL",
    "SUPPORTED_BY_EVIDENCE",
    "NEXT_WORKFLOW_STEP",
]

ALLOWED_RELATIONSHIP_TYPES: tuple[str, ...] = (
    "HAS_SYMPTOM",
    "HAS_CLINICAL_SIGN",
    "REQUIRES_INVESTIGATION",
    "HAS_TREATMENT",
    "HAS_PROCEDURE",
    "HAS_WORKFLOW_STEP",
    "APPLIES_TO_POPULATION",
    "APPLIES_IN_CARE_SETTING",
    "HAS_CONTRAINDICATION",
    "REQUIRES_REFERRAL",
    "SUPPORTED_BY_EVIDENCE",
    "NEXT_WORKFLOW_STEP",
)

ValidationStatus = Literal["PENDING_REVIEW", "VALIDATED", "REJECTED"]


class EntityMention(BaseModel):
    """Single source-grounded mention preserved across deduplication."""

    source_surface_form: str
    source_document_id: str
    source_filename: str
    source_page: int
    source_section: str
    source_chunk_id: str
    supporting_text: str
    extraction_method: str
    confidence: float = Field(ge=0.0, le=1.0)


class ClinicalEntity(BaseModel):
    """Source-grounded clinical entity extracted from ICMR STW chunks."""

    entity_id: str
    canonical_name: str
    entity_type: EntityCategory
    source_surface_form: str
    source_document_id: str
    source_filename: str
    source_page: int
    source_section: str
    source_chunk_id: str
    supporting_text: str
    extraction_method: str
    confidence: float = Field(ge=0.0, le=1.0)
    validation_status: ValidationStatus = "PENDING_REVIEW"
    normalized_key: str = ""
    icd10_code: str | None = None
    aliases: list[str] = Field(default_factory=list)
    provenance_mentions: list[EntityMention] = Field(default_factory=list)
    validation_notes: list[str] = Field(default_factory=list)


class ClinicalRelationship(BaseModel):
    """Evidence-grounded clinical relationship between two extracted entities."""

    relationship_id: str
    source_entity_id: str
    target_entity_id: str
    relationship_type: RelationshipCategory
    source_document_id: str
    source_filename: str = ""
    source_page: int
    source_section: str
    source_chunk_id: str
    supporting_text: str
    extraction_method: str
    confidence: float = Field(ge=0.0, le=1.0)
    validation_status: ValidationStatus = "PENDING_REVIEW"
    validation_notes: list[str] = Field(default_factory=list)
