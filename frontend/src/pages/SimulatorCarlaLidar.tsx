import { int, num } from "../lib/format";
import { useI18n } from "../i18n";
import { useCarlaSession } from "../hooks/useCarlaSession";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  JsonBlock,
  KeyValue,
  PageHeader,
  Panel,
  Spinner,
} from "../components/ui";
import { DataSourceBadge, GateBanner, SessionSelect } from "../components/CarlaGate";

export function SimulatorCarlaLidarPage() {
  const { t } = useI18n();
  const { status, session, sessionId, loading, error, refresh, selectSession } = useCarlaSession(2000);

  if (loading && !status) {
    return (
      <div className="page">
        <Spinner label={t("common.loading")} />
      </div>
    );
  }

  const lidar = session?.latest_lidar ?? null;
  const lidarSensor = session?.sensors.find((sensor) => sensor.kind === "lidar") ?? null;

  return (
    <div className="page">
      <PageHeader
        title={t("v31.lidarTitle")}
        subtitle={t("v31.lidarSubtitle")}
        actions={
          <div className="page-actions-row">
            <SessionSelect sessions={status?.sessions ?? []} value={sessionId} onChange={selectSession} />
            <DataSourceBadge source={lidar ? lidar.data_source : null} />
          </div>
        }
      />

      <GateBanner status={status} />
      {error && <ErrorBanner message={error} onRetry={() => void refresh()} />}

      <div className="grid-2">
        <Panel
          title={t("v31.lidarLabel")}
          subtitle={lidar ? lidar.label : t("v31.lidarUnavailable")}
          actions={<Badge tone={lidar ? "green" : "amber"}>{lidar ? t("v31.sourceLive") : t("v31.noLiveData")}</Badge>}
        >
          {lidar ? (
            <>
              <div className="v31-label-block">
                <Badge tone="green">{lidar.label}</Badge>
                <span>{t("v31.lidarLabelNote")}</span>
              </div>
              <KeyValue
                items={[
                  { label: t("v31.sensorId"), value: lidar.sensor_id },
                  { label: t("v31.frame"), value: lidar.frame },
                  { label: t("v31.timestamp"), value: num(lidar.timestamp, 4) },
                  { label: t("v31.points"), value: int(lidar.point_count) },
                  { label: t("v31.rejected"), value: int(lidar.rejected_points) },
                  { label: t("v31.nonGround"), value: int(lidar.non_ground_count) },
                  { label: t("v31.coordinates"), value: t("v31.coordinatesValue") },
                  { label: t("v31.exports"), value: t("v31.exportsValue") },
                  { label: t("v31.dataSource"), value: <DataSourceBadge source={lidar.data_source} /> },
                ]}
                columns={3}
              />
            </>
          ) : (
            <EmptyState
              title={t("v31.lidarUnavailable")}
              hint={t("v31.noLiveDataHint")}
              action={<Badge tone="amber">{t("v31.gateBlocked")}</Badge>}
            />
          )}
        </Panel>

        <Panel title={t("v31.spec")} subtitle={lidarSensor?.blueprint}>
          {lidarSensor?.spec ? (
            <KeyValue
              items={[
                { label: t("v31.channels"), value: lidarSensor.spec.channels },
                { label: t("v31.range"), value: `${lidarSensor.spec.range_m} m` },
                { label: t("v31.pointsPerSecond"), value: int(lidarSensor.spec.points_per_second) },
                { label: t("v31.rotation"), value: `${lidarSensor.spec.rotation_frequency} Hz` },
                { label: t("v31.mount"), value: `x ${lidarSensor.mount.x} · z ${lidarSensor.mount.z}` },
                { label: t("v31.attached"), value: String(lidarSensor.attached ?? false) },
                { label: t("v31.queued"), value: lidarSensor.queued ?? 0 },
              ]}
              columns={2}
            />
          ) : (
            <EmptyState title={t("v31.noLidarSensor")} />
          )}
        </Panel>
      </div>

      <Panel title={t("v31.summary")} subtitle={t("v31.lidarHonesty")}>
        {lidar ? <JsonBlock value={lidar.summary} /> : <EmptyState title={t("common.none")} />}
      </Panel>
    </div>
  );
}