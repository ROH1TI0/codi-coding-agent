import type { Run, RunEvent } from "../types";

export type StreamHandlers = {
  onEvent: (event: RunEvent) => void;
  onRun: (run: Run) => void;
};

/** How the UI talks to a backend. The demo build swaps in an in-browser replay. */
export interface Transport {
  request<T>(path: string, body?: unknown): Promise<T>;
  /** Streams run events until the run settles. Resolves on `end`, rejects if streaming is unavailable. */
  stream?(
    runId: string,
    after: number,
    handlers: StreamHandlers,
    signal: AbortSignal,
  ): Promise<void>;
  demo?: boolean;
}

/** An API error with its HTTP status (0 when the server could not be reached). */
export class HttpError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

function headers(token: string): Record<string, string> {
  return {
    ...(token ? { Authorization: "Bearer " + token } : {}),
    "X-Codi-Local": "1",
    "Content-Type": "application/json",
  };
}

async function errorMessage(res: Response) {
  try {
    const detail = (await res.json()).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((d: { msg: string }) => d.msg).join(". ");
  } catch {
    /* Fall back to the status text. */
  }
  return res.status === 401 ? "Invalid access token" : `Request failed (${res.status})`;
}

/** Parse a text/event-stream body into (event, data) pairs. */
export function parseSse(buffer: string): {
  events: { event: string; data: string }[];
  rest: string;
} {
  const events: { event: string; data: string }[] = [];
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let event = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith(":")) continue;
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (data.length) events.push({ event, data: data.join("\n") });
  }
  return { events, rest };
}

export function httpTransport(token: string): Transport {
  return {
    async request<T>(path: string, body?: unknown): Promise<T> {
      let res: Response;
      try {
        res = await fetch("/api" + path, {
          method: body === undefined ? "GET" : "POST",
          headers: headers(token),
          body: body === undefined ? undefined : JSON.stringify(body),
        });
      } catch {
        throw new HttpError("Codi isn't reachable. Is it running?", 0);
      }
      if (!res.ok) throw new HttpError(await errorMessage(res), res.status);
      return res.json() as Promise<T>;
    },
    // EventSource cannot send auth headers, so read the event stream through fetch.
    async stream(runId, after, handlers, signal) {
      const res = await fetch(`/api/runs/${runId}/stream?after=${after}`, {
        headers: headers(token),
        signal,
      });
      if (!res.ok || !res.body) throw new HttpError(await errorMessage(res), res.status);
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) return;
        const parsed = parseSse(buffer + value);
        buffer = parsed.rest;
        for (const { event, data } of parsed.events) {
          if (event === "run_event") handlers.onEvent(JSON.parse(data));
          else if (event === "run") handlers.onRun(JSON.parse(data));
          else if (event === "end") return;
        }
      }
    },
  };
}
