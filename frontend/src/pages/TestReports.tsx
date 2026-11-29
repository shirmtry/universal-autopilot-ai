import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, errorMessage, exportUrl, reportFileUrl } from "../lib/api";
import { num, pct, shortTime, titleCase } from "../lib/format";
import type { EvidenceVerification, MetricDefinition, MetricRecord, ReportRecord, ReproducibilityResult, RunRecord } from "../types";
import { useI18n } from "../i18n";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  JsonBlock,
  KeyValue,
  OutcomeBadge,
  PageHeader,
  Panel,
  SeverityBadge,
  Spinner,
} from "../components/ui";

interface RunEvent {
  id?: number;
  t: number;
  type?: string;
  rule?: string;
  severity: string;
  message: string;
  data?: Record<string, unknown>;
}

interface RunEventsPayload {
  events: RunEvent[];
  safety_events: RunEvent[];
}

export function TestReportsPage() {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(params.get("run"));
  const [run, setRun] = useState<RunRecord | null>(null);
  const [metrics, setMetrics] = useState<MetricRecord[]>([]);
  const [definitions, setDefinitions] = useState<MetricDefinition[]>([]);
  const [checks, setChecks] = useState<Array<{ key?: string; name?: string; pass: boolean; actual?: number; limit?: number; rule?: string }>>([]);
  const [events, setEvents] = useState<RunEventsPayload | null>(null);
  const [repro, setRepro] = useState<ReproducibilityResult | null>(null);
  const [integrity, setIntegrity] = useState<EvidenceVerification | null>(null);
  const [checkingIntegrity, setCheckingIntegrity] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"metrics" | "checks" | "events" | "safety">("metrics");

  const loadReports = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.reports(200);
      setReports(list);
      setError(null);
      return list;
    } catch (err) {
      setError(errorMessage(err));
      return [];
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadReports().then((list) => {
      if (list.length > 0 && !list.some((report) => report.run_id === selectedRunId)) {
        setSelectedRunId(list[0].run_id);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadReports]);

  const loadDetail = useCallback(async (runId: string) => {
    setDetailLoading(true);
    setRepro(null);
    setIntegrity(null);
    try {
      const [runData, metricsData, eventsData] = await Promise.all([
        api.run(runId),
        api.runMetrics(runId),
        api.runEvents(runId),
      ]);
      setRun(runData);
      setMetrics(metricsData.metrics);
      setDefinitions(metricsData.metric_definitions);
      setChecks(metricsData.checks);
      setEvents(eventsData);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!selectedRunId) return;
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set("run", selectedRunId);
      return next;
    }, { replace: true });
    void loadDetail(selectedRunId);
  }, [selectedRunId, loadDetail, setParams]);

  const selectedReport = useMemo(
    () => reports.find((report) => report.run_id === selectedRunId) ?? null,
    [reports, selectedRunId],
  );
  const labelByMetric = useMemo(() => {
    const map = new Map<string, string>();
    definitions.forEach((definition) => map.set(definition.name, definition.label));
    return map;
  }, [definitions]);

  const verify = async () => {
    if (!selectedRunId) return;
    setVerifying(true);
    setError(null);
    try {
      setRepro(await api.verifyReproducibility(selectedRunId));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setVerifying(false);
    }
  };

  const verifyIntegrity = async () => {
    if (!selectedRunId) return;
    setCheckingIntegrity(true);
    setError(null);
    try {
      setIntegrity(await api.verifyEvidence(selectedRunId));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCheckingIntegrity(false);
    }
  };

  return (
    <div className="page">
      <PageHeader
        title={t("reports.title")}
        subtitle={t("reports.subtitle")}
        actions={<button type="button" className="btn btn-ghost" onClick={() => void loadReports()}>{t("common.refresh")}</button>}
      />

      {error && <ErrorBanner message={error} onRetry={() => selectedRunId ? void loadDetail(selectedRunId) : void loadReports()} />}
      {loading && reports.length === 0 && <Spinner label={t("common.loading")} />}

      <div className="reports-layout">
        <Panel title={t("reports.reports")} subtitle={`${reports.length} packages`} className="reports-list">
          {reports.length === 0 ? (
            <EmptyState title={t("reports.empty")} action={<Link className="btn btn-primary btn-sm" to="/scenarios">{t("nav.scenarios")}</Link>} />
          ) : (
            <ul className="report-list">
              {reports.map((report) => (
                <li key={report.id}>
                  <button
                    type="button"
                    className={`report-item ${report.run_id === selectedRunId ? "active" : ""}`}
                    onClick={() => setSelectedRunId(report.run_id)}
                  >
                    <div className="report-item-head">
                      <span className="mono small">{report.run_id}</span>
                      <OutcomeBadge success={report.pass_fail === "pass" ? true : report.pass_fail === "fail" ? false : null} outcome={report.outcome} />
                    </div>
                    <div className="report-item-meta">
                      <span>{shortTime(report.created_at)}</span>
                      <span>{report.files.length} files</span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <div className="reports-detail">
          {!selectedRunId ? (
            <Panel title={t("reports.selectHint")}>
              <EmptyState title={t("common.none")} />
            </Panel>
          ) : detailLoading && !run ? (
            <Spinner label={t("common.loading")} />
          ) : run ? (
            <>
              <Panel
                title={run.scenario_id}
                subtitle={`${run.id} · ${shortTime(run.started_at)}`}
                actions={
                  <>
                    <OutcomeBadge success={run.summary?.success} outcome={run.summary?.outcome ?? run.status} />
                    <Badge tone="muted">{titleCase(run.summary?.done_reason ?? "—")}</Badge>
                  </>
                }
              >
                <KeyValue
                  columns={4}
                  items={[
                    { label: t("common.profile"), value: <span className="mono">{run.profile_id}</span> },
                    { label: t("common.model"), value: <span className="mono">{run.model_id}</span> },
                    { label: t("common.perception"), value: run.perception_mode },
                    { label: t("common.seed"), value: run.seed },
                    { label: "duration", value: `${num(run.duration_s, 1)} s` },
                    { label: "distance", value: `${num(run.distance_m, 1)} m` },
                    { label: "run status", value: run.status },
                    { label: "telemetry hash", value: <span className="mono small">{run.summary?.telemetry_hash?.slice(0, 16) ?? "—"}…</span> },
                  ]}
                />
              </Panel>

              <Panel
                title={t("reports.files")}
                subtitle={selectedReport?.evidence_path}
                actions={
                  <>
                    <a className="btn btn-ghost btn-sm" href={selectedRunId ? exportUrl(selectedRunId, "json", "evidence") : "#"} download>
                      {t("common.download")} evidence.json
                    </a>
                    <a className="btn btn-ghost btn-sm" href={selectedRunId ? exportUrl(selectedRunId, "csv", "metrics") : "#"} download>
                      metrics.csv
                    </a>
                    <a className="btn btn-ghost btn-sm" href={selectedRunId ? exportUrl(selectedRunId, "csv", "events") : "#"} download>
                      events.csv
                    </a>
                  </>
                }
              >
                <div className="file-links">
                  {["evidence.json", "metrics.csv", "events.csv", "manifest.json"].map((filename) => (
                    <a key={filename} className="file-link" href={selectedRunId ? reportFileUrl(selectedRunId, filename) : "#"}>
                      <span className="file-icon" />
                      {filename}
                    </a>
                  ))}
                </div>
                <p className="form-note">
                  Evidence is written outside source control under reports/&lt;run_id&gt;/ and is immutable for audit.
                </p>
              </Panel>

              <Panel
                title={t("reports.verify")}
                subtitle="SHA-256 over canonical telemetry series"
                actions={
                  <button type="button" className="btn btn-primary btn-sm" disabled={verifying || run.status !== "completed"} onClick={() => void verify()}>
                    {verifying ? t("reports.verifying") : t("reports.verify")}
                  </button>
                }
              >
                {repro ? (
                  <div className="stack">
                    <div className="tag-row">
                      <Badge tone={repro.reproducible ? "green" : "red"}>
                        {repro.reproducible ? t("reports.reproducible") : t("reports.notReproducible")}
                      </Badge>
                      <Badge tone="muted">{repro.repeat_ticks} ticks</Badge>
                      <Badge tone="muted">{repro.repeat_outcome}</Badge>
                      <Badge tone="blue">seed {repro.seed}</Badge>
                    </div>
                    <div className="hash-grid">
                      <div><span>{t("reports.originalHash")}</span><code>{repro.original_hash ?? "—"}</code></div>
                      <div><span>{t("reports.repeatHash")}</span><code>{repro.repeat_hash ?? "—"}</code></div>
                    </div>
                  </div>
                ) : (
                  <p className="muted">
                    Only completed runs can be re-executed. The verifier reruns the same scenario, profile,
                    seed and overrides, then compares canonical telemetry hashes.
                  </p>
                )}
              </Panel>

              <Panel
                title={t("reports.integrity")}
                subtitle="SHA-256 manifest · schema validation"
                actions={
                  <button type="button" className="btn btn-primary btn-sm" disabled={checkingIntegrity} onClick={() => void verifyIntegrity()}>
                    {checkingIntegrity ? t("reports.checkingIntegrity") : t("reports.verifyIntegrity")}
                  </button>
                }
              >
                {integrity ? (
                  <div className="stack">
                    <div className="tag-row">
                      <Badge tone={integrity.valid ? "green" : "red"}>
                        {integrity.valid ? t("reports.integrityValid") : t("reports.integrityInvalid")}
                      </Badge>
                      <Badge tone={integrity.manifest_ok ? "green" : "red"}>
                        {t("reports.manifest")} {integrity.manifest_ok ? "✓" : "✗"}
                      </Badge>
                      {integrity.schema_errors.length > 0 && (
                        <Badge tone="amber">{t("reports.schemaErrors")}: {integrity.schema_errors.length}</Badge>
                      )}
                    </div>
                    <div className="table-wrap">
                      <table className="table compact">
                        <thead>
                          <tr>
                            <th>file</th>
                            <th>role</th>
                            <th>sha256</th>
                            <th>{t("common.status")}</th>
                          </tr>
                        </thead>
                        <tbody>
                          {integrity.files.map((file) => (
                            <tr key={file.path}>
                              <td className="mono">{file.path}</td>
                              <td>{file.role ?? "—"}</td>
                              <td className="mono small">{file.actual_sha256?.slice(0, 16) ?? "—"}…</td>
                              <td><Badge tone={file.ok ? "green" : "red"}>{file.ok ? "ok" : "mismatch"}</Badge></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    {integrity.errors.length > 0 && (
                      <ul className="muted small">
                        {integrity.errors.map((message) => <li key={message}>{message}</li>)}
                      </ul>
                    )}
                  </div>
                ) : (
                  <p className="muted">
                    Recomputes SHA-256 for evidence.json, metrics.csv, events.csv and validates the
                    manifest checksum plus the evidence schema. Any modification is detected.
                  </p>
                )}
              </Panel>

              <Panel
                title={t("reports.metrics")}
                actions={
                  <div className="tabs">
                    {(["metrics", "checks", "events", "safety"] as const).map((item) => (
                      <button type="button" key={item} className={tab === item ? "active" : ""} onClick={() => setTab(item)}>
                        {item === "safety" ? t("reports.safetyEvents") : t(`reports.${item}`)}
                      </button>
                    ))}
                  </div>
                }
              >
                {tab === "metrics" && (
                  <div className="table-wrap">
                    <table className="table compact">
                      <thead>
                        <tr>
                          <th>{t("common.name")}</th>
                          <th className="num">{t("common.value")}</th>
                          <th>{t("common.unit")}</th>
                          <th>{t("common.formula")}</th>
                          <th>{t("common.period")}</th>
                          <th>{t("common.source")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {metrics.map((metric) => (
                          <tr key={metric.name}>
                            <td>
                              <strong>{labelByMetric.get(metric.name) ?? metric.name}</strong>
                              <div className="mono muted small">{metric.name}</div>
                            </td>
                            <td className="num">
                              {metric.value === null || metric.value === undefined
                                ? "—"
                                : metric.unit === "%" ? pct(metric.value, 2) : num(metric.value, 3)}
                            </td>
                            <td>{metric.unit}</td>
                            <td className="mono small">{metric.formula}</td>
                            <td>{metric.period}</td>
                            <td className="muted small">{metric.source}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {tab === "checks" && (
                  checks.length === 0 ? (
                    <EmptyState title={t("common.none")} />
                  ) : (
                    <div className="check-list">
                      {checks.map((check, index) => (
                        <div className={`check-row ${check.pass ? "ok" : "bad"}`} key={`${check.key ?? check.name ?? index}`}>
                          <span className={`check-dot ${check.pass ? "ok" : "bad"}`} />
                          <div>
                            <strong>{check.name ?? check.key ?? `check ${index + 1}`}</strong>
                            <span className="muted">
                              actual {check.actual === undefined ? "—" : num(check.actual, 2)}
                              {check.limit !== undefined ? ` · limit ${num(check.limit, 2)}` : ""}
                              {check.rule ? ` · ${check.rule}` : ""}
                            </span>
                          </div>
                          <Badge tone={check.pass ? "green" : "red"}>{check.pass ? t("common.pass") : t("common.fail")}</Badge>
                        </div>
                      ))}
                    </div>
                  )
                )}

                {(tab === "events" || tab === "safety") && (
                  <EventTable
                    events={tab === "events" ? events?.events ?? [] : events?.safety_events ?? []}
                    empty={t("simulator.noEvents")}
                  />
                )}
              </Panel>

              {run.summary?.metrics && (
                <Panel title={t("simulator.sessionSummary")}>
                  <div className="summary-strip">
                    <span className="summary-metric">{t("dashboard.kpiCompletion")}: <strong>{pct(run.summary.metrics.route_completion_pct, 2)}</strong></span>
                    <span className="summary-metric">Collisions: <strong>{num(run.summary.metrics.collision_count, 0)}</strong></span>
                    <span className="summary-metric">Lane violations: <strong>{num(run.summary.metrics.lane_violation_count, 0)}</strong></span>
                    <span className="summary-metric">Red-light: <strong>{num(run.summary.metrics.red_light_violation_count, 0)}</strong></span>
                    <span className="summary-metric">{t("dashboard.kpiEmergencies")}: <strong>{num(run.summary.metrics.emergency_stop_events, 0)}</strong></span>
                    <span className="summary-metric">{t("dashboard.kpiLatency")}: <strong>{num(run.summary.metrics.inference_latency_ms, 2)} ms</strong></span>
                  </div>
                  <details className="advanced">
                    <summary>{t("scenarios.spec")}</summary>
                    <JsonBlock value={run.config} />
                  </details>
                </Panel>
              )}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function EventTable({ events, empty }: { events: RunEvent[]; empty: string }) {
  const { t } = useI18n();
  if (events.length === 0) return <EmptyState title={empty} />;
  return (
    <div className="table-wrap">
      <table className="table compact event-table">
        <thead>
          <tr>
            <th>{t("common.time")}</th>
            <th>{t("common.severity")}</th>
            <th>{t("common.name")}</th>
            <th>{t("common.message")}</th>
            <th>{t("common.details")}</th>
          </tr>
        </thead>
        <tbody>
          {events.map((event, index) => (
            <tr key={event.id ?? `${event.t}-${index}`}>
              <td className="mono">{num(event.t, 2)} s</td>
              <td><SeverityBadge severity={event.severity} /></td>
              <td className="mono">{event.rule ?? event.type ?? "event"}</td>
              <td>{event.message}</td>
              <td className="muted small">
                {event.data && Object.keys(event.data).length > 0 ? JSON.stringify(event.data) : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}