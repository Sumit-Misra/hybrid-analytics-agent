// Streaming client for POST /ask/stream.
//
// fetch() with a ReadableStream reader rather than the browser's
// EventSource, because EventSource only supports GET. Putting the question
// in a query string would cap its length and put user text into access
// logs, so the POST body is kept and the SSE frames are parsed by hand.
//
// This file and types.ts are the reusable shell: they are API-shaped, not
// project-shaped, and carry across to other projects with only the
// endpoint paths changed.

import type { AskResponse, ErrorEvent, StageEvent, StartEvent } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export interface StreamHandlers {
  onStart?: (event: StartEvent) => void;
  onStage?: (event: StageEvent) => void;
  onDone?: (response: AskResponse) => void;
  onError?: (event: ErrorEvent) => void;
}

interface ParsedEvent {
  name: string;
  data: unknown;
}

// One SSE frame is "event: <name>\ndata: <json>", frames separated by a
// blank line. A frame can arrive split across chunks, so the caller keeps
// a buffer and only parses complete frames.
function parseFrames(buffer: string): { events: ParsedEvent[]; rest: string } {
  const events: ParsedEvent[] = [];
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";

  for (const part of parts) {
    let name = "";
    let raw = "";
    for (const line of part.split("\n")) {
      if (line.startsWith("event: ")) name = line.slice(7);
      else if (line.startsWith("data: ")) raw = line.slice(6);
    }
    if (name && raw) {
      try {
        events.push({ name, data: JSON.parse(raw) });
      } catch {
        // A malformed frame is dropped rather than killing the stream.
      }
    }
  }

  return { events, rest };
}

export async function askStream(
  question: string,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE}/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, include_rows: true }),
    signal,
  });

  if (!response.ok) {
    throw new Error(`API returned ${response.status}`);
  }
  if (!response.body) {
    throw new Error("response has no body to stream");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const { events, rest } = parseFrames(buffer);
    buffer = rest;

    for (const event of events) {
      switch (event.name) {
        case "start":
          handlers.onStart?.(event.data as StartEvent);
          break;
        case "stage":
          handlers.onStage?.(event.data as StageEvent);
          break;
        case "done":
          handlers.onDone?.(event.data as AskResponse);
          break;
        case "error":
          handlers.onError?.(event.data as ErrorEvent);
          break;
      }
    }
  }
}

export async function checkHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${API_BASE}/health`);
    return response.ok;
  } catch {
    return false;
  }
}
