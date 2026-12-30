from fastapi import APIRouter
from sse_starlette import EventSourceResponse

from app.schemas.requests import (
    OpenRouterCompareRequest,
    OpenRouterFallbackRequest,
)
from app.services.openrouter import openrouter_service
from app.services.sse import sse_response
from app.stacks.openrouter_runner import (
    stream_compare_models,
    stream_fallback_demo,
)

router = APIRouter(prefix="/openrouter", tags=["openrouter"])


@router.get("/models")
async def list_models() -> list[dict]:
    return await openrouter_service.get_models()


@router.post("/compare")
async def compare_models(req: OpenRouterCompareRequest) -> EventSourceResponse:
    return sse_response(stream_compare_models(req))


@router.post("/fallback")
async def fallback_demo(req: OpenRouterFallbackRequest) -> EventSourceResponse:
    return sse_response(stream_fallback_demo(req))
