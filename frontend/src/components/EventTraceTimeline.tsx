import { useEffect, useRef } from "react";
import {
  ArrowLeftRight,
  CircleDot,
  CirclePlay,
  CircleX,
  Flag,
  Gauge,
  Hand,
  Package,
  Play,
  Save,
  ShieldAlert,
  Type,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import type { EventType, FrameworkName, StreamEvent } from "../types/api";

interface EventMeta {
  icon: LucideIcon;
  text: string;
  iconClass: string;
  chipClass: string;
}

const EVENT_META: Record<EventType, EventMeta> = {
  run_started: {
    icon: Play,
    text: "text-sky-400",
    iconClass: "text-sky-400",
    chipClass: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  },
  step_started: {
    icon: CircleDot,
    text: "text-blue-400",
    iconClass: "text-blue-400",
    chipClass: "border-blue-500/30 bg-blue-500/10 text-blue-300",
  },
  step_completed: {
    icon: CirclePlay,
    text: "text-emerald-400",
    iconClass: "text-emerald-400",
    chipClass: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  },
  tool_call: {
    icon: Wrench,
    text: "text-amber-400",
    iconClass: "text-amber-400",
    chipClass: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  },
  tool_result: {
    icon: Package,
    text: "text-cyan-400",
    iconClass: "text-cyan-400",
    chipClass: "border-cyan-500/30 bg-cyan-500/10 text-cyan-300",
  },
  guardrail_triggered: {
    icon: ShieldAlert,
    text: "text-red-400",
    iconClass: "text-red-400",
    chipClass: "border-red-500/40 bg-red-500/15 text-red-300",
  },
  interrupt: {
    icon: Hand,
    text: "text-amber-300",
    iconClass: "text-amber-300 node-waiting",
    chipClass: "border-amber-400/50 bg-amber-400/15 text-amber-200",
  },
  token: {
    icon: Type,
    text: "text-slate-400",
    iconClass: "text-slate-500",
    chipClass: "border-slate-600/40 bg-slate-700/20 text-slate-400",
  },
  artifact_saved: {
    icon: Save,
    text: "text-violet-400",
    iconClass: "text-violet-400",
    chipClass: "border-violet-500/30 bg-violet-500/10 text-violet-300",
  },
  state_update: {
    icon: ArrowLeftRight,
    text: "text-slate-400",
    iconClass: "text-slate-500",
    chipClass: "border-slate-600/40 bg-slate-700/20 text-slate-400",
  },
  metrics: {
    icon: Gauge,
    text: "text-fuchsia-400",
    iconClass: "text-fuchsia-400",
    chipClass: "border-fuchsia-500/30 bg-fuchsia-500/10 text-fuchsia-300",
  },
  run_completed: {
    icon: Flag,
    text: "text-emerald-300",
    iconClass: "text-emerald-300",
    chipClass: "border-emerald-500/40 bg-emerald-500/15 text-emerald-200",
  },
  error: {
    icon: CircleX,
    text: "text-red-500",
    iconClass: "text-red-500",
    chipClass: "border-red-500/50 bg-red-500/20 text-red-300",
  },
};

export const FRAMEWORK_STYLES: Record<
  FrameworkName,
  { label: string; text: string; border: string; bg: string; dot: string }
> = {
  crewai: {
    label: "CrewAI",
    text: "text-orange-300",
    border: "border-orange-500/40",
    bg: "bg-orange-500/10",
    dot: "bg-orange-400",
  },
  langgraph: {
    label: "LangGraph",
    text: "text-emerald-300",
    border: "border-emerald-500/40",
    bg: "bg-emerald-500/10",
    dot: "bg-emerald-400",
  },
  adk: {
    label: "Google ADK",
    text: "text-sky-300",
    border: "border-sky-500/40",
    bg: "bg-sky-500/10",
    dot: "bg-sky-400",
  },
  openrouter: {
    label: "OpenRouter",
    text: "text-violet-300",
    border: "border-violet-500/40",
    bg: "bg-violet-500/10",
    dot: "bg-violet-400",
  },
  arena: {
    label: "Arena",
    text: "text-indigo-300",
    border: "border-indigo-500/40",
    bg: "bg-indigo-500/10",
    dot: "bg-indigo-400",
  },
};

function formatTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "--:--:--";
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  const ms = String(d.getMilliseconds()).padStart(3, "0");
  return `${hh}:${mm}:${ss}.${ms}`;
}

function previewFor(ev: StreamEvent): { title: string; body: string } {
  const d = ev.data ?? {};
  if (ev.event_type === "token") {
    const delta = String(d.delta ?? "");
    return {
      title: `${d.model ?? d.agent ?? "model"}`,
      body: delta.length > 4000 ? `${delta.slice(0, 4000)}…` : delta,
    };
  }
  // Compact one-line summary for common events.
  const bits: string[] = [];
  for (const key of [
    "stage",
    "node",
    "step",
    "tool",
    "agent",
    "model",
    "model_served",
    "thread_id",
    "session_id",
    "keyword",
    "action",
    "title",
    "message",
    "query",
    "topic",
    "kind",
  ]) {
    const v = d[key];
    if (v !== undefined && v !== null && v !== "") bits.push(`${key}=${String(v).slice(0, 80)}`);
  }
  const title = bits.join("  ") || ev.event_type;
  const body = JSON.stringify(d, null, 2);
  return { title: title.slice(0, 200), body: body.length > 6000 ? `${body.slice(0, 6000)}\n…` : body };
}

interface Props {
  events: StreamEvent[];
  framework?: FrameworkName; // filter to one framework's events
  title?: string;
  emptyText?: string;
  maxHeightClass?: string;
}

export function EventTraceTimeline({
  events,
  framework,
  title = "Event Trace",
  emptyText = "No events yet — press Run to start a stream.",
  maxHeightClass = "max-h-80",
}: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const visible = framework ? events.filter((e) => e.framework === framework) : events;

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [visible.length]);

  return (
    <div className="flex min-h-0 flex-col rounded-lg border border-slate-800 bg-slate-900/60">
      <div className="flex items-center justify-between border-b border-slate-800 px-3 py-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">
          {title}
        </span>
        <span className="font-mono text-[10px] text-slate-600">
          {visible.length} events
        </span>
      </div>
      <div
        ref={scrollRef}
        className={`scroll-slim min-h-24 flex-1 space-y-0.5 overflow-y-auto p-2 font-mono text-[11px] ${maxHeightClass}`}
      >
        {visible.length === 0 && (
          <p className="px-2 py-6 text-center text-slate-600">{emptyText}</p>
        )}
        {visible.map((ev, i) => {
          const meta = EVENT_META[ev.event_type] ?? EVENT_META.state_update;
          const Icon = meta.icon;
          const { title: summary, body } = previewFor(ev);
          const isToken = ev.event_type === "token";
          return (
            <details
              key={`${ev.run_id}-${i}`}
              className="group rounded px-1.5 py-1 hover:bg-slate-800/50"
            >
              <summary className="flex cursor-pointer list-none items-center gap-2 [&::-webkit-details-marker]:hidden">
                <Icon className={`h-3.5 w-3.5 shrink-0 ${meta.iconClass}`} />
                <span
                  className={`w-36 shrink-0 truncate rounded border px-1 py-px text-center text-[9px] font-semibold uppercase tracking-wide ${meta.chipClass}`}
                >
                  {ev.event_type.replace(/_/g, " ")}
                </span>
                <span className="shrink-0 text-slate-600">
                  {formatTime(ev.timestamp)}
                </span>
                <span
                  className={`min-w-0 flex-1 truncate ${isToken ? "text-slate-400" : meta.text}`}
                >
                  {summary}
                </span>
                {ev.framework !== "arena" && (
                  <span className="shrink-0 text-[9px] uppercase text-slate-600">
                    {ev.framework}
                  </span>
                )}
              </summary>
              <pre className="scroll-slim mt-1 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded border border-slate-800 bg-slate-950/80 p-2 text-[10px] leading-relaxed text-slate-400">
                {body}
              </pre>
            </details>
          );
        })}
      </div>
    </div>
  );
}
