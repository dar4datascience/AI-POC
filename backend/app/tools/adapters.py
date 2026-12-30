"""Thin wrappers exposing the research tools to each agent framework."""

from collections.abc import Callable
from typing import Any

from app.tools import research_tools


def get_crewai_tools() -> list[Any]:
    """Return the research tools wrapped as CrewAI tools."""
    from crewai.tools import tool as crewai_tool

    @crewai_tool
    def web_search(query: str, max_results: int = 5) -> str:
        """Search the web via DuckDuckGo. Returns formatted results."""
        return research_tools.web_search(query, max_results)

    @crewai_tool
    def wikipedia_lookup(topic: str) -> str:
        """Look up a topic on English Wikipedia and return its summary."""
        return research_tools.wikipedia_lookup(topic)

    @crewai_tool
    def fetch_url_excerpt(url: str, max_chars: int = 2500) -> str:
        """Fetch a web page and return a cleaned text excerpt (SSRF-safe)."""
        return research_tools.fetch_url_excerpt(url, max_chars)

    @crewai_tool
    def verify_citations(claims: list[str], sources: list[str]) -> str:
        """Check keyword overlap between claims and source texts (JSON)."""
        return research_tools.verify_citations(claims, sources)

    @crewai_tool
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
