import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorMessage } from "../lib/api";
import type { V31SessionStatus, V31StartPayload, V31Status } from "../types_v3_1";

const STORAGE_KEY = "universal-autopilot-ai.carla.session";
const STATUS_POLL_MS = 10000;
const SESSION_POLL_MS = 2500;

function readStoredSession(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function storeSession(id: string | null): void {
  try {
    if (id) window.localStorage.setItem(STORAGE_KEY, id);
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* storage unavailable; keep in-memory only */
  }
}

export function useCarlaStatus(pollMs = STATUS_POLL_MS) {
  const [status, setStatus] = useState<V31Status | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const payload = await api.v31Status();
      setStatus(payload);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    if (pollMs <= 0) return undefined;
    const timer = window.setInterval(() => void refresh(), pollMs);
    return () => window.clearInterval(timer);
  }, [refresh, pollMs]);

  return { status, loading, error, refresh };
}

export function useCarlaSession(pollMs = SESSION_POLL_MS) {
  const [status, setStatus] = useState<V31Status | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(readStoredSession);
  const [session, setSession] = useState<V31SessionStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const sessionRef = useRef<string | null>(sessionId);

  const adoptSession = useCallback((id: string | null) => {
    sessionRef.current = id;
    storeSession(id);
    setSessionId(id);
    if (!id) setSession(null);
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const payload = await api.v31Status();
      setStatus(payload);
      setError(null);
      const stored = sessionRef.current;
      const listed = payload.sessions.find((item) => item.session_id === stored);
      if (!listed) {
        const active = payload.sessions.find((item) => item.state === "RUNNING" || item.state === "PAUSED")
          ?? payload.sessions[payload.sessions.length - 1]
          ?? null;
        adoptSession(active?.session_id ?? null);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [adoptSession]);

  const refreshSession = useCallback(async () => {
    const id = sessionRef.current;
    if (!id) {
      setSession(null);
      return;
    }
    try {
      const payload = await api.v31Session(id);
      setSession(payload);
    } catch (err) {
      setSession(null);
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void refreshStatus();
    const statusTimer = window.setInterval(() => void refreshStatus(), STATUS_POLL_MS);
    let sessionTimer: number | undefined;
    if (pollMs > 0) {
      sessionTimer = window.setInterval(() => void refreshSession(), pollMs);
    }
    return () => {
      window.clearInterval(statusTimer);
      if (sessionTimer) window.clearInterval(sessionTimer);
    };
  }, [refreshStatus, refreshSession, pollMs]);

  useEffect(() => {
    void refreshSession();
  }, [sessionId, refreshSession]);

  const refresh = useCallback(async () => {
    await refreshStatus();
    await refreshSession();
  }, [refreshStatus, refreshSession]);

  const apply = useCallback((payload: V31SessionStatus) => {
    setSession(payload);
    adoptSession(payload.session_id);
    return payload;
  }, [adoptSession]);

  const start = useCallback(
    async (payload: V31StartPayload) => apply(await api.v31StartSession(payload)),
    [apply],
  );
  const pause = useCallback(async () => {
    if (!sessionRef.current) throw new Error("no CARLA session selected");
    return apply(await api.v31Pause(sessionRef.current));
  }, [apply]);
  const resume = useCallback(async () => {
    if (!sessionRef.current) throw new Error("no CARLA session selected");
    return apply(await api.v31Resume(sessionRef.current));
  }, [apply]);
  const stop = useCallback(async () => {
    if (!sessionRef.current) throw new Error("no CARLA session selected");
    return apply(await api.v31Stop(sessionRef.current));
  }, [apply]);
  const spawnVehicle = useCallback(
    async (payload: V31StartPayload = {}) => {
      if (!sessionRef.current) throw new Error("no CARLA session selected");
      return apply(await api.v31SpawnVehicle({ session_id: sessionRef.current, ...payload }));
    },
    [apply],
  );
  const destroyVehicle = useCallback(async () => {
    if (!sessionRef.current) throw new Error("no CARLA session selected");
    return apply(await api.v31DestroyVehicle(sessionRef.current));
  }, [apply]);

  return {
    status,
    session,
    sessionId,
    loading,
    error,
    refresh,
    selectSession: adoptSession,
    start,
    pause,
    resume,
    stop,
    spawnVehicle,
    destroyVehicle,
  };
}