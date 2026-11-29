import { useI18n } from "../i18n";
import { useV3Session } from "../hooks/v3Session";
import { Badge, EmptyState, Panel, PageHeader } from "../components/ui";
import { V3SessionBar } from "../components/V3SessionBar";
import { num, pct } from "../lib/format";

const STATUS_TONE: Record<string, "green" | "cyan" | "amber" | "muted"> = {
  fused: "green",
  lidar_only: "cyan",
  camera_only: "amber",
};

export function SimulatorFusionPage() {
  const { t } = useI18n();
  const { frame } = useV3Session();
  const fusion = frame?.fusion;

  return (
    <div className="page">
      <PageHeader
        title={t("v3.fusionTitle")}
        subtitle={t("v3.fusionSubtitle")}
        actions={<Badge tone="muted">{t("v3.diagnostic")}</Badge>}
      />

      <V3SessionBar />

      <div className="sim-layout">
        <div className="sim-main">
          <Panel
            title={t("v3.fusionObjects")}
            subtitle={fusion ? `${fusion.association.matches} ${t("v3.associations")} · ${fusion.association.clusters} ${t("v3.clusters")} · ${fusion.association.detections} ${t("v3.cameraDetections")}` : t("v3.noFrame")}
            actions={
              fusion ? (
                <div className="tag-row">
                  <Badge tone="green">{t("v3.fused")}: {fusion.status_counts.fused}</Badge>
                  <Badge tone="cyan">{t("v3.lidarOnlyCount")}: {fusion.status_counts.lidar_only}</Badge>
                  <Badge tone="amber">{t("v3.cameraOnly")}: {fusion.status_counts.camera_only}</Badge>
                </div>
              ) : undefined
            }
          >
            {!frame || !fusion ? (
              <EmptyState title={t("v3.noFrame")} hint={t("v3.startHint")} />
            ) : fusion.objects.length === 0 ? (
              <span className="muted">{t("v3.noObjects")}</span>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{t("v3.object")}</th>
                      <th>{t("v3.label")}</th>
                      <th>{t("common.status")}</th>
                      <th>{t("v3.sensors")}</th>
                      <th className="num">x / y</th>
                      <th className="num">{t("v3.confidence")}</th>
                      <th className="num">{t("v3.uncertainty")}</th>
                      <th>{t("v3.association")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {fusion.objects.map((object) => (
                      <tr key={object.object_id}>
                        <td className="mono">{object.object_id}</td>
                        <td>{object.label}</td>
                        <td>
                          <Badge tone={STATUS_TONE[object.status] ?? "muted"}>{object.status}</Badge>
                        </td>
                        <td>{object.sensors.join(" + ")}</td>
                        <td className="num">
                          {object.x === null || object.y === null
                            ? "—"
                            : `${num(object.x, 1)} / ${num(object.y, 1)}`}
                        </td>
                        <td className="num">{pct(object.confidence * 100, 0)}</td>
                        <td className="num">{object.uncertainty_m === null ? "—" : `${num(object.uncertainty_m, 2)} m`}</td>
                        <td className="mono muted">{String(object.provenance.association_method ?? "—")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title={t("v3.fusionNoteTitle")} subtitle={t("v3.fusionNoteSubtitle")}>
            <p className="form-note">{t("v3.fusionNote")}</p>
          </Panel>
        </div>

        <aside className="sim-rail">
          <Panel title={t("v3.association")}>
            {!fusion ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="stack">
                <div className="kv-inline">
                  <span>{t("v3.matches")}: <strong>{fusion.association.matches}</strong></span>
                  <span>{t("v3.precision")}: <strong>{pct(fusion.association.precision * 100, 1)}</strong></span>
                  <span>{t("v3.recall")}: <strong>{pct(fusion.association.recall * 100, 1)}</strong></span>
                </div>
                <div className="kv-inline">
                  <span>{t("v3.calibration")}: <code>{fusion.calibration_id}</code></span>
                  <span>{t("v3.source")}: <code>{fusion.source}</code></span>
                </div>
                <div className="tag-row">
                  {fusion.sensors_used.map((sensor) => (
                    <Badge key={sensor} tone="blue">{sensor}</Badge>
                  ))}
                </div>
              </div>
            )}
          </Panel>

          <Panel title={t("v3.evaluation")} subtitle={frame?.evaluation.note}>
            {!frame ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="kv-inline">
                <span>{t("v3.precision")}: <strong>{pct(frame.evaluation.precision * 100, 1)}</strong></span>
                <span>{t("v3.recall")}: <strong>{pct(frame.evaluation.recall * 100, 1)}</strong></span>
                <span>{t("v3.meanError")}: <strong>{frame.evaluation.mean_error_m === null ? "—" : `${num(frame.evaluation.mean_error_m, 2)} m`}</strong></span>
              </div>
            )}
          </Panel>

          <Panel title={t("v3.cameraStatusTitle")}>
            {!frame ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="kv-inline">
                <span>{t("v3.modelStatus")}: <Badge tone="red">{frame.camera.model_status}</Badge></span>
                <span>{t("v3.trained")}: <strong>{frame.camera.trained ? t("common.pass") : t("common.fail")}</strong></span>
                <span>{t("v3.usesGroundTruth")}: <strong>{frame.camera.uses_ground_truth ? t("common.fail") : "false"}</strong></span>
              </div>
            )}
          </Panel>
        </aside>
      </div>
    </div>
  );
}