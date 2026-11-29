import { useCallback, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { useI18n } from "../i18n";
import { useCarlaStatus } from "../hooks/useCarlaSession";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  KeyValue,
  PageHeader,
  Panel,
  Spinner,
  StatCard,
} from "../components/ui";
import { DataSourceBadge, GateBanner } from "../components/CarlaGate";

export function SimulatorCarlaPage() {
  const { t } = useI18n();
  const { status, loading, error, refresh } = useCarlaStatus(5000);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [maps, setMaps] = useState<string[]>([]);
  const [blueprintCount, setBlueprintCount] = useState<number | null>(null);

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

  const loadInventory = () =>
    run("inventory", async () => {
      const [mapPayload, vehiclePayload] = await Promise.all([api.v31Maps(), api.v31Vehicles()]);
      setMaps(mapPayload.maps);
      setBlueprintCount(vehiclePayload.blueprints.length);
    });

  if (loading && !status) {
    return (
      <div className="page">
        <Spinner label={t("common.loading")} />
      </div>
    );
  }

  const gate = status?.hardware_gate;
  const connection = status?.connection;
  const sessions = status?.sessions ?? [];

  return (
    <div className="page">
      <PageHeader
        title={t("v31.title")}
        subtitle={t("v31.subtitle")}
        actions={
          <div className="page-actions-row">
            <Badge tone="blue">v3.1.0</Badge>
            <button type="button" className="btn btn-ghost" onClick={() => void refresh()} disabled={busy !== null}>
              {t("v31.refresh")}
            </button>
          </div>
        }
      />

      <GateBanner status={status} />
      {error && <ErrorBanner message={error} onRetry={() => void refresh()} />}
      {actionError && <ErrorBanner message={actionError} />}

      <div className="stat-grid">
        <StatCard
          label={t("v31.gate")}
          value={gate?.level ?? "—"}
          hint={gate?.allowed ? t("v31.gateAllowed") : t("v31.gateBlocked")}
          tone={gate?.allowed ? "green" : "amber"}
        />
        <StatCard
          label={t("v31.serverState")}
          value={status?.server.state ?? "—"}
          hint={status?.server.message}
          tone={status?.server.server_reachable ? "green" : "muted"}
        />
        <StatCard
          label={t("v31.handshake")}
          value={connection?.live_handshake ? t("v31.connected") : t("v31.notConnected")}
          hint={`${connection?.host ?? "—"}:${connection?.port ?? "—"}`}
          tone={connection?.live_handshake ? "green" : "red"}
        />
        <StatCard
          label={t("v31.sessions")}
          value={sessions.length}
          hint={`${t("v31.scenarios")}: ${status?.scenarios.length ?? 0}`}
          tone="cyan"
        />
      </div>

      <div className="grid-2">
        <Panel
          title={t("v31.server")}
          subtitle={status?.server.message}
        >
          <KeyValue
            items={[
              { label: t("v31.serverState"), value: status?.server.state ?? "—" },
              { label: t("v31.package"), value: String(status?.server.package_installed ?? false) },
              { label: t("v31.reachable"), value: String(status?.server.server_reachable ?? false) },
              { label: t("v31.expectedVersion"), value: status?.target_version ?? "—" },
            ]}
          />
        </Panel>

        <Panel
          title={t("v31.connection")}
          subtitle={connection?.reason ?? t("v31.reason")}
          actions={
            <div className="page-actions-row">
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => void run("connect", () => api.v31Connect())}
                disabled={busy !== null}
              >
                {t("v31.connect")}
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => void run("disconnect", () => api.v31Disconnect())}
                disabled={busy !== null}
              >
                {t("v31.disconnect")}
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => void loadInventory()}
                disabled={busy !== null || !connection?.live_handshake}
              >
                {t("v31.inventory")}
              </button>
            </div>
          }
        >
          <KeyValue
            items={[
              { label: t("v31.serverVersion"), value: connection?.server_version ?? "—" },
              { label: t("v31.clientVersion"), value: connection?.client_version ?? "—" },
              {
                label: t("v31.syncMode"),
                value: connection?.synchronous_mode ? t("v31.on") : t("v31.off"),
              },
              { label: t("v31.fixedDelta"), value: connection?.fixed_delta_s ?? "—" },
              { label: t("v31.map"), value: connection?.map ?? status?.config.map ?? "—" },
              { label: t("v31.actors"), value: connection?.actors ?? 0 },
              { label: t("v31.sensors"), value: connection?.sensors ?? 0 },
              { label: t("v31.maps"), value: maps.length ? maps.length : "—" },
              { label: t("v31.blueprints"), value: blueprintCount ?? "—" },
            ]}
            columns={3}
          />
        </Panel>
      </div>

      <Panel
        title={t("v31.sessions")}
        subtitle={t("v31.sessionsHint")}
      >
        {sessions.length === 0 ? (
          <EmptyState title={t("v31.noSessions")} hint={t("v31.noLiveDataHint")} />
        ) : (
          <div className="table-wrap">
            <table className="table compact">
              <thead>
                <tr>
                  <th>{t("v31.sessionId")}</th>
                  <th>{t("v31.state")}</th>
                  <th>{t("v31.controlMode")}</th>
                  <th>{t("v31.frames")}</th>
                  <th>{t("v31.collisions")}</th>
                  <th>{t("v31.laneInvasions")}</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map((session) => (
                  <tr key={session.session_id}>
                    <td className="nowrap"><code>{session.session_id.slice(0, 16)}</code></td>
                    <td><Badge tone={session.state === "RUNNING" ? "green" : session.state === "PAUSED" ? "amber" : "muted"}>{session.state}</Badge></td>
                    <td>{session.control?.mode ?? "—"}</td>
                    <td className="num">{session.frames_recorded}</td>
                    <td className="num">{session.collisions}</td>
                    <td className="num">{session.lane_invasions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <div className="grid-2">
        <Panel title={t("v31.scenarios")} subtitle={`${status?.scenarios.length ?? 0} × v1.0`}>
          <ul className="v31-scenario-list">
            {(status?.scenarios ?? []).map((scenario) => (
              <li key={scenario.id}>
                <div>
                  <strong>{scenario.id}</strong>
                  <span>{scenario.title}</span>
                </div>
                <Badge tone={scenario.requires_live ? "green" : "muted"}>
                  {scenario.requires_live ? t("v31.requiresLive") : t("v31.fixtureSafe")}
                </Badge>
              </li>
            ))}
          </ul>
        </Panel>

        <Panel title={t("v31.perception")} subtitle={status?.perception.reason}>
          <KeyValue
            items={[
              { label: t("v31.perceptionStatus"), value: status?.perception.status ?? "—" },
              { label: t("common.model"), value: status?.perception.model ?? t("common.none") },
              { label: t("v31.groundTruth"), value: String(status?.perception.uses_ground_truth ?? false) },
              { label: t("v31.dataSource"), value: <DataSourceBadge source={status?.perception.status === "INSTALLED" ? "carla_live" : null} /> },
            ]}
          />
          <p className="v31-note">{t("v31.groundTruthNote")}</p>
          <ul className="v3-list">
            <li>{t("v31.pipeline1")}</li>
            <li>{t("v31.pipeline2")}</li>
            <li>{t("v31.pipeline3")}</li>
          </ul>
        </Panel>
      </div>
    </div>
  );
}