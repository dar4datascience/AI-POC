# AI-POC · Agentic Stack Showcase

A dark-mode web showcase that runs the **same research-brief agent pipeline**
across three major agentic frameworks — **CrewAI**, **LangGraph**, and
**Google ADK** — plus raw **OpenRouter** model access, all unified behind one
FastAPI backend streaming Server-Sent Events to a React frontend.

Every run produces a structured `ExecutiveBrief` (summary, findings, risks,
recommendations, sources, confidence score) while emitting a live event trace:
steps, tool calls, guardrail triggers, human-in-the-loop interrupts, token
streams, artifacts, and run metrics (latency, tokens, estimated cost).

## Quarto Documentation & Six-Session Journey

The `docs/` directory contains a **Quarto website** that documents the
showcase and frames it as a six-session agentic-engineering methodology:

- [`docs/index.qmd`](docs/index.qmd) — overview, architecture diagram, and
  the five interactive views.
- [`docs/journey.qmd`](docs/journey.qmd) — the six-session journey (baseline
  & variance → build inspection → six evaluation dimensions → code + LLM
  judges → hill-climbing with a sealed holdout → self-healing `LoopAgent`)
  mapped concretely onto this POC.
- [`docs/demo-results.qmd`](docs/demo-results.qmd) — the live BLE-beacons
  demo with observed latency/token/cost metrics and all nine screenshots
  (including the cyclic ADK `LoopAgent` self-healing gate and Code + LLM
  Judge Scorecard).
- [`docs/roadmap.qmd`](docs/roadmap.qmd) — gap analysis for evolving the POC
  into a full evaluation & self-healing workbench.

Preview locally with `make docs-preview` (or `make docs-render` to build
`docs/_site`). The workflow
[`.github/workflows/publish-quarto.yml`](.github/workflows/publish-quarto.yml)
renders the site and **publishes it to GitHub Pages automatically on every
push to `main` that touches `docs/`**.

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│  React 19 + Vite + Tailwind v4  (frontend :5173)                 │
│  Arena · CrewAI Lab · LangGraph Lab · ADK Lab · OpenRouter Lab   │
└───────────────▲──────────────────────────────────▲───────────────┘
                │ REST + SSE (/api/*)               │
┌───────────────┴──────────────────────────────────┴───────────────┐
│  FastAPI backend (backend :8000)                                │
│                                                                  │
│   routers ──► stacks/ runners ──► framework adapters             │
│     │              │                                             │
│     │              ├─ crewai_runner   Crew + Flow orchestration  │
│     │              ├─ langgraph_runner StateGraph + interrupts   │
│     │              │                    + SQLite checkpoints     │
│     │              ├─ adk_runner      Sequential/Parallel agents │
│     │              │                    + guardrail callbacks     │
│     │              └─ openrouter_runner compare & fallback chain │
│     │                                                           │
│     └─ services/openrouter.py  ◄── single LiteLLM/OpenAI client │
│            (model catalog, pricing, LLM factories)              │
└──────────────────────────▲───────────────────────────────────────┘
                           │ openrouter/* models
                    ┌──────┴───────┐
                    │  OpenRouter  │  one API key → 400+ models
                    └──────────────┘
```

**Why OpenRouter?** CrewAI, LangGraph, and Google ADK each have their own LLM
abstraction — but all three can point at OpenRouter's OpenAI-compatible API.
That means one `OPENROUTER_API_KEY` powers every framework, every model is
hot-swappable from the UI, and the OpenRouter Lab can demo multi-model A/B
comparison and ordered fallback chains natively.

## The five views

| Tab | What it demonstrates |
| --- | --- |
| **Head-to-Head Arena** | The same topic run through CrewAI, LangGraph, and ADK in parallel (or sequentially), with per-framework live traces, metrics, briefs, and a side-by-side comparison table. |
| **CrewAI Lab** | `ResearchBriefFlow` orchestration — `scope_topic → run_research_crew → evaluate_brief → finalize/polish` — with sequential vs. hierarchical `Process`, manager delegation toggle, and per-agent role cards. |
| **LangGraph Lab** | A 6-node `StateGraph` (plan → gather → draft → critique ⇄ revise → human approval → finalize) with **human-in-the-loop** approve/edit/revise, auto-revision loops, and **SQLite checkpoint time-travel** (replay from any saved state). |
| **Google ADK Lab** | A native `SequentialAgent → ParallelAgent → LlmAgent` composition tree, **keyword guardrails** that short-circuit tool calls live, session-state inspection, and saved markdown artifacts with preview + download. |
| **OpenRouter Lab** | Raw model access: multi-model A/B streaming (tokens, TTFT, tok/s, cost per model) and a **fallback-chain simulator** showing `requested_chain` vs. `model_served` with failover detection. |

## Live Demo Showcase

All screenshots below were captured from live runs against OpenRouter using the
curated feasibility-study prompt in [`prompts/mexico-ble-beacons-cyclists.md`](prompts/mexico-ble-beacons-cyclists.md)
(evaluating dual-protocol Eddystone + iBeacon BLE trackers for cyclists in
Mexico, including Apple Find My MFi vs. Google Find Hub certification, China
white-label sourcing, Mexican import duties/IVA & IFT/CRT homologación, and
unit economics).

### 1. Head-to-Head Arena (CrewAI vs. LangGraph vs. Google ADK)
Parallel side-by-side run on `deepseek/deepseek-v4.1-flash` with live event
traces, structured `ExecutiveBrief` cards, and the Comparison Metrics table:

![Head-to-Head Arena Comparison](docs/screenshots/01-arena-comparison.png)

### 2. CrewAI Lab (Flow + 3-Agent Crew)
`ResearchBriefFlow` (`scope_topic → run_research_crew → evaluate_brief → finalize/polish`) with role cards and 43 cited sources:

![CrewAI Lab](docs/screenshots/02-crewai-lab.png)

### 3. LangGraph Lab (Human-in-the-Loop Pause & Checkpoint Replay)
Paused at `human_approval` via `interrupt()` showing critique score (`7/10 · rev 1`) and Approve / Edit / Revise controls:

![LangGraph HITL Pause](docs/screenshots/03-langgraph-hitl-pause.png)

After clicking **Approve & Finalize** — completed pipeline with SQLite Checkpoint History and one-click Time-Travel Replay:

![LangGraph Completed & Checkpoints](docs/screenshots/04-langgraph-completed.png)

### 4. Google ADK Lab (Parallel + Sequential Hierarchy, Guardrails, Self-Healing `LoopAgent` & Artifacts)
`SequentialAgent → ParallelAgent [web_research_agent, wiki_research_agent] → synthesizer_agent → artifact_publisher_agent` with live Session State and `save_brief_artifact`:

![Google ADK Lab](docs/screenshots/05-adk-lab.png)

With the cyclic **Self-Healing Release Gate** (`LoopAgent("self_healing_loop")` pairing `synthesizer_agent` ⇄ `eval_gate_agent` via `evaluate_and_gate`) on `deepseek/deepseek-v4.1-flash` (`224.78s · 95 tool calls · $0.0371 · 37 sources`):

![Google ADK Self-Healing Release Gate](docs/screenshots/08-adk-self-healing-gate.png)

### 5. Independent Code + LLM Judge Scorecard (`POST /api/eval/judge`)
One-click Release Gate evaluation combining deterministic Code Judge checks (45%) with an independent OpenRouter rubric judge (`anthropic/claude-haiku-5.5`, 55%) across 6 dimensions — scoring **PASS 74/100** (Code `80/100`, LLM Avg `3.5/5`) and surfacing concrete quantitative & citation-grounding catches:

![Code + LLM Judge Scorecard](docs/screenshots/09-eval-judge-scorecard.png)

### 6. OpenRouter Lab (Multi-Model A/B Arena & Fallback Chain Simulator)
Three models (`openai/gpt-oss-20b`, `deepseek/deepseek-v4.1-flash`, `google/gemini-2.5-flash-lite`) streaming side-by-side with TTFT, tok/s, and USD cost:

![OpenRouter Multi-Model Compare](docs/screenshots/06-openrouter-compare.png)

Automatic provider-level failover (`openai/gpt-oss-20b:batch` → `deepseek/deepseek-v4.1-flash ✓ served`, `$0.00048`):

![OpenRouter Fallback Simulator](docs/screenshots/07-openrouter-fallback.png)

## Quickstart

```bash
cp .env.example .env          # 1. create env file
# edit .env: OPENROUTER_API_KEY=sk-or-...   # 2. add your key (openrouter.ai/keys)
make install && make dev      # 3. install deps, run backend :8000 + frontend :5173
```

Open <http://localhost:5173>. Without a key the UI still works — the banner
walks you through setup and every endpoint returns a clean error event.

### Docker quickstart

```bash
docker compose up --build
# → http://localhost:5173 (nginx serves the SPA and proxies /api → backend)
```

The backend image is `python:3.12-slim` + `uv` (`uv sync --frozen --no-dev`);
the frontend is a multi-stage `node:24-alpine → nginx:alpine` build. LangGraph
checkpoints persist in the `backend_data` named volume.

### Bonus: native ADK dev UI

```bash
make adk-web   # → http://localhost:8000 (ADK's own agent inspection UI)
```

## Zero-key tools & safety

The research tools need **no API keys** and are hardened for a demo:

- **`web_search`** — DuckDuckGo via `ddgs`, with a 5-minute in-memory cache so
  parallel Arena runs don't trip rate limits.
- **`wikipedia_lookup`** — Wikipedia REST summary API with a polite UA.
- **`fetch_url_excerpt`** — SSRF-safe fetcher: scheme allowlist, DNS resolution,
  and per-hop rejection of private/loopback/link-local/reserved IPs, then
  BeautifulSoup text extraction.
- **`verify_citations`** — deterministic keyword-overlap claim checker.
- **`calculate_metrics`** — AST-only arithmetic evaluator (no `eval()`).

The API key is never exposed: `/api/health` reports only
`api_key_configured: true|false`.

## Development

```bash
make install       # uv sync (backend) + npm install (frontend)
make dev           # backend :8000 (uvicorn --reload) + frontend :5173 concurrently
make dev-backend   # backend only
make dev-frontend  # frontend only (Vite proxies /api → :8000)
make test          # backend pytest suite (45+ mocked tests, zero paid calls)
make lint          # ruff check + tsc -b + production Vite build
make docker-up     # docker compose up --build
make docker-down   # docker compose down
```

### Backend layout

```
backend/
├── app/
│   ├── config.py            # pydantic-settings (.env from repo root or backend/)
│   ├── schemas/             # brief, events (SSE), requests (Pydantic)
│   ├── services/            # sse.py (multiplexer), openrouter.py (catalog/LLM factories)
│   ├── tools/               # zero-key research tools + per-framework adapters
│   ├── stacks/              # the four runners (openrouter/crewai/langgraph/adk)
│   └── routers/             # FastAPI routers, all SSE endpoints
├── adk_agents/research_brief/   # native ADK agent tree (adk web compatible)
└── tests/                   # fully mocked pytest suite
```

### Frontend layout

```
frontend/src/
├── types/api.ts             # mirrors of backend Pydantic models
├── lib/                     # sse.ts parser, api.ts helpers, run-stream hook
├── components/              # timeline, brief card, metrics, model picker, diagram
└── pages/                   # ArenaPage + four Lab pages
```

## Notes & caveats

- **Model catalog**: `GET /api/openrouter/models` caches OpenRouter's live
  catalog for 10 minutes and falls back to 7 curated featured models offline.
- **LangGraph checkpoints** live in `backend/data/langgraph_checkpoints.db`
  (SQLite via `AsyncSqliteSaver`); the time-travel replay endpoint forks state
  from any saved checkpoint.
- **ADK artifacts** are kept in an in-memory service for the session — they
  survive for the backend process lifetime and are downloadable as `.md`.
- CrewAI's synchronous `kickoff` is offloaded with `asyncio.to_thread` and its
  callbacks bridged onto the event loop, so SSE stays live during long runs.
