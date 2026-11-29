import { useCallback, useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { num } from "../lib/format";
import type { VehicleProfile } from "../types";
import { useI18n } from "../i18n";
import { Badge, EmptyState, ErrorBanner, PageHeader, Panel, Spinner } from "../components/ui";
import { VehicleEditor } from "../components/VehicleEditor";

export function VehiclesPage() {
  const { t } = useI18n();
  const [profiles, setProfiles] = useState<VehicleProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editing, setEditing] = useState<VehicleProfile | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setProfiles(await api.vehicles());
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

  const openNew = () => {
    setEditing(null);
    setEditorOpen(true);
  };

  const openEdit = (profile: VehicleProfile) => {
    setEditing(profile);
    setEditorOpen(true);
  };

  const remove = async (profile: VehicleProfile) => {
    if (!window.confirm(t("vehicles.deleteConfirm"))) return;
    setDeleting(profile.id);
    try {
      await api.deleteVehicle(profile.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDeleting(null);
    }
  };

  return (
    <div className="page">
      <PageHeader
        title={t("vehicles.title")}
        subtitle={t("vehicles.subtitle")}
        actions={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => void load()}>{t("common.refresh")}</button>
            <button type="button" className="btn btn-primary" onClick={openNew}>{t("vehicles.new")}</button>
          </>
        }
      />

      <div className="notice-strip">
        <Badge tone="cyan">{t("common.simulated")}</Badge>
        <span>
          Every profile is virtual and exists only for the local simulator. No actuator, CAN, OBD-II or ECU
          channel is implemented.
        </span>
      </div>

      {error && <ErrorBanner message={`${t("errors.load")} ${error}`} onRetry={() => void load()} />}
      {loading && profiles.length === 0 && <Spinner label={t("common.loading")} />}

      {!loading && profiles.length === 0 && (
        <EmptyState title={t("common.none")} action={<button className="btn btn-primary" onClick={openNew}>{t("vehicles.new")}</button>} />
      )}

      <div className="profile-grid">
        {profiles.map((profile) => {
          const sensors = Object.entries(profile.sensors ?? {});
          return (
            <Panel
              key={profile.id}
              className="profile-card"
              title={profile.name}
              subtitle={<code className="mono small">{profile.id}</code>}
              actions={
                <>
                  <Badge tone={profile.is_builtin ? "blue" : "purple"}>
                    {profile.is_builtin ? t("common.builtin") : t("common.custom")}
                  </Badge>
                  <Badge tone="cyan">{t("common.simulated")}</Badge>
                </>
              }
            >
              <p className="profile-desc">{profile.description || profile.category}</p>
              <div className="spec-grid">
                <div><span>{t("vehicles.length")} / {t("vehicles.width")}</span><strong>{num(profile.dimensions.length, 2)} × {num(profile.dimensions.width, 2)} m</strong></div>
                <div><span>{t("vehicles.mass")}</span><strong>{num(profile.mass_kg, 0)} kg</strong></div>
                <div><span>{t("vehicles.maxSpeed")}</span><strong>{num(profile.max_speed_kmh, 0)} km/h</strong></div>
                <div><span>{t("vehicles.maxAccel")}</span><strong>{num(profile.acceleration.max_accel_mps2, 1)} m/s²</strong></div>
                <div><span>{t("vehicles.maxDecel")}</span><strong>{num(profile.braking.max_decel_mps2, 1)} m/s²</strong></div>
                <div><span>{t("vehicles.emergencyDecel")}</span><strong>{num(profile.braking.emergency_decel_mps2, 1)} m/s²</strong></div>
                <div><span>{t("vehicles.maxAngle")}</span><strong>{num(profile.steering.max_angle_deg, 0)}°</strong></div>
                <div><span>{t("vehicles.lateralAccel")}</span><strong>{num(profile.dynamics.max_lateral_accel_mps2, 1)} m/s²</strong></div>
              </div>
              <div className="sensor-pills">
                {sensors.map(([name, sensor]) => (
                  <span className={`sensor-pill ${sensor.enabled ? "on" : "off"}`} key={name}>
                    {name}
                    {sensor.enabled && sensor.range_m ? ` · ${sensor.range_m}m` : ""}
                  </span>
                ))}
              </div>
              {!profile.is_builtin && (
                <div className="card-actions">
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => openEdit(profile)}>{t("common.edit")}</button>
                  <button type="button" className="btn btn-danger btn-sm" disabled={deleting === profile.id}
                    onClick={() => void remove(profile)}>
                    {deleting === profile.id ? t("common.loading") : t("common.delete")}
                  </button>
                </div>
              )}
            </Panel>
          );
        })}
      </div>

      <VehicleEditor
        open={editorOpen}
        initial={editing}
        onClose={() => setEditorOpen(false)}
        onSaved={() => void load()}
      />
    </div>
  );
}