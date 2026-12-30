"""Google ADK stack runner: sequential/parallel agent pipeline + artifacts."""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from google.adk.artifacts import InMemoryArtifactService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from adk_agents.research_brief.agent import build_root_agent
from app.config import get_settings
from app.schemas.brief import parse_executive_brief
from app.schemas.events import StreamEvent
from app.schemas.requests import AdkRunRequest
from app.services.openrouter import openrouter_service

_MISSING_KEY_MESSAGE = (
    "OPENROUTER_API_KEY is not configured. Add it to .env and restart."
)

ADK_APP_NAME = "ai-poc-adk"
ADK_USER_ID = "demo-user"

# Module-level in-memory services so artifacts saved during a run remain
# retrievable afterwards via the artifacts API.
session_service = InMemorySessionService()
artifact_service = InMemoryArtifactService()


def _event_text(event: Any) -> str:
    content = getattr(event, "content", None)
    if content is None or not getattr(content, "parts", None):
        return ""
    texts = [p.text for p in content.parts if getattr(p, "text", None)]
    return "".join(texts)


async def stream_adk_run(req: AdkRunRequest) -> AsyncIterator[StreamEvent]:
    """Stream an ADK research-brief pipeline run as SSE events."""
    run_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())
    if not get_settings().has_api_key():
        yield StreamEvent(
            event_type="error",
            framework="adk",
            run_id=run_id,
            data={"message": _MISSING_KEY_MESSAGE, "session_id": session_id},
        )
        return

    queue: asyncio.Queue[StreamEvent | None] = asyncio.Queue()
    loop = asyncio.get_running_loop()
    started = time.monotonic()
    tool_calls_count = 0

    def emit(event_type: str, data: dict[str, Any]) -> None:
        # call_soon_threadsafe is safe both on-loop and from ADK worker threads.
        try:
            loop.call_soon_threadsafe(
                queue.put_nowait,
                StreamEvent(
                    event_type=event_type,  # type: ignore[arg-type]
                    framework="adk",
                    run_id=run_id,
                    data=data,
                ),
            )
        except RuntimeError:
            pass  # loop closed during shutdown

    def on_event(event_type: str, data: dict[str, Any]) -> None:
        nonlocal tool_calls_count
        if event_type == "tool_call":
            tool_calls_count += 1
        emit(event_type, {**data, "session_id": session_id})

    agent = build_root_agent(
        model=req.model,
        guardrails_enabled=req.guardrails_enabled,
        blocked_keywords=req.blocked_keywords,
        on_event=on_event,
        self_healing=req.self_healing,
        max_heal_iterations=req.max_heal_iterations,
        pass_threshold=req.pass_threshold,
    )
    runner = Runner(
        agent=agent,
        app_name=ADK_APP_NAME,
        session_service=session_service,
        artifact_service=artifact_service,
    )

    async def _run() -> None:
        prompt_tokens = 0
        completion_tokens = 0
        current_author: str | None = None
        final_text = ""
        try:
            await session_service.create_session(
                app_name=ADK_APP_NAME,
                user_id=ADK_USER_ID,
                session_id=session_id,
            )
            emit(
                "run_started",
                {
                    "session_id": session_id,
                    "topic": req.topic,
                    "model": req.model,
                    "guardrails_enabled": req.guardrails_enabled,
                },
            )

            new_message = types.Content(
                role="user", parts=[types.Part(text=req.topic)]
            )
            async for event in runner.run_async(
                user_id=ADK_USER_ID,
                session_id=session_id,
                new_message=new_message,
            ):
                author = str(getattr(event, "author", "") or "")
                if author and author != current_author:
                    if current_author:
                        emit(
                            "step_completed",
                            {"agent": current_author, "session_id": session_id},
                        )
                    current_author = author
                    emit(
                        "step_started",
                        {"agent": author, "session_id": session_id},
                    )

                usage = getattr(event, "usage_metadata", None)
                if usage is not None:
                    prompt_tokens += int(
                        getattr(usage, "prompt_token_count", 0) or 0
                    )
                    completion_tokens += int(
                        getattr(usage, "candidates_token_count", 0) or 0
                    )

                state_delta = getattr(
                    getattr(event, "actions", None), "state_delta", None
                )
                if state_delta:
                    emit(
                        "state_update",
                        {
                            "keys": sorted(state_delta.keys()),
                            "delta": {
                                k: str(v)[:2000] for k, v in state_delta.items()
                            },
                            "session_id": session_id,
                        },
                    )

                text = _event_text(event)
                if text:
                    if getattr(event, "partial", False):
                        final_text += text
                    else:
                        final_text = text
                    emit(
                        "token",
                        {"agent": author, "delta": text, "session_id": session_id},
                    )

            if current_author:
                emit(
                    "step_completed",
                    {"agent": current_author, "session_id": session_id},
                )

            # Surface the structured draft so clients can render/judge it.
            brief_payload: dict[str, Any] | None = None
            session = await session_service.get_session(
                app_name=ADK_APP_NAME,
                user_id=ADK_USER_ID,
                session_id=session_id,
            )
            if session is not None:
                state = session.state
                for key in ("draft_brief", "final_brief"):
                    raw = state.get(key) or ""
                    parsed = parse_executive_brief(raw)
                    if parsed.executive_summary.strip():
                        brief_payload = parsed.model_dump()
                        break

            latency_ms = int((time.monotonic() - started) * 1000)
            total_tokens = prompt_tokens + completion_tokens
            cost = openrouter_service.estimate_cost(
                req.model, prompt_tokens, completion_tokens
            )
            emit(
                "metrics",
                {
                    "model_requested": req.model,
                    "model_served": req.model,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens,
                    "estimated_cost_usd": round(cost, 6),
                    "latency_ms": latency_ms,
                    "tool_calls_count": tool_calls_count,
                    "session_id": session_id,
                },
            )
            emit(
                "run_completed",
                {
                    "session_id": session_id,
                    "final_response": final_text[-4000:],
                    "brief": brief_payload,
                },
            )
        except Exception as exc:  # noqa: BLE001 - surface as SSE error event
            emit("error", {"message": str(exc), "session_id": session_id})
        finally:
            # Schedule the sentinel like emit() does: a direct put_nowait would
            # jump ahead of still-pending call_soon_threadsafe event puts and
            # silently drop the terminal metrics/run_completed/error events.
            loop.call_soon_threadsafe(queue.put_nowait, None)

    driver = asyncio.create_task(_run())
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
    finally:
        if not driver.done():
            driver.cancel()


async def list_adk_artifacts(session_id: str) -> list[dict[str, str]]:
    """List artifact filenames saved for an ADK session."""
    keys = await artifact_service.list_artifact_keys(
        app_name=ADK_APP_NAME, user_id=ADK_USER_ID, session_id=session_id
    )
    return [{"filename": key} for key in keys]


async def get_adk_artifact(session_id: str, filename: str) -> tuple[bytes, str] | None:
    """Return (content_bytes, mime_type) for a saved artifact, or None."""
    part = await artifact_service.load_artifact(
        app_name=ADK_APP_NAME,
        user_id=ADK_USER_ID,
        filename=filename,
        session_id=session_id,
    )
    if part is None:
        return None
    inline = getattr(part, "inline_data", None)
    if inline is None or inline.data is None:
        return None
    return bytes(inline.data), str(inline.mime_type or "application/octet-stream")
