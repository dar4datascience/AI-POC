from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

EventType = Literal[
    "run_started",
    "step_started",
    "step_completed",
    "tool_call",
    "tool_result",
    "guardrail_triggered",
    "interrupt",
    "token",
    "artifact_saved",
    "state_update",
    "metrics",
    "run_completed",
    "error",
]

FrameworkName = Literal["crewai", "langgraph", "adk", "openrouter", "arena"]


class RunMetrics(BaseModel):
    model_requested: str
    model_served: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_ms: int = 0
    ttft_ms: int | None = None
    tool_calls_count: int = 0


class StreamEvent(BaseModel):
    event_type: EventType
    framework: FrameworkName
    run_id: str
    timestamp: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    data: dict[str, Any] = Field(default_factory=dict)
