import asyncio
import json

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.brief import parse_executive_brief
from app.schemas.events import StreamEvent
from app.services.sse import format_sse, multiplex_event_streams
from app.tools import research_tools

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


def test_parse_executive_brief_json_and_prose():
    raw = json.dumps(
        {
            "title": "Q4 Report",
            "executive_summary": "Summary",
            "key_findings": ["finding"],
            "risks_and_counterpoints": ["risk"],
            "recommendations": ["rec"],
            "sources": [{"title": "Src", "url": "https://example.com"}],
            "confidence_score": 0.9,
        }
    )
    brief = parse_executive_brief(raw)
    assert brief.title == "Q4 Report"
    assert brief.key_findings == ["finding"]
    assert brief.sources[0].url == "https://example.com"

    prose = parse_executive_brief("plain prose output")
    assert prose.title == "Executive Brief"
    assert prose.executive_summary == "plain prose output"


def test_calculate_metrics_safe_eval():
    assert research_tools.calculate_metrics("2 + 3 * 4") == "14"
    assert research_tools.calculate_metrics("max(1, min(5, 2**10 % 100))") == "5"
    assert "Error" in research_tools.calculate_metrics("__import__('os')")
    assert "Error" in research_tools.calculate_metrics("1/0")


def test_verify_citations():
    claims = ["Revenue grew strongly in 2024"]
    sources = ["Company revenue grew strongly during fiscal 2024 overall"]
    result = json.loads(research_tools.verify_citations(claims, sources))
    assert result["total_claims"] == 1
    assert result["supported"] + result["weakly_supported"] + result["unsupported"] == 1


def test_fetch_url_excerpt_blocks_private_ips():
    assert "blocked" in research_tools.fetch_url_excerpt("http://127.0.0.1/")
    assert "blocked" in research_tools.fetch_url_excerpt("http://169.254.169.254/")
    assert "scheme" in research_tools.fetch_url_excerpt("file:///etc/passwd")


def test_format_sse_and_multiplex():
    async def gen(n: int, framework: str):
        for i in range(n):
            yield StreamEvent(
                event_type="token", framework=framework, run_id="r", data={"i": i}
            )

    async def run():
        events = [
            e
            async for e in multiplex_event_streams(
                [gen(2, "crewai"), gen(3, "adk")]
            )
        ]
        return events

    events = asyncio.run(run())
    assert len(events) == 5
    sse = format_sse(events[0])
    assert sse["event"] == "token"
    assert '"framework"' in sse["data"]
