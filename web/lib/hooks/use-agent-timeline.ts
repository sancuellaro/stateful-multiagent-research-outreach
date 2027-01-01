"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { runEventsUrl, type RunSseMessage } from "@/lib/api/runs";

export type TimelineEntry = RunSseMessage & {
  duration_ms: number | null;
};

function payloadLabel(payload: RunSseMessage["payload"]): string | null {
  if (!payload) {
    return null;
  }
  const parts: string[] = [];
  for (const key of ["phase", "status", "node", "detail"] as const) {
    const v = payload[key];
    if (typeof v === "string" && v.trim()) {
      parts.push(v);
    }
  }
  if (payload.side_effect_token && typeof payload.side_effect_token === "string") {
    parts.push(`tool:${payload.side_effect_token.split(":")[0]}`);
  }
  return parts.length ? parts.join(" · ") : null;
}

export function useAgentTimeline(runId: string | null) {
  const [entries, setEntries] = useState<TimelineEntry[]>([]);
  const [connected, setConnected] = useState(false);
  const [paused, setPaused] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const lastTime = useRef<number | null>(null);
  const pausedRef = useRef(false);

  const reset = useCallback(() => {
    setEntries([]);
    lastTime.current = null;
    setError(null);
  }, []);

  useEffect(() => {
    if (!runId) {
      setConnected(false);
      return;
    }
    reset();
    pausedRef.current = false;
    setPaused(false);
    const source = new EventSource(runEventsUrl(runId), { withCredentials: true });

    source.onopen = () => {
      setConnected(true);
      setError(null);
    };

    const onEvent = (ev: MessageEvent<string>) => {
      try {
        const parsed = JSON.parse(ev.data) as RunSseMessage;
        if (typeof parsed.seq !== "number") {
          return;
        }
        const ts = Date.parse(parsed.created_at);
        let duration_ms: number | null = null;
        if (!Number.isNaN(ts) && lastTime.current != null) {
          duration_ms = ts - lastTime.current;
        }
        if (!Number.isNaN(ts)) {
          lastTime.current = ts;
        }
        setEntries((prev) => {
          if (prev.some((e) => e.seq === parsed.seq)) {
            return prev;
          }
          return [...prev, { ...parsed, duration_ms }];
        });
        if (parsed.event_type === "waiting_approval" || parsed.event_type === "run_terminal") {
          pausedRef.current = true;
          setPaused(true);
          setConnected(false);
          setError(null);
          source.close();
        }
      } catch {
        /* ignore */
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
      if (pausedRef.current || source.readyState === EventSource.CLOSED) {
        setError(null);
        return;
      }
      setError("Event stream disconnected");
    };

    return () => {
      source.close();
      setConnected(false);
    };
  }, [runId, reset]);

  return { entries, connected, paused, error, payloadLabel, reset };
}