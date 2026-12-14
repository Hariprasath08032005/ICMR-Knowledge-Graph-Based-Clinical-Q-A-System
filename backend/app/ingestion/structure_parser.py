"""Conservative document structure and clinical section parser for extracted PDF pages."""

from __future__ import annotations

import re
from statistics import median
from typing import Literal

from pydantic import BaseModel, Field

from backend.app.ingestion.pdf_extractor import ExtractedDocument, PageRecord

UncertaintyLevel = Literal["low", "medium", "high"]

_BOILERPLATE_LINES = {
    "department of health research",
    "ministry of health and family welfare, government of india",
    "ministry of health and family welfare",
    "government of india",
    "indian council of medical research",
    "p a r t n e r s",
}

_CLINICAL_SECTION_HEADERS = {
    "INTRODUCTION",
    "GOAL",
    "OBJECTIVES",
    "DEFINITION",
    "EPIDEMIOLOGY",
    "ETIOLOGY",
    "AETIOLOGY",
    "RISK FACTORS",
    "WHEN TO SUSPECT",
    "SYMPTOMS",
    "SIGNS AND SYMPTOMS",
    "CLINICAL PRESENTATION",
    "CLINICAL FEATURES",
    "HISTORY",
    "EXAMINATION",
    "EXAMINATION FINDINGS",
    "HISTORY AND EXAMINATION",
    "PHYSICAL EXAMINATION",
    "DIAGNOSIS",
    "DIAGNOSTIC CRITERIA",
    "DIFFERENTIAL DIAGNOSIS",
    "INVESTIGATIONS",
    "LABORATORY INVESTIGATIONS",
    "MANAGEMENT",
    "TREATMENT",
    "MEDICAL MANAGEMENT",
    "SURGICAL MANAGEMENT",
    "SUPPORTIVE CARE",
    "PHARMACOLOGICAL TREATMENT",
    "NON-PHARMACOLOGICAL TREATMENT",
    "MONITORING",
    "FOLLOW UP",
    "FOLLOW-UP",
    "WHEN TO REFER",
    "REFERRAL",
    "REFERRAL CRITERIA",
    "COMPLICATIONS",
    "PREVENTION",
    "COUNSELLING",
    "COUNSELING",
    "PATIENT EDUCATION",
    "RECOMMENDATIONS",
    "KEY RECOMMENDATIONS",
    "RED FLAGS",
    "RED FLAG SIGNS",
    "GENERAL PRINCIPLES",
    "USEFUL INFORMATION",
    "ABBREVIATIONS",
    "REFERENCES",
    "BIBLIOGRAPHY",
    "FOREWORD",
    "PREFACE",
    "ACKNOWLEDGEMENTS",
    "TABLE OF CONTENTS",
    "CONTENTS",
}

_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[•›●▪◦\-–—*]|\(\d+\)|[a-z]\))\s+")
_NUMBERED_HEADING_RE = re.compile(
    r"^\s*(\d+(?:\.\d+){0,3})[.)]?\s+([A-Z][A-Za-z0-9\s/,&\-()]{2,75})\s*$"
)
_ICD_RE = re.compile(r"^\s*ICD[-\s]?10[-\s:]?[A-Z0-9.\-]+\s*$", re.IGNORECASE)
_STW_PREFIX_RE = re.compile(
    r"^\s*Standard\s+Treatment\s+Workf?low\s*\(?STW\)?",
    re.IGNORECASE,
)
_FLOWCHART_CUE_RE = re.compile(r"(?:->|-->|=>|↓|→|←|\bSTEP\s+\d+\b|\bALGORITHM\b|\bFLOWCHART\b)", re.IGNORECASE)
_RECOMMENDATION_CUE_RE = re.compile(
    r"\b(?:recommended|recommend|should be|must be|first[- ]line|do not start|avoid)\b",
    re.IGNORECASE,
)
_TABLE_LINE_RE = re.compile(r"\S+\s{3,}\S+|\|")


class StructuredSection(BaseModel):
    """A conservatively detected structural section from a single page."""

    document_id: str
    filename: str
    page_number: int
    section_title: str
    heading_level: int | None = None
    section_kind: str = "unclassified"
    text: str
    detection_method: str
    confidence: float
    uncertainty_indicator: UncertaintyLevel
    contains_list: bool = False
    contains_table_like: bool = False
    contains_recommendation: bool = False
    contains_flowchart_cues: bool = False


def _normalize_header_key(line: str) -> str:
    cleaned = line.strip().replace("\ufb01", "fi").replace("\ufb02", "fl")
    cleaned = re.sub(r"[?:]+$", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.upper()


def _has_heading_casing(line: str) -> bool:
    """Reject all-lowercase wrapped line fragments from matching keyword headers."""
    alpha_words = [w for w in re.findall(r"[A-Za-z]+", line)]
    if not alpha_words:
        return False
    if line == line.lower():
        return False
    return line == line.upper() or alpha_words[0][0].isupper()


def _is_boilerplate(line: str) -> bool:
    norm = re.sub(r"\s+", " ", line.strip().lower())
    return norm in _BOILERPLATE_LINES


def _looks_like_sentence_or_value(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if _BULLET_PREFIX_RE.match(stripped):
        return True
    if len(stripped) > 95:
        return True
    if stripped.endswith(".") and not re.match(r"^\d+\.\s", stripped):
        return True
    if re.search(r"\b(?:mg|mcg|ml|kg|day|days|weeks|months|years|hrs)\b", stripped.lower()):
        return True
    if "," in stripped and len(stripped.split()) > 7:
        return True
    return False


def _classify_heading(
    line: str,
    prev_line: str | None,
    block_font_map: dict[str, tuple[float, bool]],
    median_font: float,
) -> tuple[str, int, str, float, UncertaintyLevel] | None:
    """
    Conservatively decide if a line is a section heading.

    Returns (title, level, kind, method, confidence, uncertainty) -> packed as
    (title, level_and_kind_or..., ...) wait: returns (title, level, kind, method, confidence, uncertainty)
    """
    return None  # unused placeholder; see _detect_heading below


def _detect_heading(
    line: str,
    prev_line: str | None,
    line_typography: dict[str, tuple[float, bool]],
    median_font: float,
) -> tuple[str, int, str, str, float, UncertaintyLevel] | None:
    stripped = re.sub(r"\s+", " ", line.strip())
    if not stripped or _is_boilerplate(stripped) or _ICD_RE.match(stripped):
        return None
    if _looks_like_sentence_or_value(stripped):
        return None

    upper_key = _normalize_header_key(stripped)

    # 1. STW Condition Title right after "Standard Treatment Workflow (STW)..."
    if prev_line and _STW_PREFIX_RE.match(prev_line.strip()):
        if len(stripped.split()) <= 12 and not stripped.endswith("."):
            return (
                stripped,
                1,
                "main_heading",
                "stw_title_pattern",
                0.95,
                "low",
            )

    # 2. Explicit References / Recommendations headers
    if upper_key in {"REFERENCES", "BIBLIOGRAPHY"} and _has_heading_casing(stripped):
        return (stripped, 2, "references", "keyword_header", 0.95, "low")
    if upper_key in {"RECOMMENDATIONS", "KEY RECOMMENDATIONS"} and _has_heading_casing(stripped):
        return (stripped, 2, "recommendation", "keyword_header", 0.95, "low")

    # 3. Known clinical workflow headers
    if upper_key in _CLINICAL_SECTION_HEADERS and _has_heading_casing(stripped):
        return (
            stripped.rstrip(":"),
            2,
            "clinical_workflow_section",
            "clinical_keyword_header",
            0.95,
            "low",
        )

    # 4. Numbered section headings (conservative)
    num_match = _NUMBERED_HEADING_RE.match(stripped)
    if num_match:
        num_part, title_part = num_match.group(1), num_match.group(2).strip()
        words = title_part.split()
        if 1 <= len(words) <= 10 and not title_part.endswith("."):
            level = min(3, num_part.count(".") + 1)
            return (
                f"{num_part} {title_part}",
                level,
                "numbered_section",
                "numbered_heading_pattern",
                0.85,
                "low",
            )

    # 5. Typography + short ALL-CAPS heading (conservative: requires larger/bold font or strict short uppercase phrase)
    font_size, is_bold = line_typography.get(stripped, (0.0, False))
    words = stripped.split()
    alpha_chars = [c for c in stripped if c.isalpha()]
    is_all_caps = bool(alpha_chars) and all(c.isupper() for c in alpha_chars)

    if (
        is_all_caps
        and 1 <= len(words) <= 7
        and 3 <= len(stripped) <= 65
        and not any(ch in stripped for ch in [";", "="])
    ):
        if font_size >= max(14.5, median_font * 1.15) and is_bold:
            level = 1 if font_size >= 18.0 else 2
            return (
                stripped.rstrip(":"),
                level,
                "main_heading" if level == 1 else "subheading",
                "typography_uppercase",
                0.9,
                "low",
            )
        if is_bold or font_size == 0.0:
            # Conservative fallback for plain-text or non-block headings in ALL CAPS
            if not re.match(r"^[A-Z0-9\-/]+$", stripped) or len(words) >= 2 or stripped in _CLINICAL_SECTION_HEADERS:
                return (
                    stripped.rstrip(":"),
                    2,
                    "subheading",
                    "uppercase_heading_heuristic",
                    0.75,
                    "medium",
                )

    return None


def _build_typography_index(page: PageRecord) -> tuple[dict[str, tuple[float, bool]], float]:
    line_map: dict[str, tuple[float, bool]] = {}
    sizes: list[float] = []
    for blk in page.blocks:
        if blk.max_font_size > 0:
            sizes.append(blk.max_font_size)
        first_line = re.sub(r"\s+", " ", blk.text.splitlines()[0].strip()) if blk.text.strip() else ""
        if first_line:
            prev = line_map.get(first_line)
            if prev is None or blk.max_font_size > prev[0]:
                line_map[first_line] = (blk.max_font_size, blk.is_bold)
    med = median(sizes) if sizes else 12.0
    return line_map, med


def _annotate_content_flags(text: str) -> tuple[bool, bool, bool, bool]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    contains_list = any(_BULLET_PREFIX_RE.match(ln) for ln in lines)
    table_lines = sum(1 for ln in lines if _TABLE_LINE_RE.search(ln))
    contains_table_like = table_lines >= 2
    contains_recommendation = bool(_RECOMMENDATION_CUE_RE.search(text))
    contains_flowchart_cues = bool(_FLOWCHART_CUE_RE.search(text))
    return contains_list, contains_table_like, contains_recommendation, contains_flowchart_cues


def parse_page_structure(page: PageRecord) -> list[StructuredSection]:
    """Detect conservative sections within a single extracted page, preserving original text."""
    if not page.text.strip():
        return []

    line_typography, median_font = _build_typography_index(page)
    raw_lines = page.text.splitlines()

    sections: list[StructuredSection] = []
    current_title = "Unclassified"
    current_level: int | None = None
    current_kind = "unclassified"
    current_method = "fallback_unclassified"
    current_conf = 0.0
    current_uncertainty: UncertaintyLevel = "high"
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        body = "\n".join(buffer).strip()
        buffer = []
        if not body:
            return
        c_list, c_table, c_rec, c_flow = _annotate_content_flags(body)
        kind = current_kind
        if kind == "unclassified":
            if c_flow:
                kind = "flowchart"
            elif c_table:
                kind = "table"
            elif c_list:
                kind = "list"
            elif c_rec:
                kind = "recommendation"

        sections.append(
            StructuredSection(
                document_id=page.document_id,
                filename=page.filename,
                page_number=page.page_number,
                section_title=current_title,
                heading_level=current_level,
                section_kind=kind,
                text=body,
                detection_method=current_method,
                confidence=current_conf,
                uncertainty_indicator=current_uncertainty,
                contains_list=c_list,
                contains_table_like=c_table,
                contains_recommendation=c_rec,
                contains_flowchart_cues=c_flow,
            )
        )

    prev_nonempty: str | None = None
    for raw_line in raw_lines:
        stripped = raw_line.strip()
        if not stripped:
            if buffer:
                buffer.append("")
            continue

        detected = _detect_heading(stripped, prev_nonempty, line_typography, median_font)
        if detected is not None:
            flush()
            (
                current_title,
                current_level,
                current_kind,
                current_method,
                current_conf,
                current_uncertainty,
            ) = detected
            buffer.append(raw_line)
        else:
            buffer.append(raw_line)

        prev_nonempty = stripped

    flush()
    return sections


def parse_document_structure(extracted: ExtractedDocument) -> list[StructuredSection]:
    """Parse structure across all successfully extracted pages of a document."""
    all_sections: list[StructuredSection] = []
    for page in extracted.pages:
        if page.extraction_status == "success" and page.text.strip():
            all_sections.extend(parse_page_structure(page))
    return all_sections
