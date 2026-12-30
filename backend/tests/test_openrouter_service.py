"""OpenRouter service tests: cost estimation and fallback chain building."""

import pytest

from app.config import get_settings
from app.schemas.requests import OpenRouterCompareRequest
from app.services.openrouter import FEATURED_MODELS, OpenRouterService
from app.stacks.openrouter_runner import (
    build_fallback_chain,
    stream_compare_models,
)


def test_estimate_cost_uses_cached_pricing():
    svc = OpenRouterService()
    svc._pricing["test/model"] = (1e-6, 2e-6)  # $1/M prompt, $2/M completion
    cost = svc.estimate_cost("test/model", 1000, 500)
    assert cost == pytest.approx(0.001 + 0.001)


def test_estimate_cost_unknown_model_is_zero():
    svc = OpenRouterService()
    assert svc.estimate_cost("no/such-model", 1000, 1000) == 0.0


def test_featured_models_shape():
    assert len(FEATURED_MODELS) == 7
    for m in FEATURED_MODELS:
        assert m.id and m.name and m.provider
        assert m.tier in {"fast", "balanced", "budget", "reasoning", "free"}
        assert isinstance(m.supports_tools, bool)


def test_fallback_chain_normal():
    primary, fallbacks, chain = build_fallback_chain(
        ["a/1", "b/2", "c/3", "d/4"], simulate_primary_failure=False
    )
    assert primary == "a/1"
    assert fallbacks == ["b/2", "c/3", "d/4"]  # capped at 3
    assert chain == ["a/1", "b/2", "c/3", "d/4"]


def test_fallback_chain_simulated_failure():
    primary, fallbacks, chain = build_fallback_chain(
        ["a/1", "b/2", "c/3", "d/4"], simulate_primary_failure=True
    )
    # Simulated outage uses the batch-only variant of the primary so the
    # provider-level failure engages OpenRouter's models[] fallback.
    assert primary == "a/1:batch"
    assert fallbacks == ["b/2", "c/3", "d/4"]  # models[1:4], primary excluded
    assert chain[0] == primary
    assert chain[1:] == fallbacks


def test_fallback_chain_simulated_failure_single_model():
    primary, fallbacks, chain = build_fallback_chain(
        ["a/1"], simulate_primary_failure=True
    )
    assert primary == "a/1:batch"
    assert fallbacks == ["a/1"]  # falls back to the real primary itself
    assert chain == ["a/1:batch", "a/1"]


def test_fallback_chain_caps_at_three():
    _, fallbacks, _ = build_fallback_chain(
        ["a", "b", "c", "d", "e"], simulate_primary_failure=False
    )
    assert len(fallbacks) == 3


@pytest.mark.asyncio
async def test_compare_missing_api_key_yields_error(monkeypatch):
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "")
    req = OpenRouterCompareRequest(prompt="hi", models=["openai/gpt-4o-mini"])
    events = [e async for e in stream_compare_models(req)]
    assert len(events) == 1
    assert events[0].event_type == "error"
    assert "OPENROUTER_API_KEY" in events[0].data["message"]
