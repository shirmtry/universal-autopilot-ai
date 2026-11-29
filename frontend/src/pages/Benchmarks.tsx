import { useCallback, useEffect, useMemo, useState } from "react";
import { API_BASE, api, errorMessage } from "../lib/api";
import { num, pct, shortTime } from "../lib/format";
import type {
  BenchmarkResult,
  BenchmarkSummary,
  ScenarioBenchmark,
  ScenarioSummary,
} from "../types";
import { useI18n } from "../i18n";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Panel,
  Spinner,
  StatCard,
  type Tone,
} from "../components/ui";

const VERDICT_TONE: Record<ScenarioBenchmark["safety"]["verdict"], Tone> = {
  clean: "green",
  degraded: "amber",
  unsafe: "red",
};

const METRIC_KEYS = [
  "route_completion_pct",
  "collision_count",
  "red_light_violation_count",
  "lane_violation_count",
  "emergency_stop_events",
  "inference_latency_p95_ms",
];

export function BenchmarksPage() {
  const { t } = useI18n();
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [seeds, setSeeds] = useState<10 | 30>(10);
  const [history, setHistory] = useState<BenchmarkSummary[]>([]);
  const [result, setResult] = useState<BenchmarkResult | null>(null);
  const [baselineId, setBaselineId] = useState("");
  const [comparison, setComparison] = useState<Record<string, unknown> | null>(null);
  const [detailScenario, setDetailScenario] = useState<string>("");
  const [metric, setMetric] = useState("route_completion_pct");
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [scenarioList, benchmarks] = await Promise.all([api.scenarios(), api.benchmarks()]);
      setScenarios(scenarioList);
      setHistory(benchmarks);
      setSelected((prev) => {
        if (prev.size > 0) return prev;
        const preferred = scenarioList.find((item) => item.scenario_id === "scn_urban_straight") ?? scenarioList[0];
        return preferred ? new Set([preferred.scenario_id]) : new Set();
      });
      const latest = benchmarks.find((item) => item.status === "completed");
      if (latest) {
        const detail = await api.benchmark(latest.benchmark_id);
        setResult(detail);
        setDetailScenario(detail.scenarios[0]?.scenario_id ?? "");
      }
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

  const toggle = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const run = async () => {
    if (selected.size === 0) return;
    setRunning(true);
    setError(null);
    try {
      const payload = {
        scenario_ids: [...selected],
        seeds,
        name: `Benchmark ${new Date().toISOString().slice(0, 16).replace("T", " ")}`,
      };
      const body = await api.runBenchmark(payload);
      setResult(body);
      setDetailScenario(body.scenarios[0]?.scenario_id ?? "");
      setComparison(null);
      setHistory(await api.benchmarks());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunning(false);
    }
  };

  const compare = async () => {
    if (!result || !baselineId) return;
    try {
      setComparison(await api.compareBenchmarks({ current_id: result.benchmark_id, baseline_id: baselineId }));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const metricOptions = useMemo(() => {
    const available = result?.scenarios[0]?.metrics ?? {};
    const ordered = METRIC_KEYS.filter((key) => key in available);
    const extra = Object.keys(available).filter((key) => !ordered.includes(key));
    return [...ordered, ...extra];
  }, [result]);

  const detail = useMemo(
    () => result?.scenarios.find((item) => item.scenario_id === detailScenario) ?? result?.scenarios[0] ?? null,
    [result, detailScenario],
  );

  const baselineOptions = history.filter(
    (item) => item.status === "completed" && item.benchmark_id !== result?.benchmark_id,
  );

  return (
    <div className="page">
      <PageHeader
        title={t("benchmarks.title")}
        subtitle={t("benchmarks.subtitle")}
        actions={<button type="button" className="btn btn-ghost" onClick={() => void load()}>{t("common.refresh")}</button>}
      />

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}
      {loading && <Spinner label={t("common.loading")} />}

      <Panel title={t("benchmarks.config")} subtitle={t("benchmarks.configHint")}>
        <div className="chip-row">
          {scenarios.map((scenario) => (
            <button
              key={scenario.scenario_id}
              type="button"
              className={`chip ${selected.has(scenario.scenario_id) ? "active" : ""}`}
              onClick={() => toggle(scenario.scenario_id)}
            >
              {scenario.scenario_name}
            </button>
          ))}
        </div>
        <div className="toolbar">
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setSelected(new Set(scenarios.map((s) => s.scenario_id)))}>
            {t("benchmarks.selectAll")}
          </button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setSelected(new Set())}>
            {t("benchmarks.selectNone")}
          </button>
          <div className="segmented">
            <button type="button" className={seeds === 10 ? "active" : ""} onClick={() => setSeeds(10)}>{t("benchmarks.quick")}</button>
            <button type="button" className={seeds === 30 ? "active" : ""} onClick={() => setSeeds(30)}>{t("benchmarks.extended")}</button>
          </div>
          <button type="button" className="btn btn-primary" disabled={running || selected.size === 0} onClick={() => void run()}>
            {running ? t("benchmarks.running") : t("benchmarks.run")}
          </button>
          <span className="muted small">
            {t("benchmarks.estimate", { scenarios: selected.size, seeds, runs: selected.size * seeds })}
          </span>
        </div>
      </Panel>

      {result && (
        <>
          <div className="stat-grid">
            <StatCard label={t("benchmarks.runs")} value={result.overall.runs} hint={`${result.overall.scenarios} scenarios`} />
            <StatCard label={t("benchmarks.successRate")} value={pct(result.overall.success_rate * 100, 1)} hint={`${result.overall.passes} pass · ${result.overall.fails} fail · ${result.overall.aborted} aborted`} />
            <StatCard label={t("benchmarks.collisions")} value={result.overall.safety.collisions} hint={`${result.overall.safety.red_light_violations} red-light · ${result.overall.safety.lane_violations} lane`} />
            <StatCard
              label={t("benchmarks.safetyVerdict")}
              value={t(`benchmarks.${result.overall.safety.verdict}`)}
              hint={`${result.overall.safety.emergency_stops} emergency stops`}
            />
          </div>

          <Panel
            title={t("benchmarks.overall")}
            subtitle={result.name}
            actions={
              <>
                <Badge tone={VERDICT_TONE[result.overall.safety.verdict]}>{t(`benchmarks.${result.overall.safety.verdict}`)}</Badge>
                <Badge tone="muted">{result.benchmark_version}</Badge>
                <a className="btn btn-ghost btn-sm" href={`${API_BASE}/benchmarks/${encodeURIComponent(result.benchmark_id)}/export`} download>
                  {t("benchmarks.export")}
                </a>
              </>
            }
          >
            <p className="form-note">{t("benchmarks.noScore")}</p>
            <div className="table-wrap">
              <table className="table compact">
                <thead>
                  <tr>
                    <th>{t("benchmarks.scenario")}</th>
                    <th className="num">{t("benchmarks.runs")}</th>
                    <th className="num">{t("benchmarks.successRate")}</th>
                    <th className="num">{t("benchmarks.routeMean")}</th>
                    <th className="num">{t("benchmarks.routeP95")}</th>
                    <th className="num">{t("benchmarks.collisions")}</th>
                    <th className="num">{t("benchmarks.redLight")}</th>
                    <th className="num">{t("benchmarks.lane")}</th>
                    <th className="num">{t("benchmarks.emergency")}</th>
                    <th>{t("benchmarks.safetyVerdict")}</th>
                  </tr>
                </thead>
                <tbody>
                  {result.scenarios.map((item) => (
                    <tr
                      key={item.scenario_id}
                      className={item.scenario_id === detail?.scenario_id ? "row-active" : ""}
                      onClick={() => setDetailScenario(item.scenario_id)}
                    >
                      <td><strong>{item.scenario_name}</strong><div className="mono muted small">{item.scenario_id}</div></td>
                      <td className="num">{item.run_count}</td>
                      <td className="num">{pct(item.success_rate * 100, 1)}</td>
                      <td className="num">{num(item.metrics.route_completion_pct?.mean, 1)}</td>
                      <td className="num">{num(item.metrics.route_completion_pct?.p95, 1)}</td>
                      <td className="num">{item.safety.collisions}</td>
                      <td className="num">{item.safety.red_light_violations}</td>
                      <td className="num">{item.safety.lane_violations}</td>
                      <td className="num">{item.safety.emergency_stops}</td>
                      <td><Badge tone={VERDICT_TONE[item.safety.verdict]}>{t(`benchmarks.${item.safety.verdict}`)}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          {detail && (
            <Panel
              title={`${t("benchmarks.distribution")} · ${detail.scenario_name}`}
              actions={
                <select className="select" value={metric} onChange={(event) => setMetric(event.target.value)}>
                  {metricOptions.map((key) => (
                    <option key={key} value={key}>{key}</option>
                  ))}
                </select>
              }
            >
              <div className="stat-grid">
                {(["mean", "median", "std", "min", "max", "p50", "p95", "ci95"] as const).map((key) => (
                  <StatCard key={key} label={t(`benchmarks.${key}`)} value={num(detail.metrics[metric]?.[key], 3)} hint={`n = ${detail.metrics[metric]?.n ?? 0}`} />
                ))}
              </div>
              {Object.keys(detail.failure_categories).length > 0 && (
                <div className="tag-row">
                  <span className="muted small">{t("benchmarks.failureCategories")}:</span>
                  {Object.entries(detail.failure_categories).map(([category, count]) => (
                    <Badge key={category} tone="amber">{category} · {count}</Badge>
                  ))}
                </div>
              )}
              <div className="table-wrap">
                <table className="table compact">
                  <thead>
                    <tr>
                      <th>seed</th>
                      <th>outcome</th>
                      <th className="num">{t("benchmarks.collisions")}</th>
                      <th className="num">{t("benchmarks.routeMean")}</th>
                      <th>{t("benchmarks.failureCategories")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.seed_results.map((seed) => (
                      <tr key={seed.seed}>
                        <td className="mono">{seed.seed}</td>
                        <td><Badge tone={seed.success ? "green" : seed.outcome === "aborted" ? "muted" : "red"}>{seed.outcome}</Badge></td>
                        <td className="num">{num(seed.collision_count, 0)}</td>
                        <td className="num">{num(seed.route_completion_pct, 1)}</td>
                        <td className="muted small">{seed.failure_categories.join(", ") || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          )}

          <Panel title={t("benchmarks.compare")}>
            <div className="toolbar">
              <select className="select" value={baselineId} onChange={(event) => setBaselineId(event.target.value)}>
                <option value="">{t("benchmarks.baseline")}…</option>
                {baselineOptions.map((item) => (
                  <option key={item.benchmark_id} value={item.benchmark_id}>
                    {item.name} · {item.overall ? pct(item.overall.success_rate * 100, 1) : "—"}
                  </option>
                ))}
              </select>
              <button type="button" className="btn btn-primary btn-sm" disabled={!baselineId} onClick={() => void compare()}>
                {t("benchmarks.compareAction")}
              </button>
            </div>
            {comparison ? (
              <div className="stack">
                <div className="tag-row">
                  <Badge tone="green">{t("benchmarks.improvements")}: {((comparison.improvements as string[]) ?? []).length}</Badge>
                  <Badge tone={(((comparison.regressions as string[]) ?? []).length) ? "red" : "muted"}>
                    {t("benchmarks.regressions")}: {((comparison.regressions as string[]) ?? []).length}
                  </Badge>
                </div>
                <div className="table-wrap">
                  <table className="table compact">
                    <thead>
                      <tr>
                        <th>{t("benchmarks.scenario")}</th>
                        <th className="num">Δ success</th>
                        <th className="num">Δ collisions</th>
                        <th className="num">Δ red-light</th>
                        <th className="num">Δ route %</th>
                      </tr>
                    </thead>
                    <tbody>
                      {((comparison.scenarios as Array<Record<string, unknown>>) ?? []).map((row) => (
                        <tr key={String(row.scenario_id)}>
                          <td>{String(row.scenario_name)}</td>
                          <td className="num">{num(row.success_rate_delta as number, 2)}</td>
                          <td className="num">{num((row.safety_deltas as Record<string, number>)?.collisions, 0)}</td>
                          <td className="num">{num((row.safety_deltas as Record<string, number>)?.red_light_violations, 0)}</td>
                          <td className="num">{num((row.metric_mean_deltas as Record<string, number>)?.route_completion_pct, 2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <p className="muted">{t("benchmarks.configHint")}</p>
            )}
          </Panel>
        </>
      )}

      <Panel title={t("benchmarks.history")} subtitle={`${history.length}`}>
        {history.length === 0 ? (
          <EmptyState title={t("benchmarks.empty")} />
        ) : (
          <ul className="report-list">
            {history.map((item) => (
              <li key={item.benchmark_id}>
                <button
                  type="button"
                  className={`report-item ${item.benchmark_id === result?.benchmark_id ? "active" : ""}`}
                  onClick={() => void api.benchmark(item.benchmark_id).then((detail) => {
                    setResult(detail);
                    setDetailScenario(detail.scenarios[0]?.scenario_id ?? "");
                    setComparison(null);
                  })}
                >
                  <div className="report-item-head">
                    <span>{item.name}</span>
                    <Badge tone={item.overall ? VERDICT_TONE[item.overall.safety.verdict] : "muted"}>
                      {item.overall ? t(`benchmarks.${item.overall.safety.verdict}`) : item.status}
                    </Badge>
                  </div>
                  <div className="report-item-meta">
                    <span>{shortTime(item.created_at)}</span>
                    <span>{item.overall?.runs ?? 0} runs · {item.scenario_count} scenarios</span>
                    <span>{item.overall ? pct(item.overall.success_rate * 100, 1) : "—"}</span>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}