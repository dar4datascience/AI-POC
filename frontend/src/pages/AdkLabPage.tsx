import { useCallback, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  Bot,
  Download,
  FileText,
  Play,
  Plus,
  Shield,
  ShieldAlert,
  Square,
  X,
} from "lucide-react";
import { ExecutiveBriefCard } from "../components/ExecutiveBriefCard";
import { EventTraceTimeline } from "../components/EventTraceTimeline";
import { MetricsBadgeRow } from "../components/MetricsBadgeRow";
import { ModelSelector } from "../components/ModelSelector";
import { PresetChips } from "../components/PresetChips";
import { SectionCard } from "../components/SectionCard";
import {
  adkArtifactUrl,
  asBrief,
  fetchAdkArtifactContent,
  fetchAdkArtifacts,
} from "../lib/api";
import { useRunStream } from "../lib/useRunStream";
import type {
  AdkArtifactItem,
  ArenaPreset,
  ExecutiveBrief,
  OpenRouterModel,
  RunMetrics,
  StreamEvent,
} from "../types/api";

const DEFAULT_KEYWORDS = ["example-blocked.com", "confidential"];

interface TreeNode {
  id: string;
  label: string;
  kind: string;
  output?: string;
  children?: TreeNode[];
}

const SYNTHESIZER_NODE: TreeNode = {
  id: "synthesizer_agent",
  label: "synthesizer_agent",
  kind: "LlmAgent",
  output: "draft_brief",
};

const PUBLISHER_NODE: TreeNode = {
  id: "artifact_publisher_agent",
  label: "artifact_publisher_agent",
  kind: "LlmAgent",
  output: "final_brief",
};

const PARALLEL_NODE: TreeNode = {
  id: "parallel_research",
  label: "parallel_research",
  kind: "ParallelAgent",
  children: [
    { id: "web_research_agent", label: "web_research_agent", kind: "LlmAgent", output: "web_findings" },
    { id: "wiki_research_agent", label: "wiki_research_agent", kind: "LlmAgent", output: "wiki_findings" },
  ],
};

function agentTree(selfHealing: boolean): TreeNode[] {
  const synthesisStage: TreeNode = selfHealing
    ? {
        id: "self_healing_loop",
        label: "self_healing_loop",
        kind: "LoopAgent",
        children: [
          SYNTHESIZER_NODE,
          {
            id: "eval_gate_agent",
            label: "eval_gate_agent",
            kind: "LlmAgent",
            output: "eval_gate_summary",
          },
        ],
      }
    : SYNTHESIZER_NODE;
  return [
    {
      id: "research_brief_pipeline",
      label: "research_brief_pipeline",
      kind: "SequentialAgent",
      children: [PARALLEL_NODE, synthesisStage, PUBLISHER_NODE],
    },
  ];
}

/** State keys rendered with emphasis in the Session State inspector. */
const HIGHLIGHT_STATE_KEYS = new Set([
  "researcher_instruction",
  "eval_gate_result",
]);

function AgentNode({
  node,
  activeIds,
  doneIds,
}: {
  node: TreeNode;
  activeIds: ReadonlySet<string>;
  doneIds: ReadonlySet<string>;
}) {
  const active = activeIds.has(node.id);
  const done = doneIds.has(node.id);
  return (
    <div className="ml-4 border-l border-slate-800 pl-3">
      <div
        className={`my-1 inline-flex items-center gap-2 rounded-md border px-2 py-1 font-mono text-[11px] transition ${
          active
            ? "border-sky-400 bg-sky-500/15 text-sky-200"
            : done
              ? "border-emerald-700/60 bg-emerald-500/5 text-emerald-300/80"
              : "border-slate-800 bg-slate-950/60 text-slate-400"
        }`}
      >
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            active ? "bg-sky-400 animate-pulse" : done ? "bg-emerald-500" : "bg-slate-700"
          }`}
        />
        {node.label}
        <span className="text-[9px] uppercase text-slate-600">{node.kind}</span>
        {node.output && (
          <span className="text-[9px] text-slate-600">→ {node.output}</span>
        )}
      </div>
      {node.children?.map((c) => (
        <AgentNode key={c.id} node={c} activeIds={activeIds} doneIds={doneIds} />
      ))}
    </div>
  );
}

interface Props {
  models: OpenRouterModel[];
  presets: ArenaPreset[];
  defaultModel: string;
}

export function AdkLabPage({ models, presets, defaultModel }: Props) {
  const [topic, setTopic] = useState("");
  const [model, setModel] = useState(defaultModel);
  const [guardrails, setGuardrails] = useState(true);
  const [keywords, setKeywords] = useState<string[]>(DEFAULT_KEYWORDS);
  const [keywordInput, setKeywordInput] = useState("");
  const [selfHealing, setSelfHealing] = useState(true);
  const [maxHealIterations, setMaxHealIterations] = useState(2);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [metrics, setMetrics] = useState<RunMetrics | null>(null);
  const [finalResponse, setFinalResponse] = useState("");
  const [brief, setBrief] = useState<ExecutiveBrief | null>(null);
  const [rawBrief, setRawBrief] = useState<unknown>(null);
  const [stateDelta, setStateDelta] = useState<Record<string, string>>({});
  const [activeAgents, setActiveAgents] = useState<Set<string>>(new Set());
  const [doneAgents, setDoneAgents] = useState<Set<string>>(new Set());
  const [artifacts, setArtifacts] = useState<AdkArtifactItem[]>([]);
  const [selectedArtifact, setSelectedArtifact] = useState<string | null>(null);
  const [artifactContent, setArtifactContent] = useState<string | null>(null);
  const [artifactLoading, setArtifactLoading] = useState(false);
  const [guardrailCount, setGuardrailCount] = useState(0);

  const stream = useRunStream();

  const refreshArtifacts = useCallback(async (sid: string) => {
    try {
      setArtifacts(await fetchAdkArtifacts(sid));
    } catch {
      setArtifacts([]);
    }
  }, []);

  const openArtifact = useCallback(
    async (sid: string, filename: string) => {
      setSelectedArtifact(filename);
      setArtifactLoading(true);
      setArtifactContent(null);
      try {
        const { content } = await fetchAdkArtifactContent(sid, filename);
        setArtifactContent(content);
      } catch {
        setArtifactContent("Failed to load artifact.");
      } finally {
        setArtifactLoading(false);
      }
    },
    [],
  );

  const handleEvent = (ev: StreamEvent) => {
    const d = ev.data ?? {};
    switch (ev.event_type) {
      case "run_started": {
        const sid = String(d.session_id ?? "");
        if (sid) {
          setSessionId(sid);
          setArtifacts([]);
          setStateDelta({});
          setActiveAgents(new Set());
          setDoneAgents(new Set());
          setGuardrailCount(0);
          setFinalResponse("");
          setBrief(null);
          setRawBrief(null);
        }
        break;
      }
      case "step_started": {
        const agent = String(d.agent ?? "");
        if (agent) {
          setActiveAgents((prev) => new Set(prev).add(agent));
          setDoneAgents((prev) => {
            const next = new Set(prev);
            next.delete(agent);
            return next;
          });
        }
        break;
      }
      case "step_completed": {
        const agent = String(d.agent ?? "");
        if (agent) {
          setDoneAgents((prev) => new Set(prev).add(agent));
          setActiveAgents((prev) => {
            const next = new Set(prev);
            next.delete(agent);
            return next;
          });
        }
        break;
      }
      case "state_update": {
        const delta = (d.delta ?? {}) as Record<string, unknown>;
        setStateDelta((prev) => {
          const next = { ...prev };
          for (const [k, v] of Object.entries(delta)) next[k] = String(v);
          return next;
        });
        break;
      }
      case "guardrail_triggered":
        setGuardrailCount((c) => c + 1);
        break;
      case "metrics":
        setMetrics(d as RunMetrics);
        break;
      case "run_completed":
        setFinalResponse(String(d.final_response ?? ""));
        setBrief(asBrief(d.brief));
        setRawBrief(d.brief ?? null);
        if (sessionId) void refreshArtifacts(sessionId);
        break;
    }
  };

  const run = () => {
    if (!topic.trim() || !model) return;
    setSessionId(null);
    setMetrics(null);
    void stream.start(
      "/api/adk/run",
      {
        topic: topic.trim(),
        model,
        guardrails_enabled: guardrails,
        blocked_keywords: keywords,
        self_healing: selfHealing,
        max_heal_iterations: maxHealIterations,
      },
      handleEvent,
    );
  };

  const addKeyword = () => {
    const kw = keywordInput.trim();
    if (kw && !keywords.includes(kw)) {
      setKeywords((prev) => [...prev, kw]);
    }
    setKeywordInput("");
  };

  return (
    <div className="space-y-5">
      <SectionCard
        title="Google ADK Lab — Composable agent pipeline with guardrails"
        icon={<Bot className="h-4 w-4 text-sky-400" />}
        right={
          <div className="flex items-center gap-2">
            <button
              onClick={run}
              disabled={stream.running || !topic.trim() || !model}
              className="inline-flex items-center gap-1.5 rounded-md bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Play className="h-3.5 w-3.5" /> Run Pipeline
            </button>
            <button
              onClick={stream.stop}
              disabled={!stream.running}
              className="inline-flex items-center gap-1.5 rounded-md border border-red-500/50 bg-red-500/10 px-3 py-1.5 text-xs font-semibold text-red-300 transition hover:bg-red-500/20 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Square className="h-3.5 w-3.5" /> Stop
            </button>
          </div>
        }
      >
        <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
          <div className="space-y-3">
            <textarea
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              rows={2}
              placeholder="Topic for the ADK research pipeline…"
              className="w-full rounded-md border border-slate-700 bg-slate-950/60 px-3 py-2 text-sm text-slate-200 placeholder:text-slate-600 focus:border-sky-500 focus:outline-none"
            />
            <PresetChips presets={presets} disabled={stream.running} onSelect={(p) => setTopic(p.topic)} />
          </div>
          <div className="space-y-3">
            <ModelSelector models={models} value={model} onChange={setModel} label="Model" />
            <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={guardrails}
                onChange={(e) => setGuardrails(e.target.checked)}
                className="h-4 w-4 rounded border-slate-600 bg-slate-900 accent-sky-500"
              />
              Guardrails enabled
            </label>
            <div className="flex items-center gap-3">
              <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-300">
                <input
                  type="checkbox"
                  checked={selfHealing}
                  onChange={(e) => setSelfHealing(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-600 bg-slate-900 accent-sky-500"
                />
                Self-Healing Release Gate (LoopAgent)
              </label>
              {selfHealing && (
                <label className="flex items-center gap-1.5 text-xs text-slate-400">
                  Max heal cycles
                  <select
                    value={maxHealIterations}
                    onChange={(e) => setMaxHealIterations(Number(e.target.value))}
                    className="rounded border border-slate-700 bg-slate-900 px-1.5 py-1 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
                  >
                    {[1, 2, 3].map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
            <div>
              <span className="mb-1 flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-slate-400">
                <Shield className="h-3.5 w-3.5 text-sky-400" /> Blocked keywords / domains
              </span>
              <div className="flex flex-wrap items-center gap-1.5 rounded-md border border-slate-700 bg-slate-950/60 p-2">
                {keywords.map((kw) => (
                  <span
                    key={kw}
                    className="inline-flex items-center gap-1 rounded-full border border-red-500/40 bg-red-500/10 px-2 py-0.5 font-mono text-[11px] text-red-300"
                  >
                    {kw}
                    <button
                      onClick={() => setKeywords((prev) => prev.filter((k) => k !== kw))}
                      className="text-red-400/70 hover:text-red-200"
                      aria-label={`Remove ${kw}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
                <input
                  value={keywordInput}
                  onChange={(e) => setKeywordInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === ",") {
                      e.preventDefault();
                      addKeyword();
                    }
                  }}
                  placeholder="add keyword…"
                  className="min-w-24 flex-1 bg-transparent px-1 py-0.5 font-mono text-[11px] text-slate-200 placeholder:text-slate-600 focus:outline-none"
                />
                <button
                  onClick={addKeyword}
                  className="rounded border border-slate-700 p-1 text-slate-400 hover:text-sky-300"
                  aria-label="Add keyword"
                >
                  <Plus className="h-3.5 w-3.5" />
                </button>
              </div>
              <p className="mt-1 text-[10px] text-slate-600">
                Matched case-insensitively against tool-call arguments — add a
                word from your topic to watch a live block.
              </p>
            </div>
          </div>
        </div>
      </SectionCard>

      {guardrailCount > 0 && (
        <div className="flex items-center gap-2 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-200">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          Guardrail triggered {guardrailCount}× this run — see the amber/red
          events in the trace below.
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-[340px_1fr]">
        <div className="space-y-4">
          <SectionCard title="Agent Composition" icon={<Bot className="h-4 w-4 text-sky-400" />}>
            {agentTree(selfHealing).map((root) => (
              <AgentNode
                key={root.id}
                node={root}
                activeIds={activeAgents}
                doneIds={doneAgents}
              />
            ))}
          </SectionCard>

          <SectionCard
            title="Session State"
            icon={<FileText className="h-4 w-4 text-sky-400" />}
            bodyClassName="max-h-72 overflow-y-auto scroll-slim p-2"
          >
            {Object.keys(stateDelta).length === 0 ? (
              <p className="px-2 py-4 text-center text-xs text-slate-600">
                {sessionId
                  ? "Waiting for state_delta events…"
                  : "Run the pipeline to inspect session state."}
              </p>
            ) : (
              <div className="space-y-2">
                {Object.entries(stateDelta).map(([k, v]) => {
                  const highlighted = HIGHLIGHT_STATE_KEYS.has(k);
                  return (
                    <div
                      key={k}
                      className={`rounded-md border p-2 ${
                        highlighted
                          ? "border-violet-500/40 bg-violet-500/[0.06]"
                          : "border-slate-800 bg-slate-950/60"
                      }`}
                    >
                      <div
                        className={`mb-1 font-mono text-[10px] font-semibold ${
                          highlighted ? "text-violet-300" : "text-sky-300"
                        }`}
                      >
                        state.{k}
                        {highlighted && (
                          <span className="ml-1.5 rounded border border-violet-500/40 px-1 text-[8px] uppercase tracking-wide text-violet-300">
                            gate
                          </span>
                        )}
                      </div>
                      <pre className="scroll-slim max-h-40 overflow-auto whitespace-pre-wrap break-words font-mono text-[10px] leading-relaxed text-slate-400">
                        {v.length > 3000 ? `${v.slice(0, 3000)}…` : v}
                      </pre>
                    </div>
                  );
                })}
              </div>
            )}
          </SectionCard>
        </div>

        <div className="space-y-4">
          <MetricsBadgeRow metrics={metrics} />
          <EventTraceTimeline
            events={stream.events}
            title="ADK Trace"
            maxHeightClass="max-h-[420px]"
          />

          {/* Artifacts panel */}
          <SectionCard
            title="Artifacts"
            icon={<FileText className="h-4 w-4 text-violet-400" />}
            right={
              sessionId ? (
                <button
                  onClick={() => void refreshArtifacts(sessionId)}
                  className="text-[11px] text-slate-500 hover:text-violet-300"
                >
                  refresh
                </button>
              ) : undefined
            }
          >
            {!sessionId && (
              <p className="text-xs text-slate-600">
                Artifacts saved by artifact_publisher_agent appear here after a run.
              </p>
            )}
            {sessionId && artifacts.length === 0 && (
              <p className="text-xs text-slate-600">No artifacts saved yet.</p>
            )}
            {artifacts.length > 0 && (
              <div className="grid gap-3 lg:grid-cols-2">
                <ul className="space-y-1.5">
                  {artifacts.map((a) => (
                    <li key={a.filename}>
                      <button
                        onClick={() => sessionId && void openArtifact(sessionId, a.filename)}
                        className={`flex w-full items-center gap-2 rounded-md border px-2.5 py-1.5 text-left font-mono text-[11px] transition ${
                          selectedArtifact === a.filename
                            ? "border-violet-500/60 bg-violet-500/10 text-violet-200"
                            : "border-slate-800 bg-slate-950/50 text-slate-400 hover:border-slate-700"
                        }`}
                      >
                        <FileText className="h-3.5 w-3.5 shrink-0 text-violet-400" />
                        <span className="truncate">{a.filename}</span>
                      </button>
                    </li>
                  ))}
                </ul>
                <div className="rounded-md border border-slate-800 bg-slate-950/60">
                  {artifactLoading && (
                    <p className="p-3 text-xs text-slate-500">Loading…</p>
                  )}
                  {!artifactLoading && artifactContent !== null && (
                    <div className="relative">
                      <a
                        href={sessionId ? adkArtifactUrl(sessionId, selectedArtifact ?? "") : "#"}
                        download={selectedArtifact ?? "artifact.md"}
                        className="absolute right-2 top-2 inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-[10px] text-slate-300 hover:text-white"
                      >
                        <Download className="h-3 w-3" /> .md
                      </a>
                      <div className="scroll-slim max-h-80 overflow-y-auto p-3">
                        {selectedArtifact?.endsWith(".md") ? (
                          <div className="prose-sm max-w-none text-sm text-slate-300">
                            <ReactMarkdown>{artifactContent}</ReactMarkdown>
                          </div>
                        ) : (
                          <pre className="whitespace-pre-wrap font-mono text-[11px] text-slate-400">
                            {artifactContent}
                          </pre>
                        )}
                      </div>
                    </div>
                  )}
                  {!artifactLoading && artifactContent === null && (
                    <p className="p-3 text-xs text-slate-600">
                      Select an artifact to preview.
                    </p>
                  )}
                </div>
              </div>
            )}
          </SectionCard>

          {brief ? (
            <ExecutiveBriefCard
              brief={brief}
              raw={rawBrief}
              topic={topic.trim() || undefined}
              models={models}
            />
          ) : null}

          {finalResponse && (
            <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                Final Response
              </h4>
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-300">
                {finalResponse}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
