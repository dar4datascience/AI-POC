/** TypeScript mirrors of the FastAPI backend schemas (app/schemas/*). */

export type EventType =
  | "run_started"
  | "step_started"
  | "step_completed"
  | "tool_call"
  | "tool_result"
  | "guardrail_triggered"
  | "interrupt"
  | "token"
  | "artifact_saved"
  | "state_update"
  | "metrics"
  | "run_completed"
  | "error";

export type FrameworkName =
  | "crewai"
  | "langgraph"
  | "adk"
  | "openrouter"
  | "arena";

export interface HealthResponse {
  status: string;
  api_key_configured: boolean;
  default_model: string;
  sdk_versions: Record<string, string>;
}

export interface ArenaPreset {
  id: string;
  title: string;
  topic: string;
  category: string;
}

export interface ModelPricing {
  prompt: number;
  completion: number;
}

export interface OpenRouterModel {
  id: string;
  name: string;
  provider: string;
  tier?: string;
  context_length?: number | null;
  supports_tools: boolean;
  pricing?: ModelPricing;
}

export interface SourceItem {
  title: string;
  url: string;
  snippet: string;
}

export interface ExecutiveBrief {
  title: string;
  executive_summary: string;
  key_findings: string[];
  risks_and_counterpoints: string[];
  recommendations: string[];
  sources: SourceItem[];
  confidence_score: number;
}

export interface RunMetrics {
  model_requested: string;
  model_served?: string;
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  estimated_cost_usd?: number;
  latency_ms?: number;
  ttft_ms?: number | null;
  tokens_per_sec?: number;
  tool_calls_count?: number;
  failover_occurred?: boolean;
}

export interface StreamEvent {
  event_type: EventType;
  framework: FrameworkName;
  run_id: string;
  timestamp: string;
  data: Record<string, any>;
}

export interface GraphEdge {
  source: string;
  target: string;
  label?: string;
  conditional?: boolean;
}

export interface GraphDefinition {
  nodes: string[];
  edges: GraphEdge[];
  mermaid: string;
}

export interface CheckpointItem {
  checkpoint_id: string;
  step: number;
  next: string[];
  values: Record<string, any>;
}

export interface CheckpointListResponse {
  thread_id: string;
  checkpoints: CheckpointItem[];
}

export interface AdkArtifactItem {
  filename: string;
}

export interface AdkArtifactListResponse {
  session_id: string;
  artifacts: AdkArtifactItem[];
}

/* ---- Evaluation scorecard (POST /api/eval/judge) ---- */

export type DimensionStatus = "pass" | "warn" | "fail";

export interface CodeCheckResult {
  id: string;
  label: string;
  passed: boolean;
  score: number;
  detail: string;
}

export interface LlmDimensionScore {
  dimension: string;
  score: number;
  rationale: string;
}

export interface LlmJudgeResult {
  judge_model: string;
  scores: LlmDimensionScore[];
  overall_rationale: string;
  average_score: number;
  error?: string | null;
}

export interface DimensionCard {
  id: string;
  label: string;
  status: DimensionStatus;
  score_pct: number;
  summary: string;
}

export interface EvalScorecard {
  code_checks: CodeCheckResult[];
  code_score_pct: number;
  llm_judge?: LlmJudgeResult | null;
  dimensions: DimensionCard[];
  overall_score_pct: number;
  pass_threshold: number;
  passed_release_gate: boolean;
  remediation_feedback: string;
}

export interface EvalJudgeRequest {
  topic: string;
  brief: ExecutiveBrief;
  use_llm_judge: boolean;
  judge_model: string;
  required_terms: string[];
  pass_threshold: number;
}
