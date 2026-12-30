import { useCallback, useRef, useState } from "react";
import type { StreamEvent } from "../types/api";
import { streamPostSSE } from "./sse";

const MAX_EVENTS = 800;

export interface RunStreamHandle {
  events: StreamEvent[];
  running: boolean;
  /** Append a synthetic local event (e.g. client-side notices). */
  pushEvent: (event_type: StreamEvent["event_type"], data?: Record<string, any>, framework?: StreamEvent["framework"]) => void;
  /** Start an SSE POST; resolves when the stream ends or aborts.
   *  Pass `{ append: true }` to keep existing events (resume/replay flows). */
  start: (
    url: string,
    body: unknown,
    onEvent?: (ev: StreamEvent) => void,
    opts?: { append?: boolean },
  ) => Promise<void>;
  stop: () => void;
  reset: () => void;
}

/**
 * Shared lifecycle for POST->SSE runs: accumulates events for the timeline,
 * tracks running state, and supports abort/reset. Page-specific extraction
 * (briefs, metrics, ids) happens in the optional `onEvent` callback.
 */
export function useRunStream(): RunStreamHandle {
  const [events, setEvents] = useState<StreamEvent[]>([]);
  const [running, setRunning] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const pushEvent = useCallback(
    (
      event_type: StreamEvent["event_type"],
      data: Record<string, any> = {},
      framework: StreamEvent["framework"] = "arena",
    ) => {
      setEvents((prev) => [
        ...prev.slice(-(MAX_EVENTS - 1)),
        {
          event_type,
          framework,
          run_id: "local",
          timestamp: new Date().toISOString(),
          data,
        },
      ]);
    },
    [],
  );

  const reset = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setEvents([]);
    setRunning(false);
  }, []);

  const stop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const start = useCallback(
    async (
      url: string,
      body: unknown,
      onEvent?: (ev: StreamEvent) => void,
      opts?: { append?: boolean },
    ): Promise<void> => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setRunning(true);
      if (!opts?.append) setEvents([]);
      try {
        await streamPostSSE(
          url,
          body,
          (ev) => {
            setEvents((prev) => [...prev.slice(-(MAX_EVENTS - 1)), ev]);
            onEvent?.(ev);
          },
          controller.signal,
        );
      } catch (err) {
        if (controller.signal.aborted) return; // user pressed Stop
        const message =
          err instanceof Error ? err.message : "Unknown streaming error";
        setEvents((prev) => [
          ...prev.slice(-(MAX_EVENTS - 1)),
          {
            event_type: "error",
            framework: "arena",
            run_id: "local",
            timestamp: new Date().toISOString(),
            data: { message },
          },
        ]);
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
          setRunning(false);
        }
      }
    },
    [],
  );

  return { events, running, pushEvent, start, stop, reset };
}
