from typing import Any, Literal

from pydantic import BaseModel, Field

RunnableFramework = Literal["crewai", "langgraph", "adk"]


class ArenaRunRequest(BaseModel):
    """Run the same research task across frameworks in parallel or sequence."""

    topic: str = Field(min_length=1, max_length=2000)
    model: str = "openai/gpt-oss-20b"
    frameworks: list[RunnableFramework] = Field(
        default_factory=lambda: ["crewai", "langgraph", "adk"]
    )
    parallel: bool = True


class CrewAIRunRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=2000)
    model: str = "openai/gpt-oss-20b"
    process: Literal["sequential", "hierarchical"] = "sequential"
    allow_delegation: bool = False
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)


class LangGraphRunRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=2000)
    model: str = "openai/gpt-oss-20b"
    thread_id: str | None = None
    enable_hitl: bool = True
    max_revisions: int = Field(default=1, ge=0, le=3)


class LangGraphResumeRequest(BaseModel):
    action: Literal["approve", "edit", "revise"]
    feedback: str = ""
    edited_brief: dict[str, Any] | None = None


class LangGraphReplayRequest(BaseModel):
    checkpoint_id: str = Field(min_length=1)
    model: str | None = None


class AdkRunRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=2000)
    model: str = "openai/gpt-oss-20b"
    guardrails_enabled: bool = True
    blocked_keywords: list[str] = Field(
        default_factory=lambda: ["example-blocked.com", "confidential"]
    )


class OpenRouterCompareRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    models: list[str] = Field(min_length=1, max_length=4)
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int = Field(default=800, ge=1)


class OpenRouterFallbackRequest(BaseModel):
    """Demonstrate OpenRouter model fallback with an ordered chain."""

    prompt: str = Field(min_length=1, max_length=8000)
    models: list[str] = Field(min_length=1, max_length=4)
    simulate_primary_failure: bool = False
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int = Field(default=800, ge=1)
