from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from sse_starlette import EventSourceResponse

from app.schemas.requests import AdkRunRequest
from app.services.sse import sse_response
from app.stacks.adk_runner import (
    get_adk_artifact,
    list_adk_artifacts,
    stream_adk_run,
)

router = APIRouter(prefix="/adk", tags=["adk"])


@router.post("/run")
async def run_adk(req: AdkRunRequest) -> EventSourceResponse:
    return sse_response(stream_adk_run(req))


@router.get("/runs/{session_id}/artifacts")
async def list_artifacts(session_id: str) -> dict:
    return {
        "session_id": session_id,
        "artifacts": await list_adk_artifacts(session_id),
    }


@router.get("/runs/{session_id}/artifacts/{filename}")
async def download_artifact(session_id: str, filename: str) -> Response:
    result = await get_adk_artifact(session_id, filename)
    if result is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    content, mime_type = result
    return Response(content=content, media_type=mime_type)
