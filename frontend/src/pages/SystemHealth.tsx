import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { useI18n } from "../i18n";
import type { Health, SystemStatus } from "../types";
import type { V3EvidenceVerification, V3Status } from "../types_v3";
import { Badge, ErrorBanner, KeyValue, Panel, PageHeader, Spinner } from "../components/ui";
import { num } from "../lib/format";

function toneForStatus(status: string): "green" | "red" | "amber" | "muted" | "cyan" {
  if (status === "ok" || status === "LIVE_SUPPORTED" || status === "AVAILABLE") return "green";
  if (status === "BLOCKED_BY_HARDWARE" || status === "NOT_INSTALLED") return "red";
  if (status === "DEMONSTRATION") return "amber";
  if (status === "TRAINED" || status === "VALIDATED") return "cyan";
  return "muted";
}

export function SystemHealthPage() {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const runId = params.get("run");

  const [v3, setV3] = useState<V3Status | null>(null);
  const [system, setSystem] = useState<SystemStatus | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [evidence, setEvidence] = useState<V3EvidenceVerification | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [v3Status, systemStatus, healthStatus] = await Promise.all([
        api.v3Status(),
        api.systemStatus(),
        api.health(),
      ]);
      setV3(v3Status);
      setSystem(systemStatus);
      setHealth(healthStatus);
      if (runId) {
        try {
          setEvidence(await api.v3VerifyEvidence(runId));
        } catch (err) {
          setEvidence(null);
          setError(errorMessage(err));
        }
      } else {
        setEvidence(null);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [runId]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="page">
      <PageHeader
        title={t("v3.healthTitle")}
        subtitle={t("v3.healthSubtitle")}
        actions={
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => void load()} disabled={loading}>
            {t("common.refresh")}
          </button>
        }
      />

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}
      {loading && !v3 && <Spinner label={t("common.loading")} />}

      {runId && (
        <Panel title={t("v3.evidenceVerification")} subtitle={runId}>
          {!evidence ? (
            <span className="muted">{t("common.loading")}</span>
          ) : (
            <div className="stack">
              <div className="tag-row">
                <Badge tone={evidence.valid ? "green" : "red"}>
                  {evidence.valid ? t("v3.evidenceValid") : t("v3.evidenceInvalid")}
                </Badge>
                <Badge tone={evidence.manifest_present ? "green" : "red"}>
                  manifest: {evidence.manifest_present ? t("common.verified") : t("common.unverified")}
                </Badge>
                <span className="muted">{evidence.files.length} {t("v3.files")}</span>
              </div>
              {evidence.errors.length > 0 && (
                <ul className="v3-list">
                  {evidence.errors.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              )}
              <div className="table-wrap slim">
                <table className="table compact">
                  <thead>
                    <tr><th>{t("v3.file")}</th><th>{t("common.status")}</th><th>sha256</th></tr>
                  </thead>
                  <tbody>
                    {evidence.files.map((file) => (
                      <tr key={file.path}>
                        <td className="mono">{file.path}</td>
                        <td>
                          <Badge tone={file.ok ? "green" : "red"}>{file.ok ? t("common.pass") : t("common.fail")}</Badge>
                        </td>
                        <td className="mono muted">{file.expected_sha256?.slice(0, 16) ?? "—"}…</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </Panel>
      )}

      {v3 && (
        <>
          <div className="grid grid-3">
            <Panel title={t("v3.capabilities")} subtitle={`${v3.version} · ${v3.environment}`}>
              <div className="capability-list">
                <div className="capability-row">
                  <span>{t("v3.localSimulator")}</span>
                  <Badge tone={v3.capabilities.local_simulator.available ? "green" : "red"}>
                    {v3.capabilities.local_simulator.sensor_mode}
                  </Badge>
                </div>
                <div className="capability-row">
                  <span>{t("v3.cameraIngestion")}</span>
                  <Badge tone={v3.capabilities.camera_ingestion.available ? "green" : "red"}>
                    {v3.capabilities.camera_ingestion.available ? t("v3.available") : t("v3.notInstalled")}
                  </Badge>
                </div>
                <div className="capability-row">
                  <span>CARLA {v3.capabilities.carla.target_version ? `(${v3.capabilities.carla.target_version})` : ""}</span>
                  <Badge tone={toneForStatus(v3.capabilities.carla.support_status)}>
                    {v3.capabilities.carla.support_status}
                  </Badge>
                </div>
                <div className="capability-row">
                  <span>SUMO</span>
                  <Badge tone={v3.capabilities.sumo.available ? "green" : "red"}>
                    {v3.capabilities.sumo.available ? "AVAILABLE" : "NOT_INSTALLED"}
                  </Badge>
                </div>
              </div>
              <p className="form-note">{v3.capabilities.camera_ingestion.reason}</p>
            </Panel>

            <Panel title={t("v3.streams")} subtitle={t("v3.streamsSubtitle")}>
              {Object.keys(v3.streams).length === 0 ? (
                <span className="muted">{t("common.none")}</span>
              ) : (
                <KeyValue
                  items={Object.entries(v3.streams).map(([name, count]) => ({
                    label: name,
                    value: <strong>{num(count, 0)}</strong>,
                  }))}
                />
              )}
            </Panel>

            <Panel title={t("v3.safetyBoundaryTitle")} subtitle={t("v3.safetyBoundarySubtitle")}>
              <p className="form-note">{v3.safety_boundary}</p>
            </Panel>
          </div>

          <Panel title={t("v3.modelsLabel")} subtitle={t("v3.modelsSubtitle")}>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>{t("common.model")}</th>
                    <th>{t("v3.sensor")}</th>
                    <th>{t("common.status")}</th>
                    <th>{t("v3.method")}</th>
                    <th>{t("v3.trained")}</th>
                    <th>{t("v3.usesGroundTruth")}</th>
                    <th>{t("v3.note")}</th>
                  </tr>
                </thead>
                <tbody>
                  {v3.models.map((model) => (
                    <tr key={model.id}>
                      <td className="mono">{model.id}</td>
                      <td>{model.sensor}</td>
                      <td><Badge tone={toneForStatus(model.status)}>{model.status}</Badge></td>
                      <td className="mono">{model.method}</td>
                      <td>{model.trained ? t("common.pass") : t("common.fail")}</td>
                      <td>{model.uses_ground_truth ? t("common.fail") : "false"}</td>
                      <td className="muted">{model.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      )}

      <div className="grid grid-2">
        <Panel title={t("v3.systemStatus")} subtitle={health ? `uptime ${num(system?.backend.uptime_s ?? 0, 0)}s` : undefined}>
          {!system || !health ? (
            <span className="muted">{t("common.none")}</span>
          ) : (
            <KeyValue
              items={[
                { label: t("v3.backend"), value: <Badge tone={health.status === "ok" ? "green" : "red"}>{health.status}</Badge> },
                { label: t("v3.database"), value: <Badge tone={system.database.status === "ok" ? "green" : "red"}>{system.database.status}</Badge> },
                { label: t("common.scenario"), value: system.database.scenarios },
                { label: t("common.profile"), value: system.database.vehicle_profiles },
                { label: t("common.runs"), value: system.database.runs },
                { label: t("v3.safetyEvents"), value: system.database.safety_events },
                { label: t("v3.streams"), value: health.websocket_clients },
                { label: t("v3.environment"), value: health.environment },
              ]}
            />
          )}
        </Panel>

        <Panel title={t("v3.resources")} subtitle={system?.resources.platform}>
          {!system ? (
            <span className="muted">{t("common.none")}</span>
          ) : (
            <KeyValue
              items={[
                { label: "CPU", value: `${system.resources.cpu_count} cores` },
                { label: t("v3.memory"), value: `${num(system.resources.memory.available_mb, 0)} / ${num(system.resources.memory.total_mb, 0)} MB` },
                { label: "GPU", value: system.resources.gpu.cuda_available ? system.resources.gpu.device ?? "CUDA" : t("v3.noCuda") },
                { label: t("v3.disk"), value: `${num(system.resources.disk_free_gb, 1)} / ${num(system.resources.disk_total_gb, 1)} GB` },
                { label: "Python", value: system.resources.python },
              ]}
            />
          )}
        </Panel>
      </div>
    </div>
  );
}