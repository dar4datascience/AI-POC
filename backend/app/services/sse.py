import asyncio
from collections.abc import AsyncIterator

from sse_starlette import EventSourceResponse

from app.schemas.events import FrameworkName, StreamEvent


def format_sse(event: StreamEvent) -> dict[str, str]:
    """Format a StreamEvent for sse_starlette.EventSourceResponse."""
    return {"event": event.event_type, "data": event.model_dump_json()}


def sse_response(stream: AsyncIterator[StreamEvent]) -> EventSourceResponse:
    """Wrap a StreamEvent stream so EventSourceResponse emits proper SSE frames."""

    async def _gen() -> AsyncIterator[dict[str, str]]:
        async for event in stream:
            yield format_sse(event)

    return EventSourceResponse(_gen())


async def multiplex_event_streams(
    streams: list[AsyncIterator[StreamEvent]],
) -> AsyncIterator[StreamEvent]:
    """Merge multiple event streams into one, preserving arrival order.

    Each source stream is pumped by a background task into a shared queue.
    When the consumer stops iterating (e.g. client disconnect), all pump
    tasks are cancelled.
    """
    queue: asyncio.Queue[StreamEvent | None] = asyncio.Queue()
    tasks: list[asyncio.Task[None]] = []
    total = len(streams)

    async def pump(stream: AsyncIterator[StreamEvent]) -> None:
        framework: FrameworkName = "arena"
        try:
            async for event in stream:
                framework = event.framework
                await queue.put(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - surface as SSE error event
            await queue.put(
                StreamEvent(
                    event_type="error",
                    framework=framework,
                    run_id="multiplex",
                    data={"message": str(exc)},
                )
            )
        finally:
            await queue.put(None)

    for stream in streams:
        tasks.append(asyncio.create_task(pump(stream)))

    done = 0
    try:
        while done < total:
            item = await queue.get()
            if item is None:
                done += 1
            else:
                yield item
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
