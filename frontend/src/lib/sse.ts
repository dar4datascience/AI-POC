import type { StreamEvent } from "../types/api";

/**
 * POST a JSON body and consume the response as a Server-Sent Events stream.
 *
 * Handles chunked delivery, `\n` / `\r\n` line endings, multi-line `data:`
 * payloads, and mid-stream aborts. Resolves when the stream ends; throws on
 * HTTP errors or malformed setup. AbortSignal cancellation surfaces as a
 * DOMException (AbortError) from fetch/read — callers should treat that as a
 * clean stop.
 */
export async function streamPostSSE(
  url: string,
  body: unknown,
  onEvent: (ev: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const resp = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(body),
    signal,
  });

  if (!resp.ok || !resp.body) {
    const detail = await resp.text().catch(() => "");
    throw new Error(
      `SSE request failed: HTTP ${resp.status}${detail ? ` — ${detail.slice(0, 300)}` : ""}`,
    );
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let dataLines: string[] = [];

  const dispatch = () => {
    if (dataLines.length === 0) return;
    const payload = dataLines.join("\n");
    dataLines = [];
    try {
      onEvent(JSON.parse(payload) as StreamEvent);
    } catch {
      // Ignore malformed frames rather than killing the whole stream.
    }
  };

  const handleLine = (raw: string) => {
    const line = raw.endsWith("\r") ? raw.slice(0, -1) : raw;
    if (line === "") {
      dispatch();
      return;
    }
    if (line.startsWith(":")) return; // comment / keep-alive
    if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).replace(/^ /, ""));
    }
    // event:/id:/retry: fields are ignored — the JSON payload carries type.
  };

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) handleLine(line);
    }
    buffer += decoder.decode();
    if (buffer) handleLine(buffer);
    dispatch(); // flush a trailing event without a blank-line terminator
  } finally {
    reader.releaseLock();
  }
}
