"""LangGraph stack runner: StateGraph research pipeline with HITL + checkpoints."""

import asyncio
import json
import re
import time
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.config import get_settings
from app.schemas.brief import parse_executive_brief
from app.schemas.events import FrameworkName, StreamEvent
from app.schemas.requests import (
    LangGraphReplayRequest,
    LangGraphResumeRequest,
    LangGraphRunRequest,
)
from app.services.openrouter import openrouter_service
from app.tools import research_tools

_MISSING_KEY_MESSAGE = (
    "OPENROUTER_API_KEY is not configured. Add it to .env and restart."
)

EmitFn = Callable[[str, dict[str, Any]], None]
LlmFactory = Callable[[str], Any]


class BriefGraphState(TypedDict):
    topic: str
    model: str
    research_plan: str
    sources: list[dict[str, str]]
    research_notes: str
    draft: dict[str, Any]
    critique: str
    quality_score: int
    revision_count: int
    max_revisions: int
    enable_hitl: bool
    human_decision: str
    human_feedback: str
    final_brief: dict[str, Any]
    prompt_tokens: int
    completion_tokens: int
    tool_calls_count: int


# ---------------------------------------------------------------------------
# Checkpointer (shared AsyncSqliteSaver singleton)
# ---------------------------------------------------------------------------

_checkpointer: Any = None
_checkpointer_ctx: Any = None


async def get_checkpointer() -> Any:
    """Return the shared AsyncSqliteSaver, creating the DB file if needed."""
    global _checkpointer, _checkpointer_ctx
    if _checkpointer is None:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        settings = get_settings()
        db_path = settings.sqlite_db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        ctx = AsyncSqliteSaver.from_conn_string(db_path)
        _checkpointer_ctx = ctx
        _checkpointer = await ctx.__aenter__()
    return _checkpointer


def _reset_checkpointer() -> None:
    """Drop cached checkpointer references (used by tests)."""
    global _checkpointer, _checkpointer_ctx
    _checkpointer = None
    _checkpointer_ctx = None


def _default_llm_factory(model: str) -> Any:
    return openrouter_service.create_langchain_llm(model, temperature=0.2)


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def _usage_deltas(usage: dict[str, Any]) -> dict[str, int]:
    return {
        "prompt_tokens": int(usage.get("input_tokens", 0) or 0),
        "completion_tokens": int(usage.get("output_tokens", 0) or 0),
    }


def _extract_text(response: Any) -> str:
    content = getattr(response, "content", None)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                parts.append(str(block.get("text", "")))
            elif hasattr(block, "text"):
                parts.append(str(block.text))
        return " ".join(p for p in parts if p)
    return str(content or "")


def _extract_queries(plan_text: str) -> list[str]:
    text = plan_text.strip()
    # Strip markdown fences if the model wrapped the JSON.
    if text.startswith("```"):
        lines = [ln for ln in text.splitlines() if not ln.strip().startswith("```")]
        text = "\n".join(lines).strip()
    try:
        data = json.loads(text)
        queries = data.get("queries") if isinstance(data, dict) else None
        if isinstance(queries, list):
            return [str(q) for q in queries if str(q).strip()][:3]
    except (json.JSONDecodeError, AttributeError):
        pass
    # Fallback: treat non-empty lines as queries.
    queries = [ln.strip("-* \t") for ln in text.splitlines() if ln.strip()]
    return queries[:3] or [text[:120]]


def _parse_critique(text: str) -> tuple[int, str]:
    match = re.search(r"\b(10|[1-9])\b", text)
    score = int(match.group(1)) if match else 7
    score = max(1, min(10, score))
    return score, text.strip()[:1000]


def build_graph(
    *,
    llm_factory: LlmFactory | None = None,
    checkpointer: Any = None,
    emit: EmitFn | None = None,
):
    """Build and compile the research-brief StateGraph.

    ``llm_factory`` and ``emit`` are injectable so tests can substitute a
    fake LLM and capture events without touching OpenRouter.
    """
    llm_factory = llm_factory or _default_llm_factory
    emit = emit or (lambda _et, _data: None)

    async def _chat(state: BriefGraphState, prompt: str) -> tuple[str, dict[str, int]]:
        model = state.get("model") or get_settings().default_model
        llm = llm_factory(model)
        response = await llm.ainvoke(
            [{"role": "user", "content": prompt}]
        )
        usage = getattr(response, "usage_metadata", None) or {}
        return _extract_text(response), _usage_deltas(dict(usage))

    async def plan_research(state: BriefGraphState) -> dict[str, Any]:
        emit("step_started", {"node": "plan_research"})
        prompt = (
            f"Topic: {state['topic']}\n\n"
            "Act as a research planner. Produce 2-3 focused, distinct web "
            "search queries that would gather the best sources for an "
            "executive brief on this topic.\n\n"
            'Respond with ONLY a JSON object: {"queries": ["...", "..."]}'
        )
        text, usage = await _chat(state, prompt)
        queries = _extract_queries(text)
        emit("step_completed", {"node": "plan_research", "queries": queries})
        return {
            "research_plan": json.dumps({"queries": queries}),
            **usage,
        }

    async def gather_sources(state: BriefGraphState) -> dict[str, Any]:
        emit("step_started", {"node": "gather_sources"})
        try:
            plan = json.loads(state.get("research_plan") or "{}")
            queries = plan.get("queries") or [state["topic"]]
        except json.JSONDecodeError:
            queries = [state["topic"]]

        sources: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        notes_parts: list[str] = []
        tool_calls = int(state.get("tool_calls_count", 0) or 0)

        for query in queries[:3]:
            emit("tool_call", {"tool": "web_search", "query": query})
            results = await asyncio.to_thread(
                research_tools.web_search_results, query, 3
            )
            tool_calls += 1
            emit(
                "tool_result",
                {"tool": "web_search", "query": query, "count": len(results)},
            )
            for r in results:
                url = r.get("url", "")
                if url and url in seen_urls:
                    continue
                if url:
                    seen_urls.add(url)
                sources.append(
                    {
                        "title": r.get("title", ""),
                        "url": url,
                        "snippet": r.get("snippet", "")[:400],
                    }
                )
            notes_parts.append(
                f"## Search: {query}\n"
                + "\n".join(
                    f"- {r.get('title', '')}: {r.get('snippet', '')[:300]}"
                    for r in results
                )
            )

        emit("tool_call", {"tool": "wikipedia_lookup", "topic": state["topic"]})
        wiki_text = await asyncio.to_thread(
            research_tools.wikipedia_lookup, state["topic"]
        )
        tool_calls += 1
        emit("tool_result", {"tool": "wikipedia_lookup", "chars": len(wiki_text)})
        wiki_lines = wiki_text.splitlines()
        wiki_title = wiki_lines[0].removeprefix("Title:").strip() if wiki_lines else state["topic"]
        wiki_url = (
            wiki_lines[1].removeprefix("URL:").strip()
            if len(wiki_lines) > 1
            else ""
        )
        wiki_extract = wiki_text.split("\n\n", 1)[-1]
        if wiki_url and wiki_url not in seen_urls:
            seen_urls.add(wiki_url)
            sources.append(
                {
                    "title": wiki_title or state["topic"],
                    "url": wiki_url,
                    "snippet": wiki_extract[:400],
                }
            )
        notes_parts.append(f"## Wikipedia: {state['topic']}\n{wiki_text[:2000]}")

        research_notes = "\n\n".join(notes_parts)[:9000]
        emit(
            "step_completed",
            {"node": "gather_sources", "sources_count": len(sources)},
        )
        return {
            "sources": sources,
            "research_notes": research_notes,
            "tool_calls_count": tool_calls,
        }

    async def draft_brief(state: BriefGraphState) -> dict[str, Any]:
        emit("step_started", {"node": "draft_brief"})
        revision_parts: list[str] = []
        if state.get("critique"):
            revision_parts.append(f"Reviewer critique: {state['critique']}")
        if state.get("human_feedback"):
            revision_parts.append(f"Human feedback: {state['human_feedback']}")
        revision_block = (
            "\n\n" + "\n".join(revision_parts) if revision_parts else ""
        )
        sources_block = "\n".join(
            f"- {s.get('title', '')} ({s.get('url', '')}): {s.get('snippet', '')}"
            for s in (state.get("sources") or [])[:10]
        )
        prompt = (
            f"Topic: {state['topic']}\n\n"
            f"Research notes:\n{state.get('research_notes', '')[:6000]}\n\n"
            f"Sources:\n{sources_block}\n"
            f"{revision_block}\n\n"
            "Write an executive brief on this topic. Respond with ONLY a JSON "
            "object matching this schema: title (str), executive_summary "
            "(str), key_findings (list[str]), risks_and_counterpoints "
            "(list[str]), recommendations (list[str]), sources (list of "
            "{title,url,snippet}), confidence_score (0-1)."
        )
        text, usage = await _chat(state, prompt)
        brief = parse_executive_brief(text, fallback_title=f"Brief: {state['topic'][:60]}")
        updates: dict[str, Any] = {"draft": brief.model_dump(), **usage}
        # Every draft after the first is a revision (auto-critique loop or
        # human "revise"); counting here keeps revision_count bounded.
        if state.get("draft"):
            updates["revision_count"] = int(state.get("revision_count", 0) or 0) + 1
        emit(
            "step_completed",
            {"node": "draft_brief", "title": brief.title},
        )
        return updates

    async def critique_brief(state: BriefGraphState) -> dict[str, Any]:
        emit("step_started", {"node": "critique_brief"})
        draft = state.get("draft") or {}
        prompt = (
            "You are a rigorous editor reviewing an executive brief draft. "
            "Score its overall quality from 1 to 10 and give concise, "
            "actionable critique.\n\n"
            f"Draft JSON:\n{json.dumps(draft)[:4000]}\n\n"
            "Respond in this exact format:\nSCORE: <1-10>\nCRITIQUE: <text>"
        )
        text, usage = await _chat(state, prompt)
        score, critique = _parse_critique(text)
        emit("step_completed", {"node": "critique_brief", "quality_score": score})
        return {"quality_score": score, "critique": critique, **usage}

    async def human_approval(state: BriefGraphState) -> dict[str, Any]:
        decision = interrupt(
            {
                "draft": state.get("draft") or {},
                "critique": state.get("critique", ""),
                "quality_score": state.get("quality_score", 0),
                "revision_count": state.get("revision_count", 0),
            }
        )
        if not isinstance(decision, dict):
            decision = {"action": "approve"}
        action = decision.get("action", "approve")
        updates: dict[str, Any] = {"human_decision": action}
        if action == "edit":
            edited = decision.get("edited_brief") or {}
            if isinstance(edited, dict) and edited:
                updates["draft"] = {**(state.get("draft") or {}), **edited}
        elif action == "revise":
            updates["human_feedback"] = (
                decision.get("feedback") or "Please revise the draft."
            )
            updates["critique"] = ""
        emit("state_update", {"human_decision": action})
        return updates

    async def finalize_brief(state: BriefGraphState) -> dict[str, Any]:
        emit("step_started", {"node": "finalize_brief"})
        draft = state.get("draft") or {}
        brief = parse_executive_brief(
            draft, fallback_title=f"Brief: {state.get('topic', 'topic')[:60]}"
        )
        emit(
            "artifact_saved",
            {"kind": "executive_brief", "title": brief.title},
        )
        emit("step_completed", {"node": "finalize_brief", "title": brief.title})
        return {"final_brief": brief.model_dump()}

    def route_after_critique(state: BriefGraphState) -> str:
        score = int(state.get("quality_score", 0) or 0)
        revisions = int(state.get("revision_count", 0) or 0)
        max_revisions = int(state.get("max_revisions", 1) or 0)
        if score < 8 and revisions < max_revisions:
            return "draft_brief"
        if state.get("enable_hitl", True):
            return "human_approval"
        return "finalize_brief"

    def route_after_human(state: BriefGraphState) -> str:
        if state.get("human_decision") == "revise":
            return "draft_brief"
        return "finalize_brief"

    graph = StateGraph(BriefGraphState)
    graph.add_node("plan_research", plan_research)
    graph.add_node("gather_sources", gather_sources)
    graph.add_node("draft_brief", draft_brief)
    graph.add_node("critique_brief", critique_brief)
    graph.add_node("human_approval", human_approval)
    graph.add_node("finalize_brief", finalize_brief)

    graph.add_edge(START, "plan_research")
    graph.add_edge("plan_research", "gather_sources")
    graph.add_edge("gather_sources", "draft_brief")
    graph.add_edge("draft_brief", "critique_brief")
    graph.add_conditional_edges("critique_brief", route_after_critique)
    graph.add_conditional_edges("human_approval", route_after_human)
    graph.add_edge("finalize_brief", END)

    return graph.compile(checkpointer=checkpointer)


def get_graph_definition() -> dict[str, Any]:
    """Static metadata for the frontend graph visualization."""
    nodes = [
        "plan_research",
        "gather_sources",
        "draft_brief",
        "critique_brief",
        "human_approval",
        "finalize_brief",
    ]
    edges = [
        {"source": "START", "target": "plan_research"},
        {"source": "plan_research", "target": "gather_sources"},
        {"source": "gather_sources", "target": "draft_brief"},
        {"source": "draft_brief", "target": "critique_brief"},
        {
            "source": "critique_brief",
            "target": "draft_brief",
            "label": "score<8 & revisions left",
            "conditional": True,
        },
        {"source": "critique_brief", "target": "human_approval", "conditional": True},
        {"source": "critique_brief", "target": "finalize_brief", "conditional": True},
        {
            "source": "human_approval",
            "target": "draft_brief",
            "label": "revise",
            "conditional": True,
        },
        {
            "source": "human_approval",
            "target": "finalize_brief",
            "label": "approve/edit",
            "conditional": True,
        },
        {"source": "finalize_brief", "target": "END"},
    ]
    mermaid = (
        "graph LR\n"
        "  START --> plan_research\n"
        "  plan_research --> gather_sources\n"
        "  gather_sources --> draft_brief\n"
        "  draft_brief --> critique_brief\n"
        "  critique_brief -->|score<8 & revisions left| draft_brief\n"
        "  critique_brief -->|HITL enabled| human_approval\n"
        "  critique_brief -->|HITL disabled| finalize_brief\n"
        "  human_approval -->|revise| draft_brief\n"
        "  human_approval -->|approve / edit| finalize_brief\n"
        "  finalize_brief --> END\n"
    )
    return {"nodes": nodes, "edges": edges, "mermaid": mermaid}


# ---------------------------------------------------------------------------
# Public streaming API
# ---------------------------------------------------------------------------


def _missing_key_event(run_id: str, framework: FrameworkName) -> StreamEvent:
    return StreamEvent(
        event_type="error",
        framework=framework,
        run_id=run_id,
        data={"message": _MISSING_KEY_MESSAGE},
    )


def _initial_state(req: LangGraphRunRequest) -> dict[str, Any]:
    return {
        "topic": req.topic,
        "model": req.model,
        "research_plan": "",
        "sources": [],
        "research_notes": "",
        "draft": {},
        "critique": "",
        "quality_score": 0,
        "revision_count": 0,
        "max_revisions": req.max_revisions,
        "enable_hitl": req.enable_hitl,
        "human_decision": "",
        "human_feedback": "",
        "final_brief": {},
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "tool_calls_count": 0,
    }


def _snapshot_interrupts(snapshot: Any) -> list[Any]:
    interrupts = list(getattr(snapshot, "interrupts", None) or [])
    if not interrupts:
        for task in getattr(snapshot, "tasks", None) or []:
            interrupts.extend(getattr(task, "interrupts", None) or [])
    return interrupts


async def _emit_terminal_events(
    *,
    graph: Any,
    config: dict[str, Any],
    emit: EmitFn,
    thread_id: str,
    model: str,
    started: float,
) -> None:
    """After astream finishes: emit interrupt (if paused) or completion."""
    snapshot = await graph.aget_state(config)
    interrupts = _snapshot_interrupts(snapshot)
    if interrupts:
        values = [getattr(i, "value", i) for i in interrupts]
        emit(
            "interrupt",
            {
                "thread_id": thread_id,
                "interrupts": values,
                "message": "Run paused for human approval. Use the resume endpoint.",
            },
        )
    else:
        state = dict(getattr(snapshot, "values", {}) or {})
        prompt_tokens = int(state.get("prompt_tokens", 0) or 0)
        completion_tokens = int(state.get("completion_tokens", 0) or 0)
        total_tokens = prompt_tokens + completion_tokens
        latency_ms = int((time.monotonic() - started) * 1000)
        served_model = state.get("model") or model or "unknown"
        cost = openrouter_service.estimate_cost(
            served_model, prompt_tokens, completion_tokens
        )
        emit(
            "metrics",
            {
                "model_requested": served_model,
                "model_served": served_model,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "estimated_cost_usd": round(cost, 6),
                "latency_ms": latency_ms,
                "tool_calls_count": int(state.get("tool_calls_count", 0) or 0),
            },
        )
        emit(
            "run_completed",
            {
                "thread_id": thread_id,
                "brief": state.get("final_brief") or state.get("draft") or {},
                "quality_score": state.get("quality_score", 0),
                "revision_count": state.get("revision_count", 0),
                "sources_count": len(state.get("sources") or []),
            },
        )


async def _drive_graph(
    *,
    graph: Any,
    stream_input: Any,
    config: dict[str, Any],
    queue: asyncio.Queue[StreamEvent | None],
    emit: EmitFn,
    thread_id: str,
    model: str,
    started: float,
) -> None:
    try:
        async for _chunk in graph.astream(
            stream_input, config, stream_mode="updates"
        ):
            pass
        await _emit_terminal_events(
            graph=graph,
            config=config,
            emit=emit,
            thread_id=thread_id,
            model=model,
            started=started,
        )
    except Exception as exc:  # noqa: BLE001 - surface as SSE error event
        emit("error", {"message": str(exc), "thread_id": thread_id})
    finally:
        queue.put_nowait(None)


def _make_emitter(
    queue: asyncio.Queue[StreamEvent | None],
    run_id: str,
    framework: FrameworkName,
) -> EmitFn:
    def emit(event_type: str, data: dict[str, Any]) -> None:
        queue.put_nowait(
            StreamEvent(
                event_type=event_type,  # type: ignore[arg-type]
                framework=framework,
                run_id=run_id,
                data=data,
            )
        )

    return emit


async def stream_langgraph_run(
    req: LangGraphRunRequest,
    *,
    framework_tag: FrameworkName = "langgraph",
    llm_factory: LlmFactory | None = None,
) -> AsyncIterator[StreamEvent]:
    """Stream a new LangGraph research-brief run (may pause for HITL)."""
    run_id = str(uuid.uuid4())
    if not get_settings().has_api_key():
        yield _missing_key_event(run_id, framework_tag)
        return

    thread_id = req.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    queue: asyncio.Queue[StreamEvent | None] = asyncio.Queue()
    started = time.monotonic()
    emit = _make_emitter(queue, run_id, framework_tag)

    checkpointer = await get_checkpointer()
    graph = build_graph(
        llm_factory=llm_factory, checkpointer=checkpointer, emit=emit
    )

    emit(
        "run_started",
        {
            "thread_id": thread_id,
            "topic": req.topic,
            "model": req.model,
            "enable_hitl": req.enable_hitl,
            "max_revisions": req.max_revisions,
        },
    )

    driver = asyncio.create_task(
        _drive_graph(
            graph=graph,
            stream_input=_initial_state(req),
            config=config,
            queue=queue,
            emit=emit,
            thread_id=thread_id,
            model=req.model,
            started=started,
        )
    )
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
    finally:
        if not driver.done():
            driver.cancel()


async def stream_langgraph_resume(
    thread_id: str,
    req: LangGraphResumeRequest,
    *,
    framework_tag: FrameworkName = "langgraph",
    llm_factory: LlmFactory | None = None,
) -> AsyncIterator[StreamEvent]:
    """Resume a paused LangGraph run with a human decision."""
    run_id = str(uuid.uuid4())
    if not get_settings().has_api_key():
        yield _missing_key_event(run_id, framework_tag)
        return

    decision = {
        "action": req.action,
        "feedback": req.feedback,
        "edited_brief": req.edited_brief,
    }
    config = {"configurable": {"thread_id": thread_id}}
    queue: asyncio.Queue[StreamEvent | None] = asyncio.Queue()
    started = time.monotonic()
    emit = _make_emitter(queue, run_id, framework_tag)

    checkpointer = await get_checkpointer()
    graph = build_graph(
        llm_factory=llm_factory, checkpointer=checkpointer, emit=emit
    )

    emit(
        "run_started",
        {"thread_id": thread_id, "resume_action": req.action},
    )

    driver = asyncio.create_task(
        _drive_graph(
            graph=graph,
            stream_input=Command(resume=decision),
            config=config,
            queue=queue,
            emit=emit,
            thread_id=thread_id,
            model="",
            started=started,
        )
    )
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
    finally:
        if not driver.done():
            driver.cancel()


async def get_langgraph_checkpoints(thread_id: str) -> list[dict[str, Any]]:
    """Return persisted checkpoint snapshots for a thread (oldest first)."""
    checkpointer = await get_checkpointer()
    graph = build_graph(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": thread_id}}
    snapshots = [s async for s in graph.aget_state_history(config)]
    checkpoints = []
    for snap in reversed(snapshots):
        snap_config = getattr(snap, "config", {}) or {}
        configurable = snap_config.get("configurable", {})
        checkpoints.append(
            {
                "checkpoint_id": configurable.get("checkpoint_id", ""),
                "step": (getattr(snap, "metadata", {}) or {}).get("step", -1),
                "next": list(getattr(snap, "next", ()) or ()),
                "values": getattr(snap, "values", {}) or {},
            }
        )
    return checkpoints


async def stream_langgraph_replay(
    thread_id: str,
    req: LangGraphReplayRequest,
    *,
    framework_tag: FrameworkName = "langgraph",
    llm_factory: LlmFactory | None = None,
) -> AsyncIterator[StreamEvent]:
    """Replay the graph seeded with a past checkpoint's state values."""
    run_id = str(uuid.uuid4())
    if not get_settings().has_api_key():
        yield _missing_key_event(run_id, framework_tag)
        return

    queue: asyncio.Queue[StreamEvent | None] = asyncio.Queue()
    started = time.monotonic()
    emit = _make_emitter(queue, run_id, framework_tag)

    checkpointer = await get_checkpointer()
    graph = build_graph(
        llm_factory=llm_factory, checkpointer=checkpointer, emit=emit
    )

    cp_config = {
        "configurable": {
            "thread_id": thread_id,
            "checkpoint_id": req.checkpoint_id,
        }
    }
    snapshot = await graph.aget_state(cp_config)
    values = dict(getattr(snapshot, "values", {}) or {})
    if not values:
        emit(
            "error",
            {
                "message": f"Checkpoint {req.checkpoint_id} not found or empty.",
                "thread_id": thread_id,
            },
        )
        queue.put_nowait(None)
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
        return

    if req.model:
        values["model"] = req.model
    model = values.get("model") or get_settings().default_model

    emit(
        "run_started",
        {
            "thread_id": thread_id,
            "replay_checkpoint_id": req.checkpoint_id,
            "model": model,
        },
    )

    driver = asyncio.create_task(
        _drive_graph(
            graph=graph,
            stream_input=values,
            config={"configurable": {"thread_id": thread_id}},
            queue=queue,
            emit=emit,
            thread_id=thread_id,
            model=model,
            started=started,
        )
    )
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
    finally:
        if not driver.done():
            driver.cancel()
