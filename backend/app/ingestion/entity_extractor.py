"""M05 — Deterministic, source-grounded Clinical Entity Extraction from ICMR STW chunks."""

from __future__ import annotations

import hashlib
import re
from typing import Iterable, Protocol

from backend.app.ingestion.chunker import DocumentChunk
from backend.app.models.clinical_entity import ClinicalEntity, EntityCategory

_SKIP_SECTIONS = {
    "REFERENCES",
    "BIBLIOGRAPHY",
    "ABBREVIATIONS",
    "ABBREVATIONS",
    "CONTENTS",
    "TABLE OF CONTENTS",
    "FOREWORD",
    "PREFACE",
    "ACKNOWLEDGEMENTS",
    "KEEP A HIGH THRESHOLD FOR INVASIVE PROCEDURES",
    "STW SECRETARIAT",
    "PROCESS OVERVIEW",
    "PARTNERS",
}

_GENERIC_STOPWORDS = {
    "patient",
    "patients",
    "doctor",
    "doctors",
    "hospital",
    "hospitals",
    "treatment",
    "management",
    "clinical",
    "workflow",
    "standard",
    "india",
    "icmr",
    "icmr stw",
    "stw",
    "symptoms",
    "signs",
    "examination",
    "investigations",
    "diagnosis",
    "monitoring",
    "referral",
    "references",
    "abbreviations",
    "introduction",
    "goal",
    "objectives",
    "definition",
    "general measures",
    "useful information",
    "diagnostic algorithm",
    "diagnostic",
    "when to",
    "when to suspect",
    "when to refer",
    "suspect",
    "clinical features",
    "clinical presentation",
    "general principles",
    "red flags",
    "red flag signs",
    "evaluation",
    "screening",
    "classification",
    "staging",
    "pathophysiology",
    "complications",
    "risk factors",
    "etiology",
    "aetiology",
    "epidemiology",
    "prevention",
    "special considerations",
    "follow up",
    "follow-up",
    "note",
    "key points",
    "highlights",
    "summary",
}

_DISEASE_SUFFIXES = (
    "tuberculosis",
    "tb",
    "diabetes",
    "hypertension",
    "asthma",
    "pneumonia",
    "meningitis",
    "hepatitis",
    "malaria",
    "dengue",
    "typhoid",
    "epilepsy",
    "stroke",
    "anaemia",
    "anemia",
    "cancer",
    "carcinoma",
    "sarcoma",
    "leukemia",
    "lymphoma",
    "arthritis",
    "osteoarthritis",
    "osteoarthrosis",
    "glaucoma",
    "cataract",
    "retinopathy",
    "nephropathy",
    "kidney disease",
    "heart failure",
    "fibrillation",
    "arrhythmia",
    "bradyarrhythmia",
    "infarction",
    "ischemia",
    "ischaemia",
    "sepsis",
    "cholera",
    "diarrhoea",
    "diarrhea",
    "dermatitis",
    "eczema",
    "psoriasis",
    "acne",
    "rosacea",
    "alopecia",
    "infertility",
    "endometriosis",
    "hypothyroidism",
    "hyperthyroidism",
    "cirrhosis",
    "pancreatitis",
    "appendicitis",
    "cholecystitis",
    "peritonitis",
    "encephalitis",
    "hydrocephalus",
    "aneurysm",
    "dissection",
    "thrombosis",
    "embolism",
    "infections",
    "infection",
    "disease",
    "disorder",
    "syndrome",
)

# Curated clinical term dictionaries grounded in ICMR STW terminology.
_TERM_DICTIONARIES: dict[EntityCategory, tuple[str, ...]] = {
    "Disease": (
        "tuberculosis",
        "pulmonary tuberculosis",
        "extrapulmonary tuberculosis",
        "abdominal tuberculosis",
        "peritoneal tb",
        "nodal tb",
        "intestinal tb",
        "tb meningitis",
        "pleural tuberculosis",
        "atrial fibrillation",
        "heart failure",
        "congestive heart failure",
        "hypertension",
        "myocardial infarction",
        "acute coronary syndrome",
        "coronary artery disease",
        "stroke",
        "transient ischemic attack",
        "acute kidney injury",
        "chronic kidney disease",
        "nephrotic syndrome",
        "glomerulonephritis",
        "diabetes mellitus",
        "diabetic ketoacidosis",
        "hypothyroidism",
        "hyperthyroidism",
        "bronchial asthma",
        "copd",
        "community acquired pneumonia",
        "pneumonia",
        "pleural effusion",
        "pneumothorax",
        "dengue",
        "malaria",
        "typhoid",
        "sepsis",
        "meningitis",
        "epilepsy",
        "status epilepticus",
        "osteoarthritis",
        "rheumatoid arthritis",
        "sickle cell anemia",
        "sickle cell disease",
        "iron deficiency anemia",
        "acne vulgaris",
        "rosacea",
        "psoriasis",
        "atopic dermatitis",
        "scabies",
        "alopecia",
        "female infertility",
        "polycystic ovary syndrome",
        "endometriosis",
        "glaucoma",
        "cataract",
        "diabetic retinopathy",
        "acute aortic syndrome",
        "aortic dissection",
        "deep vein thrombosis",
        "pulmonary embolism",
        "liver cirrhosis",
        "pancreatitis",
        "cholelithiasis",
        "appendicitis",
        "hiv",
    ),
    "Condition": (
        "severe acute malnutrition",
        "malnutrition",
        "dehydration",
        "shock",
        "septic shock",
        "cardiogenic shock",
        "respiratory failure",
        "acute abdomen",
        "intestinal obstruction",
        "bowel perforation",
        "angina",
        "unstable angina",
        "pregnancy",
        "drug intolerance",
        "renal impairment",
        "hepatic impairment",
        "portal hypertension",
        "raised intracranial pressure",
        "electrolyte imbalance",
        "hyponatremia",
        "hyperkalemia",
        "hypoglycemia",
        "hyperglycemia",
        "hypoxia",
        "thrombocytopenia",
        "coagulopathy",
    ),
    "Symptom": (
        "fever",
        "persistent cough",
        "cough",
        "shortness of breath",
        "dyspnoea",
        "dyspnea",
        "breathlessness",
        "palpitations",
        "chest pain",
        "back pain",
        "abdominal pain",
        "pain abdomen",
        "weight loss",
        "failure to gain weight",
        "night sweats",
        "fatigue",
        "weakness",
        "dizziness",
        "syncope",
        "near syncope",
        "headache",
        "vomiting",
        "nausea",
        "diarrhoea",
        "diarrhea",
        "chronic diarrhoea",
        "constipation",
        "haemoptysis",
        "hemoptysis",
        "haematuria",
        "hematuria",
        "dysuria",
        "oliguria",
        "anuria",
        "pruritus",
        "itching",
        "joint pain",
        "arthralgia",
        "blurred vision",
        "vision loss",
        "photophobia",
        "seizures",
        "convulsions",
        "altered sensorium",
        "orthopnoea",
        "orthopnea",
        "anorexia",
        "loss of appetite",
        "hoarseness",
        "dysphagia",
    ),
    "ClinicalSign": (
        "tachycardia",
        "bradycardia",
        "hypotension",
        "tachypnea",
        "tachypnoea",
        "cyanosis",
        "pallor",
        "jaundice",
        "icterus",
        "oedema",
        "edema",
        "pedal edema",
        "lymphadenopathy",
        "hepatomegaly",
        "splenomegaly",
        "hepatosplenomegaly",
        "ascites",
        "abdominal distension",
        "abdominal lump",
        "diastolic murmur",
        "systolic murmur",
        "murmur",
        "wheeze",
        "crepitations",
        "neck stiffness",
        "papilloedema",
        "papilledema",
        "erythema",
        "telangiectasia",
        "comedones",
        "papules",
        "pustules",
        "nodules",
        "cysts",
        "scarring",
        "tenderness",
        "guarding",
        "rigidity",
        "clubbing",
        "raised jvp",
        "pulse deficit",
    ),
    "LaboratoryTest": (
        "complete blood count",
        "cbc",
        "hemogram",
        "haemogram",
        "hemoglobin",
        "haemoglobin",
        "esr",
        "crp",
        "c-reactive protein",
        "blood sugar",
        "fasting blood glucose",
        "random blood sugar",
        "hba1c",
        "serum creatinine",
        "blood urea",
        "renal function test",
        "liver function test",
        "lft",
        "rft",
        "serum electrolytes",
        "electrolytes",
        "troponin",
        "troponins",
        "prothrombin time",
        "inr",
        "coagulation profile",
        "aptt",
        "d-dimer",
        "thyroid function test",
        "tsh",
        "lipid profile",
        "arterial blood gas",
        "abg",
        "urine routine",
        "urine microscopy",
        "urine culture",
        "blood culture",
        "sputum afb",
        "smear microscopy",
        "cbnaat",
        "genexpert",
        "truenat",
        "mantoux test",
        "tuberculin skin test",
        "csf analysis",
        "serum amylase",
        "serum lipase",
        "serum ferritin",
        "lactate",
        "histopathology",
        "fnac",
    ),
    "ImagingStudy": (
        "chest x-ray",
        "x-ray chest",
        "plain x-ray chest",
        "cxr",
        "ultrasound",
        "ultrasonography",
        "usg",
        "echocardiography",
        "echocardiogram",
        "trans-esophageal echocardiography",
        "transesophageal echocardiography",
        "ct scan",
        "cect",
        "hrct",
        "ct angiography",
        "computed tomography",
        "mri",
        "magnetic resonance imaging",
        "mrcp",
        "pet-ct",
        "coronary angiography",
        "angiography",
        "aortogram",
        "doppler",
        "mammography",
        "barium study",
    ),
    "Investigation": (
        "12 lead ecg",
        "ecg",
        "electrocardiogram",
        "holter monitoring",
        "prolonged ecg monitoring",
        "exercise stress test",
        "treadmill test",
        "ep study",
        "electrophysiological study",
        "endoscopy",
        "upper gi endoscopy",
        "colonoscopy",
        "bronchoscopy",
        "laparoscopy",
        "spirometry",
        "pulmonary function test",
        "electroencephalography",
        "eeg",
        "electromyography",
        "emg",
        "nerve conduction study",
        "fundoscopy",
        "slit lamp examination",
        "tonometry",
        "audiometry",
        "bone marrow examination",
        "biopsy",
    ),
    "Medication": (
        "isoniazid",
        "rifampicin",
        "pyrazinamide",
        "ethambutol",
        "streptomycin",
        "pyridoxine",
        "prednisolone",
        "dexamethasone",
        "hydrocortisone",
        "methylprednisolone",
        "corticosteroids",
        "steroids",
        "amoxicillin",
        "amoxicillin-clavulanate",
        "azithromycin",
        "ceftriaxone",
        "cefotaxime",
        "cefuroxime",
        "ciprofloxacin",
        "levofloxacin",
        "moxifloxacin",
        "metronidazole",
        "doxycycline",
        "minocycline",
        "clindamycin",
        "vancomycin",
        "piperacillin-tazobactam",
        "meropenem",
        "aspirin",
        "clopidogrel",
        "prasugrel",
        "ticagrelor",
        "warfarin",
        "heparin",
        "unfractionated heparin",
        "enoxaparin",
        "lmwh",
        "apixaban",
        "rivaroxaban",
        "dabigatran",
        "metoprolol",
        "atenolol",
        "bisoprolol",
        "carvedilol",
        "labetalol",
        "esmolol",
        "propranolol",
        "amiodarone",
        "digoxin",
        "diltiazem",
        "verapamil",
        "adenosine",
        "atropine",
        "amlodipine",
        "nifedipine",
        "nitroglycerin",
        "enalapril",
        "ramipril",
        "losartan",
        "telmisartan",
        "furosemide",
        "spironolactone",
        "atorvastatin",
        "rosuvastatin",
        "insulin",
        "metformin",
        "glimepiride",
        "paracetamol",
        "ibuprofen",
        "diclofenac",
        "morphine",
        "fentanyl",
        "tramadol",
        "omeprazole",
        "pantoprazole",
        "ondansetron",
        "azelaic acid",
        "benzoyl peroxide",
        "adapalene",
        "tretinoin",
        "isotretinoin",
        "ivermectin",
        "permethrin",
        "methotrexate",
        "hydroxyurea",
        "folic acid",
        "oral contraceptives",
        "salbutamol",
        "budesonide",
        "tiotropium",
        "levothyroxine",
        "phenytoin",
        "valproate",
        "levetiracetam",
        "carbamazepine",
        "lorazepam",
        "diazepam",
        "mannitol",
        "ors",
        "oral rehydration solution",
        "zinc",
        "iron",
        "vitamin d",
        "calcium",
    ),
    "Treatment": (
        "anti-tubercular therapy",
        "att",
        "2hrze + 4hre",
        "oral anticoagulation",
        "anticoagulation",
        "antiplatelet therapy",
        "dual antiplatelet therapy",
        "rate control",
        "rhythm control",
        "fluid resuscitation",
        "iv fluids",
        "oxygen therapy",
        "empirical therapy",
        "conservative management",
        "supportive treatment",
        "supportive care",
        "photoprotection",
        "topical therapy",
        "systemic therapy",
        "immunotherapy",
        "chemotherapy",
        "radiotherapy",
        "hormonal therapy",
        "nutritional rehabilitation",
        "bronchodilator therapy",
        "pain management",
        "analgesia",
        "blood pressure control",
        "glycemic control",
    ),
    "Procedure": (
        "cardioversion",
        "electrical cardioversion",
        "defibrillation",
        "pacemaker implantation",
        "temporary pacing",
        "catheter ablation",
        "percutaneous coronary intervention",
        "pci",
        "cabg",
        "thrombolysis",
        "endotracheal intubation",
        "intubation",
        "mechanical ventilation",
        "tracheostomy",
        "intercostal drainage",
        "chest tube insertion",
        "thoracentesis",
        "paracentesis",
        "pericardiocentesis",
        "lumbar puncture",
        "hemodialysis",
        "dialysis",
        "blood transfusion",
        "debridement",
        "incision and drainage",
        "angioplasty",
        "stenting",
        "tevar",
        "open surgical repair",
        "surgical intervention",
        "surgical resection",
        "appendectomy",
        "cholecystectomy",
        "cataract surgery",
        "trabeculectomy",
        "laser photocoagulation",
        "physiotherapy",
        "counselling",
    ),
    "PatientPopulation": (
        "paediatric",
        "pediatric",
        "children",
        "child",
        "neonates",
        "newborns",
        "infants",
        "adolescents",
        "adults",
        "elderly",
        "older adults",
        "pregnant women",
        "pregnancy",
        "lactating women",
        "immunocompromised",
        "plhiv",
        "hiv-positive",
        "women of reproductive age",
        "geriatric",
    ),
    "CareSetting": (
        "primary health centre",
        "phc",
        "primary care",
        "primary level",
        "community health centre",
        "chc",
        "secondary care",
        "secondary level",
        "district hospital",
        "tertiary care",
        "tertiary level",
        "tertiary centre",
        "intensive care unit",
        "icu",
        "picu",
        "nicu",
        "emergency department",
        "outpatient",
        "opd",
        "inpatient",
        "ntep",
        "dots centre",
    ),
    "ClinicalSpecialty": (
        "cardiology",
        "cardiothoracic and vascular surgery",
        "dermatology",
        "endocrinology",
        "ent",
        "gastroenterology",
        "general medicine",
        "general surgery",
        "gynaecology",
        "obstetrics",
        "obstetrics and gynaecology",
        "hematology",
        "interventional radiology",
        "nephrology",
        "neurology",
        "neurosurgery",
        "oncology",
        "ophthalmology",
        "orthopaedics",
        "orthopedics",
        "paediatrics",
        "pediatrics",
        "paediatric tuberculosis",
        "psychiatry",
        "pulmonology",
        "respiratory medicine",
        "rheumatology",
        "urology",
    ),
}

_ICD_LINE_RE = re.compile(r"\bICD[-\s]?10[-\s:]?([A-Z0-9.\-]+)\b", re.IGNORECASE)
_STW_TITLE_RE = re.compile(
    r"Standard\s+Treatment\s+Workf?low\s*(?:\(STW\))?\s*(?:for\s+the\s+Management\s+of)?\s*[:\-]?\s*(.*)",
    re.IGNORECASE,
)
_BULLET_RE = re.compile(r"^\s*(?:[•›●▪◦\-–—*]|\d+[.)])\s+(.+)$")
_CONTRAINDICATION_CUE_RE = re.compile(
    r"\b(?:do\s+not|contraindicated|contraindication|avoid\b|not\s+recommended|not\s+useful|never\s+use)\b",
    re.IGNORECASE,
)
_REFERRAL_CUE_RE = re.compile(
    r"\b(?:refer\s+to|referral|tertiary\s+centre|tertiary\s+level|higher\s+centre|specialist\s+care)\b",
    re.IGNORECASE,
)

# Precompile regexes longest-first per category so multi-word terms match before single words.
_COMPILED_TERMS: dict[EntityCategory, list[tuple[str, re.Pattern[str]]]] = {}
for _cat, _terms in _TERM_DICTIONARIES.items():
    sorted_terms = sorted(set(_terms), key=len, reverse=True)
    _COMPILED_TERMS[_cat] = [
        (term, re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE))
        for term in sorted_terms
    ]

_WORKFLOW_STEP_SECTIONS = {
    "WHEN TO SUSPECT",
    "SUSPECT",
    "DIAGNOSIS",
    "DIAGNOSTIC ALGORITHM",
    "INVESTIGATIONS",
    "BASIC INVESTIGATIONS",
    "DESIRABLE INVESTIGATIONS",
    "OPTIONAL INVESTIGATIONS",
    "TREATMENT",
    "MANAGEMENT",
    "MEDICAL MANAGEMENT",
    "SURGICAL MANAGEMENT",
    "GENERAL MEASURES",
    "MONITORING",
    "FOLLOW UP",
    "FOLLOW-UP",
    "WHEN TO REFER",
    "REFERRAL",
    "RED FLAGS",
    "RED FLAG SIGNS",
}

_REFERRAL_SECTIONS = {"WHEN TO REFER", "REFERRAL", "REFERRAL CRITERIA"}


class EntityExtractorBackend(Protocol):
    """Optional interface allowing an LLM-based extractor to be plugged in later."""

    def extract_from_chunk(
        self, chunk: DocumentChunk, page_context_condition: str | None = None
    ) -> list[ClinicalEntity]:
        ...


def normalize_ligatures(text: str) -> str:
    """Replace common PDF ligatures for matching while keeping surface text faithful."""
    return text.replace("\ufb01", "fi").replace("\ufb02", "fl")


def normalize_section_key(section_title: str) -> str:
    """Normalize a section title for section-context lookup."""
    cleaned = normalize_ligatures(section_title).strip()
    cleaned = re.sub(r"[?:]+$", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.upper()


def make_canonical_key(name: str) -> str:
    """Create a deterministic normalized key from a clinical concept name."""
    cleaned = normalize_ligatures(name).lower().strip()
    cleaned = re.sub(r"[^\w\s\-/+]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def make_deterministic_entity_id(
    entity_type: str,
    canonical_name: str,
    scope_suffix: str = "",
) -> str:
    """Generate a deterministic, repeatable entity ID."""
    key = make_canonical_key(canonical_name)
    slug = re.sub(r"[^a-z0-9]+", "_", key).strip("_")[:36] or "entity"
    digest = hashlib.sha256(f"{entity_type}|{key}|{scope_suffix}".encode("utf-8")).hexdigest()[:10]
    return f"{entity_type.lower()}_{slug}_{digest}"


def _classify_condition_or_disease(name: str) -> EntityCategory:
    low = normalize_ligatures(name).lower()
    if any(suf in low for suf in _DISEASE_SUFFIXES):
        return "Disease"
    return "Condition"


def _extract_sentence_context(text: str, start: int, end: int, max_len: int = 260) -> str:
    """Return the enclosing line or sentence snippet for exact supporting text."""
    lines = text.splitlines(keepends=True)
    offset = 0
    for line in lines:
        line_end = offset + len(line)
        if offset <= start < line_end:
            snippet = line.strip()
            if len(snippet) <= max_len:
                return snippet
            left = max(0, start - offset - 80)
            right = min(len(snippet), end - offset + 120)
            return snippet[left:right].strip()
        offset = line_end
    return text[max(0, start - 60) : min(len(text), end + 120)].strip()


def _should_skip_chunk(chunk: DocumentChunk) -> bool:
    sec_key = normalize_section_key(chunk.section_title)
    if sec_key in _SKIP_SECTIONS:
        return True
    low = normalize_ligatures(chunk.text).lower().strip()
    if low.startswith("suggested citation:") or low.startswith("department of health research"):
        if "icd-10" not in low and len(low) < 250:
            return True
    return False


def _detect_page_stw_headers(chunks: Iterable[DocumentChunk]) -> dict[tuple[str, int], tuple[str, str | None]]:
    """
    Identify the primary condition/workflow title and optional ICD-10 code per (document_id, page).
    """
    page_headers: dict[tuple[str, int], tuple[str, str | None]] = {}
    for chunk in chunks:
        if _should_skip_chunk(chunk):
            continue
        norm_text = normalize_ligatures(chunk.text)
        icd_match = _ICD_LINE_RE.search(norm_text)
        key = (chunk.document_id, chunk.page_start)

        if chunk.heading_level == 1 and chunk.section_title != "Unclassified":
            candidate = normalize_ligatures(chunk.section_title).strip()
            candidate_low = candidate.lower().rstrip("?:")
            if (
                candidate_low not in _GENERIC_STOPWORDS
                and not candidate_low.startswith("standard treatment")
                and not candidate.startswith("(")
                and not candidate.endswith("?")
                and len(candidate) >= 4
            ):
                prev = page_headers.get(key)
                icd_code = icd_match.group(1) if icd_match else (prev[1] if prev else None)
                page_headers[key] = (candidate, icd_code)
                continue

        if icd_match and key not in page_headers:
            first_line = normalize_ligatures(chunk.text.splitlines()[0]).strip()
            if first_line and len(first_line) <= 90 and first_line.lower() not in _GENERIC_STOPWORDS:
                page_headers[key] = (first_line, icd_match.group(1))
    return page_headers


class DeterministicClinicalExtractor:
    """Conservative, rule- and dictionary-based extractor requiring no external APIs."""

    def extract_from_chunk(
        self,
        chunk: DocumentChunk,
        page_condition: tuple[str, str | None] | None = None,
    ) -> list[ClinicalEntity]:
        """Extract grounded clinical entities from a single chunk."""
        if _should_skip_chunk(chunk):
            return []

        norm_text = normalize_ligatures(chunk.text)
        sec_key = normalize_section_key(chunk.section_title)
        entities: list[ClinicalEntity] = []
        seen_in_chunk: set[tuple[str, str]] = set()

        def add_entity(
            entity_type: EntityCategory,
            canonical_name: str,
            surface_form: str,
            supporting_text: str,
            method: str,
            confidence: float,
            scope_suffix: str = "",
            icd10_code: str | None = None,
        ) -> None:
            clean_name = re.sub(r"\s+", " ", normalize_ligatures(canonical_name)).strip(" :;-")
            if not clean_name or clean_name.lower() in _GENERIC_STOPWORDS or len(clean_name) < 2:
                return
            if not supporting_text.strip():
                return
            norm_k = make_canonical_key(clean_name)
            dedup_pair = (entity_type, norm_k)
            if dedup_pair in seen_in_chunk:
                return
            seen_in_chunk.add(dedup_pair)
            ent_id = make_deterministic_entity_id(entity_type, clean_name, scope_suffix=scope_suffix)
            entities.append(
                ClinicalEntity(
                    entity_id=ent_id,
                    canonical_name=clean_name,
                    entity_type=entity_type,
                    source_surface_form=surface_form.strip(),
                    source_document_id=chunk.document_id,
                    source_filename=chunk.filename,
                    source_page=chunk.page_start,
                    source_section=chunk.section_title,
                    source_chunk_id=chunk.chunk_id,
                    supporting_text=supporting_text.strip(),
                    extraction_method=method,
                    confidence=confidence,
                    validation_status="PENDING_REVIEW",
                    normalized_key=norm_k,
                    icd10_code=icd10_code,
                    aliases=[surface_form.strip()],
                )
            )

        # 1. Primary STW Condition/Disease & Workflow entity on STW header chunks
        icd_match = _ICD_LINE_RE.search(norm_text)
        if chunk.heading_level == 1 and chunk.section_title != "Unclassified":
            cond_name = normalize_ligatures(chunk.section_title).strip()
            cond_low = cond_name.lower().rstrip("?:")
            if (
                cond_low not in _GENERIC_STOPWORDS
                and not cond_low.startswith("standard treatment")
                and not cond_name.startswith("(")
                and not cond_name.endswith("?")
                and len(cond_name) >= 4
            ):
                cond_type = _classify_condition_or_disease(cond_name)
                icd_code = icd_match.group(1) if icd_match else (page_condition[1] if page_condition else None)
                add_entity(
                    entity_type=cond_type,
                    canonical_name=cond_name.title() if cond_name.isupper() else cond_name,
                    surface_form=chunk.section_title,
                    supporting_text=chunk.text[:300],
                    method="stw_heading_pattern",
                    confidence=0.92,
                    icd10_code=icd_code,
                )
                add_entity(
                    entity_type="Workflow",
                    canonical_name=f"STW: {cond_name.title() if cond_name.isupper() else cond_name}",
                    surface_form=chunk.section_title,
                    supporting_text=chunk.text[:300],
                    method="stw_workflow_header",
                    confidence=0.95,
                    scope_suffix=f"{chunk.document_id}:p{chunk.page_start}",
                    icd10_code=icd_code,
                )

        # 2. Standalone ClinicalSpecialty divider pages (short uppercase specialty page)
        if (
            chunk.character_count <= 80
            and chunk.page_start > 2
            and sec_key in {t.upper() for t in _TERM_DICTIONARIES["ClinicalSpecialty"]}
        ):
            add_entity(
                entity_type="ClinicalSpecialty",
                canonical_name=chunk.text.strip().title(),
                surface_form=chunk.text.strip(),
                supporting_text=chunk.text.strip(),
                method="specialty_divider_match",
                confidence=0.92,
            )

        # 3. Dictionary-based terminology extraction with exact supporting snippet
        for category, patterns in _COMPILED_TERMS.items():
            for canonical_term, regex in patterns:
                match = regex.search(norm_text)
                if match:
                    surface = chunk.text[match.start() : match.end()]
                    snippet = _extract_sentence_context(chunk.text, match.start(), match.end())
                    # Slightly higher confidence when section context matches entity category
                    conf = 0.85
                    if category == "Symptom" and "SYMPTOM" in sec_key:
                        conf = 0.92
                    elif category in {"LaboratoryTest", "ImagingStudy", "Investigation"} and "INVESTIGATION" in sec_key:
                        conf = 0.92
                    elif category in {"Medication", "Treatment", "Procedure"} and (
                        "TREATMENT" in sec_key or "MANAGEMENT" in sec_key
                    ):
                        conf = 0.90

                    display_name = canonical_term.upper() if canonical_term in {"ecg", "cbc", "esr", "crp", "hba1c", "lft", "rft", "inr", "tsh", "abg", "cxr", "usg", "cect", "hrct", "mri", "mrcp", "pet-ct", "eeg", "emg", "pci", "cabg", "tevar", "lmwh", "att", "ors", "hiv", "copd", "plhiv", "phc", "chc", "icu", "picu", "nicu", "opd", "ntep", "ent", "cbnaat", "fnac"} else canonical_term.title()
                    add_entity(
                        entity_type=category,
                        canonical_name=display_name,
                        surface_form=surface,
                        supporting_text=snippet,
                        method="clinical_dictionary_match",
                        confidence=conf,
                    )

        # 4. Context-aware bullet extraction for WorkflowStep, Contraindication, and Referral
        for raw_line in chunk.text.splitlines():
            line_stripped = raw_line.strip()
            if not line_stripped or len(line_stripped) < 18:
                continue
            norm_line = normalize_ligatures(line_stripped)
            bullet_match = _BULLET_RE.match(norm_line)
            item_text = bullet_match.group(1).strip() if bullet_match else norm_line

            # Contraindication cues (high precision phrase match)
            if _CONTRAINDICATION_CUE_RE.search(item_text) and len(item_text) <= 260:
                add_entity(
                    entity_type="Contraindication",
                    canonical_name=item_text[:120],
                    surface_form=line_stripped,
                    supporting_text=line_stripped,
                    method="contraindication_phrase_pattern",
                    confidence=0.86,
                    scope_suffix=f"{chunk.chunk_id}",
                )

            # Referral cues (inside referral section or explicit referral phrase)
            if (sec_key in _REFERRAL_SECTIONS and bullet_match) or (
                _REFERRAL_CUE_RE.search(item_text) and len(item_text) <= 240
            ):
                if len(item_text) >= 12:
                    add_entity(
                        entity_type="Referral",
                        canonical_name=item_text[:120],
                        surface_form=line_stripped,
                        supporting_text=line_stripped,
                        method="referral_context_pattern",
                        confidence=0.88 if sec_key in _REFERRAL_SECTIONS else 0.80,
                        scope_suffix=f"{chunk.chunk_id}",
                    )

            # Workflow steps (only concrete bullet items inside known workflow sections)
            if sec_key in _WORKFLOW_STEP_SECTIONS and bullet_match and 18 <= len(item_text) <= 240:
                add_entity(
                    entity_type="WorkflowStep",
                    canonical_name=item_text[:140],
                    surface_form=line_stripped,
                    supporting_text=line_stripped,
                    method="workflow_section_bullet",
                    confidence=0.88,
                    scope_suffix=f"{chunk.chunk_id}",
                )

        return entities


def extract_entities_from_chunks(
    chunks: list[DocumentChunk],
    extractor: EntityExtractorBackend | None = None,
) -> tuple[list[ClinicalEntity], dict[tuple[str, int], tuple[str, str | None]]]:
    """
    Extract clinical entities across a list of provenance-preserving chunks.

    Returns:
        Tuple of (extracted entity mentions, detected page-level condition headers).
    """
    backend = extractor or DeterministicClinicalExtractor()
    page_headers = _detect_page_stw_headers(chunks)
    all_entities: list[ClinicalEntity] = []
    for chunk in chunks:
        cond = page_headers.get((chunk.document_id, chunk.page_start))
        all_entities.extend(backend.extract_from_chunk(chunk, cond))
    return all_entities, page_headers
