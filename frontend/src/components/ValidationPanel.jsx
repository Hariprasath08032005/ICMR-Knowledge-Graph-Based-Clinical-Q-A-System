import {
  AlertTriangle,
  CheckCircle2,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";

const VALIDATION_STYLES = {
  VALID: {
    container: "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200",
    badge: "bg-emerald-600 text-white",
    icon: ShieldCheck,
    description:
      "All displayed excerpts and citations match retrieved M14 ICMR evidence.",
  },
  VALID_WITH_WARNINGS: {
    container: "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200",
    badge: "bg-amber-600 text-white",
    icon: AlertTriangle,
    description:
      "Citations match M14 source text, with warnings or PENDING_REVIEW relationships flagged below.",
  },
  INVALID: {
    container: "border-rose-300 bg-rose-50 text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200",
    badge: "bg-rose-600 text-white",
    icon: ShieldAlert,
    description:
      "Validation failed: this answer needs correction or manual review before relying on any citation.",
  },
};

export default function ValidationPanel({ validationResult }) {
  if (!validationResult) return null;

  const status = validationResult.validation_status || "INVALID";
  const style = VALIDATION_STYLES[status] || VALIDATION_STYLES.INVALID;
  const StatusIcon = style.icon;

  const errors = (validationResult.issues || []).filter(
    (i) => i.severity === "ERROR"
  );
  const warnings = (validationResult.issues || []).filter(
    (i) => i.severity !== "ERROR"
  );

  return (
    <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Citation &amp; Answer Validation (M16)
        </h2>
        <span className={`rounded-full px-3 py-1 text-xs font-bold ${style.badge}`}>
          {status}
        </span>
      </div>

      <div className={`flex items-start gap-2.5 rounded-xl border p-3.5 text-xs ${style.container}`}>
        <StatusIcon className="mt-0.5 h-4 w-4 shrink-0" />
        <div>
          <p className="font-semibold">{status}</p>
          <p className="mt-0.5">{style.description}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
          <div className="text-xs text-slate-500 dark:text-slate-400">
            Citation Coverage
          </div>
          <div className="mt-1 text-lg font-bold text-slate-900 dark:text-slate-100">
            {Math.round((validationResult.citation_coverage ?? 0) * 100)}%
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
          <div className="text-xs text-slate-500 dark:text-slate-400">
            Evidence Match Count
          </div>
          <div className="mt-1 text-lg font-bold text-slate-900 dark:text-slate-100">
            {validationResult.evidence_match_count}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
          <div className="text-xs text-slate-500 dark:text-slate-400">
            Citation Count
          </div>
          <div className="mt-1 text-lg font-bold text-slate-900 dark:text-slate-100">
            {validationResult.citation_count}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
          <div className="text-xs font-semibold text-slate-700 dark:text-slate-200">
            Scope-Review Citation IDs
          </div>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {validationResult.scope_review_citation_ids?.length > 0 ? (
              validationResult.scope_review_citation_ids.map((cid) => (
                <span
                  key={cid}
                  className="rounded-md bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900 dark:bg-amber-950 dark:text-amber-200"
                >
                  {cid}
                </span>
              ))
            ) : (
              <span className="text-xs text-slate-400 dark:text-slate-500">None</span>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
          <div className="text-xs font-semibold text-slate-700 dark:text-slate-200">
            Pending-Review Citation IDs
          </div>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {validationResult.pending_review_citation_ids?.length > 0 ? (
              validationResult.pending_review_citation_ids.map((cid) => (
                <span
                  key={cid}
                  className="rounded-md bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900 dark:bg-amber-950 dark:text-amber-200"
                >
                  {cid}
                </span>
              ))
            ) : (
              <span className="text-xs text-slate-400 dark:text-slate-500">None</span>
            )}
          </div>
        </div>
      </div>

      {errors.length > 0 && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 dark:border-rose-800 dark:bg-rose-950/40">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-rose-900 dark:text-rose-200">
            <XCircle className="h-4 w-4 text-rose-600 dark:text-rose-400" />
            <span>Validation Errors ({errors.length})</span>
          </div>
          <ul className="space-y-1 text-xs text-rose-800 dark:text-rose-200">
            {errors.map((err, idx) => (
              <li key={idx}>
                <span className="font-mono font-semibold">{err.code}</span>
                {err.citation_id ? ` [${err.citation_id}]` : ""}: {err.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {warnings.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 dark:border-amber-800/80 dark:bg-amber-950/30">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-amber-900 dark:text-amber-200">
            <AlertTriangle className="h-4 w-4 text-amber-600 dark:text-amber-400" />
            <span>Validation Warnings ({warnings.length})</span>
          </div>
          <ul className="space-y-1 text-xs text-amber-900 dark:text-amber-200">
            {warnings.map((warn, idx) => (
              <li key={idx}>
                <span className="font-mono font-semibold">{warn.code}</span>
                {warn.citation_id ? ` [${warn.citation_id}]` : ""}: {warn.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {Array.isArray(validationResult.checks) && validationResult.checks.length > 0 && (
        <div>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Automated Verification Checks ({validationResult.checks.length})
          </h3>
          <div className="divide-y divide-slate-100 rounded-xl border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
            {validationResult.checks.map((chk, idx) => (
              <div
                key={idx}
                className="flex items-start justify-between gap-3 px-3.5 py-2.5 text-xs"
              >
                <div className="flex items-start gap-2">
                  {chk.passed ? (
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                  ) : (
                    <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-600 dark:text-rose-400" />
                  )}
                  <div>
                    <div className="font-mono font-medium text-slate-800 dark:text-slate-100">
                      {chk.check_name}
                    </div>
                    <div className="text-slate-500 dark:text-slate-400">
                      {chk.details}
                    </div>
                  </div>
                </div>
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    chk.passed
                      ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                      : "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300"
                  }`}
                >
                  {chk.passed ? "PASS" : "FAIL"}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
