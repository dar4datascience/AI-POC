"""CrewAI stack runner: sequential crew or Flow-orchestrated research brief."""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

from crewai import Agent, Crew, Process, Task
from crewai.flow.flow import Flow, listen, router, start
from crewai.types.usage_metrics import UsageMetrics

from app.config import get_settings
from app.schemas.brief import ExecutiveBrief, parse_executive_brief
from app.schemas.events import StreamEvent
from app.services.openrouter import openrouter_service
from app.tools.adapters import get_crewai_tools

_MISSING_KEY_MESSAGE = (
    "OPENROUTER_API_KEY is not configured. Add it to .env and restart."
)

EmitFn = Callable[[str, dict[str, Any]], None]


def _research_scope(topic: str) -> str:
    return (
        f"Produce a focused research scope for '{topic}': identify 2-3 "
        "high-value angles, the key questions to answer, and the types of "
        "sources that would be most credible."
    )


def _build_agents(
    llm: Any,
    tools_by_name: dict[str, Any],
    allow_delegation: bool,
) -> tuple[Agent, Agent, Agent]:
    researcher = Agent(
        role="Web Researcher",
        goal=(
            "Find credible, recent sources on the assigned topic using web "
            "search, Wikipedia, and direct page fetches."
        ),
        backstory=(
            "You are a meticulous research analyst who gathers factual, "
            "well-sourced information before anyone writes about it."
        ),
        tools=[
            tools_by_name["web_search"],
            tools_by_name["wikipedia_lookup"],
            tools_by_name["fetch_url_excerpt"],
        ],
        llm=llm,
        allow_delegation=allow_delegation,
        verbose=False,
    )
    analyst = Agent(
        role="Fact Analyst",
        goal=(
            "Verify claims in research output, check citation coverage, and "
            "compute supporting metrics."
        ),
        backstory=(
            "You are a skeptical fact-checker who validates claims against "
            "sources and quantifies confidence."
        ),
        tools=[
            tools_by_name["verify_citations"],
            tools_by_name["calculate_metrics"],
        ],
        llm=llm,
        allow_delegation=allow_delegation,
        verbose=False,
    )
    writer = Agent(
        role="Executive Brief Writer",
        goal=(
            "Synthesize verified research into a concise, decision-ready "
            "executive brief with findings, risks, and recommendations."
        ),
        backstory=(
            "You are an executive communications specialist who turns complex "
            "research into crisp leadership-ready briefs."
        ),
        llm=llm,
        allow_delegation=False,
        verbose=False,
    )
    return researcher, analyst, writer


def _build_tasks(
    topic: str,
    researcher: Agent,
    analyst: Agent,
    writer: Agent,
    feedback: str = "",
) -> list[Task]:
    feedback_block = (
        f"\n\nIMPORTANT reviewer feedback to address: {feedback}" if feedback else ""
    )
    research_task = Task(
        description=(
            f"Research the topic '{topic}' thoroughly. Use web search, "
            "Wikipedia lookups, and URL fetches to gather 3-5 credible "
            "sources. Capture key facts, dates, figures, and direct quotes "
            "with their source URLs."
        ),
        agent=researcher,
        expected_output=(
            "A structured research digest listing sources (title + URL), "
            "key facts, and notable data points."
        ),
    )
    analysis_task = Task(
        description=(
            "Review the research digest. Use verify_citations to check that "
            "key claims are supported by the gathered sources, and use "
            "calculate_metrics for any quantitative claims (growth rates, "
            "totals, comparisons). Report which claims are well-supported "
            "and which are weak."
        ),
        agent=analyst,
        context=[research_task],
        expected_output=(
            "A verification report: supported vs weak claims, computed "
            "metrics, and confidence notes."
        ),
    )
    brief_task = Task(
        description=(
            "Synthesize the research digest and verification report into an "
            "executive brief. Populate every field of the ExecutiveBrief "
            "schema: title, executive_summary, key_findings, "
            "risks_and_counterpoints, recommendations, sources (title/url/"
            "snippet), and confidence_score (0-1)." + feedback_block
        ),
        agent=writer,
        context=[research_task, analysis_task],
        expected_output="A complete ExecutiveBrief JSON object.",
        output_pydantic=ExecutiveBrief,
    )
    return [research_task, analysis_task, brief_task]


def _kickoff_crew(
    *,
    topic: str,
    model: str,
    process: str,
    allow_delegation: bool,
    temperature: float,
    emit: EmitFn,
    feedback: str = "",
) -> dict[str, Any]:
    """Build and run the 3-agent crew synchronously. Returns payload dict."""
    llm = openrouter_service.create_crewai_llm(model, temperature)

    tool_events: dict[str, int] = {"count": 0}

    def tool_hook(event_type: str, tool_name: str, data: dict[str, Any]) -> None:
        if event_type == "tool_call":
            tool_events["count"] += 1
        emit(event_type, {"tool": tool_name, **data})

    tools = {t.name: t for t in get_crewai_tools(event_hook=tool_hook)}
    researcher, analyst, writer = _build_agents(llm, tools, allow_delegation)
    tasks = _build_tasks(topic, researcher, analyst, writer, feedback)

    def step_cb(answer: Any) -> None:
        tool = getattr(answer, "tool", None)
        if tool:
            emit(
                "state_update",
                {
                    "kind": "agent_action",
                    "tool": tool,
                    "input": str(getattr(answer, "tool_input", ""))[:300],
                },
            )
        else:
            emit(
                "state_update",
                {
                    "kind": "agent_step",
                    "output": str(getattr(answer, "text", ""))[:400],
                },
            )

    task_names = [t.description.split(".")[0][:80] for t in tasks]
    for i, name in enumerate(task_names):
        emit(
            "step_started",
            {"step": f"task_{i + 1}", "task": name, "index": i, "total": len(tasks)},
        )

    def task_cb(output: Any) -> None:
        emit(
            "step_completed",
            {
                "task": str(getattr(output, "description", ""))[:120],
                "agent": str(getattr(output, "agent", "")),
                "output_preview": str(getattr(output, "raw", ""))[:500],
            },
        )

    crew_kwargs: dict[str, Any] = {
        "agents": [researcher, analyst, writer],
        "tasks": tasks,
        "verbose": False,
        "step_callback": step_cb,
        "task_callback": task_cb,
    }
    if process == "hierarchical":
        crew = Crew(
            process=Process.hierarchical,
            manager_llm=llm,
            **crew_kwargs,
        )
    else:
        crew = Crew(process=Process.sequential, **crew_kwargs)

    result = crew.kickoff()

    usage = getattr(result, "token_usage", None)
    brief_source = (
        getattr(result, "pydantic", None)
        or getattr(result, "json_dict", None)
        or getattr(result, "raw", "")
    )
    brief = parse_executive_brief(brief_source, fallback_title=f"Brief: {topic[:60]}")

    return {
        "brief": brief,
        "raw": getattr(result, "raw", ""),
        "token_usage": usage,
        "tool_calls_count": tool_events["count"],
    }


def _is_empty_llm_error(exc: Exception) -> bool:
    return "returned no content" in str(exc)


def _kickoff_crew_with_retry(
    *,
    emit: EmitFn,
    max_attempts: int = 3,
    **kwargs: Any,
) -> dict[str, Any]:
    """Run the crew, retrying when the provider returns empty LLM answers.

    Reasoning models occasionally answer with neither content nor tool calls;
    CrewAI only retries that once internally before failing the whole crew.
    """
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return _kickoff_crew(emit=emit, **kwargs)
        except Exception as exc:
            last_exc = exc
            if attempt < max_attempts and _is_empty_llm_error(exc):
                emit(
                    "state_update",
                    {
                        "kind": "llm_retry",
                        "attempt": attempt + 1,
                        "detail": str(exc)[:200],
                    },
                )
                continue
            raise
    assert last_exc is not None
    raise last_exc


def _payload_to_events_data(payload: dict[str, Any]) -> dict[str, Any]:
    brief: ExecutiveBrief = payload["brief"]
    usage = payload.get("token_usage")
    usage_dict = (
        usage.model_dump() if isinstance(usage, UsageMetrics) else (usage or {})
    )
    return {
        "brief": brief.model_dump(),
        "raw_pydantic": brief.model_dump(),
        "raw": payload.get("raw", ""),
        "token_usage": usage_dict,
        "tool_calls_count": payload.get("tool_calls_count", 0),
    }


async def stream_crewai_run(
    topic: str,
    model: str,
    *,
    process: str = "sequential",
    allow_delegation: bool = False,
    temperature: float = 0.2,
    use_flow: bool = True,
) -> AsyncIterator[StreamEvent]:
    """Stream a CrewAI research-brief run as SSE events."""
    run_id = str(uuid.uuid4())
    if not get_settings().has_api_key():
        yield StreamEvent(
            event_type="error",
            framework="crewai",
            run_id=run_id,
            data={"message": _MISSING_KEY_MESSAGE},
        )
        return

    # Warm the model catalog so create_crewai_llm can resolve context_window_size.
    await openrouter_service.get_models()

    queue: asyncio.Queue[StreamEvent | None] = asyncio.Queue()
    loop = asyncio.get_running_loop()
    started = time.monotonic()

    def emit(event_type: str, data: dict[str, Any]) -> None:
        event = StreamEvent(
            event_type=event_type,  # type: ignore[arg-type]
            framework="crewai",
            run_id=run_id,
            data=data,
        )
        try:
            loop.call_soon_threadsafe(queue.put_nowait, event)
        except RuntimeError:
            pass  # event loop already closed during shutdown

    async def _run_payload(feedback: str = "") -> dict[str, Any]:
        return await asyncio.to_thread(
            _kickoff_crew_with_retry,
            topic=topic,
            model=model,
            process=process,
            allow_delegation=allow_delegation,
            temperature=temperature,
            emit=emit,
            feedback=feedback,
        )

    class ResearchBriefFlow(Flow):
        """Lab-mode orchestration: scope -> crew -> evaluate -> finalize/polish."""

        @start()
        def scope_topic(self) -> str:
            emit("step_started", {"stage": "scope_topic", "detail": "scope"})
            scope = _research_scope(topic)
            emit("step_completed", {"stage": "scope_topic", "detail": scope[:300]})
            return scope

        @listen(scope_topic)
        async def run_research_crew(self, scope: str) -> dict[str, Any]:
            emit(
                "step_started",
                {"stage": "run_research_crew", "detail": "crew kickoff"},
            )
            payload = await _run_payload()
            self.state["crew_payload"] = payload
            emit(
                "step_completed",
                {
                    "stage": "run_research_crew",
                    "detail": f"confidence={payload['brief'].confidence_score}",
                },
            )
            return payload

        @router(run_research_crew)
        def evaluate_brief(self, payload: dict[str, Any]) -> str:
            emit("step_started", {"stage": "evaluate_brief", "detail": "score"})
            brief: ExecutiveBrief = payload["brief"]
            approved = (
                brief.confidence_score >= 0.7 and len(brief.key_findings) >= 2
            )
            verdict = "approved" if approved else "needs_polish"
            emit(
                "step_completed",
                {"stage": "evaluate_brief", "detail": verdict},
            )
            return verdict

        @listen("approved")
        def finalize(self, _trigger: Any = None) -> dict[str, Any]:
            emit("step_started", {"stage": "finalize", "detail": "ship it"})
            payload = self.state.get("crew_payload") or {}
            emit("step_completed", {"stage": "finalize", "detail": "done"})
            return payload

        @listen("needs_polish")
        async def polish(self, _trigger: Any = None) -> dict[str, Any]:
            emit("step_started", {"stage": "polish", "detail": "revise draft"})
            feedback = (
                "The previous draft needs stronger key findings, clearer "
                "risks, and more concrete recommendations."
            )
            payload = await _run_payload(feedback=feedback)
            self.state["crew_payload"] = payload
            emit("step_completed", {"stage": "polish", "detail": "revised"})
            return payload

    def worker() -> None:
        try:
            emit(
                "run_started",
                {
                    "topic": topic,
                    "model": model,
                    "process": process,
                    "use_flow": use_flow,
                    "allow_delegation": allow_delegation,
                },
            )
            if use_flow:
                flow = ResearchBriefFlow()
                payload = flow.kickoff()
                if not isinstance(payload, dict) or "brief" not in payload:
                    payload = flow.state.get("crew_payload") or {}
            else:
                payload = _kickoff_crew_with_retry(
                    topic=topic,
                    model=model,
                    process=process,
                    allow_delegation=allow_delegation,
                    temperature=temperature,
                    emit=emit,
                )

            latency_ms = int((time.monotonic() - started) * 1000)
            brief: ExecutiveBrief = payload["brief"]
            usage = payload.get("token_usage")
            prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
            completion_tokens = int(
                getattr(usage, "completion_tokens", 0) or 0
            )
            total_tokens = int(getattr(usage, "total_tokens", 0) or 0)
            if not total_tokens:
                total_tokens = prompt_tokens + completion_tokens
            cost = openrouter_service.estimate_cost(
                model, prompt_tokens, completion_tokens
            )

            emit(
                "metrics",
                {
                    "model_requested": model,
                    "model_served": model,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens,
                    "estimated_cost_usd": round(cost, 6),
                    "latency_ms": latency_ms,
                    "tool_calls_count": payload.get("tool_calls_count", 0),
                },
            )
            emit(
                "artifact_saved",
                {"kind": "executive_brief", "title": brief.title},
            )
            emit(
                "run_completed",
                _payload_to_events_data(payload)
                | {"latency_ms": latency_ms, "mode": "flow" if use_flow else "crew"},
            )
        except Exception as exc:  # noqa: BLE001 - surface as SSE error event
            emit("error", {"message": str(exc)})
        finally:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, None)
            except RuntimeError:
                pass

    task = asyncio.create_task(asyncio.to_thread(worker))
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
    finally:
        if not task.done():
            task.cancel()
