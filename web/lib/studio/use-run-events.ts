"use client";

import { useEffect, useState } from "react";

import { runEventsUrl } from "@/lib/studio/api";
import type { RunSseMessage } from "@/lib/studio/types";

export function useRunEvents(runId: string | null) {
  const [lastEvent, setLastEvent] = useState<RunSseMessage | null>(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!runId) {
      setConnected(false);
      return;
    }
    const url = runEventsUrl(runId);
    const source = new EventSource(url, { withCredentials: true });

    source.onopen = () => {
      setConnected(true);
      setError(null);
    };

    const onEvent = (ev: MessageEvent<string>) => {
      try {
        const parsed = JSON.parse(ev.data) as RunSseMessage;
        setLastEvent(parsed);
      } catch {
        /* ignore malformed heartbeat payloads */
      }
    };

    source.onmessage = onEvent;
    for (const eventName of [
      "run_created",
      "progress",
      "node_complete",
      "waiting_approval",
      "run_terminal",
    ]) {
      source.addEventListener(eventName, onEvent as EventListener);
    }

    source.onerror = () => {
      setConnected(false);
      setError("Run event stream disconnected");
    };

    return () => {
      source.close();
      setConnected(false);
    };
  }, [runId]);

  return { lastEvent, connected, error };
}