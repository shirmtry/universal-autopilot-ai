import { useI18n } from "../i18n";
import { useV3Session } from "../hooks/v3Session";
import { Badge, EmptyState, Panel, PageHeader } from "../components/ui";
import { LidarCanvas } from "../components/LidarCanvas";
import { V3SessionBar } from "../components/V3SessionBar";
import { num, pct } from "../lib/format";

export function SimulatorLidarPage() {
  const { t } = useI18n();
  const { frame, sensors } = useV3Session();

  const points = sensors?.lidar.points ?? frame?.lidar.points ?? [];
  const clusters = sensors?.clusters ?? frame?.clusters ?? [];
  const tracks = frame?.tracks ?? [];
  const lidarHealth = frame?.sensor_health.lidar;
  const dropouts = !lidarHealth || lidarHealth.healthy === false;

  return (
    <div className="page">
      <PageHeader
        title={t("v3.lidarTitle")}
        subtitle={t("v3.lidarSubtitle")}
        actions={<Badge tone="cyan">{t("v3.lidarOnly")}</Badge>}
      />

      <V3SessionBar />

      {dropouts && frame && (
        <div className="v3-banner v3-banner-danger" role="alert">
          <strong>{t("v3.dropoutActive")}</strong>
          <span>
            {t("v3.dropoutExplain")} ({t("v3.syncState")}: <code>{frame.sync.state}</code>)
          </span>
        </div>
      )}

      <div className="sim-layout">
        <div className="sim-main">
          <Panel
            title={t("v3.pointCloud")}
            subtitle={t("v3.pointCloudSubtitle")}
            actions={<Badge tone="muted">{frame?.source ?? "local_simulation"}</Badge>}
            className="viewport-panel"
          >
            {frame ? (
              <>
                <LidarCanvas points={points} clusters={clusters} tracks={tracks} rangeM={80} />
                <div className="viewport-stats">
                  <div className="vstat">
                    <span>{t("v3.points")}</span>
                    <strong>{num(frame.lidar.point_count, 0)}</strong>
                  </div>
                  <div className="vstat">
                    <span>{t("v3.streamPoints")}</span>
                    <strong>{num(points.length, 0)}</strong>
                  </div>
                  <div className="vstat">
                    <span>{t("v3.clusters")}</span>
                    <strong>{clusters.length}</strong>
                  </div>
                  <div className="vstat">
                    <span>{t("v3.tracks")}</span>
                    <strong>{tracks.length}</strong>
                  </div>
                  <div className="vstat">
                    <span>{t("v3.syncState")}</span>
                    <strong><code>{frame.sync.state}</code></strong>
                  </div>
                </div>
              </>
            ) : (
              <EmptyState title={t("v3.noFrame")} hint={t("v3.startHint")} />
            )}
          </Panel>

          <Panel
            title={t("v3.sensorLimitationTitle")}
            subtitle={t("v3.sensorLimitationSubtitle")}
          >
            <p className="form-note">{t("v3.sensorLimitationBody")}</p>
          </Panel>
        </div>

        <aside className="sim-rail">
          <Panel title={t("v3.clusters")} subtitle={t("v3.clustersSubtitle")}>
            {clusters.length === 0 ? (
              <span className="muted">{t("v3.noObjects")}</span>
            ) : (
              <div className="table-wrap slim">
                <table className="table compact">
                  <thead>
                    <tr>
                      <th>Cluster</th>
                      <th>{t("v3.label")}</th>
                      <th className="num">x / y</th>
                      <th className="num">{t("v3.confidence")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {clusters.map((cluster) => (
                      <tr key={cluster.cluster_id}>
                        <td className="mono">{cluster.cluster_id}</td>
                        <td>{cluster.label}</td>
                        <td className="num">{num(cluster.x, 1)} / {num(cluster.y, 1)}</td>
                        <td className="num">{pct(cluster.confidence * 100, 0)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title={t("v3.sensorHealthTitle")}>
            {!frame ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="sensor-list">
                <div className="sensor-row">
                  <span className={`sensor-dot ${frame.sensor_health.lidar.healthy ? "ok" : "bad"}`} />
                  <span className="sensor-name">lidar_top</span>
                  <span className="muted">{frame.sensor_health.lidar.state}</span>
                  <Badge tone={frame.sensor_health.lidar.healthy ? "green" : "red"}>
                    {frame.sensor_health.lidar.healthy ? t("v3.healthy") : t("v3.unhealthy")}
                  </Badge>
                </div>
                <div className="sensor-row">
                  <span className="sensor-dot bad" />
                  <span className="sensor-name">camera</span>
                  <span className="muted">{frame.sensor_health.camera.state}</span>
                  <Badge tone="red">{t("v3.notInstalled")}</Badge>
                </div>
              </div>
            )}
          </Panel>

          <Panel title={t("v3.modelsLabel")} subtitle={frame?.models ? t("v3.modelNote") : undefined}>
            {!frame ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="kv-inline">
                <span>LiDAR: <strong>{(frame.models as { lidar?: { model_status?: string } }).lidar?.model_status ?? "DEMONSTRATION"}</strong></span>
                <span>Camera: <strong>{(frame.models as { camera?: { model_status?: string } }).camera?.model_status ?? "NOT_INSTALLED"}</strong></span>
                <span>Fusion: <strong>{(frame.models as { fusion?: { method?: string } }).fusion?.method ?? "centroid_in_bbox_v1"}</strong></span>
              </div>
            )}
          </Panel>
        </aside>
      </div>
    </div>
  );
}