from fastapi import APIRouter
from sse_starlette import EventSourceResponse

from app.schemas.requests import (
    LangGraphReplayRequest,
    LangGraphResumeRequest,
    LangGraphRunRequest,
)
from app.services.sse import sse_response
from app.stacks.langgraph_runner import (
    get_graph_definition,
    get_langgraph_checkpoints,
    stream_langgraph_replay,
    stream_langgraph_resume,
    stream_langgraph_run,
)

router = APIRouter(prefix="/langgraph", tags=["langgraph"])


@router.get("/graph")
def graph_definition() -> dict:
    return get_graph_definition()


@router.post("/runs")
async def run_graph(req: LangGraphRunRequest) -> EventSourceResponse:
    return sse_response(stream_langgraph_run(req))


@router.post("/runs/{thread_id}/resume")
async def resume_run(
    thread_id: str, req: LangGraphResumeRequest
) -> EventSourceResponse:
    return sse_response(stream_langgraph_resume(thread_id, req))


@router.get("/runs/{thread_id}/checkpoints")
async def list_checkpoints(thread_id: str) -> dict:
    return {
        "thread_id": thread_id,
        "checkpoints": await get_langgraph_checkpoints(thread_id),
    }


@router.post("/runs/{thread_id}/replay")
async def replay_run(
    thread_id: str, req: LangGraphReplayRequest
) -> EventSourceResponse:
    return sse_response(stream_langgraph_replay(thread_id, req))
