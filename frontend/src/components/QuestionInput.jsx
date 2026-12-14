import { AlertCircle, Eraser, Loader2, Send, Sparkles } from "lucide-react";

const EXAMPLE_QUESTIONS = [
  "What are the investigations for Atrial Fibrillation?",
  "When to refer a patient with paediatric abdominal tuberculosis?",
  "What is the standard treatment for Acne and Rosacea?",
  "When should steroids be avoided in paediatric abdominal tuberculosis?",
  "What is the treatment for tuberculosis?",
];

export default function QuestionInput({
  question,
  onChangeQuestion,
  onSubmit,
  onClear,
  isLoading,
  validationError,
}) {
  const handleFormSubmit = (event) => {
    event.preventDefault();
    onSubmit();
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Clinical Guideline Question
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Queries run sequentially through M12–M16 using deterministic ICMR graph retrieval.
          </p>
        </div>
        <span className="rounded-full border border-teal-200 bg-teal-50 px-2.5 py-0.5 text-[11px] font-medium text-teal-800 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-200">
          Deterministic Extractive Mode
        </span>
      </div>

      <form onSubmit={handleFormSubmit} className="space-y-3">
        <div>
          <label htmlFor="clinical-question-input" className="sr-only">
            Clinical Question
          </label>
          <textarea
            id="clinical-question-input"
            rows={3}
            value={question}
            onChange={(e) => onChangeQuestion(e.target.value)}
            placeholder="Ask a clinical question, e.g. What are the investigations for Atrial Fibrillation?"
            disabled={isLoading}
            className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 placeholder-slate-400 shadow-inner focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20 disabled:bg-slate-50 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder-slate-500 dark:disabled:bg-slate-900"
          />
        </div>

        {validationError && (
          <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-200">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{validationError}</span>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="submit"
              disabled={isLoading}
              className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-500/40 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Running Pipeline...</span>
                </>
              ) : (
                <>
                  <Send className="h-4 w-4" />
                  <span>Submit Question</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={onClear}
              disabled={isLoading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-teal-500/40 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <Eraser className="h-4 w-4" />
              <span>Clear</span>
            </button>
          </div>

          <span className="text-xs text-slate-400 dark:text-slate-500">
            {question.length} / 500 chars
          </span>
        </div>
      </form>

      <div className="mt-4 border-t border-slate-100 pt-3 dark:border-slate-800">
        <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-slate-500 dark:text-slate-400">
          <Sparkles className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400" />
          <span>Example clinical queries</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {EXAMPLE_QUESTIONS.map((sample) => (
            <button
              key={sample}
              type="button"
              disabled={isLoading}
              onClick={() => onChangeQuestion(sample)}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-left text-xs text-slate-700 transition-colors hover:border-teal-300 hover:bg-teal-50/70 hover:text-teal-900 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:border-teal-700 dark:hover:bg-teal-950/60 dark:hover:text-teal-200"
            >
              {sample}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
