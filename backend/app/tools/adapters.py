"""Thin wrappers exposing the research tools to each agent framework."""

from collections.abc import Callable
from typing import Any

from app.tools import research_tools

ToolEventHook = Callable[[str, str, dict[str, Any]], None]
"""Callback receiving (event_type, tool_name, data) for tool_call/tool_result."""


def get_crewai_tools(event_hook: ToolEventHook | None = None) -> list[Any]:
    """Return the research tools wrapped as CrewAI tools.

    When ``event_hook`` is provided it is invoked with ``tool_call`` before
    and ``tool_result`` after each tool execution.
    """
    from crewai.tools import tool as crewai_tool

    def _emit(event_type: str, tool_name: str, data: dict[str, Any]) -> None:
        if event_hook is not None:
            event_hook(event_type, tool_name, data)

    @crewai_tool
    def web_search(query: str, max_results: int = 5) -> str:
        """Search the web via DuckDuckGo. Returns formatted results."""
        _emit("tool_call", "web_search", {"query": query, "max_results": max_results})
        result = research_tools.web_search(query, max_results)
        _emit("tool_result", "web_search", {"result": result[:4000]})
        return result

    @crewai_tool
    def wikipedia_lookup(topic: str) -> str:
        """Look up a topic on English Wikipedia and return its summary."""
        _emit("tool_call", "wikipedia_lookup", {"topic": topic})
        result = research_tools.wikipedia_lookup(topic)
        _emit("tool_result", "wikipedia_lookup", {"result": result[:4000]})
        return result

    @crewai_tool
    def fetch_url_excerpt(url: str, max_chars: int = 2500) -> str:
        """Fetch a web page and return a cleaned text excerpt (SSRF-safe)."""
        _emit("tool_call", "fetch_url_excerpt", {"url": url, "max_chars": max_chars})
        result = research_tools.fetch_url_excerpt(url, max_chars)
        _emit("tool_result", "fetch_url_excerpt", {"result": result[:4000]})
        return result

    @crewai_tool
    def verify_citations(claims: list[str], sources: list[str]) -> str:
        """Check keyword overlap between claims and source texts (JSON)."""
        _emit(
            "tool_call",
            "verify_citations",
            {"claims": claims, "sources_count": len(sources)},
        )
        result = research_tools.verify_citations(claims, sources)
        _emit("tool_result", "verify_citations", {"result": result[:4000]})
        return result

    @crewai_tool
    def calculate_metrics(expression: str) -> str:
        """Safely evaluate an arithmetic expression (+ - * / ** %)."""
        _emit("tool_call", "calculate_metrics", {"expression": expression})
        result = research_tools.calculate_metrics(expression)
        _emit("tool_result", "calculate_metrics", {"result": result[:4000]})
        return result

    return [
        web_search,
        wikipedia_lookup,
        fetch_url_excerpt,
        verify_citations,
        calculate_metrics,
    ]


def get_langgraph_tools() -> list[Any]:
    """Return the research tools wrapped as LangChain/LangGraph tools."""
    from langchain_core.tools import tool as lc_tool

    @lc_tool
    def web_search(query: str, max_results: int = 5) -> str:
        """Search the web via DuckDuckGo. Returns formatted results."""
        return research_tools.web_search(query, max_results)

    @lc_tool
    def wikipedia_lookup(topic: str) -> str:
        """Look up a topic on English Wikipedia and return its summary."""
        return research_tools.wikipedia_lookup(topic)

    @lc_tool
    def fetch_url_excerpt(url: str, max_chars: int = 2500) -> str:
        """Fetch a web page and return a cleaned text excerpt (SSRF-safe)."""
        return research_tools.fetch_url_excerpt(url, max_chars)

    @lc_tool
    def verify_citations(claims: list[str], sources: list[str]) -> str:
        """Check keyword overlap between claims and source texts (JSON)."""
        return research_tools.verify_citations(claims, sources)

    @lc_tool
    def calculate_metrics(expression: str) -> str:
        """Safely evaluate an arithmetic expression (+ - * / ** %)."""
        return research_tools.calculate_metrics(expression)

    return [
        web_search,
        wikipedia_lookup,
        fetch_url_excerpt,
        verify_citations,
        calculate_metrics,
    ]


def get_adk_tools() -> list[Callable[..., str]]:
    """Return the research tools as plain typed functions for ADK.

    google-adk wraps plain Python functions in FunctionTool automatically.
    """
    return [
        research_tools.web_search,
        research_tools.wikipedia_lookup,
        research_tools.fetch_url_excerpt,
        research_tools.verify_citations,
        research_tools.calculate_metrics,
    ]
