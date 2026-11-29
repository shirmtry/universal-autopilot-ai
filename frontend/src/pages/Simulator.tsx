import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, errorMessage } from "../lib/api";
import { clockTime, num, pct, titleCase } from "../lib/format";
import type { AIModel, MapGeometry, ScenarioSummary, VehicleProfile } from "../types";
import { useI18n } from "../i18n";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  Field,
  OutcomeBadge,
  PageHeader,
  Panel,
  ProgressBar,
  SeverityBadge,
  StatusBadge,
  Toggle,
} from "../components/ui";
import { LineChart } from "../components/Charts";
import { SimulationCanvas } from "../components/SimulationCanvas";
import { useTelemetryContext } from "../hooks/telemetryContext";

const SIGNAL_TONE: Record<string, string> = { green: "green", yellow: "amber", red: "red" } as const;

export function SimulatorPage() {
  const { t } = useI18n();
  const { session, frame, connected, refresh, history, safetyFeed } = useTelemetryContext();
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [profiles, setProfiles] = useState<VehicleProfile[]>([]);
  const [models, setModels] = useState<AIModel[]>([]);
  const [scenarioId, setScenarioId] = useState("");
  const [profileId, setProfileId] = useState("");
  const [modelId, setModelId] = useState("model_stack_baseline_v1");
  const [seed, setSeed] = useState("");
  const [perceptionMode, setPerceptionMode] = useState("");
  const [realTime, setRealTime] = useState(true);
  const [timeLimit, setTimeLimit] = useState("");
  const [weatherEnabled, setWeatherEnabled] = useState(false);
  const [weatherCondition, setWeatherCondition] = useState("rain");
  const [visibility, setVisibility] = useState("0.6");
  const [friction, setFriction] = useState("0.6");
  const [map, setMap] = useState<MapGeometry | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"start" | "pause" | "resume" | "stop" | "reset" | null>(null);
  const [loadingForm, setLoadingForm] = useState(true);

  const selectedScenario = useMemo(
    () => scenarios.find((item) => item.scenario_id === scenarioId) ?? null,
    [scenarios, scenarioId],
  );
  const selectedProfile = useMemo(
    () => profiles.find((item) => item.id === profileId) ?? null,
    [profiles, profileId],
  );
  const activeMapId = session?.map_id ?? selectedScenario?.map_id ?? null;

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [scenarioList, profileList, modelList] = await Promise.all([
          api.scenarios(),
          api.vehicles(),
          api.models(),
        ]);
        if (cancelled) return;
        setScenarios(scenarioList);
        setProfiles(profileList);
        setModels(modelList);
        const first = scenarioList[0];
        if (first) {
          setScenarioId(first.scenario_id);
          setProfileId(first.vehicle_profile);
        }
        const preferredModel =
          modelList.find((model) => model.id === "model_stack_baseline_v1") ?? modelList[0];
        if (preferredModel) setModelId(preferredModel.id);
        setLoadingForm(false);
      } catch (err) {
        if (!cancelled) {
          setError(errorMessage(err));
          setLoadingForm(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!activeMapId) return;
    let cancelled = false;
    api
      .world(activeMapId)
      .then((geometry) => {
        if (!cancelled) setMap(geometry);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [activeMapId]);

  const chooseScenario = (id: string) => {
    setScenarioId(id);
    const scenario = scenarios.find((item) => item.scenario_id === id);
    if (scenario) setProfileId(scenario.vehicle_profile);
  };

  const start = async () => {
    if (!scenarioId) return;
    setBusy("start");
    setError(null);
    try {
      await api.startSimulation({
        scenario_id: scenarioId,
        profile_id: profileId || null,
        model_id: modelId,
        seed: seed.trim() === "" ? null : Number(seed),
        perception_mode: perceptionMode === "" ? null : (perceptionMode as "ground_truth" | "demo_perception"),
        real_time: realTime,
        time_limit: timeLimit.trim() === "" ? null : Number(timeLimit),
        weather: weatherEnabled
          ? {
              condition: weatherCondition,
              visibility: Number(visibility),
              friction: Number(friction),
            }
          : null,
      });
      await refresh();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        await refresh();
        setError(`${errorMessage(err)} ${t("common.stop")} / ${t("common.reset")} → ${t("common.start")}.`);
      } else {
        setError(`${t("errors.start")} ${errorMessage(err)}`);
      }
    } finally {
      setBusy(null);
    }
  };

  const control = async (action: "pause" | "resume" | "stop" | "reset") => {
    if (!session?.session_id) return;
    setBusy(action);
    setError(null);
    try {
      if (action === "pause") await api.pauseSimulation(session.session_id);
      if (action === "resume") await api.resumeSimulation(session.session_id);
      if (action === "stop") await api.stopSimulation(session.session_id);
      if (action === "reset") await api.resetSimulation(session.session_id);
      await refresh();
    } catch (err) {
      setError(`${t("errors.control")} ${errorMessage(err)}`);
    } finally {
      setBusy(null);
    }
  };

  const status = session?.status ?? "idle";
  const active = status === "running" || status === "paused";
  const speedSeries = history.map((sample) => sample.speed_kmh);
  const targetSeries = history.map((sample) => sample.target_kmh);
  const latencyValues = history.map((sample) => sample.latency_ms).filter((value) => Number.isFinite(value));
  const summaryMetrics = session?.summary?.metrics;
  const plan = frame?.planning;
  const controlState = frame?.control;
  const perception = frame?.perception;
  const prediction = frame?.prediction;

  return (
    <div className="page">
      <PageHeader
        title={t("simulator.title")}
        subtitle={t("simulator.subtitle")}
        actions={
          <>
            <span className={`ws-pill ${connected ? "ws-on" : "ws-off"}`}>
              <span className="ws-dot" />
              {connected ? t("topbar.connected") : t("topbar.disconnected")}
            </span>
            <StatusBadge status={status} />
          </>
        }
      />

      {error && <ErrorBanner message={error} onRetry={() => void refresh()} />}

      <div className="sim-layout">
        <div className="sim-main">
          <Panel
            title={t("simulator.liveView")}
            subtitle={
              session
                ? `${session.scenario_name ?? session.scenario_id} · ${session.map_id ?? "—"} · seed ${session.seed}`
                : t("simulator.noSessionHint")
            }
            actions={
              <div className="legend-inline">
                <span><i className="lg-ego" />{t("simulator.legendEgo")}</span>
                <span><i className="lg-actor" />{t("simulator.legendActor")}</span>
                <span><i className="lg-track" />{t("simulator.legendTrack")}</span>
                <span><i className="lg-route" />{t("simulator.legendRoute")}</span>
                <span><i className="lg-conflict" />{t("simulator.legendConflict")}</span>
              </div>
            }
            className="viewport-panel"
          >
            <SimulationCanvas frame={frame} map={map} egoSize={selectedProfile
              ? { length: selectedProfile.dimensions.length, width: selectedProfile.dimensions.width }
              : undefined} emptyLabel={t("simulator.noSession")} />
            <div className="viewport-stats">
              <div className="vstat">
                <span>{t("simulator.speed")}</span>
                <strong>{num(frame?.ego?.speed_kmh, 1)} <em>km/h</em></strong>
              </div>
              <div className="vstat">
                <span>{t("simulator.targetSpeed")}</span>
                <strong>{num(plan?.target_speed_kmh, 1)} <em>km/h</em></strong>
              </div>
              <div className="vstat">
                <span>{t("simulator.aiLatency")}</span>
                <strong>{num(frame?.ai_latency_ms, 2)} <em>ms</em></strong>
              </div>
              <div className="vstat">
                <span>{t("simulator.conflicts")}</span>
                <strong>{prediction?.conflicts.length ?? 0} <em>{t("simulator.maxRisk")} {pct((prediction?.max_risk ?? 0) * 100, 0)}</em></strong>
              </div>
              <div className="vstat">
                <span>{t("simulator.simTime")}</span>
                <strong>{clockTime(frame?.sim_time ?? session?.sim_time)}</strong>
              </div>
            </div>
          </Panel>

          {active && (
            <div className="control-strip">
              <div className="control-actions">
                {status === "running" && (
                  <button type="button" className="btn btn-warn" disabled={busy !== null} onClick={() => void control("pause")}>
                    {t("common.pause")}
                  </button>
                )}
                {status === "paused" && (
                  <button type="button" className="btn btn-primary" disabled={busy !== null} onClick={() => void control("resume")}>
                    {t("common.resume")}
                  </button>
                )}
                <button type="button" className="btn btn-danger" disabled={busy !== null} onClick={() => void control("stop")}>
                  {t("common.stop")}
                </button>
                <button type="button" className="btn btn-ghost" disabled={busy !== null} onClick={() => void control("reset")}>
                  {t("common.reset")}
                </button>
                {session?.run_id && (
                  <Link className="btn btn-ghost" to={`/test-reports?run=${session.run_id}`}>
                    {t("simulator.openReports")}
                  </Link>
                )}
              </div>
              <div className="control-bars">
                <span className="bar-mini">
                  <label>{t("simulator.throttle")}</label>
                  <ProgressBar value={(controlState?.throttle ?? 0) * 100} tone="green" />
                  <em>{pct((controlState?.throttle ?? 0) * 100, 0)}</em>
                </span>
                <span className="bar-mini">
                  <label>{t("simulator.brake")}</label>
                  <ProgressBar value={(controlState?.brake ?? 0) * 100} tone="red" />
                  <em>{pct((controlState?.brake ?? 0) * 100, 0)}</em>
                </span>
                <span className="bar-mini">
                  <label>{t("simulator.steer")}</label>
                  <ProgressBar value={Math.abs(controlState?.steer_deg ?? 0)} max={35} tone="cyan" />
                  <em>{num(controlState?.steer_deg, 1)}°</em>
                </span>
              </div>
            </div>
          )}

          <div className="grid grid-2">
            <Panel title={t("simulator.telemetry")} subtitle="closed-loop speed and planner target">
              <LineChart
                series={[
                  { name: "speed", color: "#22d3ee", values: speedSeries },
                  { name: "target", color: "#818cf8", values: targetSeries },
                ]}
                unit="km/h"
                fill
              />
              <div className="mini-legend">
                <span><i style={{ background: "#22d3ee" }} />{t("simulator.speed")}</span>
                <span><i style={{ background: "#818cf8" }} />{t("simulator.targetSpeed")}</span>
              </div>
            </Panel>
            <Panel title={t("simulator.aiLatency")} subtitle={`${latencyValues.length} samples`}>
              <LineChart series={[{ name: "latency", color: "#a78bfa", values: latencyValues }]} unit="ms" digits={2} />
            </Panel>
          </div>

          {session?.summary && (
            <Panel title={t("simulator.sessionSummary")} subtitle={session.summary.done_reason ?? undefined}>
              <div className="summary-strip">
                <OutcomeBadge success={session.summary.success} outcome={session.summary.outcome} />
                <Badge tone="muted">{titleCase(session.summary.done_reason ?? "—")}</Badge>
                {summaryMetrics && (
                  <>
                    <span className="summary-metric">{t("dashboard.kpiCompletion")}: <strong>{pct(summaryMetrics.route_completion_pct, 1)}</strong></span>
                    <span className="summary-metric">Collisions: <strong>{num(summaryMetrics.collision_count, 0)}</strong></span>
                    <span className="summary-metric">Lane violations: <strong>{num(summaryMetrics.lane_violation_count, 0)}</strong></span>
                    <span className="summary-metric">{t("dashboard.kpiEmergencies")}: <strong>{num(summaryMetrics.emergency_stop_events, 0)}</strong></span>
                    <span className="summary-metric">{t("dashboard.kpiLatency")}: <strong>{num(summaryMetrics.inference_latency_ms, 2)} ms</strong></span>
                  </>
                )}
              </div>
            </Panel>
          )}
        </div>

        <aside className="sim-rail">
          <Panel title={t("simulator.setup")} subtitle={active ? t("simulator.running") : t("simulator.idle")}>
            {loadingForm ? (
              <span className="muted">{t("common.loading")}</span>
            ) : (
              <div className="stack">
                <Field label={t("simulator.scenario")}>
                  <select className="input" value={scenarioId} onChange={(event) => chooseScenario(event.target.value)}>
                    {scenarios.map((scenario) => (
                      <option key={scenario.scenario_id} value={scenario.scenario_id}>
                        [{scenario.difficulty}] {scenario.scenario_name}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label={t("simulator.profile")}>
                  <select className="input" value={profileId} onChange={(event) => setProfileId(event.target.value)}>
                    {profiles.map((profile) => (
                      <option key={profile.id} value={profile.id}>
                        {profile.name}{profile.is_builtin ? "" : " · custom"}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label={t("simulator.model")}>
                  <select className="input" value={modelId} onChange={(event) => setModelId(event.target.value)}>
                    {models.map((model) => (
                      <option key={model.id} value={model.id}>{model.name}</option>
                    ))}
                  </select>
                </Field>
                <div className="form-grid form-grid-2">
                  <Field label={t("simulator.seed")} hint={t("simulator.seedHint")}>
                    <input className="input" value={seed} inputMode="numeric" placeholder="scenario"
                      onChange={(event) => setSeed(event.target.value.replace(/[^0-9]/g, ""))} />
                  </Field>
                  <Field label={t("simulator.perceptionMode")}>
                    <select className="input" value={perceptionMode} onChange={(event) => setPerceptionMode(event.target.value)}>
                      <option value="">scenario default</option>
                      <option value="ground_truth">ground truth</option>
                      <option value="demo_perception">demo perception</option>
                    </select>
                  </Field>
                </div>
                <Toggle checked={realTime} onChange={setRealTime} label={t("simulator.realTime")} hint={t("simulator.realTimeHint")} />
                <details className="advanced">
                  <summary>{t("scenarios.overrides")}</summary>
                  <div className="stack">
                    <Field label={t("scenarios.timeLimit")} hint={t("scenarios.overrideHint")}>
                      <input className="input" value={timeLimit} inputMode="numeric" placeholder="scenario default"
                        onChange={(event) => setTimeLimit(event.target.value.replace(/[^0-9.]/g, ""))} />
                    </Field>
                    <Toggle checked={weatherEnabled} onChange={setWeatherEnabled} label={t("simulator.weatherPanel")} />
                    {weatherEnabled && (
                      <div className="form-grid form-grid-2">
                        <Field label={t("simulator.weatherPanel")}>
                          <select className="input" value={weatherCondition} onChange={(event) => setWeatherCondition(event.target.value)}>
                            <option value="clear">clear</option>
                            <option value="rain">rain</option>
                            <option value="fog">fog</option>
                            <option value="night">night</option>
                            <option value="snow">snow</option>
                          </select>
                        </Field>
                        <Field label="friction (0.1–1)">
                          <input className="input" value={friction} inputMode="decimal"
                            onChange={(event) => setFriction(event.target.value.replace(/[^0-9.]/g, ""))} />
                        </Field>
                        <Field label="visibility (0–1)" wide>
                          <input className="input" value={visibility} inputMode="decimal"
                            onChange={(event) => setVisibility(event.target.value.replace(/[^0-9.]/g, ""))} />
                        </Field>
                      </div>
                    )}
                  </div>
                </details>
                <button type="button" className="btn btn-primary btn-block" disabled={!scenarioId || active || busy !== null}
                  onClick={() => void start()}>
                  {busy === "start" ? t("common.loading") : t("simulator.start")}
                </button>
                {active && <p className="form-note">{t("simulator.running")} — {t("common.stop")} / {t("common.reset")} → {t("simulator.start")}.</p>}
              </div>
            )}
          </Panel>

          <Panel title={t("simulator.safety")} subtitle={frame?.safety?.latched_reason ?? undefined}>
            {!frame ? (
              <EmptyState title={t("simulator.noSession")} />
            ) : (
              <div className="stack">
                <div className="safety-state">
                  <span className={`safety-orb ${frame.safety.emergency_active ? "danger" : "ok"}`} />
                  <div>
                    <strong>{frame.safety.emergency_active ? "EMERGENCY STOP" : "Safety monitor nominal"}</strong>
                    <span>
                      {frame.safety.events.length > 0
                        ? `${frame.safety.events.length} new event(s) this tick`
                        : t("simulator.noEvents")}
                    </span>
                  </div>
                </div>
                <div className="event-feed">
                  {safetyFeed.length === 0 && <span className="muted">{t("simulator.noEvents")}</span>}
                  {[...safetyFeed].reverse().slice(0, 8).map((event) => (
                    <div className="event-row" key={event.key}>
                      <span className="mono muted">{num(event.t, 1)}s</span>
                      <SeverityBadge severity={event.severity} />
                      <span className="event-rule">{event.rule}</span>
                      <span className="event-msg">{event.message}</span>
                    </div>
                  ))}
                </div>
                <div className="collision-note">
                  {frame.collision.length > 0
                    ? <Badge tone="red">{frame.collision.length} collision(s) this tick</Badge>
                    : <Badge tone="green">No collisions this tick</Badge>}
                </div>
              </div>
            )}
          </Panel>

          <Panel title={t("simulator.perceptionPanel")} subtitle={perception?.accuracy_claim}>
            {!frame || !perception ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="stack">
                <div className="tag-row">
                  <Badge tone={perception.is_ground_truth ? "blue" : "amber"}>
                    {perception.is_ground_truth ? "ground truth" : "demo perception"}
                  </Badge>
                  <Badge tone={perception.available ? "green" : "red"}>
                    {perception.available ? t("ailab.available") : "unavailable"}
                  </Badge>
                  {perception.degraded && <Badge tone="amber">{t("ailab.degraded")}</Badge>}
                </div>
                <div className="metric-row">
                  <span>{t("simulator.tracks")}: <strong>{perception.track_count}</strong></span>
                  <span>{t("simulator.effectiveRange")}: <strong>{num(perception.effective_range_m, 0)} m</strong></span>
                  <span>signs: <strong>{perception.signs.length}</strong></span>
                </div>
                <div className="table-wrap slim">
                  <table className="table compact">
                    <thead>
                      <tr><th>Track</th><th>Kind</th><th className="num">Speed</th></tr>
                    </thead>
                    <tbody>
                      {perception.tracks.slice(0, 6).map((track) => (
                        <tr key={track.track_id}>
                          <td className="mono">{track.track_id}</td>
                          <td>{track.kind}</td>
                          <td className="num">{num(track.speed_kmh ?? (track.speed_mps ?? 0) * 3.6, 1)} km/h</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {perception.tracks.length === 0 && <span className="muted">{t("common.none")}</span>}
                </div>
              </div>
            )}
          </Panel>

          <Panel title={t("simulator.predictionPanel")} subtitle={prediction ? `${prediction.method} · ${prediction.horizon_s}s horizon` : undefined}>
            {!prediction ? (
              <span className="muted">{t("common.none")}</span>
            ) : prediction.conflicts.length === 0 ? (
              <span className="muted">No predicted conflicts within horizon.</span>
            ) : (
              <div className="table-wrap slim">
                <table className="table compact">
                  <thead>
                    <tr><th>Track</th><th className="num">Min dist</th><th className="num">TTC</th><th className="num">Risk</th></tr>
                  </thead>
                  <tbody>
                    {prediction.conflicts.map((conflict) => (
                      <tr key={conflict.track_id}>
                        <td className="mono">{conflict.track_id} <em className="muted">{conflict.kind}</em></td>
                        <td className="num">{num(conflict.min_distance_m, 2)} m</td>
                        <td className="num">{conflict.ttc_s !== null ? `${num(conflict.ttc_s, 1)} s` : "—"}</td>
                        <td className="num">
                          <Badge tone={conflict.risk >= 0.6 ? "red" : "amber"}>{pct(conflict.risk * 100, 0)}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {prediction && (
              <div className="metric-row">
                <span>{t("simulator.maxRisk")}: <strong>{pct(prediction.max_risk * 100, 0)}</strong></span>
                <span><Badge tone={prediction.unsafe ? "red" : "green"}>{prediction.unsafe ? "unsafe" : "nominal"}</Badge></span>
              </div>
            )}
          </Panel>

          <Panel title={t("simulator.planningPanel")}>
            {!plan ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="stack">
                <div className="metric-row">
                  <span>{t("simulator.targetSpeed")}: <strong>{num(plan.target_speed_kmh, 1)} km/h</strong></span>
                  <span>{t("simulator.planReason")}: <Badge tone="cyan">{plan.reason}</Badge></span>
                </div>
                <div className="kv-inline">
                  <span>{t("simulator.controlMode")}: <strong>{controlState?.mode ?? "—"}</strong></span>
                  <span>{t("simulator.steer")}: <strong>{num(controlState?.steer_deg, 1)}°</strong></span>
                  <span>speed error: <strong>{num(controlState?.speed_error_mps, 2)} m/s</strong></span>
                </div>
              </div>
            )}
          </Panel>

          <Panel title={t("simulator.signalsPanel")}>
            {!frame || frame.signals.length === 0 ? (
              <span className="muted">No signalised lanes on this map.</span>
            ) : (
              <div className="signal-list">
                {frame.signals.map((signal) => (
                  <div className="signal-row" key={signal.id}>
                    <span className={`signal-dot signal-${signal.state.toLowerCase()}`} />
                    <span className="mono">{signal.id}</span>
                    <Badge tone={(SIGNAL_TONE[signal.state.toLowerCase()] ?? "muted") as "green" | "amber" | "red" | "muted"}>
                      {signal.state}
                    </Badge>
                    <span className="muted">{num(signal.remaining_s, 1)} s</span>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          <Panel title={t("simulator.sensorPanel")}>
            {!frame ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="sensor-list">
                {Object.entries(frame.sensor_health).map(([name, health]) => (
                  <div className="sensor-row" key={name}>
                    <span className={`sensor-dot ${health.healthy ? "ok" : "bad"}`} />
                    <span className="sensor-name">{name}</span>
                    <span className="muted">{health.enabled ? "enabled" : "disabled"}</span>
                    <Badge tone={health.healthy ? "green" : "red"}>
                      {health.healthy ? "healthy" : health.failure ?? "failed"}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          <Panel title={t("simulator.weatherPanel")}>
            {!frame ? (
              <span className="muted">{t("common.none")}</span>
            ) : (
              <div className="kv-inline">
                <span>condition: <strong>{String(frame.weather.condition ?? "—")}</strong></span>
                <span>visibility: <strong>{num(Number(frame.weather.visibility ?? 0), 2)}</strong></span>
                <span>friction: <strong>{num(Number(frame.weather.friction ?? 0), 2)}</strong></span>
              </div>
            )}
          </Panel>
        </aside>
      </div>
    </div>
  );
}