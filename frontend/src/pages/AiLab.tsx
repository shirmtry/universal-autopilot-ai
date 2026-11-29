import { useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { num, pct, titleCase } from "../lib/format";
import type { AIModel, MetricDefinition } from "../types";
import { useI18n } from "../i18n";
import { Badge, EmptyState, ErrorBanner, KeyValue, PageHeader, Panel, Spinner } from "../components/ui";
import { useTelemetryContext } from "../hooks/telemetryContext";

export function AiLabPage() {
  const { t } = useI18n();
  const { frame } = useTelemetryContext();
  const [models, setModels] = useState<AIModel[]>([]);
  const [definitions, setDefinitions] = useState<MetricDefinition[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [modelList, definitionList] = await Promise.all([api.models(), api.metricDefinitions()]);
        if (cancelled) return;
        setModels(modelList);
        setDefinitions(definitionList);
        setError(null);
      } catch (err) {
        if (!cancelled) setError(errorMessage(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const perception = frame?.perception;
  const prediction = frame?.prediction;
  const planning = frame?.planning;
  const control = frame?.control;

  return (
    <div className="page">
      <PageHeader
        title={t("ailab.title")}
        subtitle={t("ailab.subtitle")}
        actions={<Badge tone="cyan">no CV accuracy claims</Badge>}
      />

      {error && <ErrorBanner message={`${t("errors.load")} ${error}`} />}
      {loading && <Spinner label={t("common.loading")} />}

      <Panel title={t("ailab.models")} subtitle={t("ailab.subtitle")}>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>{t("common.name")}</th>
                <th>{t("ailab.kind")}</th>
                <th>{t("ailab.version")}</th>
                <th>{t("common.status")}</th>
                <th>{t("ailab.validated")}</th>
                <th>{t("common.description")}</th>
              </tr>
            </thead>
            <tbody>
              {models.map((model) => (
                <tr key={model.id}>
                  <td>
                    <strong>{model.name}</strong>
                    <div className="mono muted small">{model.id}</div>
                  </td>
                  <td><Badge tone="blue">{titleCase(model.kind)}</Badge></td>
                  <td className="mono nowrap">{model.version}</td>
                  <td><Badge tone={model.status === "active" ? "green" : "muted"}>{titleCase(model.status)}</Badge></td>
                  <td>
                    <Badge tone={model.validated ? "green" : "amber"}>
                      {model.validated ? t("common.verified") : t("ailab.demo")}
                    </Badge>
                  </td>
                  <td className="muted model-desc">{model.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <div className="grid grid-2">
        <Panel title={t("ailab.live")} subtitle={perception?.accuracy_claim}>
          {!frame || !perception ? (
            <EmptyState title={t("ailab.noSession")} />
          ) : (
            <div className="stack">
              <KeyValue
                columns={2}
                items={[
                  { label: t("ailab.mode"), value: <Badge tone={perception.is_ground_truth ? "blue" : "amber"}>{perception.is_ground_truth ? "ground truth" : "demo perception"}</Badge> },
                  { label: t("ailab.available"), value: perception.available ? t("common.verified") : "no" },
                  { label: t("ailab.degraded"), value: perception.degraded ? "yes" : "no" },
                  { label: t("simulator.tracks"), value: perception.track_count },
                  { label: t("simulator.effectiveRange"), value: `${num(perception.effective_range_m, 1)} m` },
                  { label: "signs detected", value: perception.signs.length },
                ]}
              />
              <div className="accuracy-note">
                {perception.accuracy_claim}
              </div>
              <div className="table-wrap slim">
                <table className="table compact">
                  <thead>
                    <tr><th>Track</th><th>Kind</th><th className="num">x</th><th className="num">y</th><th className="num">Speed</th></tr>
                  </thead>
                  <tbody>
                    {perception.tracks.map((track) => (
                      <tr key={track.track_id}>
                        <td className="mono">{track.track_id}</td>
                        <td>{track.kind}</td>
                        <td className="num">{num(track.x, 1)}</td>
                        <td className="num">{num(track.y, 1)}</td>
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

        <Panel title={t("ailab.prediction")} subtitle={prediction ? `${prediction.method} · horizon ${prediction.horizon_s}s` : undefined}>
          {!prediction ? (
            <EmptyState title={t("ailab.noSession")} />
          ) : (
            <div className="stack">
              <KeyValue
                columns={2}
                items={[
                  { label: t("simulator.maxRisk"), value: pct(prediction.max_risk * 100, 0) },
                  { label: "unsafe", value: prediction.unsafe ? "yes" : "no" },
                  { label: t("simulator.conflicts"), value: prediction.conflicts.length },
                  { label: "ego horizon points", value: prediction.ego_future.length },
                ]}
              />
              {prediction.conflicts.length > 0 ? (
                <div className="table-wrap slim">
                  <table className="table compact">
                    <thead>
                      <tr><th>Track</th><th>Kind</th><th className="num">Min dist</th><th className="num">TTC</th><th className="num">Risk</th><th className="num">Conf.</th></tr>
                    </thead>
                    <tbody>
                      {prediction.conflicts.map((conflict) => (
                        <tr key={conflict.track_id}>
                          <td className="mono">{conflict.track_id}</td>
                          <td>{conflict.kind}</td>
                          <td className="num">{num(conflict.min_distance_m, 2)} m</td>
                          <td className="num">{conflict.ttc_s !== null ? `${num(conflict.ttc_s, 1)} s` : "—"}</td>
                          <td className="num"><Badge tone={conflict.risk >= 0.6 ? "red" : "amber"}>{pct(conflict.risk * 100, 0)}</Badge></td>
                          <td className="num">{num(conflict.confidence, 2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <span className="muted">No conflicts predicted in the current horizon.</span>
              )}
            </div>
          )}
        </Panel>

        <Panel title={t("ailab.plan")}>
          {!planning ? (
            <EmptyState title={t("ailab.noSession")} />
          ) : (
            <div className="stack">
              <KeyValue
                columns={2}
                items={[
                  { label: t("simulator.targetSpeed"), value: `${num(planning.target_speed_kmh, 1)} km/h` },
                  { label: t("simulator.planReason"), value: <Badge tone="cyan">{planning.reason}</Badge> },
                  { label: "target point", value: <code className="mono">{Array.isArray(planning.target_point) ? planning.target_point.map((value) => Number(value).toFixed(1)).join(", ") : "—"}</code> },
                  { label: "hazards", value: planning.hazards?.length ?? 0 },
                ]}
              />
              {planning.hazards && planning.hazards.length > 0 && (
                <div className="hazard-list">
                  {planning.hazards.map((hazard, index) => (
                    <pre className="json-block" key={index}>{JSON.stringify(hazard, null, 2)}</pre>
                  ))}
                </div>
              )}
            </div>
          )}
        </Panel>

        <Panel title={t("ailab.control")}>
          {!control ? (
            <EmptyState title={t("ailab.noSession")} />
          ) : (
            <KeyValue
              columns={2}
              items={[
                { label: "mode", value: <Badge tone={control.emergency ? "red" : "green"}>{control.mode}</Badge> },
                { label: "emergency", value: control.emergency ? "yes" : "no" },
                { label: t("simulator.throttle"), value: pct(control.throttle * 100, 0) },
                { label: t("simulator.brake"), value: pct(control.brake * 100, 0) },
                { label: t("simulator.steer"), value: `${num(control.steer_deg, 1)}°` },
                { label: "speed error", value: `${num(control.speed_error_mps, 2)} m/s` },
              ]}
            />
          )}
        </Panel>

        <Panel title={t("ailab.environment")}>
          {!frame ? (
            <EmptyState title={t("ailab.noSession")} />
          ) : (
            <KeyValue
              columns={2}
              items={[
                { label: "objects", value: frame.environment.object_count },
                { label: "scripted events", value: frame.scripted_events.length },
                { label: "signals", value: frame.signals.length },
                { label: "sensor channels", value: Object.keys(frame.sensor_health).length },
                { label: "sim time", value: `${num(frame.sim_time, 2)} s` },
                { label: "ai latency", value: `${num(frame.ai_latency_ms, 3)} ms` },
              ]}
            />
          )}
        </Panel>

        <Panel title={t("ailab.definitions")} className="span-2">
          <div className="table-wrap">
            <table className="table compact">
              <thead>
                <tr>
                  <th>{t("common.name")}</th>
                  <th>{t("common.formula")}</th>
                  <th>{t("common.unit")}</th>
                  <th>{t("common.period")}</th>
                  <th>{t("common.source")}</th>
                  <th>{t("common.validity")}</th>
                </tr>
              </thead>
              <tbody>
                {definitions.map((definition) => (
                  <tr key={definition.name}>
                    <td><strong>{definition.label}</strong><div className="mono muted small">{definition.name}</div></td>
                    <td className="mono small">{definition.formula}</td>
                    <td>{definition.unit}</td>
                    <td>{definition.period}</td>
                    <td className="muted">{definition.source}</td>
                    <td className="muted small">{definition.validity}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      </div>
    </div>
  );
}