import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage, telemetrySocketUrl } from "../lib/api";
import type { SessionStatus, TelemetryFrame } from "../types";

export interface TelemetrySample {
  t: number;
  speed_kmh: number;
  target_kmh: number;
  latency_ms: number;
  risk: number;
}

export interface SafetyFeedItem {
  key: string;
  t: number;
  rule: string;
  severity: string;
  message: string;
}

interface TelemetryState {
  session: SessionStatus | null;
  frame: TelemetryFrame | null;
  connected: boolean;
  reconnectAttempts: number;
  loading: boolean;
  error: string | null;
  history: TelemetrySample[];
  safetyFeed: SafetyFeedItem[];
}

const MAX_HISTORY = 150;
const MAX_FEED = 120;

export function useTelemetry() {
  const [state, setState] = useState<TelemetryState>({
    session: null,
    frame: null,
    connected: false,
    reconnectAttempts: 0,
    loading: true,
    error: null,
    history: [],
    safetyFeed: [],
  });
  const sessionRef = useRef<string | null>(null);
  const socketRef = useRef<WebSocket | null>(null);

  const applyStatus = useCallback((payload: SessionStatus) => {
    setState((prev) => {
      const changedSession = (payload.session_id ?? null) !== sessionRef.current;
      if (changedSession) {
        sessionRef.current = payload.session_id ?? null;
      }
      const frame = payload.frame && payload.frame.ego ? payload.frame : prev.frame;
      return {
        ...prev,
        session: payload,
        frame: changedSession ? payload.frame ?? null : frame,
        loading: false,
        history: changedSession ? [] : prev.history,
        safetyFeed: changedSession ? [] : prev.safetyFeed,
        error: null,
      };
    });
  }, []);

  const applyFrame = useCallback((frame: TelemetryFrame) => {
    setState((prev) => {
      const changedSession = (frame.session_id ?? null) !== sessionRef.current;
      if (changedSession) sessionRef.current = frame.session_id ?? null;
      const sample: TelemetrySample = {
        t: frame.sim_time,
        speed_kmh: frame.ego?.speed_kmh ?? 0,
        target_kmh: frame.planning?.target_speed_kmh ?? 0,
        latency_ms: frame.ai_latency_ms ?? 0,
        risk: frame.prediction?.max_risk ?? 0,
      };
      const newEvents: SafetyFeedItem[] = (frame.safety?.events ?? []).map((event, index) => ({
        key: `${frame.tick}-${index}-${event.rule}`,
        t: frame.sim_time,
        rule: event.rule,
        severity: event.severity,
        message: event.message,
      }));
      const session: SessionStatus = {
        ...(prev.session ?? { status: "running", session_id: frame.session_id }),
        status: prev.session?.status === "paused" ? "paused" : "running",
        session_id: frame.session_id,
        run_id: frame.run_id,
        scenario_id: frame.scenario_id,
        map_id: frame.map_id,
        seed: frame.seed,
        sim_time: frame.sim_time,
        tick: frame.tick,
      };
      return {
        ...prev,
        session,
        frame,
        loading: false,
        history: changedSession ? [sample] : [...prev.history.slice(-(MAX_HISTORY - 1)), sample],
        safetyFeed: changedSession || newEvents.length === 0
          ? (changedSession ? newEvents.slice(-MAX_FEED) : prev.safetyFeed)
          : [...prev.safetyFeed.slice(-(MAX_FEED - newEvents.length)), ...newEvents],
      };
    });
  }, []);

  const refresh = useCallback(async () => {
    try {
      const status = await api.simulatorStatus();
      applyStatus(status);
      return status;
    } catch (error) {
      setState((prev) => ({ ...prev, loading: false, error: errorMessage(error) }));
      return null;
    }
  }, [applyStatus]);

  useEffect(() => {
    let cancelled = false;
    let retryTimer: number | undefined;
    let pingTimer: number | undefined;
    let attempt = 0;

    const scheduleReconnect = () => {
      if (cancelled) return;
      attempt += 1;
      const delay = Math.min(15000, 1000 * 2 ** (attempt - 1));
      setState((prev) => ({ ...prev, connected: false, reconnectAttempts: attempt }));
      retryTimer = window.setTimeout(connect, delay);
    };

    const connect = () => {
      if (cancelled) return;
      let socket: WebSocket;
      try {
        socket = new WebSocket(telemetrySocketUrl());
      } catch {
        scheduleReconnect();
        return;
      }
      socketRef.current = socket;
      socket.onopen = () => {
        if (cancelled) return;
        attempt = 0;
        setState((prev) => ({ ...prev, connected: true, reconnectAttempts: 0 }));
        window.clearInterval(pingTimer);
        pingTimer = window.setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) socket.send("status");
        }, 4000);
      };
      socket.onmessage = (event) => {
        if (cancelled) return;
        try {
          const payload = JSON.parse(event.data) as Record<string, unknown>;
          if (payload.type === "session") {
            applyStatus(payload as unknown as SessionStatus);
          } else if (payload.type === "telemetry" || payload.ego) {
            applyFrame(payload as unknown as TelemetryFrame);
          }
        } catch {
          /* Ignore malformed frames rather than break the stream. */
        }
      };
      socket.onclose = () => {
        if (cancelled) return;
        window.clearInterval(pingTimer);
        scheduleReconnect();
      };
      socket.onerror = () => {
        socket.close();
      };
    };

    void refresh();
    connect();
    const poll = window.setInterval(() => {
      void api
        .simulatorStatus()
        .then((status) => {
          if (!cancelled) applyStatus(status);
        })
        .catch(() => undefined);
    }, 3000);

    return () => {
      cancelled = true;
      window.clearInterval(poll);
      window.clearInterval(pingTimer);
      window.clearTimeout(retryTimer);
      if (socketRef.current) {
        socketRef.current.onclose = null;
        socketRef.current.close();
      }
    };
  }, [applyFrame, applyStatus, refresh]);

  return { ...state, refresh };
}