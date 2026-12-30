"""End-to-end LangGraph HITL test with a fake LLM - fully offline."""

import json

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.config import get_settings
from app.schemas.requests import LangGraphResumeRequest, LangGraphRunRequest
from app.stacks import langgraph_runner as lg
from app.tools import research_tools

BRIEF_JSON = {
    "title": "Test Executive Brief",
    "executive_summary": "A solid summary of the research topic.",
    "key_findings": ["Finding one", "Finding two", "Finding three"],
    "risks_and_counterpoints": ["Risk one: limited data"],
    "recommendations": ["Recommendation one"],
    "sources": [
        {"title": "Source A", "url": "https://a.test", "snippet": "alpha"}
    ],
    "confidence_score": 0.85,
}


class FakeResponse:
    def __init__(self, text: str):
        self.content = text
        self.usage_metadata = {
            "input_tokens": 11,
            "output_tokens": 22,
            "total_tokens": 33,
        }


class FakeLLM:
    """Minimal chat-model stub: routes on prompt keywords."""

    def __init__(self, responder):
        self._respond = responder
        self.calls: list[str] = []

    async def ainvoke(self, messages):
        prompt = _message_text(messages[-1])
        self.calls.append(prompt)
        return FakeResponse(self._respond(prompt))


def _message_text(message) -> str:
    if isinstance(message, dict):
        return str(message.get("content", ""))
    content = getattr(message, "content", "")
    if isinstance(content, list):
        return " ".join(str(getattr(p, "text", p)) for p in content)
    return str(content)


def fake_responder(prompt: str) -> str:
    if "research planner" in prompt:
        return json.dumps({"queries": ["alpha query", "beta query"]})
    if "SCORE:" in prompt:
        return "SCORE: 9\nCRITIQUE: Draft is solid, well sourced, and actionable."
    return json.dumps(BRIEF_JSON)


@pytest.fixture
def fake_llm_factory():
    def factory(model: str):
        return FakeLLM(fake_responder)

    return factory


@pytest.fixture
def patched_env(monkeypatch):
    """Offline env: fake API key, in-memory checkpointer, stubbed tools."""
    saver = InMemorySaver()

    async def fake_checkpointer():
        return saver

    monkeypatch.setattr(lg, "get_checkpointer", fake_checkpointer)
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "sk-test-fake")
    monkeypatch.setattr(
        research_tools,
        "web_search_results",
        lambda query, max_results=5: [
            {
                "title": f"Result-{query}",
                "url": f"https://r.test/{query}",
                "snippet": f"snippet for {query}",
            }
        ],
    )
    monkeypatch.setattr(
        research_tools,
        "wikipedia_lookup",
        lambda topic: (
            f"Title: {topic}\nURL: https://en.wikipedia.org/wiki/Test\n\n"
            f"Wiki extract about {topic}."
        ),
    )
    return saver


@pytest.mark.asyncio
async def test_langgraph_hitl_full_cycle(patched_env, fake_llm_factory):
    req = LangGraphRunRequest(
        topic="Test research topic",
        model="fake/model",
        enable_hitl=True,
        max_revisions=1,
    )
    events = [
        e async for e in lg.stream_langgraph_run(req, llm_factory=fake_llm_factory)
    ]

    event_types = [e.event_type for e in events]
    # Graph ran through all nodes then paused for human approval.
    assert "run_started" in event_types
    assert "step_started" in event_types
    assert "step_completed" in event_types
    assert "tool_call" in event_types
    assert "tool_result" in event_types
    assert "interrupt" in event_types
    assert "run_completed" not in event_types  # paused, not finished

    run_started = next(e for e in events if e.event_type == "run_started")
    thread_id = run_started.data["thread_id"]
    assert thread_id

    interrupt_event = next(e for e in events if e.event_type == "interrupt")
    assert interrupt_event.data["thread_id"] == thread_id
    assert interrupt_event.data["interrupts"]

    # Checkpoints were persisted by the sqlite/in-memory saver.
    checkpoints = await lg.get_langgraph_checkpoints(thread_id)
    assert len(checkpoints) >= 2
    assert all(c["checkpoint_id"] for c in checkpoints)

    # Approve resumes the graph to completion with a valid brief.
    resume_req = LangGraphResumeRequest(action="approve")
    resume_events = [
        e
        async for e in lg.stream_langgraph_resume(
            thread_id, resume_req, llm_factory=fake_llm_factory
        )
    ]
    resume_types = [e.event_type for e in resume_events]
    assert "run_completed" in resume_types
    assert "interrupt" not in resume_types

    completed = next(e for e in resume_events if e.event_type == "run_completed")
    assert completed.data["thread_id"] == thread_id
    brief = completed.data["brief"]
    assert brief["title"] == "Test Executive Brief"
    assert brief["executive_summary"]
    assert isinstance(brief["key_findings"], list) and brief["key_findings"]
    assert isinstance(brief["recommendations"], list)
    assert 0.0 <= brief["confidence_score"] <= 1.0

    metrics = next(e for e in resume_events if e.event_type == "metrics")
    assert metrics.data["prompt_tokens"] > 0
    assert metrics.data["tool_calls_count"] >= 2


@pytest.mark.asyncio
async def test_langgraph_hitl_disabled_completes(patched_env, fake_llm_factory):
    req = LangGraphRunRequest(
        topic="No human in loop",
        model="fake/model",
        enable_hitl=False,
        max_revisions=0,
    )
    events = [
        e async for e in lg.stream_langgraph_run(req, llm_factory=fake_llm_factory)
    ]
    event_types = [e.event_type for e in events]
    assert "run_completed" in event_types
    assert "interrupt" not in event_types
    completed = next(e for e in events if e.event_type == "run_completed")
    assert completed.data["brief"]["title"] == "Test Executive Brief"


@pytest.mark.asyncio
async def test_langgraph_revise_then_approve(patched_env, fake_llm_factory):
    req = LangGraphRunRequest(
        topic="Revision flow",
        model="fake/model",
        enable_hitl=True,
        max_revisions=1,
    )
    events = [e async for e in lg.stream_langgraph_run(req, llm_factory=fake_llm_factory)]
    thread_id = next(
        e for e in events if e.event_type == "run_started"
    ).data["thread_id"]

    # Human asks for a revision -> graph loops back through draft/critique
    # and pauses at human_approval a second time.
    revise_events = [
        e
        async for e in lg.stream_langgraph_resume(
            thread_id,
            LangGraphResumeRequest(action="revise", feedback="Add more sources"),
            llm_factory=fake_llm_factory,
        )
    ]
    revise_types = [e.event_type for e in revise_events]
    assert "interrupt" in revise_types  # paused again for approval

    approve_events = [
        e
        async for e in lg.stream_langgraph_resume(
            thread_id,
            LangGraphResumeRequest(action="approve"),
            llm_factory=fake_llm_factory,
        )
    ]
    assert "run_completed" in [e.event_type for e in approve_events]
