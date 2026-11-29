import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api, errorMessage } from "../lib/api";
import type {
  V3SensorFrame,
  V3SessionStatus,
  V3SimulationFrame,
  V3StartPayload,
  V3TelemetryFrame,
} from "../types_v3";

const STORAGE_KEY = "universal-autopilot-ai.v3.session";
const TERMINAL = new Set(["completed", "stopped", "failed"]);
const ACTIVE_POLL_MS = 800;
const ERROR_POLL_MS = 2500;

type ControlAction = "pause" | "resume" | "stop" | "reset";

interface V3SessionContextValue {
  sessionId: string | null;
  status: V3SessionStatus | null;
  frame: V3SimulationFrame | null;
  sensors: V3SensorFrame | null;
  telemetry: V3TelemetryFrame | null;
  live: boolean;
  loading: boolean;
  error: string | null;
  start: (payload: V3StartPayload) => Promise<V3SessionStatus>;
  control: (action: ControlAction) => Promise<V3SessionStatus | null>;
  refresh: () => Promise<void>;
  clear: () => void;
}

const V3SessionContext = createContext<V3SessionContextValue | null>(null);

function readStoredSession(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function V3SessionProvider({ children }: { children: ReactNode }) {
  const [sessionId, setSessionId] = useState<string | null>(readStoredSession);
  const [status, setStatus] = useState<V3SessionStatus | null>(null);
  const [frame, setFrame] = useState<V3SimulationFrame | null>(null);
  const [sensors, setSensors] = useState<V3SensorFrame | null>(null);
  const [telemetry, setTelemetry] = useState<V3TelemetryFrame | null>(null);
  const [live, setLive] = useState(false);
  const [loading, setLoading] = useState<boolean>(() => readStoredSession() !== null);
  const [error, setError] = useState<string | null>(null);
  const sessionRef = useRef<string | null>(sessionId);

  const adopt = useCallback((id: string | null) => {
    sessionRef.current = id;
    if (id) {
      try {
        window.localStorage.setItem(STORAGE_KEY, id);
      } catch {
        /* storage unavailable; keep in-memory */
      }
    } else {
      try {
        window.localStorage.removeItem(STORAGE_KEY);
      } catch {
        /* ignore */
      }
    }
    setSessionId(id);
    if (!id) {
      setStatus(null);
      setFrame(null);
      setSensors(null);
      setTelemetry(null);
      setLive(false);
    }
  }, []);

  // Adopt an already-running session (e.g. after a page reload) or clear a stale id.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const { sessions } = await api.v3Sessions();
        if (cancelled) return;
        const active = sessions.find((item) => item.status === "running" || item.status === "paused");
        const stored = readStoredSession();
        const target = active?.session_id ?? stored;
        if (!target) {
          setLoading(false);
          return;
        }
        if (active) {
          adopt(active.session_id);
          setLoading(false);
          return;
        }
        try {
          await api.v3Session(target);
          if (!cancelled) adopt(target);
        } catch {
          if (!cancelled) adopt(null);
        }
      } catch {
        /* backend offline: pages show their own empty state */
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [adopt]);

  useEffect(() => {
    if (!sessionId) return;
    const id = sessionId;
    let cancelled = false;
    let timer = 0;

    const schedule = (delay: number) => {
      if (!cancelled) timer = window.setTimeout(poll, delay);
    };

    const poll = async () => {
      try {
        const next = await api.v3Session(id);
        if (cancelled) return;
        setStatus(next);
        setError(null);
        const [nextFrame, nextSensors, nextTelemetry] = await Promise.all([
          api.v3Frame(id),
          api.v3Sensors(id),
          api.v3Telemetry(id),
        ]);
        if (cancelled) return;
        setFrame(nextFrame);
        setSensors(nextSensors);
        setTelemetry(nextTelemetry);
        if (TERMINAL.has(next.status)) {
          setLive(false);
          return;
        }
        setLive(true);
        schedule(ACTIVE_POLL_MS);
      } catch (err) {
        if (cancelled) return;
        setError(errorMessage(err));
        setLive(false);
        schedule(ERROR_POLL_MS);
      }
    };

    setLive(true);
    void poll();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [sessionId]);

  const start = useCallback(
    async (payload: V3StartPayload) => {
      setError(null);
      const next = await api.v3Start(payload);
      adopt(next.session_id);
      setStatus(next);
      return next;
    },
    [adopt],
  );

  const applyStatus = useCallback((next: V3SessionStatus) => {
    setStatus(next);
    if (TERMINAL.has(next.status)) setLive(false);
    return next;
  }, []);

  const control = useCallback(
    async (action: ControlAction) => {
      const id = sessionRef.current;
      if (!id) return null;
      setError(null);
      try {
        if (action === "pause") return applyStatus(await api.v3Pause(id));
        if (action === "resume") return applyStatus(await api.v3Resume(id));
        if (action === "stop") return applyStatus(await api.v3Stop(id));
        const next = await api.v3Reset(id);
        adopt(next.session_id);
        setStatus(next);
        return next;
      } catch (err) {
        setError(errorMessage(err));
        throw err;
      }
    },
    [adopt, applyStatus],
  );

  const refresh = useCallback(async () => {
    const id = sessionRef.current;
    if (!id) return;
    try {
      const next = await api.v3Session(id);
      setStatus(next);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  const clear = useCallback(() => adopt(null), [adopt]);

  const value = useMemo(
    () => ({
      sessionId,
      status,
      frame,
      sensors,
      telemetry,
      live,
      loading,
      error,
      start,
      control,
      refresh,
      clear,
    }),
    [sessionId, status, frame, sensors, telemetry, live, loading, error, start, control, refresh, clear],
  );

  return <V3SessionContext.Provider value={value}>{children}</V3SessionContext.Provider>;
}

export function useV3Session(): V3SessionContextValue {
  const context = useContext(V3SessionContext);
  if (!context) throw new Error("useV3Session must be used inside V3SessionProvider");
  return context;
}