import { Loader2, Send } from "lucide-react";

const MAX_LENGTH = 500;

export default function ChatInput({
  value,
  onChange,
  onSubmit,
  isLoading,
}) {
  const trimmed = value.trim();
  const isOverLimit = value.length > MAX_LENGTH;
  const canSend = Boolean(trimmed) && !isOverLimit && !isLoading;

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (canSend) {
        onSubmit();
      }
    }
  };

  return (
    <div className="border-t border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900 sm:px-6">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (canSend) onSubmit();
        }}
        className="mx-auto max-w-4xl"
      >
        <div className="flex items-end gap-2 rounded-2xl border border-slate-300 bg-slate-50 p-2 focus-within:border-teal-600 focus-within:ring-2 focus-within:ring-teal-500/20 dark:border-slate-700 dark:bg-slate-950">
          <textarea
            rows={2}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={isLoading}
            placeholder="Ask a clinical question, e.g. What are the investigations for Atrial Fibrillation?"
            aria-label="Clinical question input"
            className="max-h-36 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm text-slate-900 placeholder-slate-400 focus:outline-none disabled:opacity-60 dark:text-slate-100 dark:placeholder-slate-500"
          />

          <button
            type="submit"
            disabled={!canSend}
            aria-label="Send clinical question"
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-teal-600 text-white shadow-sm transition-colors hover:bg-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-500/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
          </button>
        </div>

        <div className="mt-1.5 flex items-center justify-between px-1 text-[11px] text-slate-400 dark:text-slate-500">
          <span>
            Enter to send · Shift+Enter for new line · Educational ICMR lookup only
          </span>
          <span className={isOverLimit ? "font-semibold text-rose-600" : ""}>
            {value.length} / {MAX_LENGTH}
          </span>
        </div>
      </form>
    </div>
  );
}
