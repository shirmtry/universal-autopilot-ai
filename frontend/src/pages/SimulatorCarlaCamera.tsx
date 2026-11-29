import { num } from "../lib/format";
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

export function SimulatorCarlaCameraPage() {
  const { t } = useI18n();
  const { status, session, sessionId, loading, error, refresh, selectSession } = useCarlaSession(2000);

  if (loading && !status) {
    return (
      <div className="page">
        <Spinner label={t("common.loading")} />
      </div>
    );
  }

  const camera = session?.latest_camera ?? null;
  const cameraSensor = session?.sensors.find((sensor) => sensor.kind === "camera") ?? null;

  return (
    <div className="page">
      <PageHeader
        title={t("v31.cameraTitle")}
        subtitle={t("v31.cameraSubtitle")}
        actions={
          <div className="page-actions-row">
            <SessionSelect sessions={status?.sessions ?? []} value={sessionId} onChange={selectSession} />
            <DataSourceBadge source={camera ? camera.data_source : null} />
          </div>
        }
      />

      <GateBanner status={status} />
      {error && <ErrorBanner message={error} onRetry={() => void refresh()} />}

      <div className="sim-layout">
        <div className="sim-main">
          <Panel
            title={t("v31.cameraLatest")}
            subtitle={camera ? `frame ${camera.frame} · ${camera.width}×${camera.height}` : t("v31.cameraSubtitle")}
            actions={<Badge tone={camera ? "green" : "amber"}>{camera ? t("v31.sourceLive") : t("v31.noLiveData")}</Badge>}
            className="viewport-panel"
          >
            {camera ? (
              <KeyValue
                items={[
                  { label: t("v31.sensorId"), value: camera.sensor_id },
                  { label: t("v31.frame"), value: camera.frame },
                  { label: t("v31.timestamp"), value: num(camera.timestamp, 4) },
                  { label: t("v31.resolution"), value: `${camera.width} × ${camera.height}` },
                  { label: t("v31.fov"), value: `${camera.fov}°` },
                  { label: t("v31.dataSource"), value: <DataSourceBadge source={camera.data_source} /> },
                ]}
                columns={3}
              />
            ) : (
              <EmptyState
                title={t("v31.cameraUnavailable")}
                hint={t("v31.noLiveDataHint")}
                action={<Badge tone="amber">{t("v31.gateBlocked")}</Badge>}
              />
            )}
          </Panel>

          <Panel title={t("v31.summary")} subtitle={t("v31.cameraPixelsNote")}>
            {camera ? <JsonBlock value={camera.summary} /> : <EmptyState title={t("common.none")} />}
          </Panel>
        </div>

        <aside className="sim-rail">
          <Panel title={t("v31.intrinsics")} subtitle={cameraSensor?.blueprint}>
            {camera || cameraSensor?.intrinsics ? (
              <KeyValue
                items={[
                  { label: "fx", value: num((camera?.intrinsics ?? cameraSensor?.intrinsics)?.fx, 2) },
                  { label: "fy", value: num((camera?.intrinsics ?? cameraSensor?.intrinsics)?.fy, 2) },
                  { label: "cx", value: num((camera?.intrinsics ?? cameraSensor?.intrinsics)?.cx, 2) },
                  { label: "cy", value: num((camera?.intrinsics ?? cameraSensor?.intrinsics)?.cy, 2) },
                  { label: t("v31.mount"), value: cameraSensor ? `x ${cameraSensor.mount.x} · z ${cameraSensor.mount.z}` : "—" },
                  { label: t("v31.attached"), value: String(cameraSensor?.attached ?? false) },
                  { label: t("v31.queued"), value: cameraSensor?.queued ?? 0 },
                ]}
                columns={2}
              />
            ) : (
              <EmptyState title={t("v31.noCameraSensor")} />
            )}
          </Panel>

          <Panel title={t("v31.pipeline")} subtitle={t("v31.simulationOnly")}>
            <ul className="v3-list ordered">
              <li>{t("v31.pipeline1")}</li>
              <li>{t("v31.pipeline2")}</li>
              <li>{t("v31.pipeline3")}</li>
            </ul>
            <p className="v31-note">{t("v31.cameraPixelsNote")}</p>
          </Panel>
        </aside>
      </div>
    </div>
  );
}