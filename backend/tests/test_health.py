"""Router-level tests: health, presets, graph definition, models (mocked)."""

import json

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services.openrouter import openrouter_service

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert isinstance(body["api_key_configured"], bool)
    assert body["default_model"] == "openai/gpt-4o-mini"
    assert set(body["sdk_versions"]) == {
        "crewai",
        "langgraph",
        "google_adk",
        "openai",
        "litellm",
    }
    assert "openrouter_api_key" not in body


def test_arena_presets():
    resp = client.get("/api/arena/presets")
    assert resp.status_code == 200
    presets = resp.json()["presets"]
    assert len(presets) == 4
    for preset in presets:
        assert preset["id"]
        assert preset["title"]
        assert preset["topic"]
        assert preset["category"]


def test_langgraph_graph_definition():
    resp = client.get("/api/langgraph/graph")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) >= {"nodes", "edges", "mermaid"}
    assert len(body["nodes"]) == 6
    assert "human_approval" in body["nodes"]
    assert "mermaid" in body and "graph" in body["mermaid"]


@pytest.mark.asyncio
async def test_openrouter_models_endpoint(monkeypatch):
    fake_models = [
        {"id": "openai/gpt-4o-mini", "name": "GPT-4o mini"},
        {"id": "google/gemini-2.5-flash", "name": "Gemini Flash"},
    ]

    async def fake_get_models(force_refresh: bool = False):
        return fake_models

    monkeypatch.setattr(openrouter_service, "get_models", fake_get_models)
    resp = client.get("/api/openrouter/models")
    assert resp.status_code == 200
    assert resp.json() == fake_models


def _sse_payloads(resp) -> list[dict]:
    return [
        json.loads(line.removeprefix("data:").strip())
        for line in resp.text.splitlines()
        if line.startswith("data:")
    ]


@pytest.mark.parametrize("path", ["/api/crewai/run", "/api/arena/run"])
def test_sse_run_endpoints_emit_error_event_without_api_key(
    path, monkeypatch
):
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "")
    resp = client.post(path, json={"topic": "Test topic"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = _sse_payloads(resp)
    assert events, "expected at least one SSE event"
    error_events = [e for e in events if e.get("event_type") == "error"]
    assert error_events, f"expected an error event, got {events!r}"
    assert error_events[0]["data"]["message"]
