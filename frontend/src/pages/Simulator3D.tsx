import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import { useV3Session } from "../hooks/v3Session";
import type { MapGeometry } from "../types";
import { Badge, EmptyState, Panel, PageHeader } from "../components/ui";
import { Scene3D, type Scene3DMode } from "../components/Scene3D";
import { V3SessionBar } from "../components/V3SessionBar";
import { clockTime, num, pct } from "../lib/format";

export function Simulator3DPage() {
  const { t } = useI18n();
  const { status, frame } = useV3Session();
  const [mode, setMode] = useState<Scene3DMode>("chase");
  const [map, setMap] = useState<MapGeometry | null>(null);

  const mapId = status?.map_id ?? frame?.map_id ?? null;

  useEffect(() => {
    if (!mapId) return;
    let cancelled = false;
    api
      .world(mapId)
      .then((geometry) => {
        if (!cancelled) setMap(geometry);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [mapId]);

  return (
    <div className="page">
      <PageHeader
        title={t("v3.3dTitle")}
        subtitle={t("v3.3dSubtitle")}
        actions={
          <div className="segmented" role="group" aria-label={t("v3.viewMode")}>
            <button type="button" className={mode === "chase" ? "active" : ""} onClick={() => setMode("chase")}>
              {t("v3.viewChase")}
            </button>
            <button type="button" className={mode === "top" ? "active" : ""} onClick={() => setMode("top")}>
              {t("v3.viewTop")}
            </button>
          </div>
        }
      />

      <V3SessionBar />

      <div className="sim-layout">
        <div className="sim-main">
          <Panel
            title={t("v3.scene")}
            subtitle={frame ? `${frame.scenario_name} · ${frame.map_id} · ${t("v3.frame")} ${frame.frame_id}` : t("v3.noFrame")}
            actions={
              <div className="tag-row">
                <Badge tone="cyan">{t("v3.source")}: {frame?.source ?? "local_simulation"}</Badge>
                <Badge tone="muted">{t("v3.notCarlaRender")}</Badge>
              </div>
            }
            className="viewport-panel"
          >
            {frame ? (
              <>
                <Scene3D frame={frame} map={map} mode={mode} />
                <div className="viewport-stats">
                  <div className="vstat">
                    <span>{t("v3.speed")}</span>
                    <strong>{num(frame.ego.speed_kmh, 1)} <em>{t("common.kmh")}</em></strong>
                  </div>
                  <div className="vstat">
                    <span>{t("v3.actors")}</span>
                    <strong>{frame.actors.length}</strong>
                  </div>
                  <div className="vstat">
                    <span>{t("v3.points")}</span>
                    <strong>{num(frame.lidar.point_count, 0)}</strong>
                  </div>
                  <div className="vstat">
                    <span>{t("v3.simTime")}</span>
                    <strong>{clockTime(frame.sim_time)}</strong>
                  </div>
                  <div className="vstat">
                    <span>{t("v3.modelsLabel")}</span>
                    <strong>{t("v3.demonstration")}</strong>
                  </div>
                </div>
              </>
            ) : (
              <EmptyState title={t("v3.noFrame")} hint={t("v3.startHint")} />
            )}
          </Panel>

          <Panel title={t("v3.evaluation")} subtitle={frame?.evaluation.note}>
            {!frame ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="metric-row">
                <span>{t("v3.precision")}: <strong>{pct(frame.evaluation.precision * 100, 1)}</strong></span>
                <span>{t("v3.recall")}: <strong>{pct(frame.evaluation.recall * 100, 1)}</strong></span>
                <span>{t("v3.meanError")}: <strong>{frame.evaluation.mean_error_m === null ? "—" : `${num(frame.evaluation.mean_error_m, 2)} m`}</strong></span>
                <span>{t("v3.matched")}: <strong>{frame.evaluation.matched} / {frame.evaluation.truth_count}</strong></span>
              </div>
            )}
          </Panel>
        </div>

        <aside className="sim-rail">
          <Panel title={t("v3.perceptionSummary")} subtitle={t("v3.lidarOnly")}>
            {!frame ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="stack">
                <div className="kv-inline">
                  <span>{t("v3.clusters")}: <strong>{frame.clusters.length}</strong></span>
                  <span>{t("v3.tracks")}: <strong>{frame.tracks.length}</strong></span>
                </div>
                <div className="tag-row">
                  <Badge tone="green">{t("v3.fused")}: {frame.fusion.status_counts.fused}</Badge>
                  <Badge tone="cyan">{t("v3.lidarOnlyCount")}: {frame.fusion.status_counts.lidar_only}</Badge>
                  <Badge tone="amber">{t("v3.cameraOnly")}: {frame.fusion.status_counts.camera_only}</Badge>
                </div>
                <p className="form-note">{t("v3.fusionNote")}</p>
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
                <div className="kv-inline">
                  <span>{t("v3.syncState")}: <code>{frame.sync.state}</code></span>
                  {frame.sync.mode && <span>{t("v3.mode")}: <code>{frame.sync.mode}</code></span>}
                </div>
              </div>
            )}
          </Panel>

          <Panel title={t("v3.groundTruthTitle")} subtitle={t("v3.groundTruthNote")}>
            <div className="tag-row">
              <Badge tone="blue">{t("v3.groundTruthView")}</Badge>
              <Badge tone="muted">{t("v3.groundTruthEval")}</Badge>
            </div>
          </Panel>

          <Panel title={t("v3.safetyTitle")}>
            {!frame ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="safety-state">
                <span className={`safety-orb ${frame.safety.emergency_active ? "danger" : "ok"}`} />
                <div>
                  <strong>{frame.safety.emergency_active ? t("v3.emergencyStop") : t("v3.safetyNominal")}</strong>
                  <span>{frame.safety.latched_reason ?? t("v3.noSafetyEvents")}</span>
                </div>
              </div>
            )}
          </Panel>
        </aside>
      </div>
    </div>
  );
}