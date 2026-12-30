from fastapi import APIRouter
from sse_starlette import EventSourceResponse

from app.schemas.requests import CrewAIRunRequest
from app.services.sse import sse_response
from app.stacks.crewai_runner import stream_crewai_run

router = APIRouter(prefix="/crewai", tags=["crewai"])


@router.post("/run")
async def run_crew(req: CrewAIRunRequest) -> EventSourceResponse:
    return sse_response(
        stream_crewai_run(
            req.topic,
            req.model,
            process=req.process,
            allow_delegation=req.allow_delegation,
            temperature=req.temperature,
            use_flow=True,
        )
    )
