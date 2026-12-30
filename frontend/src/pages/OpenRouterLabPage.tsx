import { useMemo, useState } from "react";
import {
  ArrowRight,
  Check,
  Play,
  Search,
  Square,
  X,
  Zap,
} from "lucide-react";
import { MetricsBadgeRow } from "../components/MetricsBadgeRow";
import { SectionCard } from "../components/SectionCard";
import { useRunStream } from "../lib/useRunStream";
import type {
  ArenaPreset,
  OpenRouterModel,
  RunMetrics,
  StreamEvent,
} from "../types/api";

/* ------------------------------------------------------------------ */
/* Shared bits                                                         */
/* ------------------------------------------------------------------ */

function PromptBox({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
}) {
  return (
    <textarea
      value={value}
      onChange={(e) => onChange(e.target.value)}
      rows={3}
      placeholder={placeholder}
      className="w-full rounded-md border border-slate-700 bg-slate-950/60 px-3 py-2 text-sm text-slate-200 placeholder:text-slate-600 focus:border-violet-500 focus:outline-none"
    />
  );
}

function SliderField({
  label,
  value,
  min,
  max,
  step,
  onChange,
  format,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
  format: (v: number) => string;
}) {
  return (
    <div>
      <div className="mb-1 flex items-center justify-between">
        <label className="text-xs font-medium uppercase tracking-wide text-slate-400">
          {label}
        </label>
        <span className="font-mono text-xs text-slate-400">{format(value)}</span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-violet-500"
      />
    </div>
  );
}

function RunButtons({
  running,
  disabled,
  onRun,
  onStop,
  runLabel,
}: {
  running: boolean;
  disabled: boolean;
  onRun: () => void;
  onStop: () => void;
  runLabel: string;
}) {
  return (
    <div className="flex items-center gap-2">
      <button
        onClick={onRun}
        disabled={running || disabled}
        className="inline-flex items-center gap-1.5 rounded-md bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-40"
      >
        <Play className="h-3.5 w-3.5" /> {runLabel}
      </button>
      <button
        onClick={onStop}
        disabled={!running}
        className="inline-flex items-center gap-1.5 rounded-md border border-red-500/50 bg-red-500/10 px-3 py-1.5 text-xs font-semibold text-red-300 transition hover:bg-red-500/20 disabled:cursor-not-allowed disabled:opacity-40"
      >
        <Square className="h-3.5 w-3.5" /> Stop
      </button>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Multi-model picker                                                  */
/* ------------------------------------------------------------------ */

function ModelMultiPicker({
  models,
  selected,
  onChange,
  max = 3,
}: {
  models: OpenRouterModel[];
  selected: string[];
  onChange: (ids: string[]) => void;
  max?: number;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? models.filter(
          (m) =>
            m.id.toLowerCase().includes(q) ||
            m.name.toLowerCase().includes(q) ||
            m.provider.toLowerCase().includes(q),
        )
      : models;
    return list.slice(0, 150);
  }, [models, query]);

  const toggle = (id: string) => {
    if (selected.includes(id)) {
      onChange(selected.filter((s) => s !== id));
    } else if (selected.length < max) {
      onChange([...selected, id]);
    }
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between rounded-md border border-slate-700 bg-slate-900 px-2.5 py-2 text-left text-sm text-slate-300 hover:border-violet-600"
      >
        <span className="truncate">
          {selected.length === 0
            ? "Select models…"
            : `${selected.length}/${max} selected`}
        </span>
        <span className="text-slate-500">▾</span>
      </button>
      {selected.length > 0 && (
        <div className="mt-1.5 flex flex-wrap gap-1">
          {selected.map((id) => (
            <span
              key={id}
              className="inline-flex items-center gap-1 rounded-full border border-violet-500/40 bg-violet-500/10 px-2 py-0.5 font-mono text-[10px] text-violet-300"
            >
              {id}
              <button onClick={() => toggle(id)} aria-label={`Remove ${id}`}>
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      )}
      {open && (
        <div className="absolute z-30 mt-1 w-full rounded-md border border-slate-700 bg-slate-900 shadow-xl">
          <div className="relative border-b border-slate-800 p-1.5">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
            <input
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter models…"
              className="w-full rounded bg-slate-950 py-1.5 pl-8 pr-2 text-xs text-slate-200 placeholder:text-slate-600 focus:outline-none"
            />
          </div>
          <ul className="scroll-slim max-h-64 overflow-y-auto p-1">
            {filtered.map((m) => {
              const checked = selected.includes(m.id);
              const disabled = !checked && selected.length >= max;
              return (
                <li key={m.id}>
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => toggle(m.id)}
                    className={`flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-xs transition disabled:opacity-40 ${
                      checked
                        ? "bg-violet-500/15 text-violet-200"
                        : "text-slate-300 hover:bg-slate-800"
                    }`}
                  >
                    <span
                      className={`flex h-4 w-4 items-center justify-center rounded border ${
                        checked
                          ? "border-violet-400 bg-violet-500"
                          : "border-slate-600"
                      }`}
                    >
                      {checked && <Check className="h-3 w-3 text-white" />}
                    </span>
                    <span className="truncate">{m.name}</span>
                    <span className="ml-auto shrink-0 font-mono text-[10px] text-slate-500">
                      {m.id}
                    </span>
                  </button>
                </li>
              );
            })}
            {filtered.length === 0 && (
              <li className="px-2 py-3 text-center text-xs text-slate-600">
                No models match.
              </li>
            )}
          </ul>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* A/B Compare panel                                                   */
/* ------------------------------------------------------------------ */

interface ModelResult {
  status: "idle" | "running" | "done" | "error";
  content: string;
  metrics: RunMetrics | null;
  servedModel: string;
  error: string;
}

const FRESH_RESULT: ModelResult = {
  status: "idle",
  content: "",
  metrics: null,
  servedModel: "",
  error: "",
};

function ComparePanel({ models }: { models: OpenRouterModel[] }) {
  const [selected, setSelected] = useState<string[]>([]);
  const [prompt, setPrompt] = useState("");
  const [temperature, setTemperature] = useState(0.3);
  const [maxTokens, setMaxTokens] = useState(800);
  const [results, setResults] = useState<Record<string, ModelResult>>({});

  const stream = useRunStream();

  const modelKey = (d: Record<string, any>) =>
    String(d.model ?? d.model_requested ?? "");

  const handleEvent = (ev: StreamEvent) => {
    const d = ev.data ?? {};
    if (ev.event_type === "run_completed") {
      const res = (d.results ?? {}) as Record<
        string,
        { content?: string; metrics?: RunMetrics }
      >;
      for (const [m, r] of Object.entries(res)) {
        setResults((prev) => ({
          ...prev,
          [m]: {
            ...(prev[m] ?? FRESH_RESULT),
            status: prev[m]?.status === "error" ? "error" : "done",
            content: r.content ?? prev[m]?.content ?? "",
            metrics: r.metrics ?? prev[m]?.metrics ?? null,
            servedModel: r.metrics?.model_served ?? prev[m]?.servedModel ?? "",
          },
        }));
      }
      return;
    }
    const key = modelKey(d);
    if (!key) return;
    setResults((prev) => {
      const cur = prev[key] ?? FRESH_RESULT;
      let next: ModelResult = cur;
      switch (ev.event_type) {
        case "step_started":
          next = { ...cur, status: "running" };
          break;
        case "token":
          next = {
            ...cur,
            status: "running",
            content: cur.content + String(d.delta ?? ""),
          };
          break;
        case "metrics":
          next = {
            ...cur,
            metrics: d as RunMetrics,
            servedModel: String(d.model_served ?? cur.servedModel),
          };
          break;
        case "step_completed":
          next = {
            ...cur,
            status: "done",
            content: String(d.content ?? cur.content),
            servedModel: String(d.model_served ?? cur.servedModel),
          };
          break;
        case "error":
          next = { ...cur, status: "error", error: String(d.message ?? "error") };
          break;
      }
      return next === cur ? prev : { ...prev, [key]: next };
    });
  };

  const run = () => {
    if (!prompt.trim() || selected.length < 2) return;
    const fresh: Record<string, ModelResult> = {};
    for (const m of selected) fresh[m] = FRESH_RESULT;
    setResults(fresh);
    void stream.start(
      "/api/openrouter/compare",
      {
        prompt: prompt.trim(),
        models: selected,
        temperature,
        max_tokens: maxTokens,
      },
      handleEvent,
    );
  };

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="space-y-3">
          <PromptBox
            value={prompt}
            onChange={setPrompt}
            placeholder="Prompt to send to every selected model…"
          />
          <ModelMultiPicker
            models={models}
            selected={selected}
            onChange={setSelected}
            max={3}
          />
          {selected.length > 0 && selected.length < 2 && (
            <p className="text-xs text-amber-400">
              Select at least 2 models to compare.
            </p>
          )}
        </div>
        <div className="space-y-3">
          <SliderField
            label="Temperature"
            value={temperature}
            min={0}
            max={1.5}
            step={0.05}
            onChange={setTemperature}
            format={(v) => v.toFixed(2)}
          />
          <div>
            <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
              Max tokens
            </label>
            <input
              type="number"
              min={64}
              max={4000}
              step={64}
              value={maxTokens}
              onChange={(e) => setMaxTokens(Number(e.target.value) || 800)}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-sm text-slate-200 focus:border-violet-500 focus:outline-none"
            />
          </div>
          <RunButtons
            running={stream.running}
            disabled={!prompt.trim() || selected.length < 2}
            onRun={run}
            onStop={stream.stop}
            runLabel="Compare Models"
          />
        </div>
      </div>

      {selected.length > 0 && (
        <div
          className={`grid gap-3 ${
            selected.length === 2 ? "md:grid-cols-2" : "md:grid-cols-3"
          }`}
        >
          {selected.map((id) => {
            const r = results[id] ?? FRESH_RESULT;
            return (
              <div
                key={id}
                className="flex min-h-56 flex-col rounded-lg border border-slate-800 bg-slate-900/60"
              >
                <div className="flex items-center justify-between gap-2 border-b border-slate-800 px-3 py-2">
                  <span className="truncate font-mono text-[11px] font-semibold text-violet-300" title={id}>
                    {id}
                  </span>
                  <span
                    className={`shrink-0 rounded-full border px-2 py-0.5 text-[9px] font-semibold uppercase ${
                      r.status === "running"
                        ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-300 animate-pulse"
                        : r.status === "done"
                          ? "border-emerald-600/50 bg-emerald-600/10 text-emerald-300"
                          : r.status === "error"
                            ? "border-red-500/50 bg-red-500/10 text-red-300"
                            : "border-slate-700 bg-slate-800 text-slate-500"
                    }`}
                  >
                    {r.status}
                  </span>
                </div>
                <div className="border-b border-slate-800/70 px-3 py-1.5">
                  <MetricsBadgeRow metrics={r.metrics} />
                  {r.servedModel && r.servedModel !== id && (
                    <p className="mt-1 font-mono text-[10px] text-slate-500">
                      served as {r.servedModel}
                    </p>
                  )}
                </div>
                <div className="scroll-slim min-h-0 flex-1 overflow-y-auto p-3">
                  {r.error ? (
                    <p className="text-xs text-red-400">{r.error}</p>
                  ) : r.content ? (
                    <p
                      className={`whitespace-pre-wrap text-[13px] leading-relaxed text-slate-300 ${
                        r.status === "running" ? "live-caret" : ""
                      }`}
                    >
                      {r.content}
                    </p>
                  ) : (
                    <p className="text-xs text-slate-600">
                      {r.status === "running" ? "Waiting for first token…" : "—"}
                    </p>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Fallback chain panel                                                */
/* ------------------------------------------------------------------ */

function FallbackPanel({ models }: { models: OpenRouterModel[] }) {
  const [primary, setPrimary] = useState("");
  const [fallback1, setFallback1] = useState("");
  const [fallback2, setFallback2] = useState("");
  const [simulate, setSimulate] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [temperature, setTemperature] = useState(0.3);
  const [maxTokens, setMaxTokens] = useState(800);
  const [chain, setChain] = useState<string[]>([]);
  const [served, setServed] = useState("");
  const [failover, setFailover] = useState(false);
  const [content, setContent] = useState("");
  const [metrics, setMetrics] = useState<RunMetrics | null>(null);
  const [error, setError] = useState("");
  const [simulated, setSimulated] = useState(false);

  const stream = useRunStream();

  const handleEvent = (ev: StreamEvent) => {
    const d = ev.data ?? {};
    switch (ev.event_type) {
      case "run_started":
        setChain(Array.isArray(d.requested_chain) ? d.requested_chain.map(String) : []);
        setServed("");
        setFailover(false);
        setContent("");
        setMetrics(null);
        setError("");
        setSimulated(Boolean(d.simulate_primary_failure));
        break;
      case "step_completed":
        setServed(String(d.model_served ?? ""));
        setFailover(Boolean(d.failover_occurred));
        if (d.content) setContent(String(d.content));
        break;
      case "metrics":
        setMetrics(d as RunMetrics);
        break;
      case "run_completed":
        setServed(String(d.model_served ?? ""));
        setFailover(Boolean(d.failover_occurred));
        if (d.content) setContent(String(d.content));
        break;
      case "error":
        setError(String(d.message ?? "Request failed"));
        break;
    }
  };

  const orderedModels = [primary, fallback1, fallback2].filter(Boolean);

  const run = () => {
    if (!prompt.trim() || orderedModels.length === 0) return;
    setContent("");
    setServed("");
    setFailover(false);
    setMetrics(null);
    setError("");
    setSimulated(false);
    void stream.start(
      "/api/openrouter/fallback",
      {
        prompt: prompt.trim(),
        models: orderedModels,
        simulate_primary_failure: simulate,
        temperature,
        max_tokens: maxTokens,
      },
      handleEvent,
    );
  };

  const servedIndex = served ? chain.indexOf(served) : -1;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="space-y-3">
          <PromptBox
            value={prompt}
            onChange={setPrompt}
            placeholder="Prompt routed through the fallback chain…"
          />
          <div className="grid gap-2 sm:grid-cols-3">
            {(
              [
                ["Primary", primary, setPrimary, false],
                ["Fallback 1", fallback1, setFallback1, true],
                ["Fallback 2", fallback2, setFallback2, true],
              ] as const
            ).map(([label, value, setter, optional]) => (
              <div key={label}>
                <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
                  {label}
                  {optional && <span className="ml-1 text-slate-600">(opt)</span>}
                </label>
                <select
                  value={value}
                  onChange={(e) => setter(e.target.value)}
                  className="w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono text-[11px] text-slate-200 focus:border-violet-500 focus:outline-none"
                >
                  <option value="">—</option>
                  {models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.id}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
        </div>
        <div className="space-y-3">
          <label className="flex cursor-pointer items-center gap-2 rounded-md border border-amber-500/40 bg-amber-500/5 px-3 py-2 text-sm text-amber-200">
            <input
              type="checkbox"
              checked={simulate}
              onChange={(e) => setSimulate(e.target.checked)}
              className="h-4 w-4 rounded border-slate-600 bg-slate-900 accent-amber-500"
            />
            Simulate primary outage
          </label>
          <SliderField
            label="Temperature"
            value={temperature}
            min={0}
            max={1.5}
            step={0.05}
            onChange={setTemperature}
            format={(v) => v.toFixed(2)}
          />
          <div>
            <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
              Max tokens
            </label>
            <input
              type="number"
              min={64}
              max={4000}
              step={64}
              value={maxTokens}
              onChange={(e) => setMaxTokens(Number(e.target.value) || 800)}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-sm text-slate-200 focus:border-violet-500 focus:outline-none"
            />
          </div>
          <RunButtons
            running={stream.running}
            disabled={!prompt.trim() || orderedModels.length === 0}
            onRun={run}
            onStop={stream.stop}
            runLabel="Run Fallback"
          />
        </div>
      </div>

      {(chain.length > 0 || served) && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-4">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">
              Requested chain
            </span>
            {chain.map((m, i) => (
              <span key={`${m}-${i}`} className="flex items-center gap-2">
                {i > 0 && <ArrowRight className="h-3.5 w-3.5 text-slate-600" />}
                <span
                  className={`rounded-md border px-2 py-1 font-mono text-[11px] ${
                    served && m === served
                      ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-200"
                      : simulated && i === 0
                        ? "border-red-500/50 bg-red-500/10 text-red-300"
                        : "border-slate-700 bg-slate-950 text-slate-300"
                  }`}
                  title={m}
                >
                  {m.length > 40 ? `${m.slice(0, 40)}…` : m}
                  {served && m === served && " ✓ served"}
                </span>
              </span>
            ))}
            {served && (
              <span
                className={`ml-2 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                  failover
                    ? "border-amber-500/50 bg-amber-500/10 text-amber-300"
                    : "border-emerald-500/50 bg-emerald-500/10 text-emerald-300"
                }`}
              >
                {failover ? "failover occurred" : "served by primary"}
              </span>
            )}
            {servedIndex > 0 && (
              <span className="text-[11px] text-slate-500">
                (served by fallback #{servedIndex})
              </span>
            )}
          </div>
          <MetricsBadgeRow metrics={metrics} />
          {error && (
            <p className="mt-3 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
              {error}
            </p>
          )}
          {content && (
            <div className="mt-3 rounded-md border border-slate-800 bg-slate-950/60 p-3">
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-300">
                {content}
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Page                                                                */
/* ------------------------------------------------------------------ */

interface Props {
  models: OpenRouterModel[];
  presets: ArenaPreset[];
  defaultModel: string;
}

export function OpenRouterLabPage({ models }: Props) {
  const [tab, setTab] = useState<"compare" | "fallback">("compare");

  return (
    <div className="space-y-5">
      <SectionCard
        title="OpenRouter Lab — Raw model access, streaming & failover"
        icon={<Zap className="h-4 w-4 text-violet-400" />}
        right={
          <div className="flex overflow-hidden rounded-md border border-slate-700">
            {(["compare", "fallback"] as const).map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`px-3 py-1.5 text-xs font-medium transition ${
                  tab === t
                    ? "bg-violet-600/80 text-white"
                    : "bg-slate-900 text-slate-400 hover:text-slate-200"
                }`}
              >
                {t === "compare" ? "Multi-Model A/B Arena" : "Fallback Chain Simulator"}
              </button>
            ))}
          </div>
        }
      >
        {tab === "compare" ? (
          <ComparePanel models={models} />
        ) : (
          <FallbackPanel models={models} />
        )}
      </SectionCard>
    </div>
  );
}
