import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import { num, pct, titleCase } from "../lib/format";
import type { BatchRunResult, RunResultResponse, ScenarioDetail, ScenarioSummary, VehicleProfile } from "../types";
import { useI18n } from "../i18n";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  Field,
  JsonBlock,
  KeyValue,
  Modal,
  OutcomeBadge,
  PageHeader,
  Panel,
  Spinner,
} from "../components/ui";

const DIFFICULTY_TONE: Record<string, "green" | "amber" | "red" | "muted"> = {
  easy: "green",
  medium: "amber",
  hard: "red",
};

export function ScenariosPage() {
  const { t } = useI18n();
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [profiles, setProfiles] = useState<VehicleProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [difficulty, setDifficulty] = useState("all");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [detail, setDetail] = useState<ScenarioDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [runProfile, setRunProfile] = useState("");
  const [runSeed, setRunSeed] = useState("");
  const [runPerception, setRunPerception] = useState("");
  const [running, setRunning] = useState(false);
  const [runResult, setRunResult] = useState<RunResultResponse | null>(null);
  const [batchProfile, setBatchProfile] = useState("");
  const [batchPerception, setBatchPerception] = useState("");
  const [repeats, setRepeats] = useState("1");
  const [seedStart, setSeedStart] = useState("");
  const [batchRunning, setBatchRunning] = useState(false);
  const [batchResult, setBatchResult] = useState<BatchRunResult | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [scenarioList, profileList] = await Promise.all([api.scenarios(), api.vehicles()]);
      setScenarios(scenarioList);
      setProfiles(profileList);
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

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();
    return scenarios.filter((scenario) => {
      if (difficulty !== "all" && scenario.difficulty !== difficulty) return false;
      if (!query) return true;
      return [scenario.scenario_id, scenario.scenario_name, scenario.description, ...(scenario.tags ?? [])]
        .join(" ")
        .toLowerCase()
        .includes(query);
    });
  }, [scenarios, search, difficulty]);

  const openDetail = async (scenarioId: string) => {
    setDetailLoading(true);
    setRunResult(null);
    try {
      const data = await api.scenario(scenarioId);
      setDetail(data);
      setRunProfile(data.vehicle_profile);
      setRunSeed(String(data.random_seed));
      setRunPerception("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDetailLoading(false);
    }
  };

  const runScenario = async () => {
    if (!detail) return;
    setRunning(true);
    setError(null);
    try {
      const result = await api.runScenario(detail.scenario_id, {
        profile_id: runProfile || null,
        seed: runSeed.trim() === "" ? null : Number(runSeed),
        perception_mode: runPerception === "" ? null : runPerception,
      });
      setRunResult(result);
    } catch (err) {
      setError(`${t("errors.run")} ${errorMessage(err)}`);
    } finally {
      setRunning(false);
    }
  };

  const toggleSelected = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const selectAll = () => {
    if (selected.size === filtered.length) setSelected(new Set());
    else setSelected(new Set(filtered.map((scenario) => scenario.scenario_id)));
  };

  const executeBatch = async () => {
    if (selected.size === 0) return;
    setBatchRunning(true);
    setError(null);
    try {
      const result = await api.runBatch({
        scenario_ids: Array.from(selected),
        repeats: Number(repeats) || 1,
        seed_start: seedStart.trim() === "" ? null : Number(seedStart),
        perception_mode: batchPerception === "" ? null : batchPerception,
        profile_id: batchProfile || null,
      });
      setBatchResult(result);
    } catch (err) {
      setError(`${t("errors.run")} ${errorMessage(err)}`);
    } finally {
      setBatchRunning(false);
    }
  };

  return (
    <div className="page">
      <PageHeader
        title={t("scenarios.title")}
        subtitle={t("scenarios.subtitle")}
        actions={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => void load()}>{t("common.refresh")}</button>
            <Badge tone="cyan">{scenarios.length} scenarios</Badge>
          </>
        }
      />

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}
      {loading && <Spinner label={t("common.loading")} />}

      <div className="filter-bar">
        <input className="input" placeholder="Search scenarios, tags…" value={search} onChange={(event) => setSearch(event.target.value)} />
        <select className="input" value={difficulty} onChange={(event) => setDifficulty(event.target.value)}>
          <option value="all">{t("common.all")}</option>
          <option value="easy">easy</option>
          <option value="medium">medium</option>
          <option value="hard">hard</option>
        </select>
        <button type="button" className="btn btn-ghost btn-sm" onClick={selectAll}>
          {selected.size === filtered.length && filtered.length > 0 ? t("scenarios.clear") : t("scenarios.selectAll")}
        </button>
        <span className="muted">{selected.size} {t("scenarios.selected")}</span>
      </div>

      <div className="scenario-grid">
        {filtered.map((scenario) => (
          <article className={`scenario-card ${selected.has(scenario.scenario_id) ? "selected" : ""}`} key={scenario.scenario_id}>
            <div className="scenario-card-head">
              <label className="check">
                <input type="checkbox" checked={selected.has(scenario.scenario_id)}
                  onChange={() => toggleSelected(scenario.scenario_id)} />
                <span />
              </label>
              <div>
                <h3>{scenario.scenario_name}</h3>
                <code className="mono small muted">{scenario.scenario_id}</code>
              </div>
              <Badge tone={DIFFICULTY_TONE[scenario.difficulty] ?? "muted"}>{scenario.difficulty}</Badge>
            </div>
            <p>{scenario.description}</p>
            <div className="scenario-meta">
              <span><em>{t("common.map")}</em>{scenario.map_id}</span>
              <span><em>{t("common.environment")}</em>{scenario.environment}</span>
              <span><em>{t("common.profile")}</em>{scenario.vehicle_profile}</span>
              <span><em>{t("common.seed")}</em>{scenario.random_seed}</span>
              <span><em>{t("scenarios.timeLimit")}</em>{num(scenario.time_limit, 0)} s</span>
            </div>
            {(scenario.tags ?? []).length > 0 && (
              <div className="tag-row">
                {(scenario.tags ?? []).map((tag) => <Badge key={tag} tone="muted">{tag}</Badge>)}
              </div>
            )}
            <div className="card-actions">
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => void openDetail(scenario.scenario_id)}>
                {t("common.details")}
              </button>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => void openDetail(scenario.scenario_id)}>
                {t("scenarios.runOne")}
              </button>
            </div>
          </article>
        ))}
      </div>

      {filtered.length === 0 && <EmptyState title={t("common.none")} hint={t("scenarios.subtitle")} />}

      <Panel title={t("scenarios.batch")} subtitle={t("scenarios.batchHint")}>
        <div className="batch-bar">
          <Field label={t("common.profile")}>
            <select className="input" value={batchProfile} onChange={(event) => setBatchProfile(event.target.value)}>
              <option value="">{t("common.optional")}</option>
              {profiles.map((profile) => <option key={profile.id} value={profile.id}>{profile.name}</option>)}
            </select>
          </Field>
          <Field label={t("common.perception")}>
            <select className="input" value={batchPerception} onChange={(event) => setBatchPerception(event.target.value)}>
              <option value="">scenario default</option>
              <option value="ground_truth">ground_truth</option>
              <option value="demo_perception">demo_perception</option>
            </select>
          </Field>
          <Field label={t("scenarios.repeats")}>
            <input className="input" value={repeats} inputMode="numeric" onChange={(event) => setRepeats(event.target.value.replace(/[^0-9]/g, ""))} />
          </Field>
          <Field label={t("scenarios.seedStart")}>
            <input className="input" value={seedStart} inputMode="numeric" onChange={(event) => setSeedStart(event.target.value.replace(/[^0-9]/g, ""))} />
          </Field>
          <button type="button" className="btn btn-primary" disabled={selected.size === 0 || batchRunning} onClick={() => void executeBatch()}>
            {batchRunning ? t("scenarios.running") : t("scenarios.execute")}
          </button>
        </div>
        {batchRunning && <Spinner label={t("scenarios.running")} />}
        {batchResult ? (
          <>
            <div className="batch-summary">
              <Badge tone="cyan">{batchResult.executed} / {batchResult.requested} executed</Badge>
              <Badge tone="green">{batchResult.results.filter((item) => item.success).length} {t("common.pass").toLowerCase()}</Badge>
              <Badge tone="red">{batchResult.results.filter((item) => !item.success).length} {t("common.fail").toLowerCase()}</Badge>
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>{t("common.scenario")}</th>
                    <th>{t("common.seed")}</th>
                    <th className="num">{t("dashboard.kpiCompletion")}</th>
                    <th className="num">Collisions</th>
                    <th className="num">Lane viol.</th>
                    <th className="num">{t("dashboard.kpiLatency")}</th>
                    <th>{t("reports.outcome")}</th>
                    <th>{t("common.details")}</th>
                  </tr>
                </thead>
                <tbody>
                  {batchResult.results.map((item) => (
                    <tr key={item.run_id}>
                      <td><strong>{item.scenario_name}</strong><div className="mono muted small">{item.scenario_id}</div></td>
                      <td className="mono">{item.seed}</td>
                      <td className="num">{pct(item.metrics.route_completion_pct, 1)}</td>
                      <td className="num">{num(item.metrics.collision_count, 0)}</td>
                      <td className="num">{num(item.metrics.lane_violation_count, 0)}</td>
                      <td className="num">{num(item.metrics.inference_latency_ms, 2)} ms</td>
                      <td><OutcomeBadge success={item.success} outcome={item.outcome} /></td>
                      <td><Link className="link" to={`/test-reports?run=${item.run_id}`}>{t("scenarios.runDetail")}</Link></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p className="muted">{t("scenarios.noResults")}</p>
        )}
      </Panel>

      <Modal
        open={Boolean(detail) || detailLoading}
        title={detail?.scenario_name ?? t("common.loading")}
        subtitle={detail?.scenario_id}
        onClose={() => setDetail(null)}
        wide
        footer={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => setDetail(null)}>{t("common.close")}</button>
            <button type="button" className="btn btn-primary" disabled={!detail || running} onClick={() => void runScenario()}>
              {running ? t("common.loading") : t("scenarios.runOne")}
            </button>
          </>
        }
      >
        {detailLoading || !detail ? (
          <Spinner label={t("common.loading")} />
        ) : (
          <div className="stack">
            <p className="detail-description">{detail.description}</p>
            <div className="tag-row">
              <Badge tone={DIFFICULTY_TONE[detail.difficulty] ?? "muted"}>{detail.difficulty}</Badge>
              <Badge tone="muted">{detail.environment}</Badge>
              <Badge tone="blue">{detail.map_id}</Badge>
              <Badge tone="cyan">{detail.vehicle_profile}</Badge>
            </div>
            <KeyValue
              columns={3}
              items={[
                { label: t("scenarios.randomSeed"), value: detail.random_seed },
                { label: t("scenarios.timeLimit"), value: `${detail.time_limit} s` },
                { label: "route lanes", value: Array.isArray(detail.initial_conditions.ego_route) ? (detail.initial_conditions.ego_route as unknown[]).length : "default" },
              ]}
            />
            <div className="spec-two">
              <div>
                <h4>{t("scenarios.expected")}</h4>
                <div className="prop-list">
                  {Object.entries(detail.expected_safety_properties).map(([key, value]) => (
                    <div className="prop-row" key={key}>
                      <span>{titleCase(key)}</span>
                      <strong>{String(value)}</strong>
                    </div>
                  ))}
                </div>
                <h4>{t("scenarios.initial")}</h4>
                <JsonBlock value={detail.initial_conditions} />
              </div>
              <div>
                <h4>{t("scenarios.weather")}</h4>
                <JsonBlock value={detail.weather_configuration} />
                <h4>{t("scenarios.traffic")}</h4>
                <JsonBlock value={detail.traffic_configuration} />
                <h4>{t("scenarios.sensors")}</h4>
                <JsonBlock value={detail.sensor_configuration} />
                <h4>{t("scenarios.events")}</h4>
                <JsonBlock value={detail.scripted_events} />
              </div>
            </div>
            <div className="form-section">
              <h3>{t("scenarios.overrides")}</h3>
              <div className="form-grid form-grid-3">
                <Field label={t("common.profile")}>
                  <select className="input" value={runProfile} onChange={(event) => setRunProfile(event.target.value)}>
                    {profiles.map((profile) => <option key={profile.id} value={profile.id}>{profile.name}</option>)}
                  </select>
                </Field>
                <Field label={t("common.seed")}>
                  <input className="input" value={runSeed} inputMode="numeric" onChange={(event) => setRunSeed(event.target.value.replace(/[^0-9]/g, ""))} />
                </Field>
                <Field label={t("common.perception")}>
                  <select className="input" value={runPerception} onChange={(event) => setRunPerception(event.target.value)}>
                    <option value="">scenario default</option>
                    <option value="ground_truth">ground_truth</option>
                    <option value="demo_perception">demo_perception</option>
                  </select>
                </Field>
              </div>
              {runResult && (
                <div className="run-result">
                  <div className="tag-row">
                    <OutcomeBadge success={runResult.success} outcome={runResult.outcome} />
                    <Badge tone="muted">{titleCase(runResult.done_reason ?? "—")}</Badge>
                    <code className="mono small">{runResult.run_id}</code>
                  </div>
                  {runResult.metrics && (
                    <div className="summary-strip">
                      <span className="summary-metric">{t("dashboard.kpiCompletion")}: <strong>{pct(runResult.metrics.route_completion_pct, 1)}</strong></span>
                      <span className="summary-metric">Collisions: <strong>{num(runResult.metrics.collision_count, 0)}</strong></span>
                      <span className="summary-metric">Lane violations: <strong>{num(runResult.metrics.lane_violation_count, 0)}</strong></span>
                      <span className="summary-metric">{t("dashboard.kpiEmergencies")}: <strong>{num(runResult.metrics.emergency_stop_events, 0)}</strong></span>
                      <span className="summary-metric">{t("dashboard.kpiLatency")}: <strong>{num(runResult.metrics.inference_latency_ms, 2)} ms</strong></span>
                    </div>
                  )}
                  <Link className="link" to={`/test-reports?run=${runResult.run_id}`}>{t("scenarios.runDetail")}</Link>
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}