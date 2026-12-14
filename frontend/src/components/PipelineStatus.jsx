import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CircleDashed,
  Loader2,
  XCircle,
} from "lucide-react";

const STATUS_STYLE = {
  idle: {
    badge: "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
    icon: CircleDashed,
    iconColor: "text-slate-400 dark:text-slate-500",
    label: "Pending",
  },
  running: {
    badge: "bg-cyan-50 text-cyan-800 border-cyan-200 dark:bg-cyan-950/60 dark:text-cyan-200 dark:border-cyan-800",
    icon: Loader2,
    iconColor: "text-cyan-600 dark:text-cyan-400 animate-spin",
    label: "Running",
  },
  success: {
    badge: "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-200 dark:border-emerald-800",
    icon: CheckCircle2,
    iconColor: "text-emerald-600 dark:text-emerald-400",
    label: "Completed",
  },
  warning: {
    badge: "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800",
    icon: AlertTriangle,
    iconColor: "text-amber-600 dark:text-amber-400",
    label: "Completed (Warnings)",
  },
  error: {
    badge: "bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800",
    icon: XCircle,
    iconColor: "text-rose-600 dark:text-rose-400",
    label: "Failed",
  },
};

function StageRow({ stage }) {
  const [expanded, setExpanded] = useState(false);
  const cfg = STATUS_STYLE[stage.status] || STATUS_STYLE.idle;
  const Icon = cfg.icon;
  const hasDetails = Boolean(stage.data || stage.error);

  return (
    <div className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
        <div className="flex items-center gap-3">
          <Icon className={`h-4 w-4 shrink-0 ${cfg.iconColor}`} />
          <div>
            <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {stage.name}
            </div>
            <div className="text-xs text-slate-500 dark:text-slate-400">
              {stage.summary}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${cfg.badge}`}
          >
            {stage.outcomeLabel || cfg.label}
          </span>

          {hasDetails && (
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <span>Details</span>
              {expanded ? (
                <ChevronUp className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
            </button>
          )}
        </div>
      </div>

      {stage.error && (
        <div className="border-t border-rose-100 bg-rose-50 px-4 py-2 text-xs text-rose-800 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200">
          {stage.error}
        </div>
      )}

      {expanded && stage.data && (
        <div className="border-t border-slate-100 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
          <pre className="max-h-64 overflow-auto rounded-lg bg-slate-900 p-3 text-[11px] leading-relaxed text-slate-100 dark:bg-slate-950">
            {JSON.stringify(stage.data, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}

export default function PipelineStatus({ stages }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            5-Stage Pipeline Execution
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Sequential stage progression with expandable technical outputs
          </p>
        </div>
      </div>
      <div className="space-y-2.5">
        {stages.map((stage) => (
          <StageRow key={stage.id} stage={stage} />
        ))}
      </div>
    </section>
  );
}
