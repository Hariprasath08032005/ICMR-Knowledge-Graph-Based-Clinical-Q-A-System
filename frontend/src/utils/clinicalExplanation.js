const DETAILED_SECTIONS = [
  {
    key: "overview",
    title: "1. Overview",
    keywords: [
      "overview",
      "introduction",
      "definition",
      "general",
      "background",
      "clinical syndrome",
      "case definition",
    ],
  },
  {
    key: "causes",
    title: "2. Causes and Risk Factors",
    keywords: [
      "cause",
      "etiology",
      "aetiology",
      "risk factor",
      "pathogenesis",
      "transmission",
      "predisposing",
    ],
  },
  {
    key: "symptoms",
    title: "3. Symptoms and Clinical Features",
    keywords: [
      "symptom",
      "clinical feature",
      "clinical presentation",
      "sign",
      "history",
      "manifestation",
      "fever",
      "pain",
    ],
  },
  {
    key: "diagnosis",
    title: "4. Diagnosis and Investigations",
    keywords: [
      "investigation",
      "diagnosis",
      "diagnostic",
      "test",
      "lab",
      "imaging",
      "ecg",
      "x-ray",
      "ultrasound",
      "workup",
      "screening",
      "evaluation",
    ],
  },
  {
    key: "treatment_options",
    title: "5. Treatment Options",
    keywords: [
      "treatment",
      "therapy",
      "medication",
      "drug",
      "pharmacological",
      "regimen",
      "antibiotic",
      "antitubercular",
      "att",
      "fluid",
    ],
  },
  {
    key: "management_plan",
    title: "6. Treatment Plan and Management",
    keywords: [
      "management",
      "plan",
      "workflow",
      "algorithm",
      "protocol",
      "step",
      "care",
      "monitoring",
      "supportive",
    ],
  },
  {
    key: "complications",
    title: "7. Complications and Warning Signs",
    keywords: [
      "complication",
      "warning sign",
      "shock",
      "bleeding",
      "severe",
      "red flag",
      "deterioration",
    ],
  },
  {
    key: "referral",
    title: "8. When to Refer",
    keywords: [
      "refer",
      "referral",
      "specialist",
      "tertiary",
      "hospitalize",
      "admission",
      "icu",
      "emergency",
    ],
  },
  {
    key: "precautions",
    title: "9. Important Precautions",
    keywords: [
      "contraindication",
      "precaution",
      "warning",
      "caution",
      "avoid",
      "follow-up",
      "follow up",
      "adverse",
      "side effect",
    ],
  },
];

function cleanExcerptLines(exactText, sectionTitle) {
  const lines = (exactText || "")
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l.length > 0);
  const normSec = (sectionTitle || "").replace(/[?:]+$/, "").trim().toUpperCase();
  const firstLine = (lines[0] || "").replace(/[?:]+$/, "").trim().toUpperCase();
  return normSec && firstLine === normSec ? lines.slice(1) : lines;
}

function classifyExcerptSection(sectionTitle, text) {
  const secLower = (sectionTitle || "").toLowerCase();
  const textLower = (text || "").toLowerCase();

  for (const sec of DETAILED_SECTIONS) {
    if (sec.keywords.some((kw) => secLower.includes(kw))) {
      return sec.key;
    }
  }
  for (const sec of DETAILED_SECTIONS) {
    if (sec.keywords.some((kw) => textLower.includes(kw))) {
      return sec.key;
    }
  }
  return "overview";
}

export function buildClinicalExplanation(m15) {
  const excerpts = m15?.excerpts || [];
  const citations = m15?.citations || [];
  const citMap = {};
  for (const c of citations) {
    citMap[c.citation_id] = c;
  }

  const buckets = {};
  for (const sec of DETAILED_SECTIONS) {
    buckets[sec.key] = [];
  }

  const summaryItems = [];

  for (const ex of excerpts) {
    const cit = citMap[ex.citation_id] || {};
    const sectionTitle = cit.section_title || ex.section_title || "Unclassified";
    const lines = cleanExcerptLines(ex.exact_text, sectionTitle);
    if (lines.length === 0) continue;

    const entry = {
      citationId: ex.citation_id,
      sectionTitle,
      documentTitle: cit.document_title || cit.filename || "ICMR Guideline",
      pageNumber: cit.page_number,
      lines,
    };

    const targetKey = classifyExcerptSection(sectionTitle, ex.exact_text);
    buckets[targetKey].push(entry);

    if (summaryItems.length < 3) {
      summaryItems.push({
        citationId: ex.citation_id,
        sectionTitle,
        documentTitle: entry.documentTitle,
        pageNumber: entry.pageNumber,
        lines: [lines[0]],
      });
    }
  }

  const sections = DETAILED_SECTIONS.map((sec) => ({
    key: sec.key,
    title: sec.title,
    items: buckets[sec.key],
  }));

  sections.push({
    key: "summary",
    title: "10. Summary",
    items: summaryItems,
  });

  return sections;
}

export function buildQuickAnswer(m15) {
  const excerpts = m15?.excerpts || [];
  const citations = m15?.citations || [];
  const citMap = {};
  for (const c of citations) {
    citMap[c.citation_id] = c;
  }

  const points = [];
  for (const ex of excerpts.slice(0, 3)) {
    const cit = citMap[ex.citation_id] || {};
    const sectionTitle = cit.section_title || ex.section_title || "Guideline";
    const lines = cleanExcerptLines(ex.exact_text, sectionTitle);
    if (lines.length === 0) continue;
    points.push({
      citationId: ex.citation_id,
      sectionTitle,
      text: lines[0],
      documentTitle: cit.document_title || cit.filename || "ICMR Guideline",
      pageNumber: cit.page_number,
    });
  }
  return points;
}
