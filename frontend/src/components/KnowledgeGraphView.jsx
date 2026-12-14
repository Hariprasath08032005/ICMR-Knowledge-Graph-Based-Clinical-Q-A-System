import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  Database,
  Expand,
  Loader2,
  Maximize2,
  Network,
  RefreshCw,
  RotateCcw,
  Search,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

import { fetchQuestionSpecificGraph } from "../services/api";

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

function computeRadialLayout(nodes, width = 820, height = 500) {
  const cx = width / 2;
  const cy = height / 2;
  const positions = {};
  if (!nodes.length) return positions;

  const seeds = nodes.filter((n) => n.is_seed);
  const centerNode = seeds[0] || nodes[0];
  positions[centerNode.id] = { x: cx, y: cy };

  const outerNodes = nodes.filter((n) => n.id !== centerNode.id);
  const radiusX = Math.min(width, height) * 0.42;
  const radiusY = Math.min(width, height) * 0.38;

  outerNodes.forEach((node, idx) => {
    const angle =
      (2 * Math.PI * idx) / Math.max(1, outerNodes.length) - Math.PI / 2;
    const ring = idx % 2 === 0 ? 1.0 : 0.72;
    positions[node.id] = {
      x: cx + Math.cos(angle) * radiusX * ring,
      y: cy + Math.sin(angle) * radiusY * ring,
    };
  });

  return positions;
}

export default function KnowledgeGraphView({
  healthData,
  connectionStatus,
  activeM12,
}) {
  const [graphData, setGraphData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [localFilter, setLocalFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [selectedNodeId, setSelectedNodeId] = useState(null);
  const [selectedRel, setSelectedRel] = useState(null);
  const [expanding, setExpanding] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const dragRef = useRef({ active: false, startX: 0, startY: 0, origX: 0, origY: 0 });

  const entityIds = useMemo(
    () => activeM12?.candidate_entity_ids || [],
    [activeM12]
  );
  const questionText = activeM12?.original_question || "";

  const loadGraph = useCallback(async () => {
    if (!activeM12 || entityIds.length === 0) {
      setGraphData(null);
      setSelectedNodeId(null);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const data = await fetchQuestionSpecificGraph({
        question: questionText,
        entityIds,
        maxDepth: 1,
        limit: 30,
      });
      if (!data.available) {
        setError(data.message || "Neo4j graph is unavailable.");
        setGraphData(null);
      } else {
        setGraphData(data);
        const seed = data.nodes?.find((n) => n.is_seed) || data.nodes?.[0];
        setSelectedNodeId(seed?.id || null);
        setSelectedRel(null);
        setPan({ x: 0, y: 0 });
        setZoom(1);
      }
    } catch (err) {
      setError(err?.message || "Failed to load question-specific graph.");
      setGraphData(null);
    } finally {
      setLoading(false);
    }
  }, [activeM12, entityIds, questionText]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  const allNodes = graphData?.nodes || [];
  const allEdges = graphData?.relationships || [];

  const availableCategories = useMemo(
    () => Array.from(new Set(allNodes.map((n) => n.category))).sort(),
    [allNodes]
  );

  const filteredNodes = useMemo(() => {
    const q = localFilter.trim().toLowerCase();
    return allNodes.filter((n) => {
      if (categoryFilter !== "ALL" && n.category !== categoryFilter && !n.is_seed) {
        return false;
      }
      if (!q) return true;
      return (
        n.is_seed ||
        n.label.toLowerCase().includes(q) ||
        n.category.toLowerCase().includes(q)
      );
    });
  }, [allNodes, localFilter, categoryFilter]);

  const filteredNodeIds = useMemo(
    () => new Set(filteredNodes.map((n) => n.id)),
    [filteredNodes]
  );

  const filteredEdges = useMemo(
    () =>
      allEdges.filter((e) => {
        if (!filteredNodeIds.has(e.source) || !filteredNodeIds.has(e.target)) {
          return false;
        }
        if (statusFilter !== "ALL" && e.validation_status !== statusFilter) {
          return false;
        }
        return true;
      }),
    [allEdges, filteredNodeIds, statusFilter]
  );

  const handleExpandNode = async (nodeId) => {
    if (!nodeId || expanding) return;
    setExpanding(true);
    try {
      const extra = await fetchQuestionSpecificGraph({
        question: questionText,
        entityIds: [nodeId],
        maxDepth: 1,
        limit: 30,
      });
      if (extra?.available) {
        setGraphData((prev) => {
          if (!prev) return extra;
          const nodeMap = new Map((prev.nodes || []).map((n) => [n.id, n]));
          for (const n of extra.nodes || []) {
            if (!nodeMap.has(n.id)) nodeMap.set(n.id, n);
          }
          const relMap = new Map(
            (prev.relationships || []).map((r) => [r.id || `${r.source}-${r.type}-${r.target}`, r])
          );
          for (const r of extra.relationships || []) {
            const key = r.id || `${r.source}-${r.type}-${r.target}`;
            if (!relMap.has(key)) relMap.set(key, r);
          }
          const nodes = Array.from(nodeMap.values());
          const relationships = Array.from(relMap.values());
          return {
            ...prev,
            nodes,
            relationships,
            node_count: nodes.length,
            relationship_count: relationships.length,
          };
        });
      }
    } finally {
      setExpanding(false);
    }
  };

  const handleFitToScreen = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handleWheel = (e) => {
    e.preventDefault();
    const delta = e.deltaY < 0 ? 0.12 : -0.12;
    setZoom((z) => Math.max(0.5, Math.min(2.5, Number((z + delta).toFixed(2)))));
  };

  const handlePointerDown = (clientX, clientY) => {
    dragRef.current = {
      active: true,
      startX: clientX,
      startY: clientY,
      origX: pan.x,
      origY: pan.y,
    };
  };

  const handlePointerMove = (clientX, clientY) => {
    if (!dragRef.current.active) return;
    const dx = clientX - dragRef.current.startX;
    const dy = clientY - dragRef.current.startY;
    setPan({ x: dragRef.current.origX + dx, y: dragRef.current.origY + dy });
  };

  const handlePointerUp = () => {
    dragRef.current.active = false;
  };

  const positions = useMemo(
    () => computeRadialLayout(filteredNodes),
    [filteredNodes]
  );

  const selectedNode = useMemo(
    () => allNodes.find((n) => n.id === selectedNodeId) || null,
    [allNodes, selectedNodeId]
  );

  const connectedEdges = useMemo(() => {
    if (!selectedNodeId) return [];
    const nodeById = Object.fromEntries(allNodes.map((n) => [n.id, n]));
    return allEdges
      .filter((e) => e.source === selectedNodeId || e.target === selectedNodeId)
      .map((e) => ({
        ...e,
        direction: e.source === selectedNodeId ? "OUT" : "IN",
        otherNode:
          e.source === selectedNodeId
            ? nodeById[e.target]
            : nodeById[e.source],
      }));
  }, [allEdges, allNodes, selectedNodeId]);

  const db = healthData?.database;
  const graphStats = healthData?.graph_statistics;

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Database className="h-5 w-5 text-teal-600 dark:text-teal-400" />
            <div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                Question-Specific Knowledge Graph
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {questionText
                  ? `Showing Neo4j subgraph for: "${questionText}"`
                  : "Submit a clinical question in Clinical Q&A to inspect its Neo4j subgraph."}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(1.8, Number((z + 0.15).toFixed(2))))}
              title="Zoom in"
              aria-label="Zoom in"
              className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <ZoomIn className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.6, Number((z - 0.15).toFixed(2))))}
              title="Zoom out"
              aria-label="Zoom out"
              className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <ZoomOut className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={handleFitToScreen}
              title="Fit graph to screen"
              aria-label="Fit graph to screen"
              className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <Maximize2 className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => {
                setZoom(1);
                setPan({ x: 0, y: 0 });
                setLocalFilter("");
                setCategoryFilter("ALL");
                setStatusFilter("ALL");
              }}
              title="Reset layout"
              aria-label="Reset layout"
              className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <RotateCcw className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={loadGraph}
              disabled={loading || !activeM12}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
          </div>
        </div>

        <div className="mb-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="text-xs text-slate-500 dark:text-slate-400">Database</div>
            <div className="mt-0.5 text-sm font-bold text-slate-900 dark:text-slate-100">
              {db?.database || "icmr-clinical-graph"} ({connectionStatus})
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="text-xs text-slate-500 dark:text-slate-400">
              Total Neo4j Nodes / Rels
            </div>
            <div className="mt-0.5 text-sm font-bold text-slate-900 dark:text-slate-100">
              {typeof graphStats?.node_count === "number"
                ? `${graphStats.node_count.toLocaleString()} / ${graphStats.relationship_count?.toLocaleString()}`
                : "—"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
            <div className="text-xs text-slate-500 dark:text-slate-400">
              Question Subgraph
            </div>
            <div className="mt-0.5 text-sm font-bold text-slate-900 dark:text-slate-100">
              {filteredNodes.length} nodes · {filteredEdges.length} relationships
            </div>
          </div>
        </div>

        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={localFilter}
            onChange={(e) => setLocalFilter(e.target.value)}
            placeholder="Filter nodes within this question's subgraph..."
            aria-label="Filter retrieved graph nodes"
            className="w-full rounded-xl border border-slate-300 bg-white py-2 pl-9 pr-3 text-xs text-slate-900 placeholder-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder-slate-500"
          />
        </div>
      </div>

      {!activeM12 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
          No active clinical question in this conversation yet. Ask a question in{" "}
          <strong>Clinical Q&amp;A</strong> to visualize its Neo4j entities and relationships.
        </div>
      )}

      {loading && (
        <div className="flex items-center gap-2 rounded-2xl border border-teal-200 bg-teal-50/70 p-4 text-xs text-teal-900 dark:border-teal-800 dark:bg-teal-950/50 dark:text-teal-200">
          <Loader2 className="h-4 w-4 animate-spin text-teal-600 dark:text-teal-400" />
          <span>Querying Neo4j for question-specific entities...</span>
        </div>
      )}

      {error && (
        <div className="flex items-start gap-2 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {activeM12 && !loading && !error && allNodes.length === 0 && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-center text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
          {graphData?.message ||
            "No matching clinical entity was found in the Neo4j graph for this question."}
        </div>
      )}

      {!loading && filteredNodes.length > 0 && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900 lg:col-span-2">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1.5 font-medium text-slate-700 dark:text-slate-200">
                <Network className="h-4 w-4 text-teal-600 dark:text-teal-400" />
                Click any node to inspect relationships ({Math.round(zoom * 100)}%)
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

            <div
              onWheel={handleWheel}
              onMouseDown={(e) => handlePointerDown(e.clientX, e.clientY)}
              onMouseMove={(e) => handlePointerMove(e.clientX, e.clientY)}
              onMouseUp={handlePointerUp}
              onMouseLeave={handlePointerUp}
              onTouchStart={(e) => {
                if (e.touches[0]) handlePointerDown(e.touches[0].clientX, e.touches[0].clientY);
              }}
              onTouchMove={(e) => {
                if (e.touches[0]) handlePointerMove(e.touches[0].clientX, e.touches[0].clientY);
              }}
              onTouchEnd={handlePointerUp}
              className="cursor-grab overflow-hidden rounded-xl border border-slate-200 bg-slate-50 active:cursor-grabbing dark:border-slate-800 dark:bg-slate-950"
            >
              <svg
                viewBox="0 0 820 500"
                style={{
                  transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                  transformOrigin: "center center",
                }}
                className="h-[460px] w-full select-none"
                role="img"
                aria-label="Question-Specific Clinical Knowledge Graph"
              >
                <defs>
                  <marker
                    id="arrow-validated"
                    viewBox="0 0 10 10"
                    refX="18"
                    refY="5"
                    markerWidth="6"
                    markerHeight="6"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1 L 10 5 L 0 9 z" fill="#10b981" />
                  </marker>
                  <marker
                    id="arrow-pending"
                    viewBox="0 0 10 10"
                    refX="18"
                    refY="5"
                    markerWidth="6"
                    markerHeight="6"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1 L 10 5 L 0 9 z" fill="#f59e0b" />
                  </marker>
                </defs>
                {filteredEdges.map((edge) => {
                  const p1 = positions[edge.source];
                  const p2 = positions[edge.target];
                  if (!p1 || !p2) return null;
                  const isHighlighted =
                    (selectedNodeId &&
                      (edge.source === selectedNodeId || edge.target === selectedNodeId)) ||
                    selectedRel?.id === edge.id;
                  const isValidated = edge.validation_status === "VALIDATED";
                  const mx = (p1.x + p2.x) / 2;
                  const my = (p1.y + p2.y) / 2;
                  return (
                    <g
                      key={edge.id}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedRel(edge);
                      }}
                      className="cursor-pointer"
                    >
                      <line
                        x1={p1.x}
                        y1={p1.y}
                        x2={p2.x}
                        y2={p2.y}
                        stroke={isValidated ? "#10b981" : "#f59e0b"}
                        strokeWidth={isHighlighted ? 2.4 : 1.3}
                        strokeOpacity={
                          selectedNodeId || selectedRel ? (isHighlighted ? 0.95 : 0.25) : 0.7
                        }
                        strokeDasharray={isValidated ? undefined : "5 3"}
                        markerEnd={
                          isValidated ? "url(#arrow-validated)" : "url(#arrow-pending)"
                        }
                      />
                      {(isHighlighted || zoom >= 1.2) && (
                        <text
                          x={mx}
                          y={my - 4}
                          textAnchor="middle"
                          className="fill-slate-700 text-[8px] font-semibold dark:fill-slate-200"
                        >
                          {edge.type}
                        </text>
                      )}
                    </g>
                  );
                })}

                {filteredNodes.map((node) => {
                  const pos = positions[node.id];
                  if (!pos) return null;
                  const isSelected = node.id === selectedNodeId;
                  const fill = getCategoryColor(node.category);
                  const shortLabel =
                    node.label.length > 20
                      ? `${node.label.slice(0, 18)}…`
                      : node.label;
                  const radius = node.is_seed ? 16 : isSelected ? 13 : 9;
                  return (
                    <g
                      key={node.id}
                      transform={`translate(${pos.x}, ${pos.y})`}
                      onClick={() => setSelectedNodeId(node.id)}
                      className="cursor-pointer"
                    >
                      <circle
                        r={radius}
                        fill={fill}
                        stroke={isSelected ? "#0f172a" : "#ffffff"}
                        strokeWidth={isSelected || node.is_seed ? 2.5 : 1.5}
                      />
                      <text
                        y={radius + 12}
                        textAnchor="middle"
                        className={`text-[9px] ${
                          node.is_seed
                            ? "fill-slate-900 font-bold dark:fill-white"
                            : "fill-slate-700 font-medium dark:fill-slate-300"
                        }`}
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
                  <button
                    type="button"
                    onClick={() => handleExpandNode(selectedNode.id)}
                    disabled={expanding}
                    className="mt-2.5 inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                  >
                    {expanding ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Expand className="h-3.5 w-3.5" />
                    )}
                    <span>{expanding ? "Expanding..." : "Expand Connections"}</span>
                  </button>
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
