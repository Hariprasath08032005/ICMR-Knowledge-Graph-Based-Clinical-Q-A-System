import { useMemo, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  ChevronDown,
  ChevronUp,
  GitBranch,
  ShieldCheck,
} from "lucide-react";

import CitationCard from "./CitationCard";
import PipelineStatus from "./PipelineStatus";
import ValidationPanel from "./ValidationPanel";

export default function EvidenceSection({ m15, m16, stages }) {
  const [showCitations, setShowCitations] = useState(false);
  const [expandAllCitations, setExpandAllCitations] = useState(true);
  const [showValidation, setShowValidation] = useState(true);
  const [showPipeline, setShowPipeline] = useState(false);

  const excerptByCitationId = useMemo(() => {
    const map = {};
    for (const ex of m15?.excerpts || []) {
      map[ex.citation_id] = ex;
    }
    return map;
  }, [m15]);

  const pendingSet = useMemo(
    () => new Set(m16?.pending_review_citation_ids || []),
    [m16]
  );
  const scopeSet = useMemo(
    () => new Set(m16?.scope_review_citation_ids || []),
    [m16]
  );

  const citations = m15?.citations || [];
  const valStatus = m16?.validation_status;

  return (
    <div className="mt-3 space-y-2 border-t border-slate-100 pt-3 dark:border-slate-800">
      <div className="flex flex-wrap items-center gap-2">
        {citations.length > 0 && (
          <button
            type="button"
            onClick={() => setShowCitations((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/30 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <BookOpen className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400" />
            <span>Citation Cards ({citations.length})</span>
            {showCitations ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>
        )}

        {showCitations && citations.length > 1 && (
          <button
            type="button"
            onClick={() => setExpandAllCitations((v) => !v)}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {expandAllCitations ? "Collapse All Citations" : "Expand All Citations"}
          </button>
        )}

        {m16 && (
          <button
            type="button"
            onClick={() => setShowValidation((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium focus:outline-none focus:ring-2 focus:ring-teal-500/30 ${
              valStatus === "VALID"
                ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200"
                : valStatus === "VALID_WITH_WARNINGS"
                  ? "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200"
                  : "border-rose-200 bg-rose-50 text-rose-800 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-200"
            }`}
          >
            {valStatus === "VALID" ? (
              <ShieldCheck className="h-3.5 w-3.5" />
            ) : (
              <AlertTriangle className="h-3.5 w-3.5" />
            )}
            <span>Evidence &amp; Citation Validation ({valStatus})</span>
            {showValidation ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>
        )}

        {stages && stages.length > 0 && (
          <button
            type="button"
            onClick={() => setShowPipeline((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/30 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <GitBranch className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400" />
            <span>Pipeline Details</span>
            {showPipeline ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>
        )}
      </div>

      {showCitations && citations.length > 0 && (
        <div className="space-y-2.5 pt-1">
          {citations.map((cit) => (
            <CitationCard
              key={`${cit.citation_id}-${expandAllCitations}`}
              citation={cit}
              excerpt={excerptByCitationId[cit.citation_id]}
              isPendingReview={pendingSet.has(cit.citation_id)}
              isScopeReview={scopeSet.has(cit.citation_id)}
              defaultExpanded={expandAllCitations}
            />
          ))}
        </div>
      )}

      {showValidation && m16 && (
        <div className="space-y-2 pt-1">
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            {valStatus === "VALID_WITH_WARNINGS"
              ? "Source-text and citation checks passed, but some evidence or graph relationships require additional clinical review."
              : "Citation validation confirms exact source-text matching against M14 chunks, not clinical correctness."}{" "}
            (is_valid: <strong>{String(m16.is_valid)}</strong>)
          </p>
          <ValidationPanel validationResult={m16} />
        </div>
      )}

      {showPipeline && stages && (
        <div className="pt-1">
          <PipelineStatus stages={stages} />
        </div>
      )}
    </div>
  );
}
