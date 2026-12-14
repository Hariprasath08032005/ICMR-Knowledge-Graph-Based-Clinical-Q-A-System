import { useMemo, useState } from "react";
import {
  Database,
  GitBranch,
  Info,
  MessageSquarePlus,
  MessageSquareText,
  Network,
  PanelLeftClose,
  Search,
  ShieldAlert,
  Trash2,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { id: "qa", label: "Clinical Q&A", icon: MessageSquareText },
  { id: "graph", label: "Knowledge Graph", icon: Network },
  { id: "pipeline", label: "Pipeline Overview", icon: GitBranch },
  { id: "about", label: "About Project", icon: Info },
];

export default function ConversationSidebar({
  activeTab,
  onSelectTab,
  conversations,
  activeConversationId,
  onSelectConversation,
  onNewChat,
  onDeleteConversation,
  healthData,
  isOpen,
  isCollapsed,
  onToggleCollapse,
  onCloseMobile,
}) {
  const [searchQuery, setSearchQuery] = useState("");

  const filteredConversations = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter((c) =>
      (c.title || "").toLowerCase().includes(q)
    );
  }, [conversations, searchQuery]);

  const nodeCount = healthData?.graph_statistics?.node_count;
  const relCount = healthData?.graph_statistics?.relationship_count;

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col border-r border-slate-200 bg-white transition-all duration-200 dark:border-slate-800 dark:bg-slate-900 lg:static ${
          isOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        } ${isCollapsed ? "lg:w-0 lg:overflow-hidden lg:border-r-0" : "w-72"}`}
      >
        <div className="flex items-center justify-between border-b border-slate-100 px-3 py-3 dark:border-slate-800">
          <button
            type="button"
            onClick={() => {
              onNewChat();
              onSelectTab("qa");
              onCloseMobile();
            }}
            className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-teal-600 px-3 py-2 text-xs font-semibold text-white shadow-sm hover:bg-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          >
            <MessageSquarePlus className="h-4 w-4" />
            <span>New Chat</span>
          </button>

          <button
            type="button"
            onClick={onToggleCollapse}
            title="Collapse sidebar"
            aria-label="Collapse sidebar"
            className="ml-2 hidden rounded-lg border border-slate-200 p-2 text-slate-500 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800 lg:inline-flex"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close sidebar"
            className="ml-2 rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800 lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-3 pb-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search conversations..."
              aria-label="Search conversations"
              className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-3 text-xs text-slate-900 placeholder-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder-slate-500"
            />
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-3 pb-3">
          <p className="px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            Recent Conversations ({filteredConversations.length})
          </p>
          {filteredConversations.length === 0 ? (
            <p className="px-2 py-2 text-xs text-slate-400 dark:text-slate-500">
              {conversations.length === 0
                ? "No conversations yet. Start a new chat above."
                : "No matching conversations."}
            </p>
          ) : (
            <ul className="space-y-1">
              {filteredConversations.map((conv) => {
                const isActive =
                  activeTab === "qa" && conv.id === activeConversationId;
                return (
                  <li key={conv.id} className="group relative flex items-center">
                    <button
                      type="button"
                      onClick={() => {
                        onSelectConversation(conv.id);
                        onSelectTab("qa");
                        onCloseMobile();
                      }}
                      className={`flex w-full flex-col rounded-lg px-2.5 py-2 pr-8 text-left transition-colors focus:outline-none focus:ring-2 focus:ring-teal-500/30 ${
                        isActive
                          ? "border border-teal-200 bg-teal-50 text-teal-900 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-100"
                          : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                      }`}
                    >
                      <span className="truncate text-xs font-medium">
                        {conv.title || "New Clinical Chat"}
                      </span>
                      <span className="mt-0.5 text-[10px] text-slate-400 dark:text-slate-500">
                        {new Date(conv.updatedAt || conv.createdAt).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                        {" · "}
                        {conv.messages?.length || 0} msgs
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteConversation(conv.id);
                      }}
                      title="Delete conversation"
                      aria-label={`Delete conversation ${conv.title}`}
                      className="absolute right-1.5 rounded p-1 text-slate-400 opacity-0 transition-opacity hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100 focus:opacity-100 dark:hover:bg-rose-950/50 dark:hover:text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="space-y-2 border-t border-slate-200 p-3 dark:border-slate-800">
          <p className="px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            Navigation
          </p>
          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    onSelectTab(item.id);
                    onCloseMobile();
                  }}
                  className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-teal-500/30 ${
                    active
                      ? "border border-teal-200 bg-teal-50 text-teal-800 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-200"
                      : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                  }`}
                >
                  <Icon
                    className={`h-3.5 w-3.5 ${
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

          <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5 text-[11px] dark:border-slate-800 dark:bg-slate-950/60">
            <div className="flex items-center justify-between text-slate-600 dark:text-slate-400">
              <span className="inline-flex items-center gap-1 font-medium">
                <Database className="h-3 w-3 text-teal-600 dark:text-teal-400" />
                Neo4j Graph
              </span>
              <span className="font-semibold text-slate-900 dark:text-slate-100">
                {typeof nodeCount === "number"
                  ? `${nodeCount.toLocaleString()} / ${relCount?.toLocaleString()}`
                  : "—"}
              </span>
            </div>
          </div>

          <div className="flex items-start gap-1.5 rounded-xl border border-amber-200 bg-amber-50 p-2 text-[10px] leading-snug text-amber-900 dark:border-amber-800/80 dark:bg-amber-950/40 dark:text-amber-200">
            <ShieldAlert className="mt-0.5 h-3 w-3 shrink-0 text-amber-700 dark:text-amber-400" />
            <span>
              Educational ICMR lookup only; not for diagnosis or prescribing.
            </span>
          </div>
        </div>
      </aside>
    </>
  );
}
