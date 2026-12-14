import { useState } from "react";
import { ChevronDown, ChevronUp, Loader2, ShieldCheck } from "lucide-react";

import PipelineStatus from "./PipelineStatus";

export default function TypingIndicator({ currentStageLabel, stages }) {
  const [showStages, setShowStages] = useState(false);

  return (
    <div className="flex items-start gap-3">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-teal-600 text-white shadow-sm">
        <ShieldCheck className="h-4 w-4" />
      </div>

      <div className="max-w-3xl flex-1 space-y-2 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-medium text-teal-800 dark:text-teal-300">
            <Loader2 className="h-4 w-4 animate-spin text-teal-600 dark:text-teal-400" />
            <span>{currentStageLabel || "Running M12–M16 pipeline..."}</span>
          </div>

          <button
            type="button"
            onClick={() => setShowStages((v) => !v)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <span>Pipeline Progress</span>
            {showStages ? (
              <ChevronUp className="h-3 w-3" />
            ) : (
              <ChevronDown className="h-3 w-3" />
            )}
          </button>
        </div>

        {showStages && stages && <PipelineStatus stages={stages} />}
      </div>
    </div>
  );
}
