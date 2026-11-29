import { num } from "../lib/format";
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
  StatCard,
} from "../components/ui";
import { DataSourceBadge, GateBanner, SessionSelect } from "../components/CarlaGate";

export function SimulatorCarlaSynchronizationPage() {
  const { t } = useI18n();
  const { status, session, sessionId, loading, error, refresh, selectSession } = useCarlaSession(1500);

  if (loading && !status) {
    return (
      <div className="page">
        <Spinner label={t("common.loading")} />
      </div>
    );
  }

  const snapshot = session?.synchronization ?? null;
  const observation = session?.last_observation ?? null;
  const stats = snapshot?.stats ?? null;

  return (
    <div className="page">
      <PageHeader
        title={t("v31.syncTitle")}
        subtitle={t("v31.syncSubtitle")}
        actions={
          <div className="page-actions-row">
            <SessionSelect sessions={status?.sessions ?? []} value={sessionId} onChange={selectSession} />
            <DataSourceBadge source={observation ? "carla_live" : null} />
          </div>
        }
      />

      <GateBanner status={status} />
      {error && <ErrorBanner message={error} onRetry={() => void refresh()} />}

      {!snapshot ? (
        <Panel title={t("v31.syncStatus")} subtitle={t("v31.modeMatchByFrame")}>
          <EmptyState title={t("v31.noSessionHint")} hint={t("v31.noLiveDataHint")} />
        </Panel>
      ) : (
        <>
          <div className="stat-grid">
            <StatCard
              label={t("v31.syncStatus")}
              value={observation?.synchronization_status ?? "NO_FRAMES"}
              hint={`${t("v31.lastResolved")}: ${snapshot.last_resolved_frame}`}
              tone={observation?.synchronization_status === "COMPLETE" ? "green" : "amber"}
            />
            <StatCard label={t("v31.matched")} value={stats?.matched ?? 0} tone="green" />
            <StatCard label={t("v31.incomplete")} value={stats?.incomplete ?? 0} tone="amber" />
            <StatCard
              label={t("v31.staleSubstitution")}
              value={t("v31.disabled")}
              hint={t("v31.modeMatchByFrame")}
              tone="green"
            />
          </div>

          <div className="grid-2">
            <Panel title={t("v31.latestObservation")} subtitle={t("v31.modeMatchByFrame")}>
              {observation ? (
                <KeyValue
                  items={[
                    { label: t("v31.simFrame"), value: observation.simulation_frame },
                    { label: t("v31.simTime"), value: `${num(observation.simulation_timestamp, 3)} s` },
                    { label: t("v31.cameraFrame"), value: observation.camera_frame ?? "—" },
                    { label: t("v31.lidarFrame"), value: observation.lidar_frame ?? "—" },
                    { label: t("v31.timeDelta"), value: observation.time_delta === null ? "—" : `${num(observation.time_delta, 4)} s` },
                    { label: t("v31.missingSensors"), value: observation.missing_sensors.length ? observation.missing_sensors.join(", ") : "none" },
                    { label: t("v31.syncStatus"), value: observation.synchronization_status },
                    { label: t("v31.staleSubstitution"), value: String(observation.stale_substitution) },
                  ]}
                  columns={2}
                />
              ) : (
                <EmptyState title={t("v31.noObservation")} hint={t("v31.noObservationHint")} />
              )}
            </Panel>

            <Panel
              title={t("v31.syncStats")}
              subtitle={`${t("v31.tolerance")}: ${snapshot.tolerance_s} s · ${t("v31.bufferSize")}: ${snapshot.buffer_size}`}
              actions={
                <Badge tone={(stats?.out_of_order ?? 0) + (stats?.duplicates ?? 0) > 0 ? "amber" : "muted"}>
                  {t("v31.boundsRespected")}
                </Badge>
              }
            >
              <KeyValue
                items={[
                  { label: t("v31.cameraBuffer"), value: snapshot.camera_buffer },
                  { label: t("v31.lidarBuffer"), value: snapshot.lidar_buffer },
                  { label: t("v31.matched"), value: stats?.matched ?? 0 },
                  { label: t("v31.incomplete"), value: stats?.incomplete ?? 0 },
                  { label: t("v31.missingCamera"), value: stats?.missing_camera ?? 0 },
                  { label: t("v31.missingLidar"), value: stats?.missing_lidar ?? 0 },
                  { label: t("v31.late"), value: stats?.late ?? 0 },
                  { label: t("v31.duplicates"), value: stats?.duplicates ?? 0 },
                  { label: t("v31.outOfOrder"), value: stats?.out_of_order ?? 0 },
                  { label: t("v31.evicted"), value: stats?.evicted ?? 0 },
                ]}
                columns={2}
              />
            </Panel>
          </div>

          <Panel title={t("v31.syncRules")} subtitle={t("v31.simulationOnly")}>
            <ul className="v3-list">
              <li>{t("v31.syncRule1")}</li>
              <li>{t("v31.syncRule2")}</li>
              <li>{t("v31.syncRule3")}</li>
            </ul>
          </Panel>
        </>
      )}
    </div>
  );
}