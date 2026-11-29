import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import { useV3Session } from "../hooks/v3Session";
import type { ScenarioSummary } from "../types";
import { Badge, StatusBadge } from "./ui";
import { clockTime, num } from "../lib/format";

const DEFAULT_SCENARIO = "scn_v3_multi_actor_tracking";

export function V3SessionBar({ showSetup = true }: { showSetup?: boolean }) {
  const { t } = useI18n();
  const { status, frame, live, error, start, control } = useV3Session();
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [scenarioId, setScenarioId] = useState(DEFAULT_SCENARIO);
  const [busy, setBusy] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .v3Scenarios()
      .then((library) => {
        if (cancelled) return;
        setScenarios(library.scenarios);
        setScenarioId((current) =>
          library.scenarios.some((item) => item.scenario_id === current)
            ? current
            : library.scenarios[0]?.scenario_id ?? current,
        );
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  const active = status?.status === "running" || status?.status === "paused";
  const terminal = status?.status === "completed" || status?.status === "stopped" || status?.status === "failed";

  const v3Scenarios = useMemo(
    () => scenarios.filter((scenario) => (scenario.tags ?? []).includes("v3")),
    [scenarios],
  );
  const listed = v3Scenarios.length > 0 ? v3Scenarios : scenarios;

  const doStart = async () => {
    setBusy("start");
    setStartError(null);
    try {
      await start({ scenario_id: scenarioId, real_time: true });
    } catch (err) {
      setStartError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  };

  const doControl = async (action: "pause" | "resume" | "stop" | "reset") => {
    setBusy(action);
    try {
      await control(action);
    } catch {
      /* surfaced through context error */
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="v3-session-bar">
      <div className="v3-session-main">
        <StatusBadge status={status?.status ?? "idle"} />
        <span className={`ws-pill ${live ? "ws-on" : "ws-off"}`}>
          <span className="ws-dot" />
          {live ? t("v3.polling") : t("v3.idle")}
        </span>
        {status && (
          <span className="v3-session-meta">
            <strong>{status.scenario_name}</strong>
            <span className="muted"> · seed {status.seed} · {clockTime(status.sim_time)} · {status.frames_processed} {t("v3.frames")}</span>
          </span>
        )}
        <Badge tone="cyan">{t("v3.lidarOnly")}</Badge>
        <Badge tone="muted">{t("v3.notCarla")}</Badge>
      </div>

      <div className="v3-session-actions">
        {showSetup && !active && (
          <>
            <select
              className="input input-sm"
              value={scenarioId}
              onChange={(event) => setScenarioId(event.target.value)}
              aria-label={t("v3.scenario")}
            >
              {listed.map((scenario) => (
                <option key={scenario.scenario_id} value={scenario.scenario_id}>
                  [{scenario.difficulty}] {scenario.scenario_name}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busy !== null || !scenarioId}
              onClick={() => void doStart()}
            >
              {busy === "start" ? t("common.loading") : terminal ? t("v3.restart") : t("v3.start")}
            </button>
          </>
        )}
        {active && (
          <>
            {status?.status === "running" && (
              <button type="button" className="btn btn-warn btn-sm" disabled={busy !== null} onClick={() => void doControl("pause")}>
                {t("common.pause")}
              </button>
            )}
            {status?.status === "paused" && (
              <button type="button" className="btn btn-primary btn-sm" disabled={busy !== null} onClick={() => void doControl("resume")}>
                {t("common.resume")}
              </button>
            )}
            <button type="button" className="btn btn-danger btn-sm" disabled={busy !== null} onClick={() => void doControl("stop")}>
              {t("common.stop")}
            </button>
            <button type="button" className="btn btn-ghost btn-sm" disabled={busy !== null} onClick={() => void doControl("reset")}>
              {t("common.reset")}
            </button>
          </>
        )}
        {status?.run_id && terminal && (
          <Link className="btn btn-ghost btn-sm" to={`/system-health?run=${status.run_id}`}>
            {t("v3.verifyEvidence")}
          </Link>
        )}
      </div>

      {(error || startError) && (
        <p className="v3-session-error" role="alert">
          {startError ?? error}
        </p>
      )}
      {!status && !error && showSetup && (
        <p className="v3-session-hint">{t("v3.startHint")}</p>
      )}
      {frame?.sensor_health?.lidar && (
        <p className="v3-session-hint">
          {t("v3.lidarHealth")}: {frame.sensor_health.lidar.healthy ? t("v3.healthy") : t("v3.unhealthy")} · {t("v3.syncState")}: <code>{frame.sync.state}</code> · {t("v3.points")}: {num(frame.lidar.point_count, 0)}
        </p>
      )}
    </div>
  );
}