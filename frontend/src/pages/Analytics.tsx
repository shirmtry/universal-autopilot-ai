import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { num, pct, shortTime } from "../lib/format";
import type { AnalyticsOverview } from "../types";
import { useI18n } from "../i18n";
import { Badge, EmptyState, ErrorBanner, OutcomeBadge, PageHeader, Panel, Spinner, StatCard } from "../components/ui";
import { BarList, Donut, ScatterChart } from "../components/Charts";

export function AnalyticsPage() {
  const { t } = useI18n();
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setOverview(await api.analytics(800));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const scatter = overview?.latency_series.map((point, index) => ({
    x: point.latency_ms,
    y: point.completion,
    label: point.scenario_id,
    color: ["#22d3ee", "#3b82f6", "#a78bfa", "#34d399", "#fbbf24"][index % 5],
  })) ?? [];

  return (
    <div className="page">
      <PageHeader
        title={t("analytics.title")}
        subtitle={t("analytics.subtitle")}
        actions={<button type="button" className="btn btn-ghost" onClick={() => void load()}>{t("common.refresh")}</button>}
      />

      {error && <ErrorBanner message={`${t("errors.load")} ${error}`} onRetry={() => void load()} />}
      {loading && !overview && <Spinner label={t("common.loading")} />}

      {overview && (
        <>
          <div className="analytics-hero">
            <Panel title={t("analytics.passRate")} className="donut-panel">
              <Donut
                value={overview.success_rate_pct}
                label={pct(overview.success_rate_pct, 1)}
                sublabel={`${overview.totals.pass}/${overview.totals.completed} runs`}
                tone={overview.success_rate_pct >= 80 ? "#34d399" : "#fbbf24"}
              />
            </Panel>
            <div className="stat-grid stat-grid-compact">
              <StatCard label={t("analytics.completed")} value={overview.totals.completed} hint={`${overview.totals.runs} total · ${overview.totals.aborted} aborted`} tone="cyan" />
              <StatCard label={t("common.fail")} value={overview.totals.fail} hint={`${overview.totals.pass} pass`} tone={overview.totals.fail > 0 ? "red" : "green"} />
              <StatCard label="Collisions" value={overview.safety.collisions} hint={`${overview.safety.lane_violations} lane violations`} tone={overview.safety.collisions ? "red" : "green"} />
              <StatCard label="Red-light" value={overview.safety.red_light_violations} hint={`${overview.safety.emergency_stops} emergency stops`} tone="amber" />
              <StatCard label="Avg completion" value={pct(overview.averages.route_completion_pct, 1)} tone="blue" />
              <StatCard label="Avg latency" value={`${num(overview.averages.inference_latency_ms, 2)} ms`} tone="purple" />
              <StatCard label="Safety events" value={overview.totals.safety_events} hint={`${overview.totals.test_reports} evidence packs`} tone="cyan" />
              <StatCard label="Models" value={overview.totals.models} hint={`${overview.totals.vehicle_profiles} profiles`} tone="green" />
            </div>
          </div>

          <div className="grid grid-2">
            <Panel title={t("analytics.perScenario")} subtitle={`${overview.per_scenario.length} scenarios`}>
              <BarList
                items={overview.per_scenario.map((entry) => ({
                  label: entry.scenario_id.replace(/^scn_/, ""),
                  value: entry.pass_rate_pct,
                  hint: `${entry.pass}/${entry.runs}`,
                  tone: entry.pass_rate_pct >= 99 ? "green" : entry.pass_rate_pct >= 60 ? "amber" : "red",
                }))}
                unit="%"
                maxOverride={100}
              />
            </Panel>
            <Panel title={t("analytics.safetyByRule")} subtitle="all recorded safety events">
              {overview.safety.by_rule.length === 0 ? (
                <EmptyState title={t("common.none")} />
              ) : (
                <BarList
                  items={overview.safety.by_rule.map((entry) => ({
                    label: entry.rule,
                    value: entry.count,
                    hint: entry.severity,
                    tone: entry.severity === "critical" ? "red" : entry.severity === "warning" ? "amber" : "cyan",
                  }))}
                />
              )}
            </Panel>
            <Panel title={t("analytics.latencyCompletion")} subtitle="each point is one completed run">
              <ScatterChart points={scatter} xLabel="latency (ms)" yLabel="completion (%)" />
            </Panel>
            <Panel title={t("dashboard.safetyTimeline")} subtitle="latest 20 events">
              {overview.safety.timeline.length === 0 ? (
                <EmptyState title={t("dashboard.noEvents")} />
              ) : (
                <ul className="timeline compact">
                  {overview.safety.timeline.slice(0, 20).map((event) => (
                    <li key={`${event.run_id}-${event.t}-${event.rule}`}>
                      <span className="timeline-time">{num(event.t, 1)} s</span>
                      <Badge tone={event.severity === "critical" ? "red" : event.severity === "warning" ? "amber" : "blue"}>
                        {event.severity}
                      </Badge>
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
          </div>

          <Panel title={t("analytics.recent")} subtitle={`${overview.recent_runs.length} latest runs`}>
            {overview.recent_runs.length === 0 ? (
              <EmptyState title={t("analytics.noRuns")} action={<Link className="btn btn-primary btn-sm" to="/scenarios">{t("nav.scenarios")}</Link>} />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{t("common.scenario")}</th>
                      <th>{t("common.profile")}</th>
                      <th>{t("common.perception")}</th>
                      <th>{t("common.seed")}</th>
                      <th className="num">{t("dashboard.kpiCompletion")}</th>
                      <th className="num">Collisions</th>
                      <th className="num">{t("dashboard.kpiLatency")}</th>
                      <th>{t("common.status")}</th>
                      <th>{t("common.time")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {overview.recent_runs.map((run) => (
                      <tr key={run.run_id}>
                        <td>
                          <Link className="link-strong" to={`/test-reports?run=${run.run_id}`}>{run.scenario_name}</Link>
                          <div className="mono muted small">{run.scenario_id}</div>
                        </td>
                        <td className="mono muted">{run.profile_id}</td>
                        <td><Badge tone={run.perception_mode === "ground_truth" ? "blue" : "amber"}>{run.perception_mode}</Badge></td>
                        <td className="mono">{run.seed}</td>
                        <td className="num">{pct(run.completion ?? null, 1)}</td>
                        <td className="num">{num(run.collisions ?? null, 0)}</td>
                        <td className="num">{num(run.latency_ms ?? null, 2)} ms</td>
                        <td><OutcomeBadge success={run.success} outcome={run.outcome ?? run.status} /></td>
                        <td className="muted">{shortTime(run.started_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      )}
    </div>
  );
}