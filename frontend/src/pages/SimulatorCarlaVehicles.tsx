import { useCallback, useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { useI18n } from "../i18n";
import { useCarlaSession } from "../hooks/useCarlaSession";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  KeyValue,
  PageHeader,
  Panel,
  Spinner,
  Toggle,
} from "../components/ui";
import { DataSourceBadge, GateBanner, SessionSelect } from "../components/CarlaGate";

const VEHICLE_PROFILES = [
  "veh_compact",
  "veh_sedan",
  "veh_suv",
  "veh_pickup",
  "veh_sports",
  "veh_ev",
  "veh_bus",
  "veh_truck",
  "veh_delivery",
  "veh_research",
];

const CONTROL_MODES = ["TRAFFIC_MANAGER", "PROJECT_AI"] as const;

export function SimulatorCarlaVehiclesPage() {
  const { t } = useI18n();
  const {
    status,
    session,
    sessionId,
    loading,
    error,
    refresh,
    selectSession,
    start,
    pause,
    resume,
    stop,
    spawnVehicle,
    destroyVehicle,
  } = useCarlaSession(2500);
  const [profileId, setProfileId] = useState("veh_sedan");
  const [spawnIndex, setSpawnIndex] = useState(0);
  const [cameraOn, setCameraOn] = useState(true);
  const [lidarOn, setLidarOn] = useState(true);
  const [controlMode, setControlMode] = useState<(typeof CONTROL_MODES)[number]>("TRAFFIC_MANAGER");
  const [blueprints, setBlueprints] = useState<Array<{ id: string; is_vehicle: boolean }>>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const connected = status?.connection.live_handshake ?? false;

  useEffect(() => {
    if (!connected) {
      setBlueprints([]);
      return;
    }
    let cancelled = false;
    api
      .v31Vehicles()
      .then((payload) => {
        if (!cancelled) setBlueprints(payload.blueprints);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [connected]);

  const run = useCallback(
    async (label: string, action: () => Promise<unknown>) => {
      setBusy(label);
      setActionError(null);
      try {
        await action();
        await refresh();
      } catch (err) {
        setActionError(errorMessage(err));
      } finally {
        setBusy(null);
      }
    },
    [refresh],
  );

  if (loading && !status) {
    return (
      <div className="page">
        <Spinner label={t("common.loading")} />
      </div>
    );
  }

  const sessions = status?.sessions ?? [];

  return (
    <div className="page">
      <PageHeader
        title={t("v31.vehiclesTitle")}
        subtitle={t("v31.vehiclesSubtitle")}
        actions={
          <div className="page-actions-row">
            <SessionSelect sessions={sessions} value={sessionId} onChange={selectSession} />
            <DataSourceBadge source={session?.vehicle ? "carla_live" : null} />
          </div>
        }
      />

      <GateBanner status={status} />
      {error && <ErrorBanner message={error} onRetry={() => void refresh()} />}
      {actionError && <ErrorBanner message={actionError} />}

      <div className="grid-2">
        <Panel
          title={t("v31.startSession")}
          subtitle={t("v31.startSessionHint")}
          actions={<Badge tone="amber">{t("v31.sessionBoundary")}</Badge>}
        >
          <div className="v31-form">
            <label>
              <span>{t("v31.profileId")}</span>
              <select value={profileId} onChange={(event) => setProfileId(event.target.value)}>
                {VEHICLE_PROFILES.map((id) => (
                  <option key={id} value={id}>{id}</option>
                ))}
              </select>
            </label>
            <label>
              <span>{t("v31.spawnIndex")}</span>
              <input
                type="number"
                min={0}
                value={spawnIndex}
                onChange={(event) => setSpawnIndex(Math.max(0, Number(event.target.value)))}
              />
            </label>
            <label>
              <span>{t("v31.controlMode")}</span>
              <select
                value={controlMode}
                onChange={(event) => setControlMode(event.target.value as (typeof CONTROL_MODES)[number])}
              >
                {CONTROL_MODES.map((mode) => (
                  <option key={mode} value={mode}>{mode}</option>
                ))}
              </select>
            </label>
            <div className="v31-toggles">
              <Toggle checked={cameraOn} onChange={setCameraOn} label={t("v31.cameraOn")} />
              <Toggle checked={lidarOn} onChange={setLidarOn} label={t("v31.lidarOn")} />
            </div>
          </div>
          <div className="page-actions-row v31-actions">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busy !== null}
              onClick={() =>
                void run("start", () =>
                  start({
                    vehicle_profile_id: profileId,
                    spawn_index: spawnIndex,
                    camera: cameraOn,
                    lidar: lidarOn,
                    control_mode: controlMode,
                  }),
                )
              }
            >
              {t("v31.startSession")}
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy !== null || !session || session.state !== "RUNNING"}
              onClick={() => void run("spawn", () => spawnVehicle({ vehicle_profile_id: profileId, spawn_index: spawnIndex }))}
            >
              {t("v31.spawn")}
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy !== null || !session?.vehicle}
              onClick={() => void run("destroy", () => destroyVehicle())}
            >
              {t("v31.destroy")}
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy !== null || session?.state !== "RUNNING"}
              onClick={() => void run("pause", () => pause())}
            >
              {t("v31.pause")}
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={busy !== null || session?.state !== "PAUSED"}
              onClick={() => void run("resume", () => resume())}
            >
              {t("v31.resume")}
            </button>
            <button
              type="button"
              className="btn btn-danger btn-sm"
              disabled={busy !== null || !session}
              onClick={() => void run("stop", () => stop())}
            >
              {t("v31.stop")}
            </button>
          </div>
        </Panel>

        <Panel
          title={t("v31.ego")}
          subtitle={session?.vehicle ? session.vehicle.blueprint_id ?? undefined : t("v31.noEgo")}
          actions={<Badge tone={session?.vehicle ? "green" : "muted"}>{session?.state ?? "IDLE"}</Badge>}
        >
          {session?.vehicle ? (
            <KeyValue
              items={[
                { label: t("v31.actor"), value: session.vehicle.actor_id },
                { label: t("v31.blueprint"), value: session.vehicle.blueprint_id ?? "—" },
                { label: t("v31.roleName"), value: session.vehicle.role_name },
                { label: t("v31.profileId"), value: session.vehicle.vehicle_profile.id },
                { label: t("v31.spawnIndex"), value: session.vehicle.spawn_index ?? "—" },
                { label: t("v31.maxSpeed"), value: `${session.vehicle.vehicle_profile.max_speed_kmh} km/h` },
              ]}
            />
          ) : (
            <EmptyState title={t("v31.noEgo")} hint={t("v31.noEgoHint")} />
          )}
        </Panel>
      </div>

      <Panel
        title={t("v31.blueprints")}
        subtitle={`${blueprints.length} ${t("v31.advertised")}`}
        actions={<Badge tone={blueprints.length ? "green" : "muted"}>{connected ? t("v31.connected") : t("v31.notConnected")}</Badge>}
      >
        {blueprints.length === 0 ? (
          <EmptyState title={t("v31.noBlueprints")} hint={t("v31.noBlueprintsHint")} />
        ) : (
          <div className="v31-chip-grid">
            {blueprints.map((bp) => (
              <code key={bp.id} className="v31-chip">{bp.id}</code>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}