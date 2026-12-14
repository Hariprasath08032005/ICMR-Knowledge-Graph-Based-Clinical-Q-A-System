import { useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  ChevronDown,
  ChevronUp,
  FileCode2,
} from "lucide-react";

export default function CitationCard({
  citation,
  excerpt,
  isPendingReview,
  isScopeReview,
  defaultExpanded = true,
}) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  const pageLabel =
    citation.page_end && citation.page_end !== citation.page_number
      ? `Pages ${citation.page_number}–${citation.page_end}`
      : `Page ${citation.page_number}`;

  const relStatus = excerpt?.relationship_validation_status || {};
  const pendingCount = relStatus.PENDING_REVIEW || 0;
  const validatedCount = relStatus.VALIDATED || 0;

  return (
    <article className="rounded-2xl border border-slate-200 bg-white shadow-sm transition-shadow hover:shadow dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-start justify-between gap-3 p-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center rounded-md bg-teal-600 px-2 py-0.5 text-xs font-bold text-white">
              {citation.citation_id}
            </span>
            <span
              className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                citation.evidence_type === "DIRECT"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-200"
                  : "border-slate-200 bg-slate-100 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              }`}
            >
              {citation.evidence_type}
            </span>
            <span className="rounded-full border border-cyan-200 bg-cyan-50 px-2.5 py-0.5 text-[11px] font-medium text-cyan-800 dark:border-cyan-800 dark:bg-cyan-950/60 dark:text-cyan-200">
              Score: {(citation.relevance_score ?? 0).toFixed(3)}
            </span>
            {(isPendingReview || pendingCount > 0) && (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-200">
                <AlertTriangle className="h-3 w-3" />
                PENDING_REVIEW rels{pendingCount > 0 ? `: ${pendingCount}` : ""}
              </span>
            )}
            {isScopeReview && (
              <span className="rounded-full border border-amber-300 bg-amber-100 px-2.5 py-0.5 text-[11px] font-medium text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200">
                Scope Review
              </span>
            )}
          </div>

          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Citation {citation.citation_id} · {pageLabel}
          </h3>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600 dark:text-slate-300">
            <span className="inline-flex items-center gap-1">
              <BookOpen className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400" />
              <strong>Source:</strong>{" "}
              {citation.document_title || citation.document_id}
            </span>
            <span>
              <strong>File:</strong> {citation.filename}
            </span>
            <span>
              <strong>Section:</strong> {citation.section_title || "Unclassified"}
            </span>
            {citation.workflow_name && (
              <span>
                <strong>Workflow:</strong> {citation.workflow_name}
              </span>
            )}
          </div>
        </div>

        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          <span>{expanded ? "Hide Excerpt" : "Show Excerpt"}</span>
          {expanded ? (
            <ChevronUp className="h-3.5 w-3.5" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5" />
          )}
        </button>
      </div>

      {expanded && (
        <div className="space-y-2.5 border-t border-slate-100 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-950/50">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            Exact Source Excerpt
          </div>
          <pre className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-white p-3.5 font-sans text-xs leading-relaxed text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100">
            {excerpt?.exact_text || "(No excerpt text available)"}
          </pre>
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 dark:text-slate-400">
            <span className="inline-flex items-center gap-1 font-mono">
              <FileCode2 className="h-3.5 w-3.5 text-slate-400" />
              {citation.chunk_id}
            </span>
            <span>
              Document ID: {citation.document_id} · Graph Rels (VALIDATED:{" "}
              {validatedCount}, PENDING_REVIEW: {pendingCount})
            </span>
          </div>
        </div>
      )}
    </article>
  );
}
