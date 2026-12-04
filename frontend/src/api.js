const DEFAULT_API_BASE = "http://127.0.0.1:8000";

export function getApiBaseUrl() {
  const configured = import.meta.env?.VITE_API_BASE_URL;
  if (typeof configured === "string") {
    const trimmed = configured.trim().replace(/\/+$/, "");
    if (trimmed === "/") return "";
    if (trimmed) return trimmed;
  }
  if (typeof window !== "undefined" && !["5173", "4173"].includes(window.location?.port || "")) {
    return "";
  }
  return DEFAULT_API_BASE;
}

async function parseResponse(response) {
  const contentType = response.headers?.get?.("content-type") || "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await response.json() : await response.text();
  if (!response.ok) {
    const detail =
      (payload && typeof payload === "object" && (payload.detail || payload.message)) ||
      (typeof payload === "string" && payload) ||
      `Request failed with status ${response.status}`;
    throw new Error(String(detail));
  }
  return payload;
}

export async function checkHealth() {
  const response = await fetch(`${getApiBaseUrl()}/health`);
  return parseResponse(response);
}

export async function extractAgreementText(file) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch(`${getApiBaseUrl()}/extract-text`, {
    method: "POST",
    body: formData,
  });
  return parseResponse(response);
}

export async function analyzeAgreementFile(file, language = "en") {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("language", language);
  const response = await fetch(`${getApiBaseUrl()}/analyze`, {
    method: "POST",
    body: formData,
  });
  return parseResponse(response);
}

export async function analyzeAgreementText(text, language = "en") {
  const response = await fetch(`${getApiBaseUrl()}/analyze-text`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, language }),
  });
  return parseResponse(response);
}

export async function askQuestion(question, language = "en") {
  const response = await fetch(`${getApiBaseUrl()}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, language }),
  });
  return parseResponse(response);
}

export async function draftNotice({ templateType, facts, language = "en", polish = false }) {
  const response = await fetch(`${getApiBaseUrl()}/draft-notice`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      template_type: templateType,
      facts,
      language,
      polish,
    }),
  });
  return parseResponse(response);
}
