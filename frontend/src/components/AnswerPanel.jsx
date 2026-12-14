import { AlertTriangle, FileText, Info, ShieldAlert } from "lucide-react";

const GENERATION_BADGES = {
  EXTRACTIVE_ONLY:
    "bg-teal-50 text-teal-800 border-teal-200 dark:bg-teal-950/60 dark:text-teal-200 dark:border-teal-800",
  PARTIAL_EXTRACTIVE:
    "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800",
  CLARIFICATION_REQUIRED:
    "bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800",
  NO_EVIDENCE:
    "bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800",
};

export default function AnswerPanel({ answerResult, retrievalResult }) {
  if (!answerResult) return null;

  const badgeClass =
    GENERATION_BADGES[answerResult.generation_status] ||
    "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700";
  const isNoEvidence = answerResult.generation_status === "NO_EVIDENCE";

  const citationById = {};
  for (const cit of answerResult.citations || []) {
    citationById[cit.citation_id] = cit;
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-3 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-teal-200 bg-teal-50 text-teal-700 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-300">
            <FileText className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Evidence-Grounded Clinical Answer
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Original Question:{" "}
              <span className="font-medium text-slate-700 dark:text-slate-200">
                {answerResult.original_question}
              </span>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className={`rounded-full border px-2.5 py-0.5 font-medium ${badgeClass}`}>
            {answerResult.generation_status}
          </span>
          <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
            {answerResult.generation_method}
          </span>
          <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
            Excerpts: {answerResult.evidence_count}
          </span>
        </div>
      </div>

      <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900 dark:border-amber-800/80 dark:bg-amber-950/40 dark:text-amber-200">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-700 dark:text-amber-400" />
        <span>
          {answerResult.safety_notice ||
            "Educational ICMR guideline lookup only; does not diagnose, prescribe, or replace clinician judgment."}
        </span>
      </div>

      {retrievalResult?.clarification_required &&
        retrievalResult?.clarification_reason && (
          <div className="flex items-start gap-2 rounded-xl border border-cyan-200 bg-cyan-50 px-3.5 py-2.5 text-xs text-cyan-900 dark:border-cyan-800 dark:bg-cyan-950/40 dark:text-cyan-200">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-cyan-700 dark:text-cyan-400" />
            <div>
              <span className="font-semibold">Clarification Note: </span>
              <span>{retrievalResult.clarification_reason}</span>
            </div>
          </div>
        )}

      {isNoEvidence ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
          <p className="font-semibold">No Supporting ICMR Evidence Retrieved</p>
          <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed">
            {answerResult.answer_text}
          </p>
        </div>
      ) : answerResult.excerpts?.length > 0 ? (
        <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-950/50">
          <p className="text-xs text-slate-600 dark:text-slate-300">
            The following are verbatim excerpts retrieved from ICMR source documents. They are not
            an independently generated or clinically interpreted recommendation.
          </p>
          {answerResult.excerpts.map((excerpt) => {
            const cit = citationById[excerpt.citation_id];
            const pageLabel = cit
              ? cit.page_end && cit.page_end !== cit.page_number
                ? `Pages ${cit.page_number}–${cit.page_end}`
                : `Page ${cit.page_number}`
              : "";
            return (
              <div
                key={excerpt.citation_id}
                className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-teal-700 dark:text-teal-300">
                    Citation {excerpt.citation_id}
                    {pageLabel ? ` · ${pageLabel}` : ""}
                  </span>
                  <span className="text-slate-500 dark:text-slate-400">
                    {cit?.document_title || cit?.filename || ""} · {excerpt.evidence_type}
                  </span>
                </div>
                <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-800 dark:text-slate-100">
                  {excerpt.exact_text}
                </pre>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-950/50">
          <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-800 dark:text-slate-100">
            {answerResult.answer_text}
          </pre>
        </div>
      )}

      {Array.isArray(answerResult.warnings) && answerResult.warnings.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 dark:border-amber-800/80 dark:bg-amber-950/30">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-amber-900 dark:text-amber-200">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-700 dark:text-amber-400" />
            <span>Evidence &amp; Pipeline Warnings ({answerResult.warnings.length})</span>
          </div>
          <ul className="list-disc space-y-1 pl-4 text-xs text-amber-900 dark:text-amber-200">
            {answerResult.warnings.map((w, idx) => (
              <li key={idx}>{w}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
