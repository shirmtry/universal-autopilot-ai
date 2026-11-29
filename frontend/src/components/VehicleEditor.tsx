import { useEffect, useState } from "react";
import { useI18n } from "../i18n";
import { api, errorMessage } from "../lib/api";
import type { VehicleProfile } from "../types";
import { Field, Modal, Toggle } from "./ui";

interface SensorForm {
  enabled: boolean;
  range_m: number;
  fov_deg: number;
}

interface FormState {
  id: string;
  name: string;
  category: string;
  description: string;
  length: number;
  width: number;
  height: number;
  mass_kg: number;
  wheelbase_m: number;
  max_speed_kmh: number;
  max_angle_deg: number;
  max_rate_deg_s: number;
  max_decel_mps2: number;
  emergency_decel_mps2: number;
  max_accel_mps2: number;
  max_lateral_accel_mps2: number;
  drag_coefficient: number;
  rolling_resistance: number;
  steer_gain: number;
  camera: SensorForm;
  lidar: SensorForm;
  radar: SensorForm;
}

const EMPTY: FormState = {
  id: "",
  name: "",
  category: "sedan",
  description: "",
  length: 4.6,
  width: 1.85,
  height: 1.45,
  mass_kg: 1500,
  wheelbase_m: 2.7,
  max_speed_kmh: 180,
  max_angle_deg: 35,
  max_rate_deg_s: 90,
  max_decel_mps2: 8.0,
  emergency_decel_mps2: 9.0,
  max_accel_mps2: 3.0,
  max_lateral_accel_mps2: 7.5,
  drag_coefficient: 0.3,
  rolling_resistance: 0.012,
  steer_gain: 1.0,
  camera: { enabled: true, range_m: 90, fov_deg: 100 },
  lidar: { enabled: true, range_m: 60, fov_deg: 360 },
  radar: { enabled: false, range_m: 120, fov_deg: 30 },
};

function fromProfile(profile: VehicleProfile): FormState {
  const sensor = (key: string, fallback: SensorForm): SensorForm => {
    const value = profile.sensors?.[key] as { enabled?: boolean; range_m?: number; fov_deg?: number } | undefined;
    return {
      enabled: Boolean(value?.enabled),
      range_m: Number(value?.range_m ?? fallback.range_m),
      fov_deg: Number(value?.fov_deg ?? fallback.fov_deg),
    };
  };
  return {
    id: profile.id,
    name: profile.name,
    category: profile.category,
    description: profile.description ?? "",
    length: profile.dimensions.length,
    width: profile.dimensions.width,
    height: profile.dimensions.height,
    mass_kg: profile.mass_kg,
    wheelbase_m: profile.wheelbase_m,
    max_speed_kmh: profile.max_speed_kmh,
    max_angle_deg: profile.steering.max_angle_deg,
    max_rate_deg_s: profile.steering.max_rate_deg_s,
    max_decel_mps2: profile.braking.max_decel_mps2,
    emergency_decel_mps2: profile.braking.emergency_decel_mps2,
    max_accel_mps2: profile.acceleration.max_accel_mps2,
    max_lateral_accel_mps2: profile.dynamics.max_lateral_accel_mps2,
    drag_coefficient: profile.dynamics.drag_coefficient,
    rolling_resistance: profile.dynamics.rolling_resistance,
    steer_gain: profile.dynamics.steer_gain,
    camera: sensor("camera", EMPTY.camera),
    lidar: sensor("lidar", EMPTY.lidar),
    radar: sensor("radar", EMPTY.radar),
  };
}

function toPayload(form: FormState): Record<string, unknown> {
  return {
    id: form.id.trim(),
    name: form.name.trim(),
    category: form.category.trim(),
    description: form.description,
    dimensions: { length: form.length, width: form.width, height: form.height },
    mass_kg: form.mass_kg,
    wheelbase_m: form.wheelbase_m,
    max_speed_kmh: form.max_speed_kmh,
    steering: { max_angle_deg: form.max_angle_deg, max_rate_deg_s: form.max_rate_deg_s },
    braking: { max_decel_mps2: form.max_decel_mps2, emergency_decel_mps2: form.emergency_decel_mps2 },
    acceleration: { max_accel_mps2: form.max_accel_mps2 },
    dynamics: {
      max_lateral_accel_mps2: form.max_lateral_accel_mps2,
      drag_coefficient: form.drag_coefficient,
      rolling_resistance: form.rolling_resistance,
      steer_gain: form.steer_gain,
    },
    sensors: {
      camera: { enabled: form.camera.enabled, range_m: form.camera.range_m, fov_deg: form.camera.fov_deg },
      lidar: { enabled: form.lidar.enabled, range_m: form.lidar.range_m, fov_deg: form.lidar.fov_deg },
      radar: { enabled: form.radar.enabled, range_m: form.radar.range_m, fov_deg: form.radar.fov_deg },
    },
  };
}

function NumberInput({
  value,
  onChange,
  step = "0.1",
  min,
}: {
  value: number;
  onChange: (value: number) => void;
  step?: string;
  min?: number;
}) {
  return (
    <input
      type="number"
      className="input"
      value={Number.isFinite(value) ? value : 0}
      step={step}
      min={min}
      onChange={(event) => onChange(Number(event.target.value))}
    />
  );
}

export function VehicleEditor({
  open,
  initial,
  onClose,
  onSaved,
}: {
  open: boolean;
  initial: VehicleProfile | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useI18n();
  const [form, setForm] = useState<FormState>(EMPTY);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const editing = Boolean(initial);

  useEffect(() => {
    if (!open) return;
    setForm(initial ? fromProfile(initial) : { ...EMPTY });
    setError(null);
    setSaving(false);
  }, [open, initial]);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }));
  const setSensor = (key: "camera" | "lidar" | "radar", patch: Partial<SensorForm>) =>
    setForm((prev) => ({ ...prev, [key]: { ...prev[key], ...patch } }));

  const submit = async () => {
    setSaving(true);
    setError(null);
    try {
      if (editing && initial) await api.updateVehicle(initial.id, toPayload(form));
      else await api.createVehicle(toPayload(form));
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      title={editing ? t("vehicles.edit") : t("vehicles.new")}
      subtitle={t("vehicles.formNote")}
      onClose={onClose}
      wide
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={saving}>
            {t("common.cancel")}
          </button>
          <button type="button" className="btn btn-primary" onClick={submit} disabled={saving}>
            {saving ? t("common.loading") : t("common.save")}
          </button>
        </>
      }
    >
      <div className="form-section">
        <h3>{t("common.details")}</h3>
        <div className="form-grid">
          <Field label="ID">
            <input className="input" value={form.id} disabled={editing} placeholder="veh_custom_01"
              onChange={(event) => set("id", event.target.value)} />
          </Field>
          <Field label={t("common.name")}>
            <input className="input" value={form.name} placeholder="Custom research platform"
              onChange={(event) => set("name", event.target.value)} />
          </Field>
          <Field label={t("common.category")}>
            <input className="input" value={form.category}
              onChange={(event) => set("category", event.target.value)} />
          </Field>
          <Field label={t("common.description")} wide>
            <textarea className="input" rows={2} value={form.description}
              onChange={(event) => set("description", event.target.value)} />
          </Field>
        </div>
      </div>

      <div className="form-section">
        <h3>{t("vehicles.dimensions")}</h3>
        <div className="form-grid form-grid-3">
          <Field label={`${t("vehicles.length")} (m)`}>
            <NumberInput value={form.length} onChange={(value) => set("length", value)} min={0.5} />
          </Field>
          <Field label={`${t("vehicles.width")} (m)`}>
            <NumberInput value={form.width} onChange={(value) => set("width", value)} min={0.3} />
          </Field>
          <Field label={`${t("vehicles.height")} (m)`}>
            <NumberInput value={form.height} onChange={(value) => set("height", value)} min={0.3} />
          </Field>
          <Field label={`${t("vehicles.mass")} (kg)`}>
            <NumberInput value={form.mass_kg} onChange={(value) => set("mass_kg", value)} step="10" min={50} />
          </Field>
          <Field label={`${t("vehicles.wheelbase")} (m)`}>
            <NumberInput value={form.wheelbase_m} onChange={(value) => set("wheelbase_m", value)} min={0.5} />
          </Field>
          <Field label={`${t("vehicles.maxSpeed")} (km/h)`}>
            <NumberInput value={form.max_speed_kmh} onChange={(value) => set("max_speed_kmh", value)} step="1" min={1} />
          </Field>
        </div>
      </div>

      <div className="form-section">
        <h3>{t("vehicles.steering")} · {t("vehicles.braking")} · {t("vehicles.acceleration")}</h3>
        <div className="form-grid form-grid-3">
          <Field label={`${t("vehicles.maxAngle")} (deg)`}>
            <NumberInput value={form.max_angle_deg} onChange={(value) => set("max_angle_deg", value)} step="1" min={1} />
          </Field>
          <Field label={`${t("vehicles.maxRate")} (deg/s)`}>
            <NumberInput value={form.max_rate_deg_s} onChange={(value) => set("max_rate_deg_s", value)} step="1" min={1} />
          </Field>
          <Field label={`${t("vehicles.maxDecel")} (m/s²)`}>
            <NumberInput value={form.max_decel_mps2} onChange={(value) => set("max_decel_mps2", value)} min={0.5} />
          </Field>
          <Field label={`${t("vehicles.emergencyDecel")} (m/s²)`}>
            <NumberInput value={form.emergency_decel_mps2} onChange={(value) => set("emergency_decel_mps2", value)} min={0.5} />
          </Field>
          <Field label={`${t("vehicles.maxAccel")} (m/s²)`}>
            <NumberInput value={form.max_accel_mps2} onChange={(value) => set("max_accel_mps2", value)} min={0.1} />
          </Field>
          <Field label={`${t("vehicles.lateralAccel")} (m/s²)`}>
            <NumberInput value={form.max_lateral_accel_mps2} onChange={(value) => set("max_lateral_accel_mps2", value)} min={0.5} />
          </Field>
        </div>
      </div>

      <div className="form-section">
        <h3>{t("vehicles.dynamics")}</h3>
        <div className="form-grid form-grid-3">
          <Field label={t("vehicles.drag")}>
            <NumberInput value={form.drag_coefficient} onChange={(value) => set("drag_coefficient", value)} step="0.01" min={0} />
          </Field>
          <Field label={t("vehicles.rolling")}>
            <NumberInput value={form.rolling_resistance} onChange={(value) => set("rolling_resistance", value)} step="0.001" min={0} />
          </Field>
          <Field label={t("vehicles.steerGain")}>
            <NumberInput value={form.steer_gain} onChange={(value) => set("steer_gain", value)} step="0.05" min={0.1} />
          </Field>
        </div>
      </div>

      <div className="form-section">
        <h3>{t("vehicles.sensors")}</h3>
        <div className="sensor-grid">
          {(["camera", "lidar", "radar"] as const).map((key) => (
            <div className="sensor-card" key={key}>
              <Toggle
                checked={form[key].enabled}
                onChange={(enabled) => setSensor(key, { enabled })}
                label={t(`vehicles.${key}`)}
              />
              <Field label={`${t("vehicles.range")} (m)`}>
                <NumberInput value={form[key].range_m} onChange={(range_m) => setSensor(key, { range_m })} step="5" min={1} />
              </Field>
              <Field label={`${t("vehicles.fov")} (deg)`}>
                <NumberInput value={form[key].fov_deg} onChange={(fov_deg) => setSensor(key, { fov_deg })} step="5" min={1} />
              </Field>
            </div>
          ))}
        </div>
      </div>

      {error && <div className="error-banner" role="alert">{error}</div>}
      <p className="form-note">{t("app.boundary")}. No profile can send actuator, CAN, OBD-II or ECU commands.</p>
    </Modal>
  );
}