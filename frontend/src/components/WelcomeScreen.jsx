import { BookOpenCheck, ShieldCheck, Sparkles } from "lucide-react";

const EXAMPLE_CARDS = [
  {
    title: "Investigations Lookup",
    question: "What are the investigations for Atrial Fibrillation?",
  },
  {
    title: "Referral Criteria",
    question: "When to refer a patient with paediatric abdominal tuberculosis?",
  },
  {
    title: "Standard Treatment",
    question: "What is the standard treatment for Acne and Rosacea?",
  },
  {
    title: "Contraindications",
    question: "When should steroids be avoided in paediatric abdominal tuberculosis?",
  },
];

export default function WelcomeScreen({ onSelectExample }) {
  return (
    <div className="mx-auto flex max-w-3xl flex-col items-center justify-center px-4 py-10 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-teal-600 text-white shadow-sm">
        <ShieldCheck className="h-7 w-7" />
      </div>

      <h2 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
        Clinical Guideline Assistant
      </h2>
      <p className="mt-1.5 text-sm font-medium text-teal-700 dark:text-teal-400">
        Ask questions based on official ICMR Standard Treatment Workflows.
      </p>
      <p className="mt-3 max-w-xl text-xs leading-relaxed text-slate-600 dark:text-slate-400">
        Every query runs sequentially through M12–M16 using deterministic Neo4j graph
        retrieval and verbatim extractive assembly—returning traceable document, page,
        and section citations without fabricated clinical claims.
      </p>

      <div className="mt-7 w-full">
        <div className="mb-3 flex items-center justify-center gap-1.5 text-xs font-semibold text-slate-500 dark:text-slate-400">
          <Sparkles className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400" />
          <span>Try an example clinical question</span>
        </div>
        <div className="grid grid-cols-1 gap-3 text-left sm:grid-cols-2">
          {EXAMPLE_CARDS.map((card) => (
            <button
              key={card.question}
              type="button"
              onClick={() => onSelectExample(card.question)}
              className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm transition-colors hover:border-teal-300 hover:bg-teal-50/50 focus:outline-none focus:ring-2 focus:ring-teal-500/30 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-teal-700 dark:hover:bg-teal-950/40"
            >
              <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
                <BookOpenCheck className="h-3.5 w-3.5" />
                <span>{card.title}</span>
              </div>
              <div className="mt-1 text-xs font-medium text-slate-800 dark:text-slate-200">
                {card.question}
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
