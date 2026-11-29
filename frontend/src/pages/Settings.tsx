import { useCallback, useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { bytes, num, shortTime } from "../lib/format";
import type { SimulatorInfo, SystemStatus } from "../types";
import { useI18n, type Lang } from "../i18n";
import { Badge, ErrorBanner, Field, KeyValue, PageHeader, Panel, Spinner } from "../components/ui";

const JSON_KEYS = ["simulation", "sensors", "logging", "safety"] as const;
type JsonKey = (typeof JSON_KEYS)[number];

export function SettingsPage() {
  const { t, setLang } = useI18n();
  const [system, setSystem] = useState<SystemStatus | null>(null);
  const [simulators, setSimulators] = useState<SimulatorInfo[]>([]);
  const [defaultSimulator, setDefaultSimulator] = useState("local");
  const [language, setLanguage] = useState<Lang>("en");
  const [jsonText, setJsonText] = useState<Record<JsonKey, string>>({
    simulation: "{}",
    sensors: "{}",
    logging: "{}",
    safety: "{}",
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [settingsData, statusData, simulatorData] = await Promise.all([
        api.settings(),
        api.systemStatus(),
        api.simulators(),
      ]);
      setSystem(statusData);
      setSimulators(simulatorData);
      const entries = settingsData.settings;
      const simulator = entries.default_simulator?.value;
      if (typeof simulator === "string") setDefaultSimulator(simulator);
      const lang = entries.default_language?.value;
      if (lang === "en" || lang === "vi") setLanguage(lang);
      const nextJson = {} as Record<JsonKey, string>;
      JSON_KEYS.forEach((key) => {
        nextJson[key] = JSON.stringify(entries[key]?.value ?? {}, null, 2);
      });
      setJsonText(nextJson);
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

  const save = async () => {
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const payload: Record<string, unknown> = {
        default_simulator: defaultSimulator,
        default_language: language,
      };
      for (const key of JSON_KEYS) {
        try {
          payload[key] = JSON.parse(jsonText[key]);
        } catch {
          throw new Error(`${key}: invalid JSON`);
        }
      }
      await api.updateSettings(payload);
      setLang(language);
      setNotice(t("settings.saved"));
      await load();
    } catch (err) {
      setError(`${t("errors.save")} ${errorMessage(err)}`);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="page">
      <PageHeader
        title={t("settings.title")}
        subtitle={t("settings.subtitle")}
        actions={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => void load()}>{t("common.refresh")}</button>
            <button type="button" className="btn btn-primary" disabled={saving} onClick={() => void save()}>
              {saving ? t("common.loading") : t("common.save")}
            </button>
          </>
        }
      />

      {error && <ErrorBanner message={error} />}
      {notice && <div className="notice-strip ok"><Badge tone="green">{notice}</Badge></div>}
      {loading && !system && <Spinner label={t("common.loading")} />}

      <div className="grid grid-2">
        <Panel title={t("settings.defaults")} subtitle="stored in the local SQLite database">
          <div className="stack">
            <Field label={t("settings.simulator")}>
              <select className="input" value={defaultSimulator} onChange={(event) => setDefaultSimulator(event.target.value)}>
                <option value="local">local (deterministic 2D simulator)</option>
                <option value="carla">carla (optional backend)</option>
                <option value="sumo">sumo (optional backend)</option>
              </select>
            </Field>
            <Field label={t("settings.language")}>
              <select className="input" value={language} onChange={(event) => setLanguage(event.target.value as Lang)}>
                <option value="en">English</option>
                <option value="vi">Tiếng Việt</option>
              </select>
            </Field>
            {JSON_KEYS.map((key) => (
              <Field key={key} label={t(`settings.${key}`)} hint={`settings.${key} · JSON`}>
                <textarea
                  className="input mono"
                  rows={key === "simulation" ? 4 : 4}
                  value={jsonText[key]}
                  onChange={(event) => setJsonText((prev) => ({ ...prev, [key]: event.target.value }))}
                />
              </Field>
            ))}
            <p className="form-note">
              Simulator, sensor, logging and safety dictionaries are replaced atomically. Invalid JSON is rejected
              before the request is sent.
            </p>
          </div>
        </Panel>

        <div className="stack">
          <Panel title={t("settings.simulators")}>
            <div className="simulator-list">
              {simulators.map((simulator) => (
                <div className="simulator-row" key={simulator.id}>
                  <div>
                    <strong>{simulator.name}</strong>
                    <span className="mono muted small">{simulator.id} · {simulator.backend}</span>
                  </div>
                  <Badge tone={simulator.available ? "green" : "muted"}>
                    {simulator.available ? "available" : "unavailable"}
                  </Badge>
                  <span className="muted small">{simulator.reason ?? simulator.notes}</span>
                  <Badge tone={simulator.real_vehicle_control ? "red" : "blue"}>
                    {simulator.real_vehicle_control ? "REAL CONTROL" : "simulation only"}
                  </Badge>
                </div>
              ))}
            </div>
          </Panel>

          {system && (
            <>
              <Panel title={t("settings.system")} subtitle={system.timestamp}>
                <KeyValue
                  columns={2}
                  items={[
                    { label: t("settings.backend"), value: `${system.backend.status} · v${system.backend.version}` },
                    { label: "uptime", value: `${num(system.backend.uptime_s / 60, 1)} min` },
                    { label: t("settings.platform"), value: system.resources.platform },
                    { label: "python", value: system.resources.python },
                    { label: t("settings.cpu"), value: system.resources.cpu_count },
                    { label: t("settings.memory"), value: system.resources.memory.available_mb ? `${Math.round(system.resources.memory.available_mb / 1024)} GB free` : "—" },
                    { label: t("settings.disk"), value: system.resources.disk_free_gb !== null ? `${system.resources.disk_free_gb} GB free` : "—" },
                    { label: t("settings.gpu"), value: system.resources.gpu.cuda_available ? system.resources.gpu.device : "CPU only" },
                  ]}
                />
              </Panel>

              <Panel title={t("settings.db")} subtitle={system.database.path}>
                <KeyValue
                  columns={2}
                  items={[
                    { label: "engine", value: system.database.engine },
                    { label: "size", value: bytes(system.database.size_bytes) },
                    { label: "runs", value: system.database.runs },
                    { label: "completed", value: system.database.completed_runs },
                    { label: "scenarios", value: system.database.scenarios },
                    { label: "profiles", value: system.database.vehicle_profiles },
                    { label: "safety events", value: system.database.safety_events },
                    { label: "reports", value: system.database.test_reports },
                    { label: "models", value: system.database.models },
                    { label: "sessions", value: system.database.sessions },
                    { label: "last update", value: shortTime(system.timestamp) },
                    { label: "session", value: system.session.status },
                  ]}
                />
              </Panel>

              <Panel title={t("settings.safetyBoundary")}>
                <p className="boundary-copy">{system.safety_boundary}</p>
                <div className="tag-row">
                  <Badge tone="cyan">no CAN / OBD-II / ECU</Badge>
                  <Badge tone="cyan">no real-vehicle actuators</Badge>
                  <Badge tone="cyan">no ROS 2 control bridge</Badge>
                  <Badge tone="amber">simulator ≠ real-world safety proof</Badge>
                </div>
              </Panel>
            </>
          )}
        </div>
      </div>
    </div>
  );
}