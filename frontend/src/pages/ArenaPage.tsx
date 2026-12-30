import { useMemo, useState } from "react";
import { GitCompareArrows, Play, Square, Swords } from "lucide-react";
import { ExecutiveBriefCard } from "../components/ExecutiveBriefCard";
import { EventTraceTimeline, FRAMEWORK_STYLES } from "../components/EventTraceTimeline";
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

type ColumnFramework = "crewai" | "langgraph" | "adk";
const COLUMN_FRAMEWORKS: ColumnFramework[] = ["crewai", "langgraph", "adk"];

interface ColumnState {
  status: "idle" | "running" | "done" | "error";
  metrics: RunMetrics | null;
  brief: ExecutiveBrief | null;
  raw: unknown;
  finalResponse: string;
  errorMessage: string;
}

const FRESH: ColumnState = {
  status: "idle",
  metrics: null,
  brief: null,
  raw: null,
  finalResponse: "",
  errorMessage: "",
};

const STATUS_STYLE: Record<ColumnState["status"], string> = {
  idle: "border-slate-600 bg-slate-800 text-slate-400",
  running: "border-emerald-500/50 bg-emerald-500/10 text-emerald-300 animate-pulse",
  done: "border-emerald-600/60 bg-emerald-600/10 text-emerald-300",
  error: "border-red-500/50 bg-red-500/10 text-red-300",
};

function StatusPill({ status }: { status: ColumnState["status"] }) {
  return (
    <span
      className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${STATUS_STYLE[status]}`}
    >
      {status}
    </span>
  );
}

function confidenceOf(c: ColumnState): number | null {
  return c.brief ? c.brief.confidence_score : null;
}

interface Props {
  models: OpenRouterModel[];
  presets: ArenaPreset[];
  defaultModel: string;
}

export function ArenaPage({ models, presets, defaultModel }: Props) {
  const [topic, setTopic] = useState("");
  const [model, setModel] = useState(defaultModel);
  const [selected, setSelected] = useState<Set<ColumnFramework>>(
    new Set(COLUMN_FRAMEWORKS),
  );
  const [parallel, setParallel] = useState(true);
  const [columns, setColumns] = useState<Record<ColumnFramework, ColumnState>>({
    crewai: FRESH,
    langgraph: FRESH,
    adk: FRESH,
  });

  const stream = useRunStream();
  const running = stream.running;

  const handleEvent = (ev: StreamEvent) => {
    const fw = ev.framework as ColumnFramework;
    if (!COLUMN_FRAMEWORKS.includes(fw)) return;
    setColumns((prev) => {
      const cur = prev[fw];
      let next: ColumnState = cur;
      switch (ev.event_type) {
        case "run_started":
          next = { ...cur, status: "running", errorMessage: "" };
          break;
        case "metrics":
          next = { ...cur, metrics: ev.data as RunMetrics };
          break;
        case "run_completed":
          next = {
            ...cur,
            status: "done",
            brief: asBrief(ev.data.brief),
            raw: ev.data.raw_pydantic ?? ev.data.raw ?? null,
            finalResponse: String(ev.data.final_response ?? ""),
          };
          break;
        case "error":
          next = {
            ...cur,
            status: "error",
            errorMessage: String(ev.data.message ?? "unknown error"),
          };
          break;
      }
      return next === cur ? prev : { ...prev, [fw]: next };
    });
  };

  const frameworks = useMemo(() => [...selected], [selected]);

  const run = () => {
    if (!topic.trim() || frameworks.length === 0 || !model) return;
    setColumns({ crewai: FRESH, langgraph: FRESH, adk: FRESH });
    void stream.start(
      "/api/arena/run",
      {
        topic: topic.trim(),
        model,
        frameworks,
        parallel,
      },
      handleEvent,
    );
  };

  const toggleFramework = (fw: ColumnFramework) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(fw)) {
        if (next.size > 1) next.delete(fw);
      } else {
        next.add(fw);
      }
      return next;
    });
  };

  const comparisonRows = COLUMN_FRAMEWORKS.filter(
    (fw) => selected.has(fw) && (columns[fw].metrics || columns[fw].brief),
  );

  return (
    <div className="space-y-5">
      <SectionCard
        title="Arena Configuration"
        icon={<Swords className="h-4 w-4 text-indigo-400" />}
        right={
          <div className="flex items-center gap-2">
            <button
              onClick={run}
              disabled={running || !topic.trim() || frameworks.length === 0 || !model}
              className="inline-flex items-center gap-1.5 rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Play className="h-3.5 w-3.5" /> Run Arena
            </button>
            <button
              onClick={stream.stop}
              disabled={!running}
              className="inline-flex items-center gap-1.5 rounded-md border border-red-500/50 bg-red-500/10 px-3 py-1.5 text-xs font-semibold text-red-300 transition hover:bg-red-500/20 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Square className="h-3.5 w-3.5" /> Stop
            </button>
          </div>
        }
      >
        <div className="grid gap-4 lg:grid-cols-[1fr_280px]">
          <div className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
                Research topic
              </label>
              <textarea
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                rows={3}
                placeholder="e.g. Analyze the economics of agentic AI adoption…"
                className="w-full rounded-md border border-slate-700 bg-slate-950/60 px-3 py-2 text-sm text-slate-200 placeholder:text-slate-600 focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <PresetChips
              presets={presets}
              disabled={running}
              onSelect={(p) => setTopic(p.topic)}
            />
          </div>
          <div className="space-y-3">
            <ModelSelector
              models={models}
              value={model}
              onChange={setModel}
              label="Model (all frameworks)"
            />
            <div>
              <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
                Frameworks
              </span>
              <div className="flex flex-wrap gap-2">
                {COLUMN_FRAMEWORKS.map((fw) => {
                  const style = FRAMEWORK_STYLES[fw];
                  const active = selected.has(fw);
                  return (
                    <button
                      key={fw}
                      type="button"
                      onClick={() => toggleFramework(fw)}
                      disabled={running}
                      className={`rounded-md border px-2.5 py-1.5 text-xs font-medium transition disabled:opacity-50 ${
                        active
                          ? `${style.border} ${style.bg} ${style.text}`
                          : "border-slate-700 bg-slate-900 text-slate-500 hover:text-slate-300"
                      }`}
                    >
                      {style.label}
                    </button>
                  );
                })}
              </div>
            </div>
            <div>
              <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
                Execution
              </span>
              <div className="flex overflow-hidden rounded-md border border-slate-700">
                {([true, false] as const).map((p) => (
                  <button
                    key={String(p)}
                    type="button"
                    onClick={() => setParallel(p)}
                    disabled={running}
                    className={`flex-1 px-2 py-1.5 text-xs font-medium transition disabled:opacity-50 ${
                      parallel === p
                        ? "bg-indigo-600/80 text-white"
                        : "bg-slate-900 text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {p ? "Parallel" : "Sequential"}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </SectionCard>

      <div
        className={`grid gap-4 ${
          frameworks.length === 1
            ? "xl:grid-cols-1"
            : frameworks.length === 2
              ? "xl:grid-cols-2"
              : "xl:grid-cols-3"
        }`}
      >
        {frameworks.map((fw) => {
          const col = columns[fw];
          const style = FRAMEWORK_STYLES[fw];
          return (
            <div
              key={fw}
              className={`flex min-w-0 flex-col gap-3 rounded-xl border ${style.border} bg-slate-900/40 p-3`}
            >
              <div className="flex items-center justify-between">
                <span className={`text-sm font-bold ${style.text}`}>
                  {style.label}
                </span>
                <StatusPill status={col.status} />
              </div>
              <MetricsBadgeRow metrics={col.metrics} />
              {col.errorMessage && (
                <p className="rounded border border-red-500/30 bg-red-500/10 px-2 py-1.5 text-xs text-red-300">
                  {col.errorMessage}
                </p>
              )}
              <EventTraceTimeline
                events={stream.events}
                framework={fw}
                title={`${style.label} Trace`}
                maxHeightClass="max-h-72"
              />
              {col.brief ? (
                <ExecutiveBriefCard
                  brief={col.brief}
                  raw={col.raw}
                  topic={topic.trim() || undefined}
                  models={models}
                />
              ) : col.finalResponse ? (
                <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                    Final Response
                  </h4>
                  <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-300">
                    {col.finalResponse}
                  </p>
                </div>
              ) : (
                <div className="rounded-lg border border-dashed border-slate-800 p-6 text-center text-xs text-slate-600">
                  {col.status === "running"
                    ? "Running…"
                    : "Brief / response will appear here."}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {comparisonRows.length > 0 && (
        <SectionCard
          title="Comparison Metrics"
          icon={<GitCompareArrows className="h-4 w-4 text-indigo-400" />}
        >
          <div className="scroll-slim overflow-x-auto">
            <table className="w-full min-w-[560px] text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="py-2 pr-4 font-medium">Framework</th>
                  <th className="py-2 pr-4 font-medium">Latency</th>
                  <th className="py-2 pr-4 font-medium">Total Tokens</th>
                  <th className="py-2 pr-4 font-medium">Est. Cost</th>
                  <th className="py-2 pr-4 font-medium">Tool Calls</th>
                  <th className="py-2 font-medium">Confidence</th>
                </tr>
              </thead>
              <tbody>
                {comparisonRows.map((fw) => {
                  const col = columns[fw];
                  const m = col.metrics;
                  const conf = confidenceOf(col);
                  return (
                    <tr key={fw} className="border-b border-slate-800/60 last:border-0">
                      <td className={`py-2 pr-4 font-semibold ${FRAMEWORK_STYLES[fw].text}`}>
                        {FRAMEWORK_STYLES[fw].label}
                      </td>
                      <td className="py-2 pr-4 font-mono text-slate-300">
                        {m?.latency_ms != null
                          ? m.latency_ms >= 1000
                            ? `${(m.latency_ms / 1000).toFixed(2)}s`
                            : `${m.latency_ms}ms`
                          : "—"}
                      </td>
                      <td className="py-2 pr-4 font-mono text-slate-300">
                        {m?.total_tokens ?? "—"}
                      </td>
                      <td className="py-2 pr-4 font-mono text-slate-300">
                        {m?.estimated_cost_usd != null
                          ? `$${m.estimated_cost_usd.toFixed(5)}`
                          : "—"}
                      </td>
                      <td className="py-2 pr-4 font-mono text-slate-300">
                        {m?.tool_calls_count ?? "—"}
                      </td>
                      <td className="py-2 font-mono text-slate-300">
                        {conf != null ? `${(conf * 100).toFixed(0)}%` : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </SectionCard>
      )}
    </div>
  );
}
