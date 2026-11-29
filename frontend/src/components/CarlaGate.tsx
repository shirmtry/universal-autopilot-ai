import { useI18n } from "../i18n";
import { Badge } from "./ui";
import type { V31SessionStatus, V31Status } from "../types_v3_1";

export function GateBanner({ status }: { status: V31Status | null }) {
  const { t } = useI18n();
  if (!status) return null;
  const gate = status.hardware_gate;
  return (
    <div className={`v31-gate ${gate.allowed ? "v31-gate-live" : "v31-gate-blocked"}`} role="status">
      <div className="v31-gate-main">
        <Badge tone={gate.allowed ? "green" : "amber"}>
          {gate.allowed ? t("v31.gateAllowed") : t("v31.gateBlocked")}
        </Badge>
        <strong>{gate.level ?? "UNKNOWN"}</strong>
        <span>{gate.reason}</span>
      </div>
      <div className="v31-gate-side">
        <Badge tone={status.live_enabled ? "green" : "muted"}>
          {t("v31.liveEnabled")}: {status.live_enabled ? t("v31.on") : t("v31.off")}
        </Badge>
        <Badge tone="blue">{t("v31.boundary")}</Badge>
      </div>
    </div>
  );
}

export function DataSourceBadge({ source }: { source: string | null | undefined }) {
  const { t } = useI18n();
  const value = source ?? "none";
  const map: Record<string, { tone: "green" | "amber" | "purple" | "muted"; label: string }> = {
    carla_live: { tone: "green", label: t("v31.sourceLive") },
    fixture: { tone: "amber", label: t("v31.sourceFixture") },
    ground_truth: { tone: "purple", label: t("v31.sourceGroundTruth") },
  };
  const entry = map[value] ?? { tone: "muted" as const, label: t("common.none") };
  return <Badge tone={entry.tone}>{entry.label}</Badge>;
}

export function SessionSelect({
  sessions,
  value,
  onChange,
}: {
  sessions: V31SessionStatus[];
  value: string | null;
  onChange: (id: string) => void;
}) {
  const { t } = useI18n();
  if (sessions.length === 0) return null;
  return (
    <label className="v31-session-select">
      <span>{t("v31.session")}</span>
      <select value={value ?? ""} onChange={(event) => onChange(event.target.value)}>
        <option value="" disabled>
          {t("common.select")}
        </option>
        {sessions.map((session) => (
          <option key={session.session_id} value={session.session_id}>
            {session.session_id.slice(0, 12)} · {session.state}
          </option>
        ))}
      </select>
    </label>
  );
}