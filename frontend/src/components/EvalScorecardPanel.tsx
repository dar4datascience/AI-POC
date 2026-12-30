import { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Gavel,
  Loader2,
  ShieldCheck,
  ShieldX,
  XCircle,
} from "lucide-react";
import { evaluateBrief } from "../lib/api";
import type {
  DimensionCard,
  DimensionStatus,
  EvalScorecard,
  ExecutiveBrief,
  OpenRouterModel,
} from "../types/api";

const STATUS_STYLES: Record<DimensionStatus, string> = {
  pass: "border-emerald-600/50 bg-emerald-500/10 text-emerald-300",
  warn: "border-amber-500/50 bg-amber-500/10 text-amber-300",
  fail: "border-rose-500/50 bg-rose-500/10 text-rose-300",
};

const STATUS_DOT: Record<DimensionStatus, string> = {
  pass: "bg-emerald-400",
  warn: "bg-amber-400",
  fail: "bg-rose-400",
};

function DimensionTile({ dim }: { dim: DimensionCard }) {
  return (
    <div
      className={`rounded-lg border p-2.5 ${STATUS_STYLES[dim.status]}`}
      title={dim.summary}
    >
      <div className="flex items-center gap-1.5">
        <span className={`h-1.5 w-1.5 rounded-full ${STATUS_DOT[dim.status]}`} />
        <span className="text-[10px] font-semibold uppercase tracking-wide opacity-80">
          {dim.label}
        </span>
      </div>
      <div className="mt-1 font-mono text-lg font-bold leading-none">
        {dim.score_pct}
        <span className="text-[10px] font-normal opacity-70">/100</span>
      </div>
      <p className="mt-1 line-clamp-2 text-[10px] leading-snug opacity-80">
        {dim.summary}
      </p>
    </div>
  );
}

interface Props {
  topic: string;
  brief: ExecutiveBrief;
  models?: OpenRouterModel[];
  initialScorecard?: EvalScorecard | null;
}

/** Code Judge + independent LLM rubric scorecard for an ExecutiveBrief. */
export function EvalScorecardPanel({
  topic,
  brief,
  models = [],
  initialScorecard = null,
}: Props) {
  const [scorecard, setScorecard] = useState<EvalScorecard | null>(
    initialScorecard,
  );
  const [useLlm, setUseLlm] = useState(true);
  const [judgeModel, setJudgeModel] = useState("anthropic/claude-haiku-5.5");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [showChecks, setShowChecks] = useState(false);
  const [showRationale, setShowRationale] = useState(false);

  const judgeOptions = (() => {
    const opts = models.map((m) => ({ id: m.id, name: m.name }));
    if (!opts.some((o) => o.id === judgeModel)) {
      opts.unshift({ id: judgeModel, name: judgeModel });
    }
    return opts;
  })();

  const run = async () => {
    setRunning(true);
    setError("");
    try {
      const result = await evaluateBrief({
        topic,
        brief,
        use_llm_judge: useLlm,
        judge_model: judgeModel,
        required_terms: [],
        pass_threshold: 70,
      });
      setScorecard(result);
      setShowChecks(true);
      setShowRationale(!!result.llm_judge?.scores?.length);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Judge request failed");
    } finally {
      setRunning(false);
    }
  };

  const llm = scorecard?.llm_judge ?? null;

  return (
    <div className="rounded-lg border border-violet-500/25 bg-violet-500/[0.04]">
      {/* Control bar */}
      <div className="flex flex-wrap items-center gap-2 border-b border-violet-500/20 px-3 py-2">
        <Gavel className="h-3.5 w-3.5 text-violet-300" />
        <span className="text-[11px] font-semibold uppercase tracking-wide text-violet-300">
          Release Gate Judge
        </span>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-400">
            <input
              type="checkbox"
              checked={useLlm}
              onChange={(e) => setUseLlm(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-900 accent-violet-500"
            />
            Include Independent LLM Judge
          </label>
          {useLlm && (
            <select
              value={judgeModel}
              onChange={(e) => setJudgeModel(e.target.value)}
              className="rounded border border-slate-700 bg-slate-900 px-1.5 py-1 font-mono text-[10px] text-slate-300 focus:border-violet-500 focus:outline-none"
              title="LLM judge model"
            >
              {judgeOptions.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          )}
          <button
            onClick={() => void run()}
            disabled={running}
            className="inline-flex items-center gap-1.5 rounded-md bg-violet-600 px-2.5 py-1 text-[11px] font-semibold text-white transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {running ? (
              <Loader2 className="h-3 w-3 animate-spin" />
            ) : (
              <ShieldCheck className="h-3 w-3" />
            )}
            {running ? "Judging…" : scorecard ? "Re-run Judge" : "Run Code + LLM Judge"}
          </button>
        </div>
      </div>

      {error && (
        <p className="border-b border-rose-500/20 bg-rose-500/10 px-3 py-1.5 text-[11px] text-rose-300">
          {error}
        </p>
      )}

      {!scorecard ? (
        <p className="px-3 py-3 text-[11px] text-slate-500">
          Score this brief with the deterministic Code Judge (schema, verdict,
          URLs, citation grounding, quantitative signals) plus an independent
          LLM rubric when enabled.
        </p>
      ) : (
        <div className="space-y-2.5 p-3">
          {/* Summary bar */}
          <div className="flex flex-wrap items-center gap-2">
            {scorecard.passed_release_gate ? (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/50 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-emerald-300">
                <ShieldCheck className="h-3 w-3" /> PASS
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/50 bg-rose-500/15 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-rose-300">
                <ShieldX className="h-3 w-3" /> FAIL
              </span>
            )}
            <span className="font-mono text-xs text-slate-300">
              Overall{" "}
              <span className="font-bold text-slate-100">
                {scorecard.overall_score_pct}
                <span className="text-slate-500">/100</span>
              </span>
            </span>
            <span className="font-mono text-xs text-slate-400">
              Code {scorecard.code_score_pct}/100
            </span>
            {llm && !llm.error && (
              <span className="font-mono text-xs text-slate-400">
                LLM Avg{" "}
                <span className="font-bold text-slate-200">
                  {llm.average_score.toFixed(1)}
                  <span className="text-slate-500">/5</span>
                </span>
              </span>
            )}
            <span className="ml-auto text-[10px] text-slate-600">
              gate ≥ {scorecard.pass_threshold}
            </span>
          </div>

          {/* 6-dimension grid */}
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {scorecard.dimensions.map((d) => (
              <DimensionTile key={d.id} dim={d} />
            ))}
          </div>

          {scorecard.remediation_feedback && (
            <p className="rounded border border-amber-500/30 bg-amber-500/5 px-2.5 py-1.5 text-[11px] leading-snug text-amber-200/90">
              {scorecard.remediation_feedback}
            </p>
          )}

          {/* Collapsible details */}
          <div className="space-y-1.5">
            <button
              onClick={() => setShowChecks((v) => !v)}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400 hover:text-slate-200"
            >
              {showChecks ? (
                <ChevronDown className="h-3 w-3" />
              ) : (
                <ChevronRight className="h-3 w-3" />
              )}
              Code Judge Checks ({scorecard.code_checks.length})
            </button>
            {showChecks && (
              <ul className="space-y-1 rounded-md border border-slate-800 bg-slate-950/60 p-2">
                {scorecard.code_checks.map((c) => (
                  <li
                    key={c.id}
                    className="flex items-start gap-2 text-[11px]"
                  >
                    {c.passed ? (
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                    ) : (
                      <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                    )}
                    <span className="min-w-0">
                      <span
                        className={`font-medium ${c.passed ? "text-slate-300" : "text-rose-300"}`}
                      >
                        {c.label}
                      </span>
                      <span className="ml-1.5 font-mono text-slate-500">
                        {(c.score * 100).toFixed(0)}%
                      </span>
                      <span className="block text-slate-500">{c.detail}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}

            {llm && (
              <>
                <button
                  onClick={() => setShowRationale((v) => !v)}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400 hover:text-slate-200"
                >
                  {showRationale ? (
                    <ChevronDown className="h-3 w-3" />
                  ) : (
                    <ChevronRight className="h-3 w-3" />
                  )}
                  LLM Rubric Rationale
                  {llm.judge_model ? (
                    <span className="font-mono text-[9px] text-slate-600">
                      {llm.judge_model}
                    </span>
                  ) : null}
                </button>
                {showRationale &&
                  (llm.error ? (
                    <p className="rounded border border-amber-500/30 bg-amber-500/5 px-2.5 py-1.5 text-[11px] text-amber-200/90">
                      LLM judge unavailable: {llm.error}
                    </p>
                  ) : (
                    <div className="space-y-1.5 rounded-md border border-slate-800 bg-slate-950/60 p-2">
                      {llm.scores.map((s) => (
                        <div
                          key={s.dimension}
                          className="flex items-start gap-2 text-[11px]"
                        >
                          <span className="w-40 shrink-0 truncate font-mono text-slate-400">
                            {s.dimension}
                          </span>
                          <span
                            className={`shrink-0 font-mono font-bold ${
                              s.score >= 4
                                ? "text-emerald-300"
                                : s.score === 3
                                  ? "text-amber-300"
                                  : "text-rose-300"
                            }`}
                          >
                            {s.score}/5
                          </span>
                          <span className="min-w-0 text-slate-500">
                            {s.rationale}
                          </span>
                        </div>
                      ))}
                      {llm.overall_rationale && (
                        <p className="border-t border-slate-800 pt-1.5 text-[11px] italic text-slate-400">
                          {llm.overall_rationale}
                        </p>
                      )}
                    </div>
                  ))}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
