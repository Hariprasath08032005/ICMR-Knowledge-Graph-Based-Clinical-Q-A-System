import {
  Database,
  GitBranch,
  Info,
  MessageSquareText,
  Network,
  ShieldAlert,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { id: "qa", label: "Clinical Q&A", icon: MessageSquareText },
  { id: "graph", label: "Knowledge Graph", icon: Network },
  { id: "pipeline", label: "Pipeline Overview", icon: GitBranch },
  { id: "about", label: "About Project", icon: Info },
];

export default function Sidebar({
  activeTab,
  onSelectTab,
  healthData,
  isOpen,
  onClose,
}) {
  const nodeCount = healthData?.graph_statistics?.node_count;
  const relCount = healthData?.graph_statistics?.relationship_count;
  const chunkCount = healthData?.document_ingestion?.total_chunks;
  const docCount = healthData?.document_ingestion?.registered_document_count;

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          onClick={onClose}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform duration-200 dark:border-slate-800 dark:bg-slate-900 lg:static lg:translate-x-0 ${
          isOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3 dark:border-slate-800 lg:hidden">
          <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Navigation
          </span>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            Workspace
          </p>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectTab(item.id);
                  onClose();
                }}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-teal-500/30 ${
                  active
                    ? "border border-teal-200 bg-teal-50 text-teal-800 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-200"
                    : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                }`}
              >
                <Icon
                  className={`h-4 w-4 ${
                    active
                      ? "text-teal-600 dark:text-teal-400"
                      : "text-slate-400 dark:text-slate-500"
                  }`}
                />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="space-y-3 border-t border-slate-200 p-3 dark:border-slate-800">
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200">
              <Database className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400" />
              <span>Live Corpus &amp; Graph</span>
            </div>
            <dl className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
              <div className="flex justify-between">
                <dt>ICMR PDFs</dt>
                <dd className="font-semibold text-slate-900 dark:text-slate-100">
                  {docCount ?? "—"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt>Indexed Chunks</dt>
                <dd className="font-semibold text-slate-900 dark:text-slate-100">
                  {typeof chunkCount === "number"
                    ? chunkCount.toLocaleString()
                    : "—"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt>Neo4j Nodes</dt>
                <dd className="font-semibold text-slate-900 dark:text-slate-100">
                  {typeof nodeCount === "number"
                    ? nodeCount.toLocaleString()
                    : "—"}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt>Relationships</dt>
                <dd className="font-semibold text-slate-900 dark:text-slate-100">
                  {typeof relCount === "number"
                    ? relCount.toLocaleString()
                    : "—"}
                </dd>
              </div>
            </dl>
          </div>

          <div className="rounded-xl border border-amber-200 bg-amber-50 p-2.5 text-[11px] leading-relaxed text-amber-900 dark:border-amber-800/80 dark:bg-amber-950/40 dark:text-amber-200">
            <div className="mb-1 flex items-center gap-1 font-semibold">
              <ShieldAlert className="h-3.5 w-3.5 text-amber-700 dark:text-amber-400" />
              <span>Research Safeguard</span>
            </div>
            Educational ICMR guideline lookup only; does not diagnose, prescribe,
            or replace clinician judgment.
          </div>
        </div>
      </aside>
    </>
  );
}
