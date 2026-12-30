# AI-POC · Agentic Stack Showcase

A dark-mode web showcase that runs the **same research-brief agent pipeline**
across three major agentic frameworks — **CrewAI**, **LangGraph**, and
**Google ADK** — plus raw **OpenRouter** model access, all unified behind one
FastAPI backend streaming Server-Sent Events to a React frontend.

Every run produces a structured `ExecutiveBrief` (summary, findings, risks,
recommendations, sources, confidence score) while emitting a live event trace:
steps, tool calls, guardrail triggers, human-in-the-loop interrupts, token
streams, artifacts, and run metrics (latency, tokens, estimated cost).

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
  catalog for 10 minutes and falls back to 6 curated featured models offline.
- **LangGraph checkpoints** live in `backend/data/langgraph_checkpoints.db`
  (SQLite via `AsyncSqliteSaver`); the time-travel replay endpoint forks state
  from any saved checkpoint.
- **ADK artifacts** are kept in an in-memory service for the session — they
  survive for the backend process lifetime and are downloadable as `.md`.
- CrewAI's synchronous `kickoff` is offloaded with `asyncio.to_thread` and its
  callbacks bridged onto the event loop, so SSE stays live during long runs.
