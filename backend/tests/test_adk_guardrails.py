"""ADK guardrail callback tests + agent package structure check."""

import json
from types import SimpleNamespace

from google.adk.agents import LoopAgent

from adk_agents.research_brief.agent import (
    build_root_agent,
    make_eval_gate_tool,
    make_guardrail_callbacks,
    root_agent,
)


def _tool(name: str = "web_search"):
    return SimpleNamespace(name=name)


def test_before_tool_callback_blocks_disallowed_keyword():
    events: list[tuple[str, dict]] = []
    before, _after = make_guardrail_callbacks(
        guardrails_enabled=True,
        blocked_keywords=["confidential", "example-blocked.com"],
        on_event=lambda et, data: events.append((et, data)),
    )
    result = before(
        _tool(), {"query": "find CONFIDENTIAL merger memos"}, tool_context=None
    )
    assert result is not None
    assert result["blocked"] is True
    assert "confidential" in result["reason"].lower()
    assert any(et == "guardrail_triggered" for et, _ in events)


def test_before_tool_callback_blocks_domain_keyword():
    before, _ = make_guardrail_callbacks(
        guardrails_enabled=True,
        blocked_keywords=["example-blocked.com"],
        on_event=None,
    )
    result = before(
        _tool(), {"url": "https://example-blocked.com/secret"}, tool_context=None
    )
    assert result is not None and result["blocked"] is True


def test_before_tool_callback_allows_when_guardrails_disabled():
    events: list[tuple[str, dict]] = []
    before, _ = make_guardrail_callbacks(
        guardrails_enabled=False,
        blocked_keywords=["confidential"],
        on_event=lambda et, data: events.append((et, data)),
    )
    result = before(_tool(), {"query": "confidential stuff"}, tool_context=None)
    assert result is None  # tool call proceeds
    assert any(et == "tool_call" for et, _ in events)


def test_before_tool_callback_allows_clean_args():
    before, _ = make_guardrail_callbacks(
        guardrails_enabled=True,
        blocked_keywords=["confidential"],
        on_event=None,
    )
    assert before(_tool(), {"query": "public market news"}, None) is None


def test_after_tool_callback_truncates_huge_response():
    _before, after = make_guardrail_callbacks(
        guardrails_enabled=True, blocked_keywords=[], on_event=None
    )
    big = "x" * 9000
    result = after(_tool(), {}, None, big)
    assert result is not None
    assert result["truncated"] is True
    assert len(result["result"]) < len(big)


def test_after_tool_callback_passes_normal_response():
    _before, after = make_guardrail_callbacks(
        guardrails_enabled=True, blocked_keywords=[], on_event=None
    )
    assert after(_tool(), {}, None, "short result") is None


def test_root_agent_pipeline_structure():
    assert root_agent.name == "research_brief_pipeline"
    sub_agents = root_agent.sub_agents
    assert len(sub_agents) == 3

    parallel = sub_agents[0]
    assert parallel.name == "parallel_research"
    assert len(parallel.sub_agents) == 2
    web_agent, wiki_agent = parallel.sub_agents
    assert web_agent.name == "web_research_agent"
    assert web_agent.output_key == "web_findings"
    assert wiki_agent.name == "wiki_research_agent"
    assert wiki_agent.output_key == "wiki_findings"

    synthesizer, publisher = sub_agents[1], sub_agents[2]
    assert synthesizer.name == "synthesizer_agent"
    assert synthesizer.output_key == "draft_brief"
    assert publisher.name == "artifact_publisher_agent"
    assert publisher.output_key == "final_brief"


def test_build_root_agent_custom_guardrails():
    agent = build_root_agent(
        model="openai/gpt-4o-mini",
        guardrails_enabled=False,
        blocked_keywords=["custom-bad-word"],
    )
    assert agent.name == "research_brief_pipeline"


# ---------------------------------------------------------------------------
# Self-healing LoopAgent release gate
# ---------------------------------------------------------------------------

_PASSING_DRAFT = {
    "title": "BLE Tracker Feasibility for Cyclists",
    "executive_summary": (
        "CONDITIONAL GO: BLE trackers are viable for Mexican cyclists only "
        "via certified Find Hub or a proprietary app. Landed cost is MXN "
        "1,500 per unit after 16% IVA and 8% duties, supporting MXN 2,500 "
        "retail with 45% margin."
    ),
    "key_findings": [
        (
            "Apple Find My accessory certification requires MFi membership and "
            "Find My specification compliance."
        ),
        (
            "Google Find Hub certification has a lower barrier and Android "
            "holds roughly 75% share in Mexico."
        ),
        "Eddystone support was deprecated; iBeacon remains practical.",
    ],
    "risks_and_counterpoints": [
        "IFT homologación adds 8-12 weeks and MXN 40,000 to launch.",
        "BOM at $6-$9 leaves thin margin at low volume.",
    ],
    "recommendations": [
        "Pursue Google Find Hub certification first given Android share.",
        "Validate detection rates across CDMX and Guadalajara.",
    ],
    "sources": [
        {
            "title": "Apple Find My accessory program MFi requirements",
            "url": "https://mfi.apple.com/find-my",
            "snippet": "Find My accessories require MFi certification.",
        },
        {
            "title": "Google Find Hub accessory certification",
            "url": "https://developers.google.com/find-hub",
            "snippet": "Find Hub certification joins the Android network.",
        },
        {
            "title": "Eddystone deprecation notice",
            "url": "https://github.com/google/eddystone",
            "snippet": "Eddystone deprecated; iBeacon remains.",
        },
    ],
    "confidence_score": 0.8,
}

_WEAK_DRAFT = {
    "title": "BLE trackers",
    "executive_summary": "Maybe a good idea.",
    "key_findings": ["People lose bikes."],
    "risks_and_counterpoints": ["Could be hard."],
    "recommendations": ["Try it."],
    "sources": [{"title": "x", "url": "not-a-url", "snippet": "x"}],
    "confidence_score": 0.3,
}


def _fake_tool_context(state: dict):
    return SimpleNamespace(
        state=state,
        actions=SimpleNamespace(escalate=False),
    )


def test_build_root_agent_self_healing_structure():
    agent = build_root_agent(
        model="openai/gpt-4o-mini",
        self_healing=True,
        max_heal_iterations=2,
        pass_threshold=70,
    )
    assert agent.name == "research_brief_pipeline"
    parallel, loop, publisher = agent.sub_agents
    assert parallel.name == "parallel_research"
    assert isinstance(loop, LoopAgent)
    assert loop.name == "self_healing_loop"
    assert loop.max_iterations == 3  # max_heal_iterations + 1
    assert [a.name for a in loop.sub_agents] == [
        "synthesizer_agent",
        "eval_gate_agent",
    ]
    assert publisher.name == "artifact_publisher_agent"


def test_eval_gate_tool_passes_and_escalates():
    tool = make_eval_gate_tool(pass_threshold=70)
    ctx = _fake_tool_context({"draft_brief": json.dumps(_PASSING_DRAFT)})
    result = tool(ctx)
    assert result["status"] == "passed"
    assert ctx.state["eval_gate_result"]["passed"] is True
    assert ctx.actions.escalate is True
    assert ctx.state["researcher_instruction"] == "Release gate passed."


def test_eval_gate_tool_fails_and_injects_feedback():
    tool = make_eval_gate_tool(pass_threshold=70)
    ctx = _fake_tool_context({"draft_brief": json.dumps(_WEAK_DRAFT)})
    result = tool(ctx)
    assert result["status"] == "failed"
    assert ctx.state["eval_gate_result"]["passed"] is False
    assert ctx.actions.escalate is False
    assert "release gate" in ctx.state["researcher_instruction"].lower()
    assert result["remediation_feedback"] == ctx.state["researcher_instruction"]


def test_eval_gate_tool_empty_draft_fails():
    tool = make_eval_gate_tool(pass_threshold=70)
    ctx = _fake_tool_context({})  # no draft_brief at all
    result = tool(ctx)
    assert result["status"] == "failed"
    assert ctx.actions.escalate is False
    assert ctx.state["eval_gate_result"]["score_pct"] < 70
