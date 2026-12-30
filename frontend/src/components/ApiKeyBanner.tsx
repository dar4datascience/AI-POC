import { useState } from "react";
import { KeyRound, X } from "lucide-react";

const STEPS = [
  {
    cmd: "cp .env.example .env",
    note: "at the repo root",
  },
  {
    cmd: 'OPENROUTER_API_KEY=sk-or-...',
    note: "paste your key from openrouter.ai/keys",
  },
  {
    cmd: "make dev-backend",
    note: "restart the FastAPI server",
  },
];

/** Non-blocking banner shown while OPENROUTER_API_KEY is unset. */
export function ApiKeyBanner({ configured }: { configured: boolean }) {
  const [dismissed, setDismissed] = useState(false);
  if (configured || dismissed) return null;

  return (
    <div className="border-b border-amber-500/30 bg-amber-500/10 px-4 py-3">
      <div className="mx-auto flex max-w-7xl items-start gap-3">
        <KeyRound className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-amber-200">
            OPENROUTER_API_KEY is not configured
          </p>
          <p className="mt-1 text-xs text-amber-100/80">
            Runs will return an error event until a key is set. You can still
            browse the UI, graph, and model catalog. To enable live runs:
          </p>
          <ol className="mt-2 space-y-1">
            {STEPS.map((s, i) => (
              <li key={i} className="flex flex-wrap items-baseline gap-x-2 text-xs">
                <span className="font-mono text-amber-200">{s.cmd}</span>
                <span className="text-amber-100/60">{s.note}</span>
              </li>
            ))}
          </ol>
        </div>
        <button
          onClick={() => setDismissed(true)}
          className="rounded p-1 text-amber-200/70 transition hover:bg-amber-500/20 hover:text-amber-100"
          aria-label="Dismiss API key banner"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
