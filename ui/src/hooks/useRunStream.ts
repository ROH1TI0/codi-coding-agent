import { useEffect, useRef, useState } from "react";
import type { Transport } from "../api/transport";
import { ACTIVE_STATUSES, type Run, type RunEvent } from "../types";

/**
 * Follows one run: streams events when the backend supports it, otherwise polls every second.
 * `refresh` forces a reload after actions such as approve or undo.
 */
export function useRunStream(transport: Transport, runId: string) {
  const [run, setRun] = useState<Run | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [tick, setTick] = useState(0);
  const cursor = useRef(0);

  useEffect(() => {
    cursor.current = 0;
    setEvents([]);
    setRun(null);
  }, [runId]);

  useEffect(() => {
    if (!runId) return;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    const controller = new AbortController();
    const addEvent = (event: RunEvent) => {
      if (event.seq <= cursor.current) return;
      cursor.current = event.seq;
      setEvents((old) => [...old, event]);
    };

    async function poll() {
      try {
        const [row, fresh] = await Promise.all([
          transport.request<Run>("/runs/" + runId),
          transport.request<RunEvent[]>(`/runs/${runId}/events?after=${cursor.current}`),
        ]);
        if (disposed) return;
        fresh.forEach(addEvent);
        setRun(row);
        if (!ACTIVE_STATUSES.includes(row.status) && !fresh.length) return;
      } catch {
        /* Transient errors: try again shortly. */
      }
      if (!disposed) timer = setTimeout(poll, 1000);
    }

    async function follow() {
      if (transport.stream) {
        try {
          setStreaming(true);
          await transport.stream(
            runId,
            cursor.current,
            { onEvent: addEvent, onRun: setRun },
            controller.signal,
          );
          setStreaming(false);
          if (!disposed) {
            setRun(await transport.request<Run>("/runs/" + runId));
          }
          return;
        } catch {
          setStreaming(false);
          if (disposed) return;
        }
      }
      void poll();
    }

    void follow();
    return () => {
      disposed = true;
      controller.abort();
      clearTimeout(timer);
    };
  }, [transport, runId, tick]);

  // Private runs drop their contents from history once they finish.
  useEffect(() => {
    if (run?.sensitive && !ACTIVE_STATUSES.includes(run.status)) setEvents([]);
  }, [run?.status, run?.sensitive]);

  return { run, events, streaming, refresh: () => setTick((n) => n + 1) };
}
