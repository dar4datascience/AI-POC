import { useMemo, useState } from "react";
import { Bot, Play, Square, Users, Wrench } from "lucide-react";
import { ExecutiveBriefCard } from "../components/ExecutiveBriefCard";
import { EventTraceTimeline } from "../components/EventTraceTimeline";
import { MetricsBadgeRow } from "../components/MetricsBadgeRow";
import { ModelSelector } from "../components/ModelSelector";
import { PresetChips } from "../components/PresetChips";
import { SectionCard } from "../components/SectionCard";
import { asBrief } from "../lib/api";
import { useRunStream } from "../lib/useRunStream";
import type {
  ArenaPreset,
  ExecutiveBrief,
  OpenRouterModel,
  RunMetrics,
  StreamEvent,
} from "../types/api";

interface FlowStage {
  key: string;
  label: string;
  aliases?: string[];
}

const FLOW_STAGES: FlowStage[] = [
  { key: "scope_topic", label: "Scope Topic" },
  { key: "run_research_crew", label: "Research Crew" },
  { key: "evaluate_brief", label: "Evaluate Brief" },
  {
    key: "finalize_or_polish",
    label: "Finalize / Polish",
    aliases: ["finalize", "polish"],
  },
];

const AGENTS = [
  {
    role: "Web Researcher",
    task: "task_1",
    tools: ["web_search", "wikipedia_lookup", "fetch_url_excerpt"],
    blurb: "Gathers credible sources and raw facts.",
  },
  {
    role: "Fact Analyst",
    task: "task_2",
    tools: ["verify_citations", "calculate_metrics"],
    blurb: "Verifies claims and computes metrics.",
  },
  {
    role: "Executive Brief Writer",
    task: "task_3",
    tools: ["output_pydantic: ExecutiveBrief"],
    blurb: "Synthesizes the final structured brief.",
  },
];

interface Props {
  models: OpenRouterModel[];
  presets: ArenaPreset[];
  defaultModel: string;
}

export function CrewAILabPage({ models, presets, defaultModel }: Props) {
  const [topic, setTopic] = useState("");
  const [model, setModel] = useState(defaultModel);
  const [process, setProcess] = useState<"sequential" | "hierarchical">("sequential");
  const [allowDelegation, setAllowDelegation] = useState(false);
  const [temperature, setTemperature] = useState(0.2);
  const [brief, setBrief] = useState<ExecutiveBrief | null>(null);
  const [raw, setRaw] = useState<unknown>(null);
  const [metrics, setMetrics] = useState<RunMetrics | null>(null);

  const stream = useRunStream();

  const handleEvent = (ev: StreamEvent) => {
    if (ev.event_type === "metrics") setMetrics(ev.data as RunMetrics);
    if (ev.event_type === "run_completed") {
      setBrief(asBrief(ev.data.brief));
      setRaw(ev.data.raw_pydantic ?? ev.data.raw ?? null);
    }
    if (ev.event_type === "run_started") {
      setBrief(null);
      setRaw(null);
      setMetrics(null);
    }
  };

  const run = () => {
    if (!topic.trim() || !model) return;
    setBrief(null);
    setRaw(null);
    setMetrics(null);
    void stream.start(
      "/api/crewai/run",
      {
        topic: topic.trim(),
        model,
        process,
        allow_delegation: allowDelegation,
        temperature,
      },
      handleEvent,
    );
  };

  // Derive live Flow-stage + active-agent state from the event stream.
  const { activeStage, doneStages, activeTask } = useMemo(() => {
    let activeStage: string | null = null;
    const doneStages = new Set<string>();
    let activeTask: string | null = null;
    for (const ev of stream.events) {
      if (ev.event_type === "step_started") {
        if (typeof ev.data.stage === "string") activeStage = ev.data.stage;
        if (typeof ev.data.step === "string") activeTask = ev.data.step;
      } else if (ev.event_type === "step_completed") {
        if (typeof ev.data.stage === "string") {
          doneStages.add(ev.data.stage);
          if (activeStage === ev.data.stage) activeStage = null;
        }
      }
    }
    return { activeStage, doneStages, activeTask };
  }, [stream.events]);

  const stageState = (stage: FlowStage) => {
    const aliases = stage.aliases ?? [stage.key];
    const isActive = activeStage !== null && aliases.includes(activeStage);
    const isDone = aliases.some((a) => doneStages.has(a));
    return { isActive, isDone };
  };

  return (
    <div className="space-y-5">
      <SectionCard
        title="CrewAI Lab — Flow-orchestrated research crew"
        icon={<Users className="h-4 w-4 text-orange-400" />}
        right={
          <div className="flex items-center gap-2">
            <button
              onClick={run}
              disabled={stream.running || !topic.trim() || !model}
              className="inline-flex items-center gap-1.5 rounded-md bg-orange-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Play className="h-3.5 w-3.5" /> Run Crew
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
        <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
          <div className="space-y-3">
            <textarea
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              rows={3}
              placeholder="Research topic for the crew…"
              className="w-full rounded-md border border-slate-700 bg-slate-950/60 px-3 py-2 text-sm text-slate-200 placeholder:text-slate-600 focus:border-orange-500 focus:outline-none"
            />
            <PresetChips presets={presets} disabled={stream.running} onSelect={(p) => setTopic(p.topic)} />
          </div>
          <div className="space-y-3">
            <ModelSelector models={models} value={model} onChange={setModel} label="Model" />
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
                  Process
                </label>
                <select
                  value={process}
                  onChange={(e) => setProcess(e.target.value as typeof process)}
                  className="w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-200 focus:border-orange-500 focus:outline-none"
                >
                  <option value="sequential">Sequential</option>
                  <option value="hierarchical">Hierarchical</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
                  Temperature
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={temperature}
                    onChange={(e) => setTemperature(Number(e.target.value))}
                    className="w-full accent-orange-500"
                  />
                  <span className="w-8 text-right font-mono text-xs text-slate-400">
                    {temperature.toFixed(2)}
                  </span>
                </div>
              </div>
            </div>
            <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={allowDelegation}
                onChange={(e) => setAllowDelegation(e.target.checked)}
                className="h-4 w-4 rounded border-slate-600 bg-slate-900 accent-orange-500"
              />
              Allow delegation {process === "hierarchical" ? "(manager can re-assign)" : "(agents may hand off)"}
            </label>
          </div>
        </div>
      </SectionCard>

      {/* Flow stage bar */}
      <SectionCard title="Flow Stages" icon={<Bot className="h-4 w-4 text-orange-400" />}>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-stretch">
          {FLOW_STAGES.map((stage, i) => {
            const { isActive, isDone } = stageState(stage);
            return (
              <div key={stage.key} className="flex flex-1 items-center gap-2">
                <div
                  className={`flex-1 rounded-lg border px-3 py-2 text-center text-xs font-medium transition ${
                    isActive
                      ? "border-orange-400 bg-orange-500/15 text-orange-200 animate-pulse"
                      : isDone
                        ? "border-emerald-600/50 bg-emerald-500/10 text-emerald-300"
                        : "border-slate-800 bg-slate-950/50 text-slate-500"
                  }`}
                >
                  <span className="mr-1.5 font-mono text-[10px] text-slate-600">
                    {i + 1}
                  </span>
                  {stage.label}
                </div>
                {i < FLOW_STAGES.length - 1 && (
                  <span className="hidden text-slate-600 sm:inline">→</span>
                )}
              </div>
            );
          })}
        </div>
      </SectionCard>

      {/* Agent role cards */}
      <div className="grid gap-3 md:grid-cols-3">
        {AGENTS.map((agent) => {
          const isActive = activeTask === agent.task;
          return (
            <div
              key={agent.role}
              className={`rounded-lg border p-3 transition ${
                isActive
                  ? "border-orange-400/70 bg-orange-500/10"
                  : "border-slate-800 bg-slate-900/50"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className={`text-sm font-semibold ${isActive ? "text-orange-200" : "text-slate-200"}`}>
                  {agent.role}
                </span>
                <span className="font-mono text-[10px] text-slate-600">{agent.task}</span>
              </div>
              <p className="mt-1 text-xs text-slate-500">{agent.blurb}</p>
              <div className="mt-2 flex flex-wrap gap-1">
                {agent.tools.map((t) => (
                  <span
                    key={t}
                    className="inline-flex items-center gap-1 rounded border border-slate-700/70 bg-slate-950/60 px-1.5 py-0.5 font-mono text-[10px] text-slate-400"
                  >
                    <Wrench className="h-2.5 w-2.5 text-orange-400/70" />
                    {t}
                  </span>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid gap-4 xl:grid-cols-[380px_1fr]">
        <EventTraceTimeline
          events={stream.events}
          title="Crew Trace"
          maxHeightClass="max-h-[560px]"
        />
        <div className="space-y-4">
          <MetricsBadgeRow metrics={metrics} />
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
                ? "Crew is working — the brief will render here."
                : "Run the crew to produce an executive brief."}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
