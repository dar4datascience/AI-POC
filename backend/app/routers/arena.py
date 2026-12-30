"""Head-to-Head Arena: run the same topic across agent frameworks."""

import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter
from sse_starlette import EventSourceResponse

from app.schemas.events import StreamEvent
from app.schemas.requests import (
    AdkRunRequest,
    ArenaRunRequest,
    LangGraphRunRequest,
)
from app.services.sse import multiplex_event_streams, sse_response
from app.stacks.adk_runner import stream_adk_run
from app.stacks.crewai_runner import stream_crewai_run
from app.stacks.langgraph_runner import stream_langgraph_run

router = APIRouter(prefix="/arena", tags=["arena"])

ARENA_PRESETS: list[dict[str, str]] = [
    {
        "id": "agentic-ai-economics",
        "title": "The Economics of Agentic AI Adoption",
        "topic": (
            "Analyze the economics of enterprise adoption of agentic AI "
            "systems: cost structures, productivity gains, labor-market "
            "effects, and the build-vs-buy decision for mid-size companies."
        ),
        "category": "Technology",
    },
    {
        "id": "critical-minerals",
        "title": "Critical Minerals and the Energy Transition",
        "topic": (
            "Assess the critical minerals supply chain for batteries and "
            "grid storage: geopolitical concentration risks, recycling "
            "potential, and policy responses shaping the energy transition."
        ),
        "category": "Energy",
    },
    {
        "id": "semiconductor-resilience",
        "title": "Semiconductor Supply Chain Resilience",
        "topic": (
            "Evaluate semiconductor supply chain resilience after recent "
            "disruptions: geographic diversification, leading-edge "
            "lithography bottlenecks, and strategic stockpiling policies."
        ),
        "category": "Technology",
    },
    {
        "id": "mrna-platforms",
        "title": "mRNA Platforms Beyond Vaccines",
        "topic": (
            "Review the expansion of mRNA therapeutic platforms beyond "
            "vaccines: oncology pipelines, manufacturing scale-up "
            "challenges, regulatory pathways, and commercial viability."
        ),
        "category": "Healthcare",
    },
]


def _framework_streams(req: ArenaRunRequest) -> list[AsyncIterator[StreamEvent]]:
    streams: list[AsyncIterator[StreamEvent]] = []
    for framework in req.frameworks:
        if framework == "crewai":
            streams.append(
                stream_crewai_run(
                    req.topic,
                    req.model,
                    process="sequential",
                    allow_delegation=False,
                    temperature=0.2,
                    use_flow=False,
                )
            )
        elif framework == "langgraph":
            streams.append(
                stream_langgraph_run(
                    LangGraphRunRequest(
                        topic=req.topic,
                        model=req.model,
                        enable_hitl=False,
                    )
                )
            )
        elif framework == "adk":
            streams.append(
                stream_adk_run(
                    AdkRunRequest(
                        topic=req.topic,
                        model=req.model,
                        guardrails_enabled=False,
                        self_healing=False,
                    )
                )
            )
    return streams


async def _arena_event_stream(req: ArenaRunRequest) -> AsyncIterator[StreamEvent]:
    run_id = str(uuid.uuid4())
    yield StreamEvent(
        event_type="run_started",
        framework="arena",
        run_id=run_id,
        data={
            "topic": req.topic,
            "model": req.model,
            "frameworks": req.frameworks,
            "parallel": req.parallel,
        },
    )

    streams = _framework_streams(req)
    if req.parallel and len(streams) > 1:
        async for event in multiplex_event_streams(streams):
            yield event
    else:
        for stream in streams:
            async for event in stream:
                yield event

    yield StreamEvent(
        event_type="run_completed",
        framework="arena",
        run_id=run_id,
        data={"frameworks": req.frameworks},
    )


@router.get("/presets")
def list_presets() -> dict:
    return {"presets": ARENA_PRESETS}


@router.post("/run")
async def run_arena(req: ArenaRunRequest) -> EventSourceResponse:
    return sse_response(_arena_event_stream(req))
