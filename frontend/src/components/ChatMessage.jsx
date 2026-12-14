import { useMemo, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  FileText,
  Info,
  ShieldCheck,
  Zap,
} from "lucide-react";

import {
  buildClinicalExplanation,
  buildQuickAnswer,
} from "../utils/clinicalExplanation";
import EvidenceSection from "./EvidenceSection";

export default function ChatMessage({ message }) {
  const [activeTab, setActiveTab] = useState("detailed");
  const explanationSections = useMemo(
    () => buildClinicalExplanation(message.m15),
    [message.m15]
  );
  const quickPoints = useMemo(
    () => buildQuickAnswer(message.m15),
    [message.m15]
  );

  const timeLabel = message.timestamp
    ? new Date(message.timestamp).toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      })
    : "";

  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-2xl rounded-2xl rounded-br-sm bg-teal-600 px-4 py-3 text-sm text-white shadow-sm">
          <p className="whitespace-pre-wrap leading-relaxed">{message.text}</p>
          {timeLabel && (
            <div className="mt-1 text-right text-[10px] text-teal-100">
              {timeLabel}
            </div>
          )}
        </div>
      </div>
    );
  }

  const m14 = message.m14;
  const m15 = message.m15;
  const m16 = message.m16;
  const stages = message.stages;
  const isError = Boolean(message.error);
  const isNoEvidence = m15?.generation_status === "NO_EVIDENCE";

  return (
    <div className="flex items-start gap-3">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-teal-600 text-white shadow-sm">
        <ShieldCheck className="h-4 w-4" />
      </div>

      <div className="min-w-0 max-w-4xl flex-1 rounded-2xl rounded-tl-sm border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5 dark:border-slate-800">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Evidence-Grounded Clinical Answer
            </span>
            {m15?.generation_status && (
              <span className="rounded-full border border-teal-200 bg-teal-50 px-2 py-0.5 text-[10px] font-semibold text-teal-800 dark:border-teal-800 dark:bg-teal-950/60 dark:text-teal-200">
                {m15.generation_status}
              </span>
            )}
            {m15?.generation_method && (
              <span className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
                {m15.generation_method}
              </span>
            )}
          </div>
          {timeLabel && (
            <span className="text-[11px] text-slate-400 dark:text-slate-500">
              {timeLabel}
            </span>
          )}
        </div>

        {isError ? (
          <div className="space-y-2">
            <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
              <div>
                <div className="font-semibold">
                  {message.failedStage
                    ? `Pipeline failed at ${message.failedStage}`
                    : "Pipeline Error"}
                </div>
                <p className="mt-0.5">{message.error}</p>
              </div>
            </div>
            {stages && <EvidenceSection m15={null} m16={null} stages={stages} />}
          </div>
        ) : (
          <div className="space-y-3.5">
            {m14?.clarification_required && m14?.clarification_reason && (
              <div className="flex items-start gap-2 rounded-xl border border-cyan-200 bg-cyan-50 px-3 py-2 text-xs text-cyan-900 dark:border-cyan-800 dark:bg-cyan-950/40 dark:text-cyan-200">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-cyan-700 dark:text-cyan-400" />
                <span>{m14.clarification_reason}</span>
              </div>
            )}

            {isNoEvidence ? (
              <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
                {m15.answer_text}
              </div>
            ) : (
              <>
                <div
                  role="tablist"
                  aria-label="Clinical response sections"
                  className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-2 dark:border-slate-800"
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeTab === "quick"}
                    onClick={() => setActiveTab("quick")}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                      activeTab === "quick"
                        ? "bg-teal-600 text-white shadow-sm"
                        : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                    }`}
                  >
                    <Zap className="h-3.5 w-3.5" />
                    <span>Quick Answer</span>
                  </button>

                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeTab === "evidence"}
                    onClick={() => setActiveTab("evidence")}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                      activeTab === "evidence"
                        ? "bg-teal-600 text-white shadow-sm"
                        : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                    }`}
                  >
                    <FileText className="h-3.5 w-3.5" />
                    <span>
                      Guideline Evidence ({m15?.evidence_count || 0})
                    </span>
                  </button>

                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeTab === "detailed"}
                    onClick={() => setActiveTab("detailed")}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                      activeTab === "detailed"
                        ? "bg-teal-600 text-white shadow-sm"
                        : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                    }`}
                  >
                    <BookOpen className="h-3.5 w-3.5" />
                    <span>Detailed Clinical Explanation</span>
                  </button>
                </div>

                {activeTab === "quick" ? (
                  <div className="space-y-3">
                    <div className="rounded-xl border border-teal-200 bg-teal-50/60 p-3.5 dark:border-teal-800/70 dark:bg-teal-950/30">
                      <h4 className="mb-2 text-xs font-bold uppercase tracking-wide text-teal-800 dark:text-teal-300">
                        Key Evidence Points
                      </h4>
                      {quickPoints.length === 0 ? (
                        <p className="text-xs italic text-slate-500 dark:text-slate-400">
                          Not available in the retrieved ICMR evidence.
                        </p>
                      ) : (
                        <ul className="space-y-2 text-sm leading-relaxed text-slate-800 dark:text-slate-100">
                          {quickPoints.map((pt) => (
                            <li key={pt.citationId} className="flex items-start gap-2">
                              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-teal-600 dark:bg-teal-400" />
                              <div>
                                <span>{pt.text}</span>
                                <button
                                  type="button"
                                  onClick={() => setActiveTab("evidence")}
                                  className="ml-1.5 inline-flex items-center rounded bg-teal-100 px-1.5 py-0.5 text-[10px] font-semibold text-teal-800 hover:bg-teal-200 dark:bg-teal-900/60 dark:text-teal-200"
                                >
                                  [{pt.citationId}]
                                </button>
                              </div>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      Educational ICMR guideline lookup only; does not diagnose, prescribe, or replace clinician judgment.
                    </p>
                  </div>
                ) : activeTab === "detailed" ? (
                  <div className="space-y-3">
                    <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                      Structured, deterministic explanation grounded in{" "}
                      <strong>{m15?.evidence_count || 0}</strong> retrieved ICMR
                      guideline excerpt(s). Every statement is linked to its
                      source citation.
                    </p>

                    <div className="space-y-2.5">
                      {explanationSections.map((sec) => (
                        <div
                          key={sec.key}
                          className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/50"
                        >
                          <h4 className="mb-1.5 text-xs font-bold uppercase tracking-wide text-teal-800 dark:text-teal-300">
                            {sec.title}
                          </h4>
                          {sec.items.length === 0 ? (
                            <p className="text-xs italic text-slate-500 dark:text-slate-400">
                              No supporting information was found in the retrieved ICMR evidence for this section.
                            </p>
                          ) : (
                            <div className="space-y-2">
                              {sec.items.map((item) => (
                                <div key={item.citationId} className="space-y-1">
                                  <div className="space-y-1 text-sm leading-relaxed text-slate-800 dark:text-slate-100">
                                    {item.lines.map((line, idx) => {
                                      const isBullet = /^[•›●▪◦\-–—*]/.test(line);
                                      const cleanLine = isBullet
                                        ? line.replace(/^[•›●▪◦\-–—*]\s*/, "")
                                        : line;
                                      return isBullet ? (
                                        <div
                                          key={idx}
                                          className="flex items-start gap-2 pl-1"
                                        >
                                          <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-teal-600 dark:bg-teal-400" />
                                          <span>
                                            {cleanLine}{" "}
                                            <button
                                              type="button"
                                              onClick={() => setActiveTab("evidence")}
                                              className="ml-1 inline-flex items-center rounded bg-teal-100 px-1.5 py-0.5 text-[10px] font-semibold text-teal-800 hover:bg-teal-200 dark:bg-teal-900/60 dark:text-teal-200"
                                            >
                                              [{item.citationId}]
                                            </button>
                                          </span>
                                        </div>
                                      ) : (
                                        <p key={idx}>
                                          {cleanLine}{" "}
                                          <button
                                            type="button"
                                            onClick={() => setActiveTab("evidence")}
                                            className="ml-1 inline-flex items-center rounded bg-teal-100 px-1.5 py-0.5 text-[10px] font-semibold text-teal-800 hover:bg-teal-200 dark:bg-teal-900/60 dark:text-teal-200"
                                          >
                                            [{item.citationId}]
                                          </button>
                                        </p>
                                      );
                                    })}
                                  </div>
                                  <div className="text-[11px] text-slate-500 dark:text-slate-400">
                                    Source: {item.documentTitle}
                                    {item.pageNumber ? ` · Page ${item.pageNumber}` : ""}
                                    {item.sectionTitle ? ` · ${item.sectionTitle}` : ""}
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  <EvidenceSection m15={m15} m16={m16} stages={stages} />
                )}
              </>
            )}

            {Array.isArray(m15?.warnings) && m15.warnings.length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/80 p-3 text-xs text-amber-900 dark:border-amber-800/80 dark:bg-amber-950/30 dark:text-amber-200">
                <div className="mb-1 flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-700 dark:text-amber-400" />
                  <span>Clinical Evidence Warnings ({m15.warnings.length})</span>
                </div>
                <ul className="list-disc space-y-0.5 pl-4">
                  {m15.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
