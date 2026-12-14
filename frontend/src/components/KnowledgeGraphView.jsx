import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Database,
  Loader2,
  Network,
  RefreshCw,
  Search,
} from "lucide-react";

import { fetchGraphVisualization } from "../services/api";

const CATEGORY_COLORS = {
  Disease: "#0d9488",
  Condition: "#0891b2",
  Workflow: "#2563eb",
  WorkflowStep: "#6366f1",
  Symptom: "#d97706",
  ClinicalSign: "#ea580c",
  Investigation: "#7c3aed",
  LaboratoryTest: "#9333ea",
  ImagingStudy: "#c026d3",
  Medication: "#16a34a",
  Treatment: "#15803d",
  Procedure: "#059669",
  PatientPopulation: "#0284c7",
  CareSetting: "#4f46e5",
  Contraindication: "#dc2626",
  Referral: "#e11d48",
  ClinicalSpecialty: "#475569",
};

function getCategoryColor(category) {
  return CATEGORY_COLORS[category] || "#0d9488";
}

function computeCircularLayout(nodes, width = 760, height = 460) {
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(width, height) * 0.37;
  const positions = {};

  nodes.forEach((node, idx) => {
    const angle = (2 * Math.PI * idx) / Math.max(1, nodes.length) - Math.PI / 2;
    const ringFactor = idx % 2 === 0 ? 1.0 : 0.72;
    positions[node.id] = {
      x: cx + Math.cos(angle) * radius * ringFactor,
      y: cy + Math.sin(angle) * radius * ringFactor,
    };
  });

  return positions;
}

export default function KnowledgeGraphView({ healthData, connectionStatus }) {
  const [graphData, setGraphData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [searchInput, setSearchInput] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState(null);

  const loadGraph = useCallback(async (searchTerm = "") => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchGraphVisualization(50, searchTerm);
      if (!data.available) {
        setError(data.detail || "Neo4j graph is unavailable.");
        setGraphData(null);
      } else {
        setGraphData(data);
        setSelectedNodeId((prev) =>
          data.nodes?.some((n) => n.id === prev)
            ? prev
            : data.nodes?.[0]?.id || null
        );
      }
    } catch (err) {
      setError(err?.message || "Failed to load Neo4j graph visualization.");
      setGraphData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadGraph("");
  }, [loadGraph]);

  const nodes = graphData?.nodes || [];
  const edges = graphData?.edges || [];
  const positions = useMemo(() => computeCircularLayout(nodes), [nodes]);

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) || null,
    [nodes, selectedNodeId]
  );

  const connectedEdges = useMemo(() => {
    if (!selectedNodeId) return [];
    const nodeById = Object.fromEntries(nodes.map((n) => [n.id, n]));
    return edges
      .filter((e) => e.source === selectedNodeId || e.target === selectedNodeId)
      .map((e) => ({
        ...e,
        direction: e.source === selectedNodeId ? "OUT" : "IN",
        otherNode:
          e.source === selectedNodeId
            ? nodeById[e.target]
            : nodeById[e.source],
      }));
  }, [edges, nodes, selectedNodeId]);

  const db = healthData?.database;
  const graphStats = healthData?.graph_statistics;

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Database className="h-5 w-5 text-teal-600 dark:text-teal-400" />
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Interactive Neo4j Knowledge Graph
            </h2>
          </div>

          <button
            type="button"
            onClick={() => loadGraph(searchInput)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-teal-500/40 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh Graph</span>
          </button>
        </div>

        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="text-xs text-slate-500 dark:text-slate-400">Database</div>
            <div className="mt-0.5 text-sm font-bold text-slate-900 dark:text-slate-100">
              {db?.database || "icmr-clinical-graph"} ({connectionStatus})
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="text-xs text-slate-500 dark:text-slate-400">
              Total Neo4j Nodes / Relationships
            </div>
            <div className="mt-0.5 text-sm font-bold text-slate-900 dark:text-slate-100">
              {typeof graphStats?.node_count === "number"
                ? `${graphStats.node_count.toLocaleString()} / ${graphStats.relationship_count?.toLocaleString()}`
                : "—"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="text-xs text-slate-500 dark:text-slate-400">
              Displayed Bounded Subgraph
            </div>
            <div className="mt-0.5 text-sm font-bold text-slate-900 dark:text-slate-100">
              {nodes.length} nodes · {edges.length} relationships
            </div>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadGraph(searchInput);
          }}
          className="flex flex-wrap gap-2"
        >
          <div className="relative flex-1 min-w-[220px]">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search clinical entity name (e.g. Atrial Fibrillation, Tuberculosis)..."
              className="w-full rounded-xl border border-slate-300 bg-white py-2 pl-9 pr-3 text-xs text-slate-900 placeholder-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder-slate-500"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-teal-600 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-500/40 disabled:opacity-60"
          >
            Filter
          </button>
          {searchInput && (
            <button
              type="button"
              onClick={() => {
                setSearchInput("");
                loadGraph("");
              }}
              className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              Reset
            </button>
          )}
        </form>
      </div>

      {loading && (
        <div className="flex items-center gap-2 rounded-2xl border border-teal-200 bg-teal-50/70 p-4 text-xs text-teal-900 dark:border-teal-800 dark:bg-teal-950/50 dark:text-teal-200">
          <Loader2 className="h-4 w-4 animate-spin text-teal-600 dark:text-teal-400" />
          <span>Loading bounded Neo4j subgraph...</span>
        </div>
      )}

      {error && (
        <div className="flex items-start gap-2 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {!loading && !error && nodes.length === 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
          No matching Neo4j clinical entities found for the current filter.
        </div>
      )}

      {!loading && nodes.length > 0 && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="lg:col-span-2 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1.5 font-medium text-slate-700 dark:text-slate-200">
                <Network className="h-4 w-4 text-teal-600 dark:text-teal-400" />
                Click any node to inspect relationships
              </span>
              <div className="flex items-center gap-3">
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-0.5 w-5 bg-emerald-500" />
                  VALIDATED
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-0.5 w-5 border-t-2 border-dashed border-amber-500" />
                  PENDING_REVIEW
                </span>
              </div>
            </div>

            <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950">
              <svg
                viewBox="0 0 760 460"
                className="h-[420px] w-full select-none"
                role="img"
                aria-label="Interactive Clinical Knowledge Graph"
              >
                {edges.map((edge) => {
                  const p1 = positions[edge.source];
                  const p2 = positions[edge.target];
                  if (!p1 || !p2) return null;
                  const isHighlighted =
                    selectedNodeId &&
                    (edge.source === selectedNodeId || edge.target === selectedNodeId);
                  const isValidated = edge.validation_status === "VALIDATED";
                  return (
                    <line
                      key={edge.id}
                      x1={p1.x}
                      y1={p1.y}
                      x2={p2.x}
                      y2={p2.y}
                      stroke={isValidated ? "#10b981" : "#f59e0b"}
                      strokeWidth={isHighlighted ? 2.2 : 1.1}
                      strokeOpacity={
                        selectedNodeId ? (isHighlighted ? 0.95 : 0.18) : 0.55
                      }
                      strokeDasharray={isValidated ? undefined : "4 3"}
                    />
                  );
                })}

                {nodes.map((node) => {
                  const pos = positions[node.id];
                  if (!pos) return null;
                  const isSelected = node.id === selectedNodeId;
                  const fill = getCategoryColor(node.category);
                  const shortLabel =
                    node.label.length > 18
                      ? `${node.label.slice(0, 16)}…`
                      : node.label;
                  return (
                    <g
                      key={node.id}
                      transform={`translate(${pos.x}, ${pos.y})`}
                      onClick={() => setSelectedNodeId(node.id)}
                      className="cursor-pointer"
                    >
                      <circle
                        r={isSelected ? 13 : 9}
                        fill={fill}
                        stroke={isSelected ? "#0f172a" : "#ffffff"}
                        strokeWidth={isSelected ? 2.5 : 1.5}
                      />
                      <text
                        y={22}
                        textAnchor="middle"
                        className="fill-slate-700 text-[9px] font-medium dark:fill-slate-300"
                      >
                        {shortLabel}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Selected Node Details
            </h3>
            {selectedNode ? (
              <div className="mt-3 space-y-3 text-xs">
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
                  <div className="font-semibold text-slate-900 dark:text-slate-100">
                    {selectedNode.label}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    <span
                      className="rounded-full px-2 py-0.5 text-[11px] font-semibold text-white"
                      style={{ backgroundColor: getCategoryColor(selectedNode.category) }}
                    >
                      {selectedNode.category}
                    </span>
                    <span className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
                      {selectedNode.validation_status}
                    </span>
                  </div>
                  <div className="mt-2 font-mono text-[10px] text-slate-500 dark:text-slate-400">
                    ID: {selectedNode.id}
                  </div>
                  {selectedNode.source_document_id && (
                    <div className="mt-1 text-[11px] text-slate-600 dark:text-slate-400">
                      Source: {selectedNode.source_document_id} (p.{selectedNode.source_page})
                    </div>
                  )}
                </div>

                <div>
                  <div className="mb-1.5 font-semibold text-slate-700 dark:text-slate-200">
                    Connected Relationships ({connectedEdges.length})
                  </div>
                  <div className="max-h-64 space-y-1.5 overflow-auto pr-1">
                    {connectedEdges.map((ce) => (
                      <div
                        key={ce.id}
                        className="rounded-lg border border-slate-200 bg-slate-50 p-2 dark:border-slate-800 dark:bg-slate-950/60"
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-mono text-[10px] font-semibold text-teal-700 dark:text-teal-300">
                            {ce.direction === "OUT" ? "→" : "←"} {ce.type}
                          </span>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                              ce.validation_status === "VALIDATED"
                                ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"
                                : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200"
                            }`}
                          >
                            {ce.validation_status}
                          </span>
                        </div>
                        <div className="mt-1 text-slate-700 dark:text-slate-300">
                          {ce.otherNode?.label || ce.target}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                Select a node in the graph to inspect its metadata and relationships.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
