"""ADK guardrail callback tests + agent package structure check."""

from types import SimpleNamespace

from adk_agents.research_brief.agent import (
    build_root_agent,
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
