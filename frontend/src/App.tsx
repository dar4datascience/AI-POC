import { useEffect, useState, type ReactNode } from "react";
import {
  Bot,
  Boxes,
  Network,
  Swords,
  Workflow,
  Zap,
} from "lucide-react";
import { ApiKeyBanner } from "./components/ApiKeyBanner";
import { ModelSelector } from "./components/ModelSelector";
import { fetchHealth, fetchPresets } from "./lib/api";
import { useModels } from "./lib/useModels";
import type { ArenaPreset, HealthResponse } from "./types/api";
import { ArenaPage } from "./pages/ArenaPage";
import { AdkLabPage } from "./pages/AdkLabPage";
import { CrewAILabPage } from "./pages/CrewAILabPage";
import { LangGraphLabPage } from "./pages/LangGraphLabPage";
import { OpenRouterLabPage } from "./pages/OpenRouterLabPage";

type Tab = "arena" | "crewai" | "langgraph" | "adk" | "openrouter";

const TABS: { id: Tab; label: string; icon: typeof Swords; accent: string }[] = [
  { id: "arena", label: "Head-to-Head Arena", icon: Swords, accent: "text-indigo-300" },
  { id: "crewai", label: "CrewAI Lab", icon: Network, accent: "text-orange-300" },
  { id: "langgraph", label: "LangGraph Lab", icon: Workflow, accent: "text-emerald-300" },
  { id: "adk", label: "Google ADK Lab", icon: Bot, accent: "text-sky-300" },
  { id: "openrouter", label: "OpenRouter Lab", icon: Zap, accent: "text-violet-300" },
];

interface PageProps {
  models: ReturnType<typeof useModels>;
  presets: ArenaPreset[];
  defaultModel: string;
}

const PAGES: Record<Tab, (props: PageProps) => ReactNode> = {
  arena: ArenaPage,
  crewai: CrewAILabPage,
  langgraph: LangGraphLabPage,
  adk: AdkLabPage,
  openrouter: OpenRouterLabPage,
};

export default function App() {
  const [tab, setTab] = useState<Tab>("arena");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [presets, setPresets] = useState<ArenaPreset[]>([]);
  const [defaultModel, setDefaultModel] = useState("openai/gpt-oss-20b");
  const models = useModels();

  useEffect(() => {
    fetchHealth()
      .then((h) => {
        setHealth(h);
        if (h.default_model) setDefaultModel((cur) => cur || h.default_model);
      })
      .catch(() => setHealth(null));
    fetchPresets()
      .then(setPresets)
      .catch(() => setPresets([]));
  }, []);

  const apiConfigured = health?.api_key_configured ?? false;
  const sdkTooltip = health
    ? Object.entries(health.sdk_versions)
        .map(([k, v]) => `${k} ${v}`)
        .join("\n")
    : "backend unreachable";

  const Page = PAGES[tab];

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-200">
      <header className="sticky top-0 z-20 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5">
          <div className="flex items-center gap-2">
            <Boxes className="h-5 w-5 text-indigo-400" />
            <div className="leading-tight">
              <h1 className="text-sm font-bold tracking-tight text-slate-100">
                AI-POC
              </h1>
              <p className="text-[10px] uppercase tracking-widest text-slate-500">
                Agentic Stack Showcase
              </p>
            </div>
          </div>

          <nav className="order-3 flex w-full items-center gap-1 overflow-x-auto lg:order-none lg:w-auto">
            {TABS.map(({ id, label, icon: Icon, accent }) => (
              <button
                key={id}
                onClick={() => setTab(id)}
                className={`flex shrink-0 items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                  tab === id
                    ? "bg-slate-800 text-slate-100"
                    : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
                }`}
              >
                <Icon className={`h-3.5 w-3.5 ${tab === id ? accent : "text-slate-500"}`} />
                {label}
              </button>
            ))}
          </nav>

          <div className="ml-auto flex items-center gap-4">
            <div
              className="hidden items-center gap-1.5 text-[10px] text-slate-500 md:flex"
              title={sdkTooltip}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  health === null
                    ? "bg-slate-600"
                    : apiConfigured
                      ? "bg-emerald-400"
                      : "bg-amber-400"
                }`}
              />
              <span className="font-mono">
                {health === null
                  ? "API …"
                  : apiConfigured
                    ? "API key OK"
                    : "No API key"}
              </span>
            </div>
            <ModelSelector
              models={models}
              value={defaultModel}
              onChange={setDefaultModel}
              label="Default model"
              className="w-56"
            />
          </div>
        </div>
      </header>

      <ApiKeyBanner configured={apiConfigured} />

      <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-5">
        <Page models={models} presets={presets} defaultModel={defaultModel} />
      </main>

      <footer className="border-t border-slate-800/60 px-4 py-3 text-center text-[11px] text-slate-600">
        CrewAI · LangGraph · Google ADK · OpenRouter — all runs stream over SSE
        from the FastAPI backend.
      </footer>
    </div>
  );
}
