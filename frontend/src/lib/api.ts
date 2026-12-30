import type {
  AdkArtifactItem,
  ArenaPreset,
  CheckpointItem,
  EvalJudgeRequest,
  EvalScorecard,
  ExecutiveBrief,
  GraphDefinition,
  HealthResponse,
  OpenRouterModel,
  SourceItem,
} from "../types/api";

async function getJSON<T>(url: string): Promise<T> {
  const resp = await fetch(url);
  if (!resp.ok) {
    throw new Error(`GET ${url} failed: HTTP ${resp.status}`);
  }
  return (await resp.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return getJSON<HealthResponse>("/api/health");
}

export async function fetchPresets(): Promise<ArenaPreset[]> {
  const body = await getJSON<{ presets: ArenaPreset[] }>("/api/arena/presets");
  return body.presets;
}

export function fetchModels(): Promise<OpenRouterModel[]> {
  return getJSON<OpenRouterModel[]>("/api/openrouter/models");
}

export function fetchLangGraphDef(): Promise<GraphDefinition> {
  return getJSON<GraphDefinition>("/api/langgraph/graph");
}

export async function fetchCheckpoints(
  threadId: string,
): Promise<CheckpointItem[]> {
  const body = await getJSON<{ checkpoints: CheckpointItem[] }>(
    `/api/langgraph/runs/${encodeURIComponent(threadId)}/checkpoints`,
  );
  return body.checkpoints;
}

export async function fetchAdkArtifacts(
  sessionId: string,
): Promise<AdkArtifactItem[]> {
  const body = await getJSON<{ artifacts: AdkArtifactItem[] }>(
    `/api/adk/runs/${encodeURIComponent(sessionId)}/artifacts`,
  );
  return body.artifacts;
}

export function adkArtifactUrl(sessionId: string, filename: string): string {
  return `/api/adk/runs/${encodeURIComponent(sessionId)}/artifacts/${encodeURIComponent(filename)}`;
}

export async function evaluateBrief(
  req: EvalJudgeRequest,
): Promise<EvalScorecard> {
  const resp = await fetch("/api/eval/judge", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!resp.ok) {
    throw new Error(`POST /api/eval/judge failed: HTTP ${resp.status}`);
  }
  return (await resp.json()) as EvalScorecard;
}

export async function fetchAdkArtifactContent(
  sessionId: string,
  filename: string,
): Promise<{ content: string; mimeType: string }> {
  const resp = await fetch(adkArtifactUrl(sessionId, filename));
  if (!resp.ok) {
    throw new Error(`Artifact fetch failed: HTTP ${resp.status}`);
  }
  return {
    content: await resp.text(),
    mimeType: resp.headers.get("content-type") ?? "text/markdown",
  };
}

/* ---- Defensive parsers for loosely-typed SSE payloads ---- */

export function asBrief(value: unknown): ExecutiveBrief | null {
  if (!value || typeof value !== "object") return null;
  const b = value as Record<string, unknown>;
  if (typeof b.title !== "string" && typeof b.executive_summary !== "string") {
    return null;
  }
  const list = (v: unknown): string[] =>
    Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
  const sources: SourceItem[] = Array.isArray(b.sources)
    ? b.sources
        .filter((s): s is Record<string, unknown> => !!s && typeof s === "object")
        .map((s) => ({
          title: String(s.title ?? ""),
          url: String(s.url ?? ""),
          snippet: String(s.snippet ?? ""),
        }))
    : [];
  return {
    title: String(b.title ?? "Executive Brief"),
    executive_summary: String(b.executive_summary ?? ""),
    key_findings: list(b.key_findings),
    risks_and_counterpoints: list(b.risks_and_counterpoints),
    recommendations: list(b.recommendations),
    sources,
    confidence_score:
      typeof b.confidence_score === "number" ? b.confidence_score : 0.8,
  };
}
