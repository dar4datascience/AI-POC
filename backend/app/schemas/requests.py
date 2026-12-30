from typing import Any, Literal

from pydantic import BaseModel, Field

RunnableFramework = Literal["crewai", "langgraph", "adk"]


class ArenaRunRequest(BaseModel):
    """Run the same research task across frameworks/models in parallel."""

    topic: str = Field(min_length=1, max_length=2000)
    models: list[str] = Field(
        default_factory=lambda: ["openai/gpt-4o-mini"], min_length=1
    )
    frameworks: list[RunnableFramework] = Field(
        default_factory=lambda: ["crewai", "langgraph", "adk"]
    )
    max_results: int = Field(default=5, ge=1, le=20)
    stream: bool = True


class CrewAIRunRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=2000)
    model: str = "openai/gpt-4o-mini"
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_results: int = Field(default=5, ge=1, le=20)
    verbose: bool = False


class LangGraphRunRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=2000)
    model: str = "openai/gpt-4o-mini"
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_results: int = Field(default=5, ge=1, le=20)
    thread_id: str | None = None


class LangGraphResumeRequest(BaseModel):
    thread_id: str = Field(min_length=1)
    input: str | None = None
    command: dict[str, Any] | None = None


class LangGraphReplayRequest(BaseModel):
    thread_id: str = Field(min_length=1)
    checkpoint_id: str | None = None


class AdkRunRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=2000)
    model: str = "openai/gpt-4o-mini"
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_results: int = Field(default=5, ge=1, le=20)


class OpenRouterCompareRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)
    models: list[str] = Field(min_length=1)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)


class OpenRouterFallbackRequest(BaseModel):
    """Try models in order until one succeeds."""

    prompt: str = Field(min_length=1, max_length=8000)
    models: list[str] = Field(min_length=1)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)
