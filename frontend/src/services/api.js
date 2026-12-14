export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

async function requestJson(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const detail =
      payload?.detail ||
      payload?.message ||
      `Request failed with HTTP ${response.status}`;
    const error = new Error(
      typeof detail === "string" ? detail : JSON.stringify(detail)
    );
    error.status = response.status;
    error.payload = payload;
    throw error;
  }

  return payload;
}

export function checkHealth() {
  return requestJson("/health", { method: "GET" });
}

export function fetchGraphVisualization(limit = 50, search = "") {
  const params = new URLSearchParams({ limit: String(limit) });
  if (search && search.trim()) {
    params.set("search", search.trim());
  }
  return requestJson(`/graph/visualization?${params.toString()}`, {
    method: "GET",
  });
}

export function fetchQuestionSpecificGraph({
  question = "",
  entityIds = [],
  entityName = "",
  maxDepth = 1,
  limit = 30,
} = {}) {
  const params = new URLSearchParams({
    max_depth: String(maxDepth),
    limit: String(limit),
  });
  if (question) params.set("question", question);
  if (entityIds && entityIds.length > 0) {
    params.set("entity_ids", entityIds.join(","));
  }
  if (entityName) params.set("entity_name", entityName);
  return requestJson(`/graph/question-specific?${params.toString()}`, {
    method: "GET",
  });
}

export function understandQuestion(question) {
  return requestJson("/qa/understand", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function selectGuidelines(parsedQuestion, topK = 5) {
  return requestJson("/qa/select-guidelines", {
    method: "POST",
    body: JSON.stringify({
      parsed_question: parsedQuestion,
      top_k: topK,
    }),
  });
}

export function retrieveEvidence(selectionResult, parsedQuestion, topK = 10) {
  return requestJson("/qa/retrieve-evidence", {
    method: "POST",
    body: JSON.stringify({
      selection_result: selectionResult,
      parsed_question: parsedQuestion,
      top_k: topK,
    }),
  });
}

export function generateAnswer(retrievalResult, maxEvidence = 5) {
  return requestJson("/qa/generate-answer", {
    method: "POST",
    body: JSON.stringify({
      retrieval_result: retrievalResult,
      max_evidence: maxEvidence,
    }),
  });
}

export function validateAnswer(retrievalResult, answerResult) {
  return requestJson("/qa/validate-answer", {
    method: "POST",
    body: JSON.stringify({
      retrieval_result: retrievalResult,
      answer_result: answerResult,
    }),
  });
}
