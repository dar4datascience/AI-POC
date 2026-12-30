import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  History,
  Pencil,
  Play,
  RotateCcw,
  Square,
  ThumbsUp,
  Workflow,
} from "lucide-react";
import { ExecutiveBriefCard } from "../components/ExecutiveBriefCard";
import { EventTraceTimeline } from "../components/EventTraceTimeline";
import { LangGraphDiagram } from "../components/LangGraphDiagram";
import { MetricsBadgeRow } from "../components/MetricsBadgeRow";
import { ModelSelector } from "../components/ModelSelector";
import { PresetChips } from "../components/PresetChips";
import { SectionCard } from "../components/SectionCard";
import { asBrief, fetchCheckpoints, fetchLangGraphDef } from "../lib/api";
import { useRunStream } from "../lib/useRunStream";
import type {
  ArenaPreset,
  CheckpointItem,
  ExecutiveBrief,
  GraphDefinition,
  OpenRouterModel,
  RunMetrics,
  StreamEvent,
} from "../types/api";

interface InterruptInfo {
  draft: Record<string, any>;
  critique: string;
  quality_score: number;
  revision_count: number;
}

interface Props {
  models: OpenRouterModel[];
  presets: ArenaPreset[];
  defaultModel: string;
}

export function LangGraphLabPage({ models, presets, defaultModel }: Props) {
  const [topic, setTopic] = useState("");
  const [model, setModel] = useState(defaultModel);
  const [enableHitl, setEnableHitl] = useState(true);
  const [maxRevisions, setMaxRevisions] = useState(1);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [interruptInfo, setInterruptInfo] = useState<InterruptInfo | null>(null);
  const [metrics, setMetrics] = useState<RunMetrics | null>(null);
  const [brief, setBrief] = useState<ExecutiveBrief | null>(null);
  const [raw, setRaw] = useState<unknown>(null);
  const [checkpoints, setCheckpoints] = useState<CheckpointItem[]>([]);
  const [cpLoading, setCpLoading] = useState(false);
  const [hitlMode, setHitlMode] = useState<"approve" | "edit" | "revise" | null>(null);
  const [editJson, setEditJson] = useState("");
  const [editError, setEditError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [graphDef, setGraphDef] = useState<GraphDefinition | null>(null);
  const [replaying, setReplaying] = useState<string | null>(null);

  const stream = useRunStream();

  const refreshCheckpoints = useCallback(async (tid: string) => {
    setCpLoading(true);
    try {
      setCheckpoints(await fetchCheckpoints(tid));
    } catch {
      setCheckpoints([]);
    } finally {
      setCpLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchLangGraphDef()
      .then(setGraphDef)
      .catch(() => setGraphDef(null));
  }, []);

  const handleEvent = (ev: StreamEvent) => {
    const d = ev.data ?? {};
    switch (ev.event_type) {
      case "run_started": {
        const tid = String(d.thread_id ?? "");
        if (tid) {
          setThreadId(tid);
          void refreshCheckpoints(tid);
        }
        setBrief(null);
        setRaw(null);
        setMetrics(null);
        setInterruptInfo(null);
        setHitlMode(null);
        break;
      }
      case "interrupt": {
        const payload = Array.isArray(d.interrupts) ? d.interrupts[0] : d;
        if (payload && typeof payload === "object") {
          setInterruptInfo({
            draft: (payload.draft as Record<string, any>) ?? {},
            critique: String(payload.critique ?? ""),
            quality_score: Number(payload.quality_score ?? 0),
            revision_count: Number(payload.revision_count ?? 0),
          });
        }
        break;
      }
      case "metrics":
        setMetrics(d as RunMetrics);
        break;
      case "run_completed":
        setBrief(asBrief(d.brief));
        setRaw(d.brief ?? null);
        setInterruptInfo(null);
        setHitlMode(null);
        if (threadId) void refreshCheckpoints(threadId);
        break;
      case "error":
        setInterruptInfo(null);
        setHitlMode(null);
        break;
    }
  };

  const run = () => {
    if (!topic.trim() || !model) return;
    setThreadId(null);
    setCheckpoints([]);
    setInterruptInfo(null);
    void stream.start(
      "/api/langgraph/runs",
      {
        topic: topic.trim(),
        model,
        enable_hitl: enableHitl,
        max_revisions: maxRevisions,
      },
      handleEvent,
    );
  };

  const submitResume = () => {
    if (!threadId || !hitlMode) return;
    const body: Record<string, unknown> = { action: hitlMode };
    if (hitlMode === "revise") body.feedback = feedback || "Please revise the draft.";
    if (hitlMode === "edit") {
      try {
        const parsed = JSON.parse(editJson);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          throw new Error("edited brief must be a JSON object");
        }
        body.edited_brief = parsed;
      } catch (e) {
        setEditError(e instanceof Error ? e.message : "Invalid JSON");
        return;
      }
    }
    setEditError("");
    void stream.start(
      `/api/langgraph/runs/${encodeURIComponent(threadId)}/resume`,
      body,
      handleEvent,
      { append: true },
    );
    setHitlMode(null);
    setFeedback("");
  };

  const replay = (cp: CheckpointItem) => {
    if (!threadId || stream.running) return;
    setReplaying(cp.checkpoint_id);
    void stream
      .start(
        `/api/langgraph/runs/${encodeURIComponent(threadId)}/replay`,
        { checkpoint_id: cp.checkpoint_id, model: model || undefined },
        handleEvent,
        { append: true },
      )
      .finally(() => setReplaying(null));
  };

  // Diagram state derived from the event stream.
  const { activeNode, completedNodes } = useMemo(() => {
    let active: string | null = null;
    const done = new Set<string>();
    for (const ev of stream.events) {
      const node = ev.data?.node;
      if (typeof node !== "string") continue;
      if (ev.event_type === "step_started") active = node;
      else if (ev.event_type === "step_completed") {
        done.add(node);
        if (active === node) active = null;
      }
    }
    return { activeNode: active, completedNodes: done };
  }, [stream.events]);

  const waitingForHuman = interruptInfo !== null;
  const draftBrief = interruptInfo ? asBrief(interruptInfo.draft) : null;

  return (
    <div className="space-y-5">
      <SectionCard
        title="LangGraph Lab — Stateful graph with human-in-the-loop"
        icon={<Workflow className="h-4 w-4 text-emerald-400" />}
        right={
          <div className="flex items-center gap-2">
            <button
              onClick={run}
              disabled={stream.running || !topic.trim() || !model}
              className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Play className="h-3.5 w-3.5" /> Run Graph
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
        <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
          <div className="space-y-3">
            <textarea
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              rows={2}
              placeholder="Topic for the LangGraph research pipeline…"
              className="w-full rounded-md border border-slate-700 bg-slate-950/60 px-3 py-2 text-sm text-slate-200 placeholder:text-slate-600 focus:border-emerald-500 focus:outline-none"
            />
            <PresetChips presets={presets} disabled={stream.running} onSelect={(p) => setTopic(p.topic)} />
          </div>
          <div className="space-y-3">
            <ModelSelector models={models} value={model} onChange={setModel} label="Model" />
            <div className="grid grid-cols-2 gap-3">
              <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-300">
                <input
                  type="checkbox"
                  checked={enableHitl}
                  onChange={(e) => setEnableHitl(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-600 bg-slate-900 accent-emerald-500"
                />
                Human approval
              </label>
              <div>
                <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
                  Max revisions
                </label>
                <select
                  value={maxRevisions}
                  onChange={(e) => setMaxRevisions(Number(e.target.value))}
                  className="w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-200 focus:border-emerald-500 focus:outline-none"
                >
                  {[0, 1, 2, 3].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            {threadId && (
              <p className="truncate font-mono text-[11px] text-slate-500" title={threadId}>
                thread: {threadId}
              </p>
            )}
          </div>
        </div>
      </SectionCard>

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <div className="space-y-4">
          <LangGraphDiagram
            activeNode={activeNode}
            completedNodes={completedNodes}
            waitingForHuman={waitingForHuman}
          />
          {graphDef && (
            <p className="px-1 text-[11px] text-slate-600">
              Graph: {graphDef.nodes.length} nodes · {graphDef.edges.length} edges
              (fetched from /api/langgraph/graph)
            </p>
          )}
          <MetricsBadgeRow metrics={metrics} />
        </div>

        <div className="space-y-4">
          {/* HITL approval panel */}
          {interruptInfo && (
            <div className="rounded-xl border border-amber-500/50 bg-amber-500/5 p-4">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="flex items-center gap-2 text-sm font-bold text-amber-300">
                  <CheckCircle2 className="h-4 w-4" /> Human Approval Required
                </h3>
                <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-200">
                  score {interruptInfo.quality_score}/10 · rev {interruptInfo.revision_count}
                </span>
              </div>
              {draftBrief?.title && (
                <p className="mb-1 text-sm font-semibold text-slate-200">
                  {draftBrief.title}
                </p>
              )}
              {draftBrief?.executive_summary && (
                <p className="mb-2 line-clamp-3 text-xs leading-relaxed text-slate-400">
                  {draftBrief.executive_summary}
                </p>
              )}
              {interruptInfo.critique && (
                <p className="mb-3 rounded border border-slate-800 bg-slate-950/60 p-2 text-xs text-slate-400">
                  <span className="font-semibold text-slate-500">Critique: </span>
                  {interruptInfo.critique}
                </p>
              )}

              {hitlMode === null ? (
                <div className="grid grid-cols-3 gap-2">
                  <button
                    onClick={() => setHitlMode("approve")}
                    className="inline-flex items-center justify-center gap-1 rounded-md bg-emerald-600 px-2 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500"
                  >
                    <ThumbsUp className="h-3.5 w-3.5" /> Approve
                  </button>
                  <button
                    onClick={() => {
                      setHitlMode("edit");
                      setEditJson(JSON.stringify(interruptInfo.draft, null, 2));
                      setEditError("");
                    }}
                    className="inline-flex items-center justify-center gap-1 rounded-md border border-sky-500/50 bg-sky-500/10 px-2 py-2 text-xs font-semibold text-sky-300 transition hover:bg-sky-500/20"
                  >
                    <Pencil className="h-3.5 w-3.5" /> Edit
                  </button>
                  <button
                    onClick={() => setHitlMode("revise")}
                    className="inline-flex items-center justify-center gap-1 rounded-md border border-amber-500/50 bg-amber-500/10 px-2 py-2 text-xs font-semibold text-amber-300 transition hover:bg-amber-500/20"
                  >
                    <RotateCcw className="h-3.5 w-3.5" /> Revise
                  </button>
                </div>
              ) : hitlMode === "approve" ? (
                <div className="flex gap-2">
                  <button
                    onClick={submitResume}
                    className="flex-1 rounded-md bg-emerald-600 px-2 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    Approve & Finalize
                  </button>
                  <button
                    onClick={() => setHitlMode(null)}
                    className="rounded-md border border-slate-700 px-3 py-1.5 text-xs text-slate-400 hover:text-slate-200"
                  >
                    Cancel
                  </button>
                </div>
              ) : hitlMode === "edit" ? (
                <div className="space-y-2">
                  <textarea
                    value={editJson}
                    onChange={(e) => setEditJson(e.target.value)}
                    rows={10}
                    className="scroll-slim w-full rounded-md border border-slate-700 bg-slate-950/80 p-2 font-mono text-[11px] text-slate-300 focus:border-sky-500 focus:outline-none"
                  />
                  {editError && <p className="text-xs text-red-400">{editError}</p>}
                  <div className="flex gap-2">
                    <button
                      onClick={submitResume}
                      className="flex-1 rounded-md bg-sky-600 px-2 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
                    >
                      Save & Finalize
                    </button>
                    <button
                      onClick={() => setHitlMode(null)}
                      className="rounded-md border border-slate-700 px-3 py-1.5 text-xs text-slate-400 hover:text-slate-200"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  <textarea
                    value={feedback}
                    onChange={(e) => setFeedback(e.target.value)}
                    rows={3}
                    placeholder="Feedback for the next draft revision…"
                    className="w-full rounded-md border border-slate-700 bg-slate-950/60 px-2.5 py-2 text-xs text-slate-200 placeholder:text-slate-600 focus:border-amber-500 focus:outline-none"
                  />
                  <div className="flex gap-2">
                    <button
                      onClick={submitResume}
                      className="flex-1 rounded-md bg-amber-600 px-2 py-1.5 text-xs font-semibold text-white hover:bg-amber-500"
                    >
                      Send Revision
                    </button>
                    <button
                      onClick={() => setHitlMode(null)}
                      className="rounded-md border border-slate-700 px-3 py-1.5 text-xs text-slate-400 hover:text-slate-200"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Checkpoint history / time travel */}
          <SectionCard
            title="Checkpoint History"
            icon={<History className="h-4 w-4 text-emerald-400" />}
            right={
              threadId ? (
                <button
                  onClick={() => void refreshCheckpoints(threadId)}
                  disabled={cpLoading}
                  className="text-[11px] text-slate-500 hover:text-emerald-300 disabled:opacity-40"
                >
                  {cpLoading ? "loading…" : "refresh"}
                </button>
              ) : undefined
            }
            bodyClassName="max-h-80 overflow-y-auto scroll-slim p-2"
          >
            {!threadId && (
              <p className="px-2 py-4 text-center text-xs text-slate-600">
                Run the graph to persist SQLite checkpoints.
              </p>
            )}
            {threadId && checkpoints.length === 0 && !cpLoading && (
              <p className="px-2 py-4 text-center text-xs text-slate-600">
                No checkpoints yet for this thread.
              </p>
            )}
            {checkpoints.map((cp, i) => (
              <div
                key={cp.checkpoint_id || i}
                className="mb-1.5 flex items-center gap-2 rounded-md border border-slate-800 bg-slate-950/50 px-2.5 py-2"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 font-mono text-[10px] text-slate-500">
                    <span>step {cp.step}</span>
                    <span className="truncate" title={cp.checkpoint_id}>
                      {cp.checkpoint_id.slice(0, 13)}…
                    </span>
                  </div>
                  <div className="mt-0.5 truncate text-[11px] text-slate-400">
                    next: {cp.next.length ? cp.next.join(", ") : "∅ done"}
                    {typeof cp.values?.quality_score === "number" &&
                      ` · score ${cp.values.quality_score}`}
                  </div>
                </div>
                <button
                  onClick={() => replay(cp)}
                  disabled={stream.running || replaying === cp.checkpoint_id}
                  title="Replay graph from this checkpoint"
                  className="inline-flex shrink-0 items-center gap-1 rounded border border-emerald-600/50 bg-emerald-500/10 px-2 py-1 text-[10px] font-semibold text-emerald-300 transition hover:bg-emerald-500/20 disabled:opacity-40"
                >
                  <RotateCcw className="h-3 w-3" />
                  {replaying === cp.checkpoint_id ? "…" : "Replay"}
                </button>
              </div>
            ))}
          </SectionCard>
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-[380px_1fr]">
        <EventTraceTimeline
          events={stream.events}
          title="Graph Trace"
          maxHeightClass="max-h-[480px]"
        />
        <div className="space-y-4">
          {brief ? (
            <ExecutiveBriefCard
              brief={brief}
              raw={raw}
              topic={topic.trim() || undefined}
              models={models}
            />
          ) : (
            <div className="rounded-lg border border-dashed border-slate-800 p-8 text-center text-sm text-slate-600">
              {stream.running
                ? "Graph is running — the brief will render here."
                : "Run the graph to produce an executive brief."}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
