import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { bytes, num, pct, shortTime, titleCase } from "../lib/format";
import type { AnalyticsOverview, RunRecord, SystemStatus } from "../types";
import { useI18n } from "../i18n";
import { Badge, EmptyState, ErrorBanner, KeyValue, OutcomeBadge, PageHeader, Panel, SeverityBadge, Spinner, StatCard } from "../components/ui";
import { BarList, LineChart } from "../components/Charts";
import { useTelemetryContext } from "../hooks/telemetryContext";

export function DashboardPage() {
  const { t } = useI18n();
  const { session } = useTelemetryContext();
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [system, setSystem] = useState<SystemStatus | null>(null);
  const [runs, setRuns] = useState<RunRecord[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [analyticsData, systemData, runData] = await Promise.all([
        api.analytics(400),
        api.systemStatus(),
        api.runs(8),
      ]);
      setOverview(analyticsData);
      setSystem(systemData);
      setRuns(runData);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => {
      void api.analytics(400).then(setOverview).catch(() => undefined);
      void api.systemStatus().then(setSystem).catch(() => undefined);
    }, 15000);
    return () => window.clearInterval(timer);
  }, [load]);

  const latencySeries = overview
    ? [...overview.latency_series].reverse().map((point) => point.latency_ms)
    : [];
  const completionSeries = overview
    ? [...overview.latency_series].reverse().map((point) => point.completion)
    : [];

  return (
    <div className="page">
      <PageHeader
        title={t("dashboard.title")}
        subtitle={t("dashboard.subtitle")}
        actions={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => void load()}>
              {t("common.refresh")}
            </button>
            <Link className="btn btn-primary" to="/simulator">{t("dashboard.openSimulator")}</Link>
          </>
        }
      />

      {session?.status === "running" && (
        <div className="live-strip">
          <span className="live-dot" />
          <span>
            {t("topbar.live")} · {session.scenario_name ?? session.scenario_id} · t = {num(session.sim_time, 1)} s
          </span>
          <Link className="btn btn-ghost btn-sm" to="/simulator">{t("nav.simulator")}</Link>
        </div>
      )}

      {error && <ErrorBanner message={`${t("errors.load")} ${error}`} onRetry={() => void load()} />}
      {loading && !overview && <Spinner label={t("common.loading")} />}

      {overview && (
        <>
          <div className="stat-grid">
            <StatCard label={t("dashboard.kpiRuns")} value={overview.totals.runs}
              hint={`${overview.totals.completed} ${t("analytics.completed").toLowerCase()}`} tone="cyan" />
            <StatCard label={t("dashboard.kpiSuccess")} value={pct(overview.success_rate_pct, 1)}
              hint={`${overview.totals.pass} ${t("common.pass").toLowerCase()} / ${overview.totals.fail} ${t("common.fail").toLowerCase()}`} tone={overview.success_rate_pct >= 80 ? "green" : "amber"} />
            <StatCard label={t("dashboard.kpiCompletion")} value={pct(overview.averages.route_completion_pct, 1)}
              hint={t("analytics.perScenario")} tone="blue" />
            <StatCard label={t("dashboard.kpiLatency")} value={`${num(overview.averages.inference_latency_ms, 2)} ms`}
              hint="closed-loop compute time" tone="purple" />
            <StatCard label={t("dashboard.kpiCollisions")} value={overview.safety.collisions}
              hint={`${overview.safety.lane_violations} lane violations`} tone={overview.safety.collisions > 0 ? "red" : "green"} />
            <StatCard label={t("dashboard.kpiEmergencies")} value={overview.safety.emergency_stops}
              hint={`${overview.safety.red_light_violations} red-light violations`} tone="amber" />
          </div>

          <div className="grid grid-2">
            <Panel
              title={t("dashboard.recentRuns")}
              actions={<Link className="link" to="/test-reports">{t("dashboard.reviewReports")}</Link>}
              className="span-2"
            >
              {runs.length === 0 ? (
                <EmptyState title={t("analytics.noRuns")} hint={t("scenarios.subtitle")}
                  action={<Link className="btn btn-primary btn-sm" to="/scenarios">{t("nav.scenarios")}</Link>} />
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>{t("common.scenario")}</th>
                        <th>{t("common.profile")}</th>
                        <th>{t("common.seed")}</th>
                        <th>{t("common.perception")}</th>
                        <th className="num">{t("dashboard.kpiCompletion")}</th>
                        <th className="num">Collisions</th>
                        <th className="num">{t("dashboard.kpiLatency")}</th>
                        <th>{t("common.status")}</th>
                        <th>{t("common.time")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {runs.map((run) => {
                        const metrics = run.summary?.metrics ?? {};
                        return (
                          <tr key={run.id}>
                            <td>
                              <Link className="link-strong" to={`/test-reports?run=${run.id}`}>
                                {run.scenario_id}
                              </Link>
                            </td>
                            <td className="mono muted">{run.profile_id}</td>
                            <td className="mono">{run.seed}</td>
                            <td><Badge tone={run.perception_mode === "ground_truth" ? "blue" : "amber"}>{titleCase(run.perception_mode)}</Badge></td>
                            <td className="num">{pct(metrics.route_completion_pct, 1)}</td>
                            <td className="num">{num(metrics.collision_count, 0)}</td>
                            <td className="num">{num(metrics.inference_latency_ms, 2)} ms</td>
                            <td><OutcomeBadge success={run.summary?.success} outcome={run.summary?.outcome ?? run.status} /></td>
                            <td className="muted">{shortTime(run.started_at)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>

            <Panel title={t("dashboard.safetyTimeline")} subtitle={overview.safety.timeline.length ? `${overview.safety.timeline.length} latest events` : undefined}>
              {overview.safety.timeline.length === 0 ? (
                <EmptyState title={t("dashboard.noEvents")} />
              ) : (
                <ul className="timeline">
                  {overview.safety.timeline.slice(0, 10).map((event) => (
                    <li key={`${event.run_id}-${event.t}-${event.rule}`}>
                      <span className="timeline-time">{num(event.t, 1)} s</span>
                      <SeverityBadge severity={event.severity} />
                      <div className="timeline-text">
                        <strong>{event.rule}</strong>
                        <span>{event.message}</span>
                        <small>{event.scenario_id}</small>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>

            <Panel title={t("dashboard.perScenario")} subtitle={`${overview.per_scenario.length} scenarios`}>
              <BarList
                items={overview.per_scenario.map((entry) => ({
                  label: entry.scenario_id.replace(/^scn_/, ""),
                  value: entry.pass_rate_pct,
                  hint: `${entry.runs}r`,
                  tone: entry.pass_rate_pct >= 99 ? "green" : entry.pass_rate_pct >= 60 ? "amber" : "red",
                }))}
                unit="%"
                maxOverride={100}
              />
            </Panel>

            <Panel title={t("dashboard.latency")} subtitle="last completed runs">
              <LineChart
                series={[
                  { name: "latency", color: "#a78bfa", values: latencySeries },
                  { name: "completion", color: "#22d3ee", values: completionSeries },
                ]}
                unit="ms"
                fill={false}
              />
              <div className="mini-legend">
                <span><i style={{ background: "#a78bfa" }} />latency (ms)</span>
                <span><i style={{ background: "#22d3ee" }} />completion (%)</span>
              </div>
            </Panel>
          </div>

          {system && (
            <Panel title={t("dashboard.system")} subtitle={system.safety_boundary}>
              <KeyValue
                columns={4}
                items={[
                  { label: t("dashboard.uptime"), value: `${Math.floor(system.backend.uptime_s / 60)} min` },
                  { label: t("dashboard.dbSize"), value: bytes(system.database.size_bytes) },
                  { label: t("dashboard.cpu"), value: system.resources.cpu_count },
                  { label: t("dashboard.gpu"), value: system.resources.gpu.cuda_available ? system.resources.gpu.device : "CPU only" },
                  { label: t("dashboard.memory"), value: system.resources.memory.available_mb ? `${Math.round(system.resources.memory.available_mb / 1024)} GB` : "—" },
                  { label: "Scenarios", value: system.counts.scenarios },
                  { label: "Profiles", value: system.counts.vehicle_profiles },
                  { label: "Reports", value: system.counts.test_reports },
                ]}
              />
            </Panel>
          )}
        </>
      )}
    </div>
  );
}