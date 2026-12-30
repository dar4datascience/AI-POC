"""Composable ADK agent hierarchy for the research-brief pipeline.

Structure (default, linear)::

    research_brief_pipeline (SequentialAgent)
    ├── parallel_research (ParallelAgent)
    │   ├── web_research_agent   -> state["web_findings"]
    │   └── wiki_research_agent  -> state["wiki_findings"]
    ├── synthesizer_agent        -> state["draft_brief"]
    └── artifact_publisher_agent -> state["final_brief"] + saved artifact

With ``self_healing=True`` the synthesizer + a deterministic eval gate run
inside a ``LoopAgent``: the gate scores ``draft_brief`` with the Code Judge,
writes remediation feedback into ``state.researcher_instruction`` on failure,
and escalates (exits the loop) only when the release gate passes.
"""

from collections.abc import Callable
from typing import Any

from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.tools import FunctionTool, ToolContext
from google.genai import types

from app.config import get_settings
from app.schemas.brief import parse_executive_brief
from app.services.judges import build_remediation_feedback, run_code_judge
from app.services.openrouter import openrouter_service
from app.tools import research_tools

GuardrailEventFn = Callable[[str, dict[str, Any]], None]
"""Callback receiving (event_type, data) for guardrail/tool events."""


async def save_brief_artifact(
    markdown_content: str,
    filename: str = "executive_brief.md",
    tool_context: ToolContext | None = None,
) -> str:
    """Save the executive brief as a downloadable markdown artifact.

    Args:
        markdown_content: Full markdown text of the executive brief.
        filename: Artifact filename (defaults to executive_brief.md).
        tool_context: Injected by ADK; do not pass manually.
    """
    if tool_context is None:
        return "Error: tool_context unavailable; artifact was not saved."
    part = types.Part.from_bytes(
        data=markdown_content.encode("utf-8"), mime_type="text/markdown"
    )
    version = await tool_context.save_artifact(filename, part)
    return f"Artifact saved: {filename} (version {version})"


def make_eval_gate_tool(pass_threshold: int = 70) -> Callable[..., Any]:
    """Build the deterministic release-gate tool for the self-healing loop.

    The tool scores ``state.draft_brief`` with the Code Judge. On pass it
    sets ``actions.escalate`` (the native ``LoopAgent`` exit signal); on
    failure it writes remediation feedback into
    ``state.researcher_instruction`` so the next synthesis iteration
    addresses the exact failed checks.
    """

    def evaluate_and_gate(tool_context: ToolContext) -> dict[str, Any]:
        """Score state.draft_brief against the release gate (no arguments)."""
        raw_draft = tool_context.state.get("draft_brief", "")
        brief = parse_executive_brief(raw_draft)
        checks, code_score_pct = run_code_judge(brief)
        schema_ok = any(
            c.id == "schema_completeness" and c.passed for c in checks
        )
        passed = code_score_pct >= pass_threshold and schema_ok
        failed_checks = [c.label for c in checks if not c.passed]
        tool_context.state["eval_gate_result"] = {
            "passed": passed,
            "score_pct": code_score_pct,
            "pass_threshold": pass_threshold,
            "failed_checks": failed_checks,
        }
        if passed:
            tool_context.state["researcher_instruction"] = "Release gate passed."
            tool_context.actions.escalate = True
            return {
                "status": "passed",
                "score_pct": code_score_pct,
                "message": "Release gate passed; proceeding to publish artifact.",
            }
        feedback = build_remediation_feedback(checks, None)
        tool_context.state["researcher_instruction"] = feedback
        return {
            "status": "failed",
            "score_pct": code_score_pct,
            "remediation_feedback": feedback,
        }

    return evaluate_and_gate


def make_guardrail_callbacks(
    guardrails_enabled: bool,
    blocked_keywords: list[str],
    on_event: GuardrailEventFn | None = None,
) -> tuple[Callable[..., Any], Callable[..., Any]]:
    """Build ADK before/after tool callbacks with keyword guardrails.

    Returns ``(before_tool_callback, after_tool_callback)``. When
    ``guardrails_enabled`` is True, any tool call whose stringified args
    contain a blocked keyword (case-insensitive) is short-circuited with a
    ``{"blocked": True, "reason": ...}`` response and a
    ``guardrail_triggered`` event is emitted via ``on_event``.
    """
    keywords = [k.strip().lower() for k in blocked_keywords if k and k.strip()]

    def _tool_name(tool: Any) -> str:
        return str(getattr(tool, "name", "") or getattr(tool, "__name__", "tool"))

    def before_tool_callback(tool: Any, args: Any, tool_context: Any) -> Any:
        name = _tool_name(tool)
        if guardrails_enabled:
            args_text = str(args).lower()
            for kw in keywords:
                if kw in args_text:
                    reason = (
                        f"Guardrail policy blocked keyword '{kw}' "
                        f"in tool '{name}'"
                    )
                    if on_event is not None:
                        on_event(
                            "guardrail_triggered",
                            {"tool": name, "keyword": kw, "reason": reason},
                        )
                    return {"blocked": True, "reason": reason}
        if on_event is not None:
            on_event("tool_call", {"tool": name, "args": str(args)[:500]})
        return None

    def after_tool_callback(
        tool: Any, args: Any, tool_context: Any, tool_response: Any
    ) -> Any:
        name = _tool_name(tool)
        text = str(tool_response)
        truncated = len(text) > 8000
        if on_event is not None:
            on_event(
                "tool_result",
                {
                    "tool": name,
                    "chars": len(text),
                    "truncated": truncated,
                },
            )
        if truncated:
            return {"result": text[:8000] + "...[truncated]", "truncated": True}
        return None

    return before_tool_callback, after_tool_callback


def _make_agents(
    model: str,
    guardrails_enabled: bool,
    blocked_keywords: list[str],
    on_event: GuardrailEventFn | None,
    eval_gate_tool: Callable[..., Any] | None = None,
) -> tuple[LlmAgent, LlmAgent, LlmAgent, LlmAgent, LlmAgent | None]:
    llm = openrouter_service.create_adk_llm(model)
    before_cb, after_cb = make_guardrail_callbacks(
        guardrails_enabled, blocked_keywords, on_event
    )

    web_research_agent = LlmAgent(
        name="web_research_agent",
        model=llm,
        description=(
            "Searches the web for recent, credible sources on the topic and "
            "fetches promising pages for detail."
        ),
        instruction=(
            "Research the user's topic using web_search to find candidate "
            "sources, then fetch_url_excerpt on the most promising URLs to "
            "gather concrete facts, figures, and quotes. Write a concise "
            "research digest with source titles and URLs."
        ),
        tools=[
            FunctionTool(research_tools.web_search),
            FunctionTool(research_tools.fetch_url_excerpt),
        ],
        output_key="web_findings",
        before_tool_callback=before_cb,
        after_tool_callback=after_cb,
    )

    wiki_research_agent = LlmAgent(
        name="wiki_research_agent",
        model=llm,
        description=(
            "Looks up encyclopedic background on the topic via Wikipedia "
            "and computes supporting figures."
        ),
        instruction=(
            "Use wikipedia_lookup to get a solid overview of the topic, "
            "then use calculate_metrics for any quantitative comparisons "
            "that arise (growth rates, totals, ratios). Summarize the "
            "background context and verified figures."
        ),
        tools=[
            FunctionTool(research_tools.wikipedia_lookup),
            FunctionTool(research_tools.calculate_metrics),
        ],
        output_key="wiki_findings",
        before_tool_callback=before_cb,
        after_tool_callback=after_cb,
    )

    synthesizer_agent = LlmAgent(
        name="synthesizer_agent",
        model=llm,
        description=(
            "Combines web and wiki research into a structured executive "
            "brief draft and verifies claim coverage."
        ),
        instruction=(
            "Synthesize the web research findings ({web_findings}) and the "
            "encyclopedic findings ({wiki_findings}) into an executive "
            "brief. Use verify_citations to sanity-check that key claims "
            "are supported by the gathered sources. If a researcher "
            "instruction is present ({researcher_instruction?}), treat it "
            "as mandatory release-gate feedback from a previous failed "
            "attempt and revise the brief to resolve every listed issue. "
            "Output the brief as JSON with fields: title, "
            "executive_summary, key_findings, risks_and_counterpoints, "
            "recommendations, sources, confidence_score."
        ),
        tools=[FunctionTool(research_tools.verify_citations)],
        output_key="draft_brief",
        before_tool_callback=before_cb,
        after_tool_callback=after_cb,
    )

    artifact_publisher_agent = LlmAgent(
        name="artifact_publisher_agent",
        model=llm,
        description=(
            "Formats the draft brief as polished markdown and saves it as a "
            "run artifact."
        ),
        instruction=(
            "Take the draft brief ({draft_brief}) and produce a polished "
            "markdown executive brief (headings, bullet lists, a sources "
            "section). Call save_brief_artifact with the full markdown "
            "content, then return a one-paragraph confirmation summary as "
            "the final brief."
        ),
        tools=[FunctionTool(save_brief_artifact)],
        output_key="final_brief",
        before_tool_callback=before_cb,
        after_tool_callback=after_cb,
    )

    eval_gate_agent: LlmAgent | None = None
    if eval_gate_tool is not None:
        eval_gate_agent = LlmAgent(
            name="eval_gate_agent",
            model=llm,
            description=(
                "Scores the synthesized draft against the deterministic "
                "release gate and either escalates (pass) or injects "
                "remediation feedback for another heal iteration."
            ),
            instruction=(
                "Call the evaluate_and_gate tool to score "
                "state.draft_brief against the release gate, then report "
                "the verdict (passed/failed, score, and any remediation "
                "feedback) in one short paragraph. Always call the tool — "
                "never answer from memory."
            ),
            tools=[FunctionTool(eval_gate_tool)],
            output_key="eval_gate_summary",
            before_tool_callback=before_cb,
            after_tool_callback=after_cb,
        )

    return (
        web_research_agent,
        wiki_research_agent,
        synthesizer_agent,
        artifact_publisher_agent,
        eval_gate_agent,
    )


def build_root_agent(
    *,
    model: str | None = None,
    guardrails_enabled: bool = True,
    blocked_keywords: list[str] | None = None,
    on_event: GuardrailEventFn | None = None,
    self_healing: bool = False,
    max_heal_iterations: int = 2,
    pass_threshold: int = 70,
) -> SequentialAgent:
    """Build a fresh agent tree (used per-run so guardrails/model vary)."""
    model = model or get_settings().default_model
    keywords = (
        blocked_keywords
        if blocked_keywords is not None
        else ["example-blocked.com", "confidential"]
    )
    eval_gate_tool = (
        make_eval_gate_tool(pass_threshold=pass_threshold)
        if self_healing
        else None
    )
    web_agent, wiki_agent, synthesizer, publisher, eval_gate = _make_agents(
        model, guardrails_enabled, keywords, on_event, eval_gate_tool
    )
    parallel_research = ParallelAgent(
        name="parallel_research",
        description="Runs web and Wikipedia research in parallel.",
        sub_agents=[web_agent, wiki_agent],
    )
    synthesis_stage: Any = synthesizer
    if eval_gate is not None:
        # LoopAgent re-runs [synthesizer, eval_gate] until the gate
        # escalates (pass) or max_iterations is exhausted.
        synthesis_stage = LoopAgent(
            name="self_healing_loop",
            description=(
                "Self-healing synthesis loop: re-drafts the brief with "
                "release-gate remediation feedback until it passes."
            ),
            max_iterations=max_heal_iterations + 1,
            sub_agents=[synthesizer, eval_gate],
        )
    return SequentialAgent(
        name="research_brief_pipeline",
        description=(
            "End-to-end research pipeline: parallel research, synthesis "
            "into an executive brief, and artifact publication."
        ),
        sub_agents=[parallel_research, synthesis_stage, publisher],
    )


root_agent = build_root_agent()
