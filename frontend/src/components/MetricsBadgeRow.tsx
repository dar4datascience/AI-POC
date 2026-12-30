import { Clock, Coins, Cpu, Server, Wrench } from "lucide-react";
import type { RunMetrics } from "../types/api";

function formatLatency(ms?: number | null): string {
  if (ms === undefined || ms === null) return "—";
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)}s` : `${ms}ms`;
}

function formatCost(cost?: number | null): string {
  if (cost === undefined || cost === null) return "—";
  if (cost === 0) return "$0";
  if (cost < 0.01) return `$${cost.toFixed(5)}`;
  return `$${cost.toFixed(4)}`;
}

function Badge({
  icon: Icon,
  label,
  value,
  title,
  accent,
}: {
  icon: typeof Clock;
  label: string;
  value: string;
  title?: string;
  accent?: string;
}) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-slate-900 px-2 py-1 text-[11px] text-slate-300 ${accent ?? ""}`}
    >
      <Icon className="h-3 w-3 text-slate-500" />
      <span className="text-slate-500">{label}</span>
      <span className="font-mono font-medium">{value}</span>
    </span>
  );
}

interface Props {
  metrics: RunMetrics | null | undefined;
}

/** Compact run-metrics badges: latency, tokens, cost, tool calls, model. */
export function MetricsBadgeRow({ metrics }: Props) {
  if (!metrics) {
    return (
      <div className="flex flex-wrap gap-1.5">
        <Badge icon={Clock} label="Latency" value="—" />
        <Badge icon={Cpu} label="Tokens" value="—" />
        <Badge icon={Coins} label="Cost" value="—" />
      </div>
    );
  }
  const served = metrics.model_served || metrics.model_requested || "";
  const tokensTitle = `prompt ${metrics.prompt_tokens ?? 0} · completion ${metrics.completion_tokens ?? 0}`;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Badge
        icon={Clock}
        label="Latency"
        value={formatLatency(metrics.latency_ms)}
      />
      {metrics.ttft_ms != null && (
        <Badge
          icon={Clock}
          label="TTFT"
          value={formatLatency(metrics.ttft_ms)}
          accent="border-sky-700/60"
        />
      )}
      {metrics.tokens_per_sec != null && metrics.tokens_per_sec > 0 && (
        <Badge
          icon={Cpu}
          label="Tok/s"
          value={metrics.tokens_per_sec.toFixed(1)}
        />
      )}
      <Badge
        icon={Cpu}
        label="Tokens"
        value={String(metrics.total_tokens ?? 0)}
        title={tokensTitle}
      />
      <Badge
        icon={Coins}
        label="Cost"
        value={formatCost(metrics.estimated_cost_usd)}
      />
      <Badge
        icon={Wrench}
        label="Tools"
        value={String(metrics.tool_calls_count ?? 0)}
      />
      {metrics.failover_occurred === true && (
        <span className="inline-flex items-center rounded-md border border-amber-500/50 bg-amber-500/10 px-2 py-1 text-[11px] font-semibold text-amber-300">
          FAILOVER
        </span>
      )}
      {served && (
        <Badge
          icon={Server}
          label="Served"
          value={served.length > 34 ? `${served.slice(0, 34)}…` : served}
          title={served}
          accent="border-violet-700/60"
        />
      )}
    </div>
  );
}
