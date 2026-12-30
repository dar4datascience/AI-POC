"""OpenRouter stack runners: model comparison and fallback-chain demo."""

import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from app.config import get_settings
from app.schemas.events import StreamEvent
from app.schemas.requests import OpenRouterCompareRequest, OpenRouterFallbackRequest
from app.services.openrouter import openrouter_service
from app.services.sse import multiplex_event_streams

_MISSING_KEY_MESSAGE = (
    "OPENROUTER_API_KEY is not configured. Add it to .env and restart."
)


def _missing_key_event(run_id: str) -> StreamEvent:
    return StreamEvent(
        event_type="error",
        framework="openrouter",
        run_id=run_id,
        data={"message": _MISSING_KEY_MESSAGE},
    )


def _build_messages(prompt: str) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "You are a concise, accurate assistant. Answer directly "
                "and keep responses under 300 words."
            ),
        },
        {"role": "user", "content": prompt},
    ]


async def _stream_single_model(
    model: str,
    req: OpenRouterCompareRequest,
    run_id: str,
    results: dict[str, dict[str, Any]],
) -> AsyncIterator[StreamEvent]:
    """Stream one model's completion, emitting token/metrics events."""
    yield StreamEvent(
        event_type="step_started",
        framework="openrouter",
        run_id=run_id,
        data={"model": model, "step": "llm_completion"},
    )

    client = openrouter_service.create_async_client()
    start = time.monotonic()
    ttft_ms: int | None = None
    model_served = model
    content_parts: list[str] = []
    usage: Any = None

    try:
        stream = await client.chat.completions.create(
            model=model,
            messages=_build_messages(req.prompt),
            stream=True,
            stream_options={"include_usage": True},
            temperature=req.temperature,
            max_tokens=req.max_tokens,
        )
        async for chunk in stream:
            if getattr(chunk, "model", None):
                model_served = chunk.model
            delta = ""
            if chunk.choices:
                delta = chunk.choices[0].delta.content or ""
            if delta:
                if ttft_ms is None:
                    ttft_ms = int((time.monotonic() - start) * 1000)
                content_parts.append(delta)
                yield StreamEvent(
                    event_type="token",
                    framework="openrouter",
                    run_id=run_id,
                    data={"model": model, "delta": delta},
                )
            if getattr(chunk, "usage", None):
                usage = chunk.usage
    except Exception as exc:  # noqa: BLE001 - surface as SSE error event
        yield StreamEvent(
            event_type="error",
            framework="openrouter",
            run_id=run_id,
            data={"model": model, "message": str(exc)},
        )
        return

    latency_ms = int((time.monotonic() - start) * 1000)
    prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
    total_tokens = int(getattr(usage, "total_tokens", 0) or 0)
    if not total_tokens:
        total_tokens = prompt_tokens + completion_tokens
    elapsed_s = max(latency_ms / 1000, 0.001)
    tokens_per_sec = round(completion_tokens / elapsed_s, 1) if completion_tokens else 0.0
    cost = openrouter_service.estimate_cost(
        model_served, prompt_tokens, completion_tokens
    )
    content = "".join(content_parts)

    metrics = {
        "model_requested": model,
        "model_served": model_served,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "estimated_cost_usd": round(cost, 6),
        "latency_ms": latency_ms,
        "ttft_ms": ttft_ms,
        "tokens_per_sec": tokens_per_sec,
    }
    results[model] = {"content": content, "metrics": metrics}

    yield StreamEvent(
        event_type="metrics",
        framework="openrouter",
        run_id=run_id,
        data=metrics,
    )
    yield StreamEvent(
        event_type="step_completed",
        framework="openrouter",
        run_id=run_id,
        data={
            "model": model,
            "model_served": model_served,
            "content": content,
            "total_tokens": total_tokens,
            "latency_ms": latency_ms,
        },
    )


async def stream_compare_models(
    req: OpenRouterCompareRequest,
) -> AsyncIterator[StreamEvent]:
    """Stream the same prompt through multiple models concurrently."""
    run_id = str(uuid.uuid4())
    if not get_settings().has_api_key():
        yield _missing_key_event(run_id)
        return

    yield StreamEvent(
        event_type="run_started",
        framework="openrouter",
        run_id=run_id,
        data={"models": req.models, "prompt": req.prompt},
    )

    results: dict[str, dict[str, Any]] = {}
    streams = [
        _stream_single_model(model, req, run_id, results) for model in req.models
    ]
    async for event in multiplex_event_streams(streams):
        yield event

    yield StreamEvent(
        event_type="run_completed",
        framework="openrouter",
        run_id=run_id,
        data={"models": req.models, "results": results},
    )


def build_fallback_chain(
    models: list[str], simulate_primary_failure: bool
) -> tuple[str, list[str], list[str]]:
    """Build (primary_model, fallback_models, requested_chain).

    OpenRouter's ``models`` fallback array accepts at most 3 entries.
    """
    if simulate_primary_failure:
        # ":batch" variants are batch-API-only, so a synchronous request fails
        # at the provider level and OpenRouter's models[] fallback engages.
        # (A nonexistent model ID would 400 before fallbacks are ever tried.)
        base = models[0]
        primary_model = base if base.endswith(":batch") else f"{base}:batch"
        fallback_models = models[1:4] or models[:1]
    else:
        primary_model = models[0]
        fallback_models = models[1:4]
    return primary_model, fallback_models, [primary_model, *fallback_models]


async def stream_fallback_demo(
    req: OpenRouterFallbackRequest,
) -> AsyncIterator[StreamEvent]:
    """Demonstrate OpenRouter's ordered model fallback chain."""
    run_id = str(uuid.uuid4())
    if not get_settings().has_api_key():
        yield _missing_key_event(run_id)
        return

    primary_model, fallback_models, requested_chain = build_fallback_chain(
        req.models, req.simulate_primary_failure
    )

    yield StreamEvent(
        event_type="run_started",
        framework="openrouter",
        run_id=run_id,
        data={
            "requested_chain": requested_chain,
            "simulate_primary_failure": req.simulate_primary_failure,
            "prompt": req.prompt,
        },
    )
    yield StreamEvent(
        event_type="step_started",
        framework="openrouter",
        run_id=run_id,
        data={"model": primary_model, "step": "fallback_chain"},
    )

    client = openrouter_service.create_async_client()
    start = time.monotonic()
    try:
        resp = await client.chat.completions.create(
            model=primary_model,
            messages=_build_messages(req.prompt),
            temperature=req.temperature,
            max_tokens=req.max_tokens,
            extra_body={
                "models": fallback_models,
                "provider": {"allow_fallbacks": True},
            },
        )
    except Exception as exc:  # noqa: BLE001 - surface as SSE error event
        yield StreamEvent(
            event_type="error",
            framework="openrouter",
            run_id=run_id,
            data={"message": str(exc), "requested_chain": requested_chain},
        )
        return

    latency_ms = int((time.monotonic() - start) * 1000)
    model_served = getattr(resp, "model", "") or primary_model
    failover_occurred = model_served != primary_model
    usage = getattr(resp, "usage", None)
    prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
    total_tokens = int(getattr(usage, "total_tokens", 0) or 0)
    if not total_tokens:
        total_tokens = prompt_tokens + completion_tokens
    content = ""
    if resp.choices:
        content = resp.choices[0].message.content or ""
    cost = openrouter_service.estimate_cost(
        model_served, prompt_tokens, completion_tokens
    )

    metrics = {
        "model_requested": primary_model,
        "model_served": model_served,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "estimated_cost_usd": round(cost, 6),
        "latency_ms": latency_ms,
        "failover_occurred": failover_occurred,
    }

    yield StreamEvent(
        event_type="step_completed",
        framework="openrouter",
        run_id=run_id,
        data={
            "model": primary_model,
            "model_served": model_served,
            "content": content,
            "failover_occurred": failover_occurred,
            "requested_chain": requested_chain,
        },
    )
    yield StreamEvent(
        event_type="metrics",
        framework="openrouter",
        run_id=run_id,
        data=metrics,
    )
    yield StreamEvent(
        event_type="run_completed",
        framework="openrouter",
        run_id=run_id,
        data={
            "content": content,
            "requested_chain": requested_chain,
            "primary_model": primary_model,
            "model_served": model_served,
            "failover_occurred": failover_occurred,
        },
    )
