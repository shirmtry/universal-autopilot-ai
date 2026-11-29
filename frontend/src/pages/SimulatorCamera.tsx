import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useI18n } from "../i18n";
import { useV3Session } from "../hooks/v3Session";
import type { V3ModelInfo } from "../types_v3";
import { Badge, Panel, PageHeader, JsonBlock } from "../components/ui";
import { V3SessionBar } from "../components/V3SessionBar";

export function SimulatorCameraPage() {
  const { t } = useI18n();
  const { frame } = useV3Session();
  const [cameraModel, setCameraModel] = useState<V3ModelInfo | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .v3Models()
      .then((payload) => {
        if (cancelled) return;
        setCameraModel(payload.models.find((model) => model.id === "camera_detector") ?? null);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  const camera = frame?.camera;
  const status = camera?.model_status ?? cameraModel?.status ?? "NOT_INSTALLED";
  const reason =
    camera?.reason ??
    cameraModel?.note ??
    t("v3.cameraReason");

  return (
    <div className="page">
      <PageHeader
        title={t("v3.cameraTitle")}
        subtitle={t("v3.cameraSubtitle")}
        actions={<Badge tone="red">{status}</Badge>}
      />

      <V3SessionBar showSetup={false} />

      <div className="sim-layout">
        <div className="sim-main">
          <Panel
            title={t("v3.cameraFeed")}
            subtitle={t("v3.cameraFeedSubtitle")}
            actions={<Badge tone="muted">{t("v3.notCarla")}</Badge>}
            className="viewport-panel"
          >
            <div className="camera-unavailable" role="img" aria-label={t("v3.cameraUnavailable")}>
              <div className="camera-unavailable-inner">
                <span className="camera-scanline" aria-hidden="true" />
                <strong>{t("v3.cameraUnavailable")}</strong>
                <p>{reason}</p>
                <Badge tone="red">{t("v3.notInstalled")}</Badge>
              </div>
            </div>
            <div className="viewport-stats">
              <div className="vstat">
                <span>{t("v3.cameraModel")}</span>
                <strong>{cameraModel?.method ?? camera?.method ?? "none"}</strong>
              </div>
              <div className="vstat">
                <span>{t("v3.modelStatus")}</span>
                <strong>{status}</strong>
              </div>
              <div className="vstat">
                <span>{t("v3.trained")}</span>
                <strong>{camera?.trained ? t("common.pass") : t("common.fail")}</strong>
              </div>
              <div className="vstat">
                <span>{t("v3.usesGroundTruth")}</span>
                <strong>{camera?.uses_ground_truth ? t("common.fail") : "false"}</strong>
              </div>
            </div>
          </Panel>

          <Panel title={t("v3.honestyTitle")} subtitle={t("v3.honestySubtitle")}>
            <ul className="v3-list">
              <li>{t("v3.honesty1")}</li>
              <li>{t("v3.honesty2")}</li>
              <li>{t("v3.honesty3")}</li>
            </ul>
          </Panel>
        </div>

        <aside className="sim-rail">
          <Panel title={t("v3.cameraModel")} subtitle={camera?.note ?? cameraModel?.note}>
            <div className="kv-inline">
              <span>{t("v3.sensor")}: <strong>{camera?.sensor ?? cameraModel?.sensor ?? "camera"}</strong></span>
              <span>{t("v3.method")}: <strong>{camera?.method ?? cameraModel?.method ?? "none"}</strong></span>
              <span>{t("v3.weights")}: <strong>{camera?.trained_weights ?? "none"}</strong></span>
              <span>{t("v3.available")}: <strong>{String(camera?.available ?? false)}</strong></span>
            </div>
          </Panel>

          <Panel title={t("v3.cameraGateTitle")} subtitle={t("v3.cameraGateSubtitle")}>
            <ol className="v3-list ordered">
              <li>{t("v3.gate1")}</li>
              <li>{t("v3.gate2")}</li>
              <li>{t("v3.gate3")}</li>
            </ol>
          </Panel>

          {cameraModel && (
            <Panel title={t("v3.rawModelRecord")} dense>
              <JsonBlock value={cameraModel} />
            </Panel>
          )}
        </aside>
      </div>
    </div>
  );
}