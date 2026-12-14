import { useCallback, useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  GitBranch,
  Info,
  PanelLeftOpen,
  ServerCrash,
} from "lucide-react";

import ChatHistory from "./components/ChatHistory";
import ChatInput from "./components/ChatInput";
import ConversationSidebar from "./components/ConversationSidebar";
import Header from "./components/Header";
import KnowledgeGraphView from "./components/KnowledgeGraphView";
import WelcomeScreen from "./components/WelcomeScreen";
import {
  API_BASE_URL,
  checkHealth,
  generateAnswer,
  retrieveEvidence,
  selectGuidelines,
  understandQuestion,
  validateAnswer,
} from "./services/api";

const CONVERSATIONS_STORAGE_KEY = "clinical_qa_conversations";

function makeInitialStages() {
  return [
    {
      id: "m12",
      name: "Stage 1 · M12 Question Understanding",
      status: "idle",
      summary: "Waiting for clinical question",
      outcomeLabel: null,
      data: null,
      error: null,
    },
    {
      id: "m13",
      name: "Stage 2 · M13 Guideline Selection",
      status: "idle",
      summary: "Waiting for M12 structured output",
      outcomeLabel: null,
      data: null,
      error: null,
    },
    {
      id: "m14",
      name: "Stage 3 · M14 Graph & Evidence Retrieval",
      status: "idle",
      summary: "Waiting for M13 selected guidelines",
      outcomeLabel: null,
      data: null,
      error: null,
    },
    {
      id: "m15",
      name: "Stage 4 · M15 Extractive Answer Generation",
      status: "idle",
      summary: "Waiting for M14 retrieved evidence",
      outcomeLabel: null,
      data: null,
      error: null,
    },
    {
      id: "m16",
      name: "Stage 5 · M16 Citation & Answer Validation",
      status: "idle",
      summary: "Waiting for M15 extractive answer",
      outcomeLabel: null,
      data: null,
      error: null,
    },
  ];
}

function loadStoredConversations() {
  try {
    const raw = localStorage.getItem(CONVERSATIONS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (c) => c && typeof c.id === "string" && Array.isArray(c.messages)
    );
  } catch {
    return [];
  }
}

function makeTitleFromQuestion(text) {
  const clean = text.trim().replace(/\s+/g, " ");
  return clean.length > 52 ? `${clean.slice(0, 50)}…` : clean;
}

function PipelineOverviewView() {
  const modules = [
    {
      code: "M12",
      endpoint: "POST /qa/understand",
      title: "Clinical Question Understanding",
      desc: "Validates question length, normalizes whitespace, classifies clinical intent, and extracts unconfirmed candidate concepts and entity IDs without calling an LLM or mutating Neo4j.",
    },
    {
      code: "M13",
      endpoint: "POST /qa/select-guidelines",
      title: "Clinical Guideline Selection",
      desc: "Queries Neo4j read-only to select and deterministically rank ICMR STW documents and workflows, enforcing population and care-setting conflict exclusions.",
    },
    {
      code: "M14",
      endpoint: "POST /qa/retrieve-evidence",
      title: "Graph & Evidence Retrieval",
      desc: "Retrieves exact source Chunk passages from Neo4j for selected guidelines, separates DIRECT vs CONTEXTUAL evidence, and preserves VALIDATED vs PENDING_REVIEW status counts.",
    },
    {
      code: "M15",
      endpoint: "POST /qa/generate-answer",
      title: "Extractive Answer Generation",
      desc: "Deterministically assembles verbatim ICMR evidence excerpts with C1..Cn citations—never paraphrasing, diagnosing, or generating clinical claims.",
    },
    {
      code: "M16",
      endpoint: "POST /qa/validate-answer",
      title: "Citation & Answer Validation",
      desc: "Audits every M15 excerpt and citation metadata field against M14 source chunks, flagging scope-review or PENDING_REVIEW citations transparently.",
    },
  ];

  return (
    <div className="mx-auto max-w-4xl space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center gap-2">
        <GitBranch className="h-5 w-5 text-teal-600 dark:text-teal-400" />
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Sequential 5-Stage Q&amp;A Pipeline
        </h2>
      </div>
      <div className="space-y-3">
        {modules.map((m) => (
          <div
            key={m.code}
            className="rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950/60"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                <span className="mr-2 rounded bg-teal-600 px-2 py-0.5 text-xs text-white">
                  {m.code}
                </span>
                {m.title}
              </div>
              <code className="rounded border border-slate-200 bg-white px-2 py-0.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
                {m.endpoint}
              </code>
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
              {m.desc}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}

function AboutProjectView() {
  return (
    <div className="mx-auto max-w-4xl space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center gap-2">
        <Info className="h-5 w-5 text-teal-600 dark:text-teal-400" />
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          About Knowledge Graph-Based Clinical Q&amp;A Pipeline
        </h2>
      </div>
      <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300">
        This research prototype retrieves verbatim clinical guideline passages from official
        Indian Council of Medical Research (ICMR) Standard Treatment Workflows (STWs) indexed
        in a Neo4j Knowledge Graph.
      </p>
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs leading-relaxed text-amber-900 dark:border-amber-800/80 dark:bg-amber-950/40 dark:text-amber-200">
        <p className="font-semibold">Clinical Safety &amp; Extractive Architecture</p>
        <ul className="mt-1.5 list-disc space-y-1 pl-4">
          <li>
            Educational ICMR guideline lookup only; does not diagnose, prescribe, or replace
            clinician judgment.
          </li>
          <li>
            Uses deterministic extractive answer assembly (DETERMINISTIC_EXTRACTIVE) rather than
            an external generative LLM.
          </li>
          <li>
            Never auto-upgrades PENDING_REVIEW graph relationships to clinically validated.
          </li>
          <li>
            Every displayed excerpt is verified against its original Neo4j Chunk and source PDF page.
          </li>
        </ul>
      </div>
      <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
        <BookOpen className="h-4 w-4 text-teal-600 dark:text-teal-400" />
        <span>
          Backend API: <code className="font-mono">{API_BASE_URL}</code>
        </span>
      </div>
    </div>
  );
}

export default function App() {
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem("clinical_qa_theme") === "dark" ? "dark" : "light";
    } catch {
      return "light";
    }
  });
  const [activeTab, setActiveTab] = useState("qa");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const [connectionStatus, setConnectionStatus] = useState("checking");
  const [healthData, setHealthData] = useState(null);
  const [healthError, setHealthError] = useState(null);

  const [conversations, setConversations] = useState(loadStoredConversations);
  const [activeConversationId, setActiveConversationId] = useState(
    () => loadStoredConversations()[0]?.id || null
  );

  const [draftQuestion, setDraftQuestion] = useState("");
  const [isRunning, setIsRunning] = useState(false);
  const [currentStageLabel, setCurrentStageLabel] = useState("");
  const [activeStages, setActiveStages] = useState(makeInitialStages);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    try {
      localStorage.setItem("clinical_qa_theme", theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  useEffect(() => {
    try {
      localStorage.setItem(
        CONVERSATIONS_STORAGE_KEY,
        JSON.stringify(conversations)
      );
    } catch {
      // ignore storage quota/availability errors
    }
  }, [conversations]);

  const refreshHealth = useCallback(async () => {
    setConnectionStatus("checking");
    setHealthError(null);
    try {
      const data = await checkHealth();
      setHealthData(data);
      setConnectionStatus("connected");
    } catch (err) {
      setHealthData(null);
      setConnectionStatus("disconnected");
      setHealthError(
        err?.message || `Unable to reach FastAPI backend at ${API_BASE_URL}`
      );
    }
  }, []);

  useEffect(() => {
    refreshHealth();
  }, [refreshHealth]);

  const activeConversation = useMemo(
    () => conversations.find((c) => c.id === activeConversationId) || null,
    [conversations, activeConversationId]
  );

  const activeM12 = useMemo(() => {
    const msgs = activeConversation?.messages || [];
    for (let i = msgs.length - 1; i >= 0; i -= 1) {
      if (msgs[i].role === "assistant" && msgs[i].m12) {
        return msgs[i].m12;
      }
    }
    return null;
  }, [activeConversation]);

  const handleNewChat = () => {
    setActiveConversationId(null);
    setDraftQuestion("");
    setActiveStages(makeInitialStages());
  };

  const handleDeleteConversation = (id) => {
    setConversations((prev) => {
      const next = prev.filter((c) => c.id !== id);
      if (activeConversationId === id) {
        setActiveConversationId(next[0]?.id || null);
      }
      return next;
    });
  };

  const appendMessageToConversation = (convId, message, questionForTitle) => {
    const now = new Date().toISOString();
    setConversations((prev) => {
      const exists = prev.some((c) => c.id === convId);
      if (!exists) {
        const newConv = {
          id: convId,
          title: makeTitleFromQuestion(questionForTitle),
          createdAt: now,
          updatedAt: now,
          messages: [message],
        };
        return [newConv, ...prev];
      }
      return prev.map((c) =>
        c.id === convId
          ? {
              ...c,
              updatedAt: now,
              messages: [...c.messages, message],
            }
          : c
      );
    });
  };

  const submitQuestion = async (rawText) => {
    const question = (rawText ?? draftQuestion).trim();
    if (!question || question.length > 500 || isRunning) return;

    const now = new Date().toISOString();
    const convId = activeConversationId || `conv_${Date.now()}`;
    if (!activeConversationId) {
      setActiveConversationId(convId);
    }

    const userMsg = {
      id: `msg_u_${Date.now()}`,
      role: "user",
      text: question,
      timestamp: now,
    };
    appendMessageToConversation(convId, userMsg, question);
    setDraftQuestion("");
    setIsRunning(true);

    let stageSnapshot = makeInitialStages();
    const setStage = (id, patch) => {
      stageSnapshot = stageSnapshot.map((s) =>
        s.id === id ? { ...s, ...patch } : s
      );
      setActiveStages(stageSnapshot);
    };
    setActiveStages(stageSnapshot);

    let m12 = null;
    let m13 = null;
    let m14 = null;
    let m15 = null;
    let m16 = null;

    // Stage 1: M12 Question Understanding
    try {
      setCurrentStageLabel("Stage 1/5: Understanding clinical question (M12)...");
      setStage("m12", { status: "running", summary: "Analyzing question..." });
      m12 = await understandQuestion(question);
      setStage("m12", {
        status: m12.clarification_required ? "warning" : "success",
        outcomeLabel: m12.intent,
        summary: `Intent: ${m12.intent} · Concepts: ${m12.detected_concepts?.length ?? 0} · Confidence: ${m12.confidence}`,
        data: m12,
      });
    } catch (err) {
      setStage("m12", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Question understanding failed",
        error: err.message,
      });
      appendMessageToConversation(
        convId,
        {
          id: `msg_a_${Date.now()}`,
          role: "assistant",
          timestamp: new Date().toISOString(),
          failedStage: "Stage 1 (M12 Question Understanding)",
          error: err.message,
          stages: stageSnapshot,
        },
        question
      );
      setIsRunning(false);
      setCurrentStageLabel("");
      return;
    }

    // Stage 2: M13 Guideline Selection
    try {
      setCurrentStageLabel("Stage 2/5: Selecting ICMR guidelines from Neo4j (M13)...");
      setStage("m13", { status: "running", summary: "Querying Neo4j workflows..." });
      m13 = await selectGuidelines(m12, 5);
      setStage("m13", {
        status:
          m13.selection_status === "NO_MATCH" || m13.clarification_required
            ? "warning"
            : "success",
        outcomeLabel: m13.selection_status,
        summary: `Status: ${m13.selection_status} · Selected guidelines: ${m13.selected_guidelines?.length ?? 0}`,
        data: m13,
      });
    } catch (err) {
      setStage("m13", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Guideline selection failed",
        error: err.message,
      });
      appendMessageToConversation(
        convId,
        {
          id: `msg_a_${Date.now()}`,
          role: "assistant",
          timestamp: new Date().toISOString(),
          failedStage: "Stage 2 (M13 Guideline Selection)",
          error: err.message,
          stages: stageSnapshot,
        },
        question
      );
      setIsRunning(false);
      setCurrentStageLabel("");
      return;
    }

    // Stage 3: M14 Evidence Retrieval
    try {
      setCurrentStageLabel("Stage 3/5: Retrieving grounded Neo4j evidence chunks (M14)...");
      setStage("m14", { status: "running", summary: "Fetching source chunks..." });
      m14 = await retrieveEvidence(m13, m12, 10);
      setStage("m14", {
        status: m14.retrieval_status === "SUCCESS" ? "success" : "warning",
        outcomeLabel: m14.retrieval_status,
        summary: `Status: ${m14.retrieval_status} · Retrieved chunks: ${m14.evidence_count}`,
        data: m14,
      });
    } catch (err) {
      setStage("m14", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Evidence retrieval failed",
        error: err.message,
      });
      appendMessageToConversation(
        convId,
        {
          id: `msg_a_${Date.now()}`,
          role: "assistant",
          timestamp: new Date().toISOString(),
          failedStage: "Stage 3 (M14 Evidence Retrieval)",
          error: err.message,
          stages: stageSnapshot,
        },
        question
      );
      setIsRunning(false);
      setCurrentStageLabel("");
      return;
    }

    // Stage 4: M15 Extractive Answer Generation
    try {
      setCurrentStageLabel("Stage 4/5: Assembling verbatim extractive answer (M15)...");
      setStage("m15", { status: "running", summary: "Assembling excerpts..." });
      m15 = await generateAnswer(m14, 5);
      setStage("m15", {
        status: m15.generation_status === "EXTRACTIVE_ONLY" ? "success" : "warning",
        outcomeLabel: m15.generation_status,
        summary: `Method: ${m15.generation_method} · Excerpts: ${m15.evidence_count}`,
        data: m15,
      });
    } catch (err) {
      setStage("m15", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Answer assembly failed",
        error: err.message,
      });
      appendMessageToConversation(
        convId,
        {
          id: `msg_a_${Date.now()}`,
          role: "assistant",
          timestamp: new Date().toISOString(),
          failedStage: "Stage 4 (M15 Answer Generation)",
          error: err.message,
          stages: stageSnapshot,
        },
        question
      );
      setIsRunning(false);
      setCurrentStageLabel("");
      return;
    }

    // Stage 5: M16 Citation & Answer Validation
    try {
      setCurrentStageLabel("Stage 5/5: Validating citations against source evidence (M16)...");
      setStage("m16", { status: "running", summary: "Verifying citations..." });
      m16 = await validateAnswer(m14, m15);
      setStage("m16", {
        status:
          m16.validation_status === "VALID"
            ? "success"
            : m16.validation_status === "VALID_WITH_WARNINGS"
              ? "warning"
              : "error",
        outcomeLabel: m16.validation_status,
        summary: `Status: ${m16.validation_status} · Coverage: ${Math.round((m16.citation_coverage ?? 0) * 100)}% (${m16.evidence_match_count}/${m16.citation_count})`,
        data: m16,
      });

      appendMessageToConversation(
        convId,
        {
          id: `msg_a_${Date.now()}`,
          role: "assistant",
          timestamp: new Date().toISOString(),
          m12,
          m13,
          m14,
          m15,
          m16,
          stages: stageSnapshot,
        },
        question
      );
    } catch (err) {
      setStage("m16", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Citation validation failed",
        error: err.message,
      });
      appendMessageToConversation(
        convId,
        {
          id: `msg_a_${Date.now()}`,
          role: "assistant",
          timestamp: new Date().toISOString(),
          failedStage: "Stage 5 (M16 Citation Validation)",
          error: err.message,
          stages: stageSnapshot,
        },
        question
      );
    } finally {
      setIsRunning(false);
      setCurrentStageLabel("");
    }
  };

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50 dark:bg-slate-950">
      <Header
        connectionStatus={connectionStatus}
        healthData={healthData}
        onRefreshHealth={refreshHealth}
        onToggleSidebar={() => setSidebarOpen((v) => !v)}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
      />

      <div className="flex flex-1 overflow-hidden">
        <ConversationSidebar
          activeTab={activeTab}
          onSelectTab={setActiveTab}
          conversations={conversations}
          activeConversationId={activeConversationId}
          onSelectConversation={setActiveConversationId}
          onNewChat={handleNewChat}
          onDeleteConversation={handleDeleteConversation}
          healthData={healthData}
          isOpen={sidebarOpen}
          isCollapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((v) => !v)}
          onCloseMobile={() => setSidebarOpen(false)}
        />

        <main className="relative flex flex-1 flex-col overflow-hidden">
          {sidebarCollapsed && (
            <button
              type="button"
              onClick={() => setSidebarCollapsed(false)}
              title="Expand sidebar"
              aria-label="Expand sidebar"
              className="absolute left-3 top-3 z-10 hidden rounded-lg border border-slate-200 bg-white p-2 text-slate-600 shadow-sm hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 lg:inline-flex"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          )}

          {connectionStatus === "disconnected" && (
            <div className="mx-4 mt-3 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200 sm:mx-6">
              <ServerCrash className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
              <div>
                <span className="font-semibold">Backend Disconnected: </span>
                <span>
                  {healthError || `Unable to reach ${API_BASE_URL}/health.`} Ensure
                  FastAPI is running on <code className="font-mono">http://127.0.0.1:8000</code>.
                </span>
              </div>
            </div>
          )}

          {activeTab === "qa" ? (
            <>
              <div className="flex-1 overflow-y-auto">
                {!activeConversation || activeConversation.messages.length === 0 ? (
                  <WelcomeScreen
                    onSelectExample={(q) => {
                      submitQuestion(q);
                    }}
                  />
                ) : (
                  <ChatHistory
                    messages={activeConversation.messages}
                    isRunning={isRunning}
                    currentStageLabel={currentStageLabel}
                    activeStages={activeStages}
                  />
                )}
              </div>

              <ChatInput
                value={draftQuestion}
                onChange={setDraftQuestion}
                onSubmit={() => submitQuestion(draftQuestion)}
                isLoading={isRunning}
              />
            </>
          ) : (
            <div className="flex-1 overflow-y-auto p-4 sm:p-6">
              {activeTab === "graph" && (
                <KnowledgeGraphView
                  healthData={healthData}
                  connectionStatus={connectionStatus}
                  activeM12={activeM12}
                />
              )}
              {activeTab === "pipeline" && <PipelineOverviewView />}
              {activeTab === "about" && <AboutProjectView />}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
