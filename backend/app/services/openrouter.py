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
        id="google/gemini-2.5-flash",
        name="Gemini 2.5 Flash",
        provider="Google",
        tier="fast",
        supports_tools=True,
    ),
    FeaturedModel(
        id="anthropic/claude-3.5-haiku",
        name="Claude 3.5 Haiku",
        provider="Anthropic",
        tier="fast",
        supports_tools=True,
    ),
    FeaturedModel(
        id="deepseek/deepseek-chat",
        name="DeepSeek Chat",
        provider="DeepSeek",
        tier="balanced",
        supports_tools=True,
    ),
    FeaturedModel(
        id="meta-llama/llama-3.3-70b-instruct",
        name="Llama 3.3 70B Instruct",
        provider="Meta",
        tier="balanced",
        supports_tools=True,
    ),
    FeaturedModel(
        id="openrouter/free",
        name="OpenRouter Free",
        provider="OpenRouter",
        tier="free",
        supports_tools=False,
    ),
]

# Approximate USD per-token pricing for curated models, used for cost
# estimation when the live /models catalog is unavailable.
_FEATURED_PRICING: dict[str, tuple[float, float]] = {
    "openai/gpt-4o-mini": (0.15e-6, 0.60e-6),
    "google/gemini-2.5-flash": (0.30e-6, 2.50e-6),
    "anthropic/claude-3.5-haiku": (0.80e-6, 4.00e-6),
    "deepseek/deepseek-chat": (0.14e-6, 0.28e-6),
    "meta-llama/llama-3.3-70b-instruct": (0.10e-6, 0.30e-6),
    "openrouter/free": (0.0, 0.0),
}


class OpenRouterService:
    def __init__(self) -> None:
        self._models_cache: list[dict[str, Any]] | None = None
        self._cache_ts: float = 0.0
        self._pricing: dict[str, tuple[float, float]] = dict(_FEATURED_PRICING)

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
        return LLM(
            model=f"openrouter/{model}",
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key or "missing-openrouter-api-key",
            temperature=temperature,
        )

    def create_langchain_llm(self, model: str, temperature: float = 0.2):
        from langchain_openai import ChatOpenAI

        settings = get_settings()
        return ChatOpenAI(
            model=model,
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key or "missing-openrouter-api-key",
            temperature=temperature,
            default_headers=settings.openrouter_headers(),
        )

    def create_adk_llm(self, model: str):
        from google.adk.models.lite_llm import LiteLlm

        settings = get_settings()
        return LiteLlm(
            model=f"openrouter/{model}",
            api_key=settings.openrouter_api_key or "missing-openrouter-api-key",
            api_base=settings.openrouter_base_url,
        )


openrouter_service = OpenRouterService()
