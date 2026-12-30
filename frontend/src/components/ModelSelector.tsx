import { useMemo, useState } from "react";
import { Search, Wrench } from "lucide-react";
import type { OpenRouterModel } from "../types/api";

const FEATURED_IDS = new Set([
  "openai/gpt-4o-mini",
  "google/gemini-2.5-flash-lite",
  "anthropic/claude-haiku-5.5",
  "qwen/qwen3.7-flash",
  "openai/gpt-oss-20b",
  "deepseek/deepseek-v4.1-flash",
  "openrouter/free",
]);

const MAX_RENDERED = 120;

function per1M(price: number): string {
  return `$${(price * 1_000_000).toFixed(2)}`;
}

function optionLabel(m: OpenRouterModel): string {
  const parts = [m.name, m.id];
  if (m.pricing) {
    parts.push(`${per1M(m.pricing.prompt)}/${per1M(m.pricing.completion)} per 1M`);
  }
  if (!m.supports_tools) parts.push("no tools");
  return parts.join(" · ");
}

interface Props {
  models: OpenRouterModel[];
  value: string;
  onChange: (id: string) => void;
  label?: string;
  className?: string;
}

/** Searchable model picker: featured optgroup + full OpenRouter catalog. */
export function ModelSelector({
  models,
  value,
  onChange,
  label,
  className,
}: Props) {
  const [query, setQuery] = useState("");

  const { featured, rest } = useMemo(() => {
    const q = query.trim().toLowerCase();
    const match = (m: OpenRouterModel) =>
      !q ||
      m.id.toLowerCase().includes(q) ||
      m.name.toLowerCase().includes(q) ||
      m.provider.toLowerCase().includes(q);
    const filtered = models.filter(match);
    return {
      featured: filtered.filter((m) => FEATURED_IDS.has(m.id)),
      rest: filtered.filter((m) => !FEATURED_IDS.has(m.id)),
    };
  }, [models, query]);

  const shown = rest.slice(0, MAX_RENDERED);
  const hidden = rest.length - shown.length;

  return (
    <div className={className}>
      {label && (
        <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-slate-400">
          {label}
        </label>
      )}
      <div className="relative">
        <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Filter models…"
          className="mb-1 w-full rounded-md border border-slate-700 bg-slate-900 py-1.5 pl-8 pr-2 text-xs text-slate-200 placeholder:text-slate-600 focus:border-violet-500 focus:outline-none"
        />
      </div>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-md border border-slate-700 bg-slate-900 px-2.5 py-2 text-sm text-slate-200 focus:border-violet-500 focus:outline-none"
      >
        {!value && <option value="">Select a model…</option>}
        {featured.length > 0 && (
          <optgroup label="Featured Recommended">
            {featured.map((m) => (
              <option key={m.id} value={m.id}>
                {optionLabel(m)}
              </option>
            ))}
          </optgroup>
        )}
        <optgroup label={`All OpenRouter Models (${rest.length})`}>
          {shown.map((m) => (
            <option key={m.id} value={m.id}>
              {optionLabel(m)}
            </option>
          ))}
          {hidden > 0 && (
            <option disabled value="">
              …and {hidden} more — refine your filter
            </option>
          )}
        </optgroup>
      </select>
      <p className="mt-1 flex items-center gap-3 text-[10px] text-slate-500">
        <span className="inline-flex items-center gap-1">
          <Wrench className="h-3 w-3 text-emerald-400" /> tool calling supported
        </span>
        <span>prices = prompt/completion per 1M tokens</span>
      </p>
    </div>
  );
}
