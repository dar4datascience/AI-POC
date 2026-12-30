import time
from typing import Any

import httpx
from openai import AsyncOpenAI
from pydantic import BaseModel

from app.config import get_settings

_MODELS_TTL_SECONDS = 600
_MODELS_URL = "/models"
_FETCH_TIMEOUT = 10.0


class FeaturedModel(BaseModel):
    id: str
    name: str
    provider: str
    tier: str  # fast | balanced | reasoning | free
    supports_tools: bool


FEATURED_MODELS: list[FeaturedModel] = [
    FeaturedModel(
        id="openai/gpt-4o-mini",
        name="GPT-4o mini",
        provider="OpenAI",
        tier="fast",
        supports_tools=True,
    ),
    FeaturedModel(
        id="google/gemini-2.5-flash-lite",
        name="Gemini 2.5 Flash Lite",
        provider="Google",
        tier="fast",
        supports_tools=True,
    ),
    FeaturedModel(
        id="anthropic/claude-haiku-5.5",
        name="Claude Haiku 5.5",
        provider="Anthropic",
        tier="fast",
        supports_tools=True,
    ),
    FeaturedModel(
        id="qwen/qwen3.7-flash",
        name="Qwen3.7 Flash",
        provider="Qwen",
        tier="budget",
        supports_tools=True,
    ),
    FeaturedModel(
        id="openai/gpt-oss-20b",
        name="GPT-OSS 20B",
        provider="OpenAI",
        tier="budget",
        supports_tools=True,
    ),
    FeaturedModel(
        id="deepseek/deepseek-v4.1-flash",
        name="DeepSeek V4.1 Flash",
        provider="DeepSeek",
        tier="budget",
        supports_tools=True,
    ),
    FeaturedModel(
        id="openrouter/free",
        name="OpenRouter Free",
        provider="OpenRouter",
        tier="free",
        supports_tools=True,
    ),
]

# Approximate USD per-token pricing for curated models, used for cost
# estimation when the live /models catalog is unavailable. Refreshed
# 2026-12-29 against the live OpenRouter catalog.
_FEATURED_PRICING: dict[str, tuple[float, float]] = {
    "openai/gpt-4o-mini": (0.15e-6, 0.60e-6),
    "google/gemini-2.5-flash-lite": (0.10e-6, 0.40e-6),
    "anthropic/claude-haiku-5.5": (0.10e-6, 0.50e-6),
    "qwen/qwen3.7-flash": (0.03e-6, 0.13e-6),
    "openai/gpt-oss-20b": (0.03e-6, 0.13e-6),
    "deepseek/deepseek-v4.1-flash": (0.05e-6, 0.24e-6),
    "openrouter/free": (0.0, 0.0),
}


def _is_reasoning_model(model: str) -> bool:
    return any(tag in model for tag in ("gpt-oss", "reasoner", "thinking", "qwq"))


class OpenRouterService:
    def __init__(self) -> None:
        self._models_cache: list[dict[str, Any]] | None = None
        self._cache_ts: float = 0.0
        self._pricing: dict[str, tuple[float, float]] = dict(_FEATURED_PRICING)
        self._context_lengths: dict[str, int] = {}

    async def get_models(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Return the OpenRouter model catalog, cached for 10 minutes.

        Falls back to the curated FEATURED_MODELS list when the API is
        unreachable.
        """
        now = time.monotonic()
        if (
            not force_refresh
            and self._models_cache is not None
            and now - self._cache_ts < _MODELS_TTL_SECONDS
        ):
            return self._models_cache

        settings = get_settings()
        try:
            async with httpx.AsyncClient(timeout=_FETCH_TIMEOUT) as client:
                resp = await client.get(
                    f"{settings.openrouter_base_url}{_MODELS_URL}",
                    headers=settings.openrouter_headers(),
                )
                resp.raise_for_status()
                payload = resp.json()
        except Exception:  # noqa: BLE001 - offline fallback is intentional
            return [m.model_dump() for m in FEATURED_MODELS]

        models: list[dict[str, Any]] = []
        pricing: dict[str, tuple[float, float]] = {}
        for item in payload.get("data", []):
            model_id = item.get("id", "")
            if not model_id:
                continue
            item_pricing = item.get("pricing") or {}
            try:
                prompt_price = float(item_pricing.get("prompt") or 0.0)
                completion_price = float(item_pricing.get("completion") or 0.0)
            except (TypeError, ValueError):
                prompt_price = completion_price = 0.0
            pricing[model_id] = (prompt_price, completion_price)
            supported = item.get("supported_parameters") or []
            models.append(
                {
                    "id": model_id,
                    "name": item.get("name") or model_id,
                    "provider": model_id.split("/", 1)[0],
                    "context_length": item.get("context_length"),
                    "supports_tools": "tools" in supported,
                    "pricing": {
                        "prompt": prompt_price,
                        "completion": completion_price,
                    },
                }
            )

        if models:
            self._models_cache = models
            self._cache_ts = now
            self._pricing.update(pricing)
            self._context_lengths = {
                m["id"]: int(m["context_length"])
                for m in models
                if m.get("context_length")
            }
        return models

    def estimate_cost(
        self, model_id: str, prompt_tokens: int, completion_tokens: int
    ) -> float:
        """Estimate USD cost from cached per-token pricing."""
        prompt_price, completion_price = self._pricing.get(model_id, (0.0, 0.0))
        return prompt_tokens * prompt_price + completion_tokens * completion_price

    def create_async_client(self) -> AsyncOpenAI:
        settings = get_settings()
        return AsyncOpenAI(
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key or "missing-openrouter-api-key",
            default_headers=settings.openrouter_headers(),
        )

    def create_crewai_llm(self, model: str, temperature: float = 0.2):
        from crewai import LLM

        settings = get_settings()
        kwargs: dict = {}
        context_length = self._context_lengths.get(model)
        if context_length:
            # CrewAI's built-in catalog lacks openrouter/* entries and would
            # otherwise assume a 4096-token window.
            kwargs["context_window_size"] = context_length
        if _is_reasoning_model(model):
            # Reasoning models can return empty content once reasoning tokens
            # exhaust the completion budget; keep effort low for reliability.
            kwargs["additional_params"] = {"reasoning_effort": "low"}
        return LLM(
            model=f"openrouter/{model}",
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key or "missing-openrouter-api-key",
            temperature=temperature,
            **kwargs,
        )

    def create_langchain_llm(self, model: str, temperature: float = 0.2):
        from langchain_openai import ChatOpenAI

        settings = get_settings()
        kwargs: dict = {}
        if _is_reasoning_model(model):
            kwargs["extra_body"] = {"reasoning": {"effort": "low"}}
        return ChatOpenAI(
            model=model,
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key or "missing-openrouter-api-key",
            temperature=temperature,
            default_headers=settings.openrouter_headers(),
            **kwargs,
        )

    def create_adk_llm(self, model: str):
        from google.adk.models.lite_llm import LiteLlm

        settings = get_settings()
        kwargs: dict = {}
        if _is_reasoning_model(model):
            kwargs["reasoning_effort"] = "low"
        return LiteLlm(
            model=f"openrouter/{model}",
            api_key=settings.openrouter_api_key or "missing-openrouter-api-key",
            api_base=settings.openrouter_base_url,
            **kwargs,
        )


openrouter_service = OpenRouterService()
