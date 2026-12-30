import { useState } from "react";
import { Braces, ExternalLink, FileText } from "lucide-react";
import { EvalScorecardPanel } from "./EvalScorecardPanel";
import type { ExecutiveBrief, OpenRouterModel } from "../types/api";

function confidenceColor(score: number): string {
  if (score >= 0.8) return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
  if (score >= 0.6) return "border-amber-500/40 bg-amber-500/10 text-amber-300";
  return "border-red-500/40 bg-red-500/10 text-red-300";
}

function BulletList({ title, items, tone }: { title: string; items: string[]; tone: string }) {
  if (items.length === 0) return null;
  return (
    <div>
      <h4 className={`mb-1.5 text-xs font-semibold uppercase tracking-wide ${tone}`}>
        {title}
      </h4>
      <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-slate-300">
        {items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

interface Props {
  brief: ExecutiveBrief | null;
  /** Optional raw payload to show in the JSON tab (defaults to the brief). */
  raw?: unknown;
  title?: string;
  /** Research topic — enables the Code + LLM Judge scorecard when set. */
  topic?: string;
  /** Model catalog for the LLM-judge model picker. */
  models?: OpenRouterModel[];
}

/** Renders a parsed ExecutiveBrief with a Formatted/Raw-JSON toggle. */
export function ExecutiveBriefCard({
  brief,
  raw,
  title = "Executive Brief",
  topic,
  models,
}: Props) {
  const [showRaw, setShowRaw] = useState(false);
  if (!brief) return null;

  const rawPayload = raw ?? brief;
  const rawText =
    typeof rawPayload === "string"
      ? rawPayload
      : JSON.stringify(rawPayload, null, 2);

  return (
    <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/60">
      <div className="flex items-center justify-between gap-2 border-b border-slate-800 px-4 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          <FileText className="h-4 w-4 shrink-0 text-slate-400" />
          <span className="truncate text-sm font-semibold text-slate-200">
            {brief.title || title}
          </span>
          <span
            className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${confidenceColor(brief.confidence_score)}`}
            title="Model-reported confidence score"
          >
            {(brief.confidence_score * 100).toFixed(0)}% conf
          </span>
        </div>
        <button
          onClick={() => setShowRaw((v) => !v)}
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] font-medium transition ${
            showRaw
              ? "border-violet-500/50 bg-violet-500/15 text-violet-300"
              : "border-slate-700 bg-slate-800/60 text-slate-400 hover:text-slate-200"
          }`}
        >
          {showRaw ? <FileText className="h-3 w-3" /> : <Braces className="h-3 w-3" />}
          {showRaw ? "Formatted" : "Raw JSON"}
        </button>
      </div>

      {showRaw ? (
        <pre className="scroll-slim max-h-96 overflow-auto whitespace-pre-wrap break-words p-4 font-mono text-[11px] leading-relaxed text-slate-400">
          {rawText}
        </pre>
      ) : (
        <div className="space-y-5 p-4">
          {brief.executive_summary && (
            <p className="text-sm leading-relaxed text-slate-300">
              {brief.executive_summary}
            </p>
          )}
          <BulletList
            title="Key Findings"
            items={brief.key_findings}
            tone="text-emerald-400"
          />
          <BulletList
            title="Risks & Counterpoints"
            items={brief.risks_and_counterpoints}
            tone="text-amber-400"
          />
          <BulletList
            title="Recommendations"
            items={brief.recommendations}
            tone="text-sky-400"
          />
          {brief.sources.length > 0 && (
            <div>
              <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
                Sources ({brief.sources.length})
              </h4>
              <ul className="space-y-1.5">
                {brief.sources.map((s, i) => (
                  <li key={i} className="text-sm">
                    {s.url ? (
                      <a
                        href={s.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-sky-400 underline decoration-sky-500/40 underline-offset-2 hover:text-sky-300"
                      >
                        {s.title || s.url}
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : (
                      <span className="text-slate-300">{s.title}</span>
                    )}
                    {s.snippet && (
                      <span className="mt-0.5 block text-xs text-slate-500">
                        {s.snippet}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {topic && (
            <EvalScorecardPanel
              topic={topic}
              brief={brief}
              models={models}
            />
          )}
        </div>
      )}
    </div>
  );
}
