import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, BookOpen, GitBranch, Info, ServerCrash } from "lucide-react";

import AnswerPanel from "./components/AnswerPanel";
import CitationCard from "./components/CitationCard";
import Header from "./components/Header";
import KnowledgeGraphView from "./components/KnowledgeGraphView";
import LoadingState from "./components/LoadingState";
import PipelineStatus from "./components/PipelineStatus";
import QuestionInput from "./components/QuestionInput";
import Sidebar from "./components/Sidebar";
import ValidationPanel from "./components/ValidationPanel";
import {
  API_BASE_URL,
  checkHealth,
  generateAnswer,
  retrieveEvidence,
  selectGuidelines,
  understandQuestion,
  validateAnswer,
} from "./services/api";

const INITIAL_STAGES = [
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
    <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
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
    <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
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

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    try {
      localStorage.setItem("clinical_qa_theme", theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const [connectionStatus, setConnectionStatus] = useState("checking");
  const [healthData, setHealthData] = useState(null);
  const [healthError, setHealthError] = useState(null);

  const [question, setQuestion] = useState("");
  const [inputError, setInputError] = useState(null);
  const [isRunning, setIsRunning] = useState(false);
  const [currentStageLabel, setCurrentStageLabel] = useState("");
  const [pipelineError, setPipelineError] = useState(null);

  const [stages, setStages] = useState(INITIAL_STAGES);
  const [pipelineResults, setPipelineResults] = useState({
    m12: null,
    m13: null,
    m14: null,
    m15: null,
    m16: null,
  });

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

  const updateStage = (id, patch) => {
    setStages((prev) =>
      prev.map((s) => (s.id === id ? { ...s, ...patch } : s))
    );
  };

  const handleClear = () => {
    setQuestion("");
    setInputError(null);
    setPipelineError(null);
    setStages(INITIAL_STAGES);
    setPipelineResults({ m12: null, m13: null, m14: null, m15: null, m16: null });
  };

  const handleSubmit = async () => {
    const trimmed = question.trim();
    if (!trimmed) {
      setInputError("Please enter a non-empty clinical question.");
      return;
    }
    if (question.length > 500) {
      setInputError("Question exceeds the 500-character limit.");
      return;
    }

    setInputError(null);
    setPipelineError(null);
    setIsRunning(true);
    setStages(INITIAL_STAGES);
    setPipelineResults({ m12: null, m13: null, m14: null, m15: null, m16: null });

    let m12 = null;
    let m13 = null;
    let m14 = null;
    let m15 = null;
    let m16 = null;

    // Stage 1: M12 Question Understanding
    try {
      setCurrentStageLabel("Stage 1/5: Understanding clinical question (M12)...");
      updateStage("m12", { status: "running", summary: "Analyzing question..." });
      m12 = await understandQuestion(question);
      setPipelineResults((prev) => ({ ...prev, m12 }));
      updateStage("m12", {
        status: m12.clarification_required ? "warning" : "success",
        outcomeLabel: m12.intent,
        summary: `Intent: ${m12.intent} · Concepts: ${m12.detected_concepts?.length ?? 0} · Confidence: ${m12.confidence}`,
        data: m12,
      });
    } catch (err) {
      updateStage("m12", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Question understanding failed",
        error: err.message,
      });
      setPipelineError(`Stage 1 (M12) failed: ${err.message}`);
      setIsRunning(false);
      setCurrentStageLabel("");
      return;
    }

    // Stage 2: M13 Guideline Selection
    try {
      setCurrentStageLabel("Stage 2/5: Selecting ICMR guidelines from Neo4j (M13)...");
      updateStage("m13", { status: "running", summary: "Querying Neo4j workflows..." });
      m13 = await selectGuidelines(m12, 5);
      setPipelineResults((prev) => ({ ...prev, m13 }));
      updateStage("m13", {
        status:
          m13.selection_status === "NO_MATCH" || m13.clarification_required
            ? "warning"
            : "success",
        outcomeLabel: m13.selection_status,
        summary: `Status: ${m13.selection_status} · Selected guidelines: ${m13.selected_guidelines?.length ?? 0}`,
        data: m13,
      });
    } catch (err) {
      updateStage("m13", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Guideline selection failed",
        error: err.message,
      });
      setPipelineError(`Stage 2 (M13) failed: ${err.message}`);
      setIsRunning(false);
      setCurrentStageLabel("");
      return;
    }

    // Stage 3: M14 Evidence Retrieval
    try {
      setCurrentStageLabel("Stage 3/5: Retrieving grounded Neo4j evidence chunks (M14)...");
      updateStage("m14", { status: "running", summary: "Fetching source chunks..." });
      m14 = await retrieveEvidence(m13, m12, 10);
      setPipelineResults((prev) => ({ ...prev, m14 }));
      updateStage("m14", {
        status: m14.retrieval_status === "SUCCESS" ? "success" : "warning",
        outcomeLabel: m14.retrieval_status,
        summary: `Status: ${m14.retrieval_status} · Retrieved chunks: ${m14.evidence_count}`,
        data: m14,
      });
    } catch (err) {
      updateStage("m14", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Evidence retrieval failed",
        error: err.message,
      });
      setPipelineError(`Stage 3 (M14) failed: ${err.message}`);
      setIsRunning(false);
      setCurrentStageLabel("");
      return;
    }

    // Stage 4: M15 Extractive Answer Generation
    try {
      setCurrentStageLabel("Stage 4/5: Assembling verbatim extractive answer (M15)...");
      updateStage("m15", { status: "running", summary: "Assembling excerpts..." });
      m15 = await generateAnswer(m14, 5);
      setPipelineResults((prev) => ({ ...prev, m15 }));
      updateStage("m15", {
        status: m15.generation_status === "EXTRACTIVE_ONLY" ? "success" : "warning",
        outcomeLabel: m15.generation_status,
        summary: `Method: ${m15.generation_method} · Excerpts: ${m15.evidence_count}`,
        data: m15,
      });
    } catch (err) {
      updateStage("m15", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Answer assembly failed",
        error: err.message,
      });
      setPipelineError(`Stage 4 (M15) failed: ${err.message}`);
      setIsRunning(false);
      setCurrentStageLabel("");
      return;
    }

    // Stage 5: M16 Citation & Answer Validation
    try {
      setCurrentStageLabel("Stage 5/5: Validating citations against source evidence (M16)...");
      updateStage("m16", { status: "running", summary: "Verifying citations..." });
      m16 = await validateAnswer(m14, m15);
      setPipelineResults((prev) => ({ ...prev, m16 }));
      updateStage("m16", {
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
    } catch (err) {
      updateStage("m16", {
        status: "error",
        outcomeLabel: "Failed",
        summary: "Citation validation failed",
        error: err.message,
      });
      setPipelineError(`Stage 5 (M16) failed: ${err.message}`);
    } finally {
      setIsRunning(false);
      setCurrentStageLabel("");
    }
  };

  const excerptByCitationId = useMemo(() => {
    const map = {};
    for (const ex of pipelineResults.m15?.excerpts || []) {
      map[ex.citation_id] = ex;
    }
    return map;
  }, [pipelineResults.m15]);

  const pendingCitationSet = useMemo(
    () => new Set(pipelineResults.m16?.pending_review_citation_ids || []),
    [pipelineResults.m16]
  );
  const scopeCitationSet = useMemo(
    () => new Set(pipelineResults.m16?.scope_review_citation_ids || []),
    [pipelineResults.m16]
  );

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 dark:bg-slate-950">
      <Header
        connectionStatus={connectionStatus}
        healthData={healthData}
        onRefreshHealth={refreshHealth}
        onToggleSidebar={() => setSidebarOpen((v) => !v)}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
      />

      <div className="flex flex-1">
        <Sidebar
          activeTab={activeTab}
          onSelectTab={setActiveTab}
          healthData={healthData}
          isOpen={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
        />

        <main className="flex-1 p-4 sm:p-6">
          <div className="mx-auto max-w-5xl space-y-5">
            {connectionStatus === "disconnected" && (
              <div className="flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900">
                <ServerCrash className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
                <div>
                  <div className="font-semibold">Backend Connection Unavailable</div>
                  <p className="mt-0.5">
                    {healthError || `Could not connect to ${API_BASE_URL}/health.`}{" "}
                    Ensure the FastAPI server is running on{" "}
                    <code className="font-mono">http://127.0.0.1:8000</code> and click Refresh.
                  </p>
                </div>
              </div>
            )}

            {activeTab === "qa" && (
              <>
                <QuestionInput
                  question={question}
                  onChangeQuestion={(val) => {
                    setQuestion(val);
                    if (inputError) setInputError(null);
                  }}
                  onSubmit={handleSubmit}
                  onClear={handleClear}
                  isLoading={isRunning}
                  validationError={inputError}
                />

                {isRunning && <LoadingState currentStageLabel={currentStageLabel} />}

                {pipelineError && (
                  <div className="flex items-start gap-2.5 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
                    <div>
                      <span className="font-semibold">Pipeline Error: </span>
                      <span>{pipelineError}</span>
                    </div>
                  </div>
                )}

                <PipelineStatus stages={stages} />

                {pipelineResults.m15 && (
                  <AnswerPanel
                    answerResult={pipelineResults.m15}
                    retrievalResult={pipelineResults.m14}
                  />
                )}

                {pipelineResults.m15?.citations?.length > 0 && (
                  <section className="space-y-3">
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                        Source Evidence &amp; Citations ({pipelineResults.m15.citations.length})
                      </h2>
                      <span className="text-xs text-slate-500 dark:text-slate-400">
                        Verbatim ICMR excerpts with document, page, and section provenance
                      </span>
                    </div>
                    <div className="space-y-3">
                      {pipelineResults.m15.citations.map((cit) => (
                        <CitationCard
                          key={cit.citation_id}
                          citation={cit}
                          excerpt={excerptByCitationId[cit.citation_id]}
                          isPendingReview={pendingCitationSet.has(cit.citation_id)}
                          isScopeReview={scopeCitationSet.has(cit.citation_id)}
                        />
                      ))}
                    </div>
                  </section>
                )}

                {pipelineResults.m16 && (
                  <ValidationPanel validationResult={pipelineResults.m16} />
                )}
              </>
            )}

            {activeTab === "graph" && (
              <KnowledgeGraphView
                healthData={healthData}
                connectionStatus={connectionStatus}
              />
            )}

            {activeTab === "pipeline" && <PipelineOverviewView />}

            {activeTab === "about" && <AboutProjectView />}
          </div>
        </main>
      </div>
    </div>
  );
}
