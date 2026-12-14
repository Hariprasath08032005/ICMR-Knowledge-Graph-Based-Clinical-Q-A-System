"""M07 — Clinical Entity Normalization, Safe Alias Mapping, and Provenance-Preserving Deduplication."""

from __future__ import annotations

import re
from collections import OrderedDict

from pydantic import BaseModel, Field

from backend.app.ingestion.entity_extractor import (
    make_canonical_key,
    make_deterministic_entity_id,
    normalize_ligatures,
)
from backend.app.models.clinical_entity import (
    ClinicalEntity,
    ClinicalRelationship,
    EntityMention,
)

# Safe orthographic and exact clinical abbreviation equivalences only.
# Distinct clinical conditions/subtypes are intentionally NOT merged.
SAFE_ALIAS_MAP: dict[tuple[str, str], str] = {
    # Symptoms & Clinical Signs (British/US spelling & exact synonyms)
    ("Symptom", "dyspnoea"): "Dyspnea",
    ("Symptom", "dyspnea"): "Dyspnea",
    ("Symptom", "shortness of breath"): "Dyspnea",
    ("Symptom", "breathlessness"): "Dyspnea",
    ("Symptom", "diarrhoea"): "Diarrhea",
    ("Symptom", "diarrhea"): "Diarrhea",
    ("Symptom", "haemoptysis"): "Hemoptysis",
    ("Symptom", "hemoptysis"): "Hemoptysis",
    ("Symptom", "haematuria"): "Hematuria",
    ("Symptom", "hematuria"): "Hematuria",
    ("Symptom", "orthopnoea"): "Orthopnea",
    ("Symptom", "orthopnea"): "Orthopnea",
    ("Symptom", "convulsions"): "Seizures",
    ("Symptom", "seizures"): "Seizures",
    ("Symptom", "itching"): "Pruritus",
    ("Symptom", "pruritus"): "Pruritus",
    ("Symptom", "pain abdomen"): "Abdominal Pain",
    ("Symptom", "abdominal pain"): "Abdominal Pain",
    ("ClinicalSign", "oedema"): "Edema",
    ("ClinicalSign", "edema"): "Edema",
    ("ClinicalSign", "tachypnoea"): "Tachypnea",
    ("ClinicalSign", "tachypnea"): "Tachypnea",
    ("ClinicalSign", "papilloedema"): "Papilledema",
    ("ClinicalSign", "papilledema"): "Papilledema",
    ("ClinicalSign", "icterus"): "Jaundice",
    ("ClinicalSign", "jaundice"): "Jaundice",
    # Investigations, Labs & Imaging
    ("LaboratoryTest", "cbc"): "Complete Blood Count",
    ("LaboratoryTest", "complete blood count"): "Complete Blood Count",
    ("LaboratoryTest", "hemogram"): "Complete Blood Count",
    ("LaboratoryTest", "haemogram"): "Complete Blood Count",
    ("LaboratoryTest", "hemoglobin"): "Hemoglobin",
    ("LaboratoryTest", "haemoglobin"): "Hemoglobin",
    ("LaboratoryTest", "lft"): "Liver Function Test",
    ("LaboratoryTest", "liver function test"): "Liver Function Test",
    ("LaboratoryTest", "rft"): "Renal Function Test",
    ("LaboratoryTest", "renal function test"): "Renal Function Test",
    ("LaboratoryTest", "abg"): "Arterial Blood Gas",
    ("LaboratoryTest", "arterial blood gas"): "Arterial Blood Gas",
    ("LaboratoryTest", "genexpert"): "CBNAAT",
    ("LaboratoryTest", "cbnaat"): "CBNAAT",
    ("LaboratoryTest", "tuberculin skin test"): "Mantoux Test",
    ("LaboratoryTest", "mantoux test"): "Mantoux Test",
    ("ImagingStudy", "cxr"): "Chest X-Ray",
    ("ImagingStudy", "chest x-ray"): "Chest X-Ray",
    ("ImagingStudy", "x-ray chest"): "Chest X-Ray",
    ("ImagingStudy", "plain x-ray chest"): "Chest X-Ray",
    ("ImagingStudy", "usg"): "Ultrasound",
    ("ImagingStudy", "ultrasonography"): "Ultrasound",
    ("ImagingStudy", "ultrasound"): "Ultrasound",
    ("ImagingStudy", "echocardiogram"): "Echocardiography",
    ("ImagingStudy", "echocardiography"): "Echocardiography",
    ("ImagingStudy", "trans-esophageal echocardiography"): "Transesophageal Echocardiography",
    ("ImagingStudy", "transesophageal echocardiography"): "Transesophageal Echocardiography",
    ("ImagingStudy", "computed tomography"): "CT Scan",
    ("ImagingStudy", "ct scan"): "CT Scan",
    ("ImagingStudy", "magnetic resonance imaging"): "MRI",
    ("ImagingStudy", "mri"): "MRI",
    ("Investigation", "ecg"): "12-Lead ECG",
    ("Investigation", "12 lead ecg"): "12-Lead ECG",
    ("Investigation", "electrocardiogram"): "12-Lead ECG",
    ("Investigation", "eeg"): "Electroencephalography",
    ("Investigation", "electroencephalography"): "Electroencephalography",
    ("Investigation", "emg"): "Electromyography",
    ("Investigation", "electromyography"): "Electromyography",
    ("Investigation", "ep study"): "Electrophysiological Study",
    ("Investigation", "electrophysiological study"): "Electrophysiological Study",
    # Treatments, Medications & Procedures
    ("Treatment", "att"): "Anti-Tubercular Therapy",
    ("Treatment", "anti-tubercular therapy"): "Anti-Tubercular Therapy",
    ("Treatment", "oral anticoagulation"): "Anticoagulation",
    ("Treatment", "anticoagulation"): "Anticoagulation",
    ("Medication", "ors"): "Oral Rehydration Solution",
    ("Medication", "oral rehydration solution"): "Oral Rehydration Solution",
    ("Medication", "lmwh"): "Low Molecular Weight Heparin",
    ("Medication", "corticosteroids"): "Corticosteroids",
    ("Medication", "steroids"): "Corticosteroids",
    ("Procedure", "pci"): "Percutaneous Coronary Intervention",
    ("Procedure", "percutaneous coronary intervention"): "Percutaneous Coronary Intervention",
    ("Procedure", "endotracheal intubation"): "Intubation",
    ("Procedure", "intubation"): "Intubation",
    # Populations & Care Settings
    ("PatientPopulation", "pediatric"): "Paediatric",
    ("PatientPopulation", "paediatric"): "Paediatric",
    ("CareSetting", "phc"): "Primary Health Centre",
    ("CareSetting", "primary health centre"): "Primary Health Centre",
    ("CareSetting", "chc"): "Community Health Centre",
    ("CareSetting", "community health centre"): "Community Health Centre",
    ("CareSetting", "icu"): "Intensive Care Unit",
    ("CareSetting", "intensive care unit"): "Intensive Care Unit",
    ("CareSetting", "opd"): "Outpatient",
    ("CareSetting", "outpatient"): "Outpatient",
    ("ClinicalSpecialty", "pediatrics"): "Paediatrics",
    ("ClinicalSpecialty", "paediatrics"): "Paediatrics",
    ("ClinicalSpecialty", "orthopedics"): "Orthopaedics",
    ("ClinicalSpecialty", "orthopaedics"): "Orthopaedics",
    ("Disease", "anaemia"): "Anemia",
    ("Disease", "sickle cell anemia"): "Sickle Cell Anemia",
}

# Types scoped per document/page/chunk so workflow-specific text is never conflated globally.
_SCOPED_ENTITY_TYPES = {"Workflow", "WorkflowStep", "Contraindication", "Referral"}


class EntityAliasRecord(BaseModel):
    """Canonical alias table entry saved to data/processed/entity_aliases.json."""

    entity_id: str
    canonical_name: str
    entity_type: str
    normalized_key: str
    aliases: list[str] = Field(default_factory=list)
    mention_count: int
    icd10_code: str | None = None


def normalize_surface_text(text: str) -> str:
    """Normalize whitespace, ligatures, and surrounding punctuation safely."""
    cleaned = normalize_ligatures(text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = cleaned.strip(".,;:")
    return cleaned


def resolve_canonical_name(entity_type: str, raw_name: str) -> tuple[str, str]:
    """
    Resolve normalized key and safe canonical display name without conflating distinct concepts.
    """
    cleaned = normalize_surface_text(raw_name)
    norm_key = make_canonical_key(cleaned)
    mapped = SAFE_ALIAS_MAP.get((entity_type, norm_key))
    if mapped is not None:
        return mapped, make_canonical_key(mapped)
    return cleaned, norm_key


def normalize_and_deduplicate_entities(
    raw_entities: list[ClinicalEntity],
) -> tuple[list[ClinicalEntity], dict[str, str], list[EntityAliasRecord], int]:
    """
    Normalize entity names/aliases and deduplicate duplicate mentions while preserving all provenance.

    Returns:
        (canonical_entities, old_id_to_canonical_id, alias_records, duplicate_mentions_merged)
    """
    grouped: OrderedDict[str, ClinicalEntity] = OrderedDict()
    id_remap: dict[str, str] = {}
    duplicate_count = 0

    for ent in raw_entities:
        canonical_name, norm_key = resolve_canonical_name(ent.entity_type, ent.canonical_name)

        if ent.entity_type in _SCOPED_ENTITY_TYPES:
            scope_suffix = (
                f"{ent.source_document_id}:p{ent.source_page}"
                if ent.entity_type == "Workflow"
                else ent.source_chunk_id
            )
        else:
            scope_suffix = ""

        canonical_id = make_deterministic_entity_id(
            entity_type=ent.entity_type,
            canonical_name=canonical_name,
            scope_suffix=scope_suffix,
        )
        id_remap[ent.entity_id] = canonical_id

        mention = EntityMention(
            source_surface_form=ent.source_surface_form,
            source_document_id=ent.source_document_id,
            source_filename=ent.source_filename,
            source_page=ent.source_page,
            source_section=ent.source_section,
            source_chunk_id=ent.source_chunk_id,
            supporting_text=ent.supporting_text,
            extraction_method=ent.extraction_method,
            confidence=ent.confidence,
        )

        if canonical_id not in grouped:
            aliases = list(dict.fromkeys([a for a in [*ent.aliases, ent.source_surface_form] if a]))
            grouped[canonical_id] = ClinicalEntity(
                entity_id=canonical_id,
                canonical_name=canonical_name,
                entity_type=ent.entity_type,
                source_surface_form=ent.source_surface_form,
                source_document_id=ent.source_document_id,
                source_filename=ent.source_filename,
                source_page=ent.source_page,
                source_section=ent.source_section,
                source_chunk_id=ent.source_chunk_id,
                supporting_text=ent.supporting_text,
                extraction_method=ent.extraction_method,
                confidence=ent.confidence,
                validation_status=ent.validation_status,
                normalized_key=norm_key,
                icd10_code=ent.icd10_code,
                aliases=aliases,
                provenance_mentions=[mention],
                validation_notes=list(ent.validation_notes),
            )
        else:
            duplicate_count += 1
            existing = grouped[canonical_id]
            # Preserve all source mentions & surface aliases without overwriting primary provenance.
            mention_key = (
                mention.source_chunk_id,
                mention.source_surface_form,
                mention.supporting_text,
            )
            existing_keys = {
                (m.source_chunk_id, m.source_surface_form, m.supporting_text)
                for m in existing.provenance_mentions
            }
            if mention_key not in existing_keys:
                existing.provenance_mentions.append(mention)

            for alias in [*ent.aliases, ent.source_surface_form]:
                if alias and alias not in existing.aliases:
                    existing.aliases.append(alias)

            if not existing.icd10_code and ent.icd10_code:
                existing.icd10_code = ent.icd10_code
            if ent.confidence > existing.confidence:
                existing.confidence = ent.confidence

    canonical_entities = list(grouped.values())
    alias_records = [
        EntityAliasRecord(
            entity_id=e.entity_id,
            canonical_name=e.canonical_name,
            entity_type=e.entity_type,
            normalized_key=e.normalized_key,
            aliases=e.aliases,
            mention_count=len(e.provenance_mentions),
            icd10_code=e.icd10_code,
        )
        for e in canonical_entities
    ]
    return canonical_entities, id_remap, alias_records, duplicate_count


def remap_and_deduplicate_relationships(
    relationships: list[ClinicalRelationship],
    id_remap: dict[str, str],
) -> list[ClinicalRelationship]:
    """Remap relationship entity IDs to canonical entity IDs and drop duplicate edges."""
    deduped: OrderedDict[tuple[str, str, str, str], ClinicalRelationship] = OrderedDict()
    for rel in relationships:
        src = id_remap.get(rel.source_entity_id, rel.source_entity_id)
        tgt = id_remap.get(rel.target_entity_id, rel.target_entity_id)
        if src == tgt:
            continue
        key = (src, rel.relationship_type, tgt, rel.source_chunk_id)
        if key not in deduped:
            updated = rel.model_copy(update={"source_entity_id": src, "target_entity_id": tgt})
            deduped[key] = updated
    return list(deduped.values())
