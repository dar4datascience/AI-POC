"""Evaluation endpoints: Code Judge + independent LLM rubric scorecard."""

from fastapi import APIRouter

from app.schemas.requests import EvalJudgeRequest
from app.services.judges import evaluate_brief

router = APIRouter(prefix="/eval", tags=["eval"])


@router.post("/judge")
async def judge_brief(req: EvalJudgeRequest):
    """Score a brief deterministically (code) and semantically (LLM)."""
    return await evaluate_brief(
        req.topic,
        req.brief,
        use_llm_judge=req.use_llm_judge,
        judge_model=req.judge_model,
        required_terms=req.required_terms,
        pass_threshold=req.pass_threshold,
    )
