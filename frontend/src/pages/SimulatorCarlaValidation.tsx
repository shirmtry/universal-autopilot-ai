import { useCallback, useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { bytes, int, shortTime } from "../lib/format";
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
} from "../components/ui";
import { DataSourceBadge, GateBanner } from "../components/CarlaGate";
import type {
  V31EvidencePack,
  V31RunRecord,
  V31ValidationReport,
  V31ValidationRunResult,
} from "../types_v3_1";

const DEFAULT_SCENARIO = "SCN_06_SYNCHRONIZED_FRAMES";

export function SimulatorCarlaValidationPage() {
  const { t } = useI18n();
  const { status, loading, error, refresh } = useCarlaStatus(10000);
  const [frames, setFrames] = useState(10);
  const [scenarioId, setScenarioId] = useState(DEFAULT_SCENARIO);
  const [controlMode, setControlMode] = useState<"TRAFFIC_MANAGER" | "PROJECT_AI">("TRAFFIC_MANAGER");
  const [runs, setRuns] = useState<V31RunRecord[]>([]);
  const [result, setResult] = useState<V31ValidationRunResult | null>(null);
  const [selectedReport, setSelectedReport] = useState<V31ValidationReport | null>(null);
  const [selectedEvidence, setSelectedEvidence] = useState<V31EvidencePack | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadRuns = useCallback(async () => {
    try {
      const payload = await api.v31Runs();
      setRuns(payload.runs);
    } catch {
      setRuns([]);
    }
  }, []);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  const execute = async () => {
    setBusy("run");
    setActionError(null);
    try {
      const payload = await api.v31RunValidation({
        frames,
        scenario_id: scenarioId,
        control_mode: controlMode,
      });
      setResult(payload);
      setSelectedReport(payload.report);
      setSelectedEvidence({ run_id: payload.run_id, schema: payload.report.schema, manifest: payload.evidence.manifest, verification: payload.evidence.verification });
      await loadRuns();
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const openRun = async (runId: string) => {
    setBusy(runId);
    setActionError(null);
    try {
      const [report, evidence] = await Promise.all([api.v31Validation(runId), api.v31Evidence(runId)]);
      setSelectedReport(report);
      setSelectedEvidence(evidence);
      setResult(null);
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  if (loading && !status) {
    return (
      <div className="page">
        <Spinner label={t("common.loading")} />
      </div>
    );
  }

  const blocked = !status?.hardware_gate.allowed || !status?.live_enabled;

  return (
    <div className="page">
      <PageHeader
        title={t("v31.validationTitle")}
        subtitle={t("v31.validationSubtitle")}
        actions={
          <div className="page-actions-row">
            <Badge tone="blue">LEVEL_1_SOFTWARE_INTEGRATION</Badge>
            <button type="button" className="btn btn-ghost" onClick={() => void refresh()} disabled={busy !== null}>
              {t("v31.refresh")}
            </button>
          </div>
        }
      />

      <GateBanner status={status} />
      {error && <ErrorBanner message={error} onRetry={() => void refresh()} />}
      {actionError && <ErrorBanner message={actionError} />}
      {blocked && (
        <div className="v31-blocked-note" role="status">
          <Badge tone="amber">{t("v31.gateBlocked")}</Badge>
          <span>{t("v31.runBlocked")}</span>
        </div>
      )}

      <div className="grid-2">
        <Panel
          title={t("v31.runValidation")}
          subtitle={t("v31.runHint")}
          actions={<DataSourceBadge source={result ? "carla_live" : null} />}
        >
          <div className="v31-form">
            <label>
              <span>{t("v31.runFrames")}</span>
              <input
                type="number"
                min={1}
                max={300}
                value={frames}
                onChange={(event) => setFrames(Math.max(1, Math.min(300, Number(event.target.value))))}
              />
            </label>
            <label>
              <span>{t("v31.scenarioId")}</span>
              <select value={scenarioId} onChange={(event) => setScenarioId(event.target.value)}>
                {(status?.scenarios ?? []).map((scenario) => (
                  <option key={scenario.id} value={scenario.id}>{scenario.id} · {scenario.title}</option>
                ))}
                {(status?.scenarios ?? []).length === 0 && <option value={DEFAULT_SCENARIO}>{DEFAULT_SCENARIO}</option>}
              </select>
            </label>
            <label>
              <span>{t("v31.controlMode")}</span>
              <select
                value={controlMode}
                onChange={(event) => setControlMode(event.target.value as "TRAFFIC_MANAGER" | "PROJECT_AI")}
              >
                <option value="TRAFFIC_MANAGER">TRAFFIC_MANAGER</option>
                <option value="PROJECT_AI">PROJECT_AI</option>
              </select>
            </label>
          </div>
          <div className="page-actions-row v31-actions">
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void execute()} disabled={busy !== null}>
              {t("v31.runValidation")}
            </button>
          </div>
        </Panel>

        <Panel title={t("v31.verdict")} subtitle={selectedReport?.note} actions={selectedReport ? (
          <Badge tone={selectedReport.status === "PASS" ? "green" : "red"}>{selectedReport.status}</Badge>
        ) : undefined}>
          {selectedReport ? (
            <KeyValue
              items={[
                { label: t("v31.acceptance"), value: selectedReport.acceptance_level },
                { label: t("v31.scenarioId"), value: selectedReport.scenario.id },
                { label: t("v31.map"), value: selectedReport.map },
                { label: t("v31.dataSource"), value: <DataSourceBadge source={selectedReport.data_source} /> },
                { label: t("v31.sessionId"), value: selectedReport.session_id.slice(0, 16) },
                { label: t("v31.checks"), value: `${selectedReport.checks.filter((c) => c.status === "PASS").length}/${selectedReport.checks.length}` },
              ]}
            />
          ) : (
            <EmptyState title={t("v31.noValidationYet")} hint={t("v31.noValidationHint")} />
          )}
        </Panel>
      </div>

      {result && (
        <Panel title={t("v31.metrics")} subtitle={`${result.frames_collected}/${result.frames_requested} ${t("v31.frames")} · ${result.duration_s}s`}>
          <KeyValue
            items={[
              { label: t("v31.frames"), value: int(result.metrics.frames_recorded) },
              { label: t("v31.cameraFramesSaved"), value: int(result.metrics.camera_frames_saved) },
              { label: t("v31.lidarSweepsExported"), value: int(result.metrics.lidar_sweeps_exported) },
              { label: t("v31.matched"), value: int(result.metrics.synchronization.matched) },
              { label: t("v31.collisions"), value: int(result.metrics.collisions) },
              { label: t("v31.laneInvasions"), value: int(result.metrics.lane_invasions) },
              { label: t("v31.safetyStop"), value: int(result.metrics.safety_decisions.stop) },
              { label: t("v31.safetyPause"), value: int(result.metrics.safety_decisions.pause) },
            ]}
            columns={4}
          />
        </Panel>
      )}

      {selectedReport && (
        <Panel title={t("v31.checks")} subtitle={t("v31.checksHint")}>
          <div className="table-wrap">
            <table className="table compact">
              <thead>
                <tr>
                  <th>{t("v31.check")}</th>
                  <th>{t("common.status")}</th>
                  <th>{t("common.details")}</th>
                </tr>
              </thead>
              <tbody>
                {selectedReport.checks.map((check) => (
                  <tr key={check.check}>
                    <td><code>{check.check}</code></td>
                    <td><Badge tone={check.status === "PASS" ? "green" : "red"}>{check.status}</Badge></td>
                    <td className="model-desc">{typeof check.detail === "string" ? check.detail : JSON.stringify(check.detail)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      {selectedEvidence && (
        <Panel
          title={t("v31.evidence")}
          subtitle={selectedEvidence.manifest ? shortTime(selectedEvidence.manifest.created_at) : selectedEvidence.run_id}
          actions={
            <Badge tone={selectedEvidence.verification.valid ? "green" : "red"}>
              {selectedEvidence.verification.valid ? t("v31.evidenceValid") : t("v31.evidenceInvalid")}
            </Badge>
          }
        >
          <KeyValue
            items={[
              { label: t("common.runs"), value: selectedEvidence.run_id },
              { label: t("v31.schema"), value: selectedEvidence.schema },
              { label: t("v31.files"), value: selectedEvidence.verification.files.length },
              { label: t("v31.totalBytes"), value: bytes(selectedEvidence.manifest?.total_bytes ?? null) },
              { label: t("v31.manifestSha"), value: <code>{selectedEvidence.manifest?.manifest_sha256?.slice(0, 20) ?? "—"}…</code> },
            ]}
          />
          {selectedEvidence.verification.errors.length > 0 && (
            <ErrorBanner message={selectedEvidence.verification.errors.join(" · ")} />
          )}
        </Panel>
      )}

      <Panel
        title={t("v31.runs")}
        subtitle={t("v31.runsHint")}
        actions={<Badge tone={runs.length ? "green" : "muted"}>{runs.length}</Badge>}
      >
        {runs.length === 0 ? (
          <EmptyState title={t("v31.noRuns")} hint={t("v31.noValidationHint")} />
        ) : (
          <div className="table-wrap">
            <table className="table compact">
              <thead>
                <tr>
                  <th>{t("common.runs")}</th>
                  <th>{t("v31.scenarioId")}</th>
                  <th>{t("common.status")}</th>
                  <th>{t("v31.dataSource")}</th>
                  <th>{t("common.details")}</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.run_id}>
                    <td className="nowrap"><code>{run.run_id.slice(0, 18)}</code></td>
                    <td>{run.scenario ?? "—"}</td>
                    <td><Badge tone={run.status === "PASS" ? "green" : "amber"}>{run.status ?? "—"}</Badge></td>
                    <td><DataSourceBadge source={run.data_source} /></td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => void openRun(run.run_id)}
                        disabled={busy !== null}
                      >
                        {t("common.details")}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}