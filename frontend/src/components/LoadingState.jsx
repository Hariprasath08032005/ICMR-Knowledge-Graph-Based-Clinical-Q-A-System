import { Loader2 } from "lucide-react";

export default function LoadingState({ currentStageLabel }) {
  return (
    <div className="flex items-center gap-3 rounded-2xl border border-teal-200 bg-teal-50/70 px-4 py-3.5 text-sm text-teal-900 dark:border-teal-800 dark:bg-teal-950/50 dark:text-teal-200">
      <Loader2 className="h-5 w-5 shrink-0 animate-spin text-teal-600 dark:text-teal-400" />
      <div>
        <div className="font-semibold">Processing Clinical Query</div>
        <div className="text-xs text-teal-700 dark:text-teal-300">
          {currentStageLabel || "Executing pipeline stages against FastAPI & Neo4j..."}
        </div>
      </div>
    </div>
  );
}
