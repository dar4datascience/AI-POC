"""Research tool tests: SSRF guard, safe evaluator, citations, DDG cache."""

import json
from typing import ClassVar

import pytest

from app.tools import research_tools

# ---------------------------------------------------------------------------
# calculate_metrics (AST-only evaluator)
# ---------------------------------------------------------------------------


def test_calculate_metrics_basics():
    assert research_tools.calculate_metrics("2 + 3 * 4") == "14"
    assert research_tools.calculate_metrics("(2 + 3) * 4") == "20"
    assert research_tools.calculate_metrics("2 ** 10") == "1024"
    assert research_tools.calculate_metrics("10 % 3") == "1"
    assert research_tools.calculate_metrics("-5 + abs(-3)") == "-2"
    assert research_tools.calculate_metrics("min(3, 1, 2)") == "1"
    assert research_tools.calculate_metrics("max(3, 1, 2)") == "3"
    assert research_tools.calculate_metrics("round(3.14159, 2)") == "3.14"


def test_calculate_metrics_rejects_unsafe():
    for expr in [
        "__import__('os')",
        "open('/etc/passwd')",
        "1; import os",
        "'string'",
        "x + 1",
        "2 ** 100000",
    ]:
        result = research_tools.calculate_metrics(expr)
        assert result.startswith("Error"), f"{expr!r} should fail, got {result!r}"


# ---------------------------------------------------------------------------
# verify_citations
# ---------------------------------------------------------------------------


def test_verify_citations_supported_and_unsupported():
    claims = [
        "Revenue grew twenty percent in fiscal 2024",
        "The CEO was born in a small town in Portugal",
    ]
    sources = [
        (
            "Company reports show revenue grew 20% during fiscal year 2024 "
            "driven by cloud segment demand"
        )
    ]
    result = json.loads(research_tools.verify_citations(claims, sources))
    assert result["total_claims"] == 2
    assert result["supported"] + result["weakly_supported"] + result["unsupported"] == 2
    statuses = [c["status"] for c in result["claims"]]
    assert "supported" in statuses
    assert "unsupported" in statuses


def test_verify_citations_empty_claims():
    result = json.loads(research_tools.verify_citations([], ["src"]))
    assert "error" in result


# ---------------------------------------------------------------------------
# fetch_url_excerpt SSRF protection
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://127.0.0.1:8000/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/router",
        "http://[::1]/",
        "file:///etc/passwd",
        "ftp://example.com/x",
        "",
    ],
)
def test_fetch_url_excerpt_blocks_unsafe(url):
    result = research_tools.fetch_url_excerpt(url)
    assert result.startswith(("URL blocked", "Error")), result


def test_fetch_url_excerpt_blocks_localhost_hostname(monkeypatch):
    """localhost resolves to loopback -> must be blocked after DNS check."""
    result = research_tools.fetch_url_excerpt("http://localhost:8000/secret")
    assert "blocked" in result.lower() or "could not resolve" in result.lower()


class _FakeStreamResponse:
    def __init__(self, body: bytes, headers: dict[str, str], status: int = 200):
        self._body = body
        self.headers = headers
        self.status_code = status
        self.is_redirect = status in (301, 302, 303, 307, 308)
        self.charset_encoding = "utf-8"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def iter_bytes(self):
        yield self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeClient:
    "Minimal httpx.Client stand-in for offline fetch tests."

    def __init__(self, *args, **kwargs):
        self._responses = kwargs.pop("_responses", [])

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def stream(self, method, url):
        return self._responses.pop(0)


def test_fetch_url_excerpt_public_page(monkeypatch):
    html = (
        b"<html><head><title>Example</title>"
        b"<style>body{color:red}</style><script>bad()</script></head>"
        b"<body><h1>Hello</h1><p>World facts here.</p></body></html>"
    )
    fake_resp = _FakeStreamResponse(
        html, {"content-type": "text/html; charset=utf-8"}
    )

    monkeypatch.setattr(
        research_tools, "_resolve_host_ips", lambda host: ["93.184.216.34"]
    )
    monkeypatch.setattr(
        research_tools.httpx,
        "Client",
        lambda *a, **k: _FakeClient(_responses=[fake_resp]),
    )

    result = research_tools.fetch_url_excerpt("http://93.184.216.34/page")
    # literal public IP passes validation without DNS
    assert "Title: Example" in result
    assert "Hello" in result and "World facts here." in result
    assert "bad()" not in result and "color:red" not in result


# ---------------------------------------------------------------------------
# web_search caching (mocked DDGS)
# ---------------------------------------------------------------------------


class _FakeDDGS:
    calls: ClassVar[list[tuple]] = []

    def __init__(self, *args, **kwargs):
        pass

    def text(self, query, max_results=5, **kwargs):
        _FakeDDGS.calls.append((query, max_results))
        return [
            {"title": f"Result for {query}", "href": "https://x.test", "body": "snip"}
        ]


@pytest.fixture(autouse=True)
def _clear_search_cache():
    research_tools._search_cache.clear()
    _FakeDDGS.calls = []
    yield
    research_tools._search_cache.clear()


def test_web_search_cache_avoids_repeat_calls(monkeypatch):
    monkeypatch.setattr(research_tools, "DDGS", _FakeDDGS)

    first = research_tools.web_search("quantum computing", max_results=3)
    second = research_tools.web_search("  Quantum Computing ", max_results=3)
    assert first == second
    assert len(_FakeDDGS.calls) == 1  # case/whitespace-insensitive cache hit

    research_tools.web_search("quantum computing", max_results=5)
    assert len(_FakeDDGS.calls) == 2  # different max_results -> new call


def test_web_search_results_structured(monkeypatch):
    monkeypatch.setattr(research_tools, "DDGS", _FakeDDGS)
    results = research_tools.web_search_results("test query", max_results=2)
    assert results == [
        {"title": "Result for test query", "url": "https://x.test", "snippet": "snip"}
    ]
