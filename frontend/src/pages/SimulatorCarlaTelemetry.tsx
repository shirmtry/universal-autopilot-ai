import { num } from "../lib/format";
import { useI18n } from "../i18n";
import { useCarlaSession } from "../hooks/useCarlaSession";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  KeyValue,
  PageHeader,
  Panel,
  Spinner,
} from "../components/ui";
import { DataSourceBadge, GateBanner, SessionSelect } from "../components/CarlaGate";

export function SimulatorCarlaTelemetryPage() {
  const { t } = useI18n();
  const { status, session, sessionId, loading, error, refresh, selectSession } = useCarlaSession(1500);

  if (loading && !status) {
    return (
      <div className="page">
        <Spinner label={t("common.loading")} />
      </div>
    );
  }

  const telemetry = [...(session?.telemetry_tail ?? [])].reverse();
  const control = session?.control ?? null;
  const safety = session?.safety ?? null;
  const events = [...(session?.events_tail ?? [])].reverse().slice(0, 20);

  return (
    <div className="page">
      <PageHeader
        title={t("v31.telemetryTitle")}
        subtitle={t("v31.telemetrySubtitle")}
        actions={
          <div className="page-actions-row">
            <SessionSelect sessions={status?.sessions ?? []} value={sessionId} onChange={selectSession} />
            <DataSourceBadge source={telemetry.length ? "carla_live" : null} />
          </div>
        }
      />

      <GateBanner status={status} />
      {error && <ErrorBanner message={error} onRetry={() => void refresh()} />}

      <div className="grid-2">
        <Panel
          title={t("v31.control")}
          subtitle={control ? `${control.mode} · ${control.session_state}` : t("v31.noSessionHint")}
          actions={
            <Badge tone={control?.mode === "PROJECT_AI" ? "blue" : "muted"}>
              {control?.mode === "PROJECT_AI" ? t("v31.modeProjectAi") : t("v31.modeTrafficManager")}
            </Badge>
          }
        >
          {control ? (
            <KeyValue
              items={[
                { label: t("v31.controlMode"), value: control.mode },
                { label: t("v31.commandsSent"), value: control.commands_sent },
                { label: t("v31.commandsRejected"), value: control.commands_rejected },
                { label: t("v31.staleRejected"), value: control.stale_rejected },
                { label: t("v31.emergencyLatched"), value: String(control.emergency_latched) },
                { label: t("v31.lastRejection"), value: control.last_rejection ?? t("common.none") },
              ]}
            />
          ) : (
            <EmptyState title={t("v31.noSessionHint")} hint={t("v31.noLiveDataHint")} />
          )}
          <p className="v31-note">{t("v31.controlBoundary")}</p>
        </Panel>

        <Panel
          title={t("v31.safetyDecision")}
          subtitle={safety ? `frame ${safety.simulation_frame ?? "—"}` : t("common.none")}
          actions={
            safety ? (
              <Badge tone={safety.action === "ALLOW" ? "green" : safety.action === "PAUSE" ? "amber" : "red"}>
                {safety.action}
              </Badge>
            ) : undefined
          }
        >
          {safety ? (
            <>
              {safety.triggers.length === 0 ? (
                <EmptyState title={t("v31.noTriggers")} />
              ) : (
                <ul className="v31-trigger-list">
                  {safety.triggers.map((trigger) => (
                    <li key={trigger.code}>
                      <Badge tone="red">{trigger.code}</Badge>
                      <span>{trigger.detail}</span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="v31-note">{t("v31.safetyBoundary")}</p>
            </>
          ) : (
            <EmptyState title={t("v31.noSafetyYet")} />
          )}
        </Panel>
      </div>

      <Panel
        title={t("v31.telemetryTitle")}
        subtitle={`${telemetry.length} ${t("v31.frames")}`}
        actions={<Badge tone="blue">{t("v31.simulatedNotice")}</Badge>}
      >
        {telemetry.length === 0 ? (
          <EmptyState title={t("v31.telemetryEmpty")} hint={t("v31.telemetryEmptyHint")} />
        ) : (
          <div className="table-wrap">
            <table className="table compact">
              <thead>
                <tr>
                  <th>{t("v31.simFrame")}</th>
                  <th>{t("v31.simTime")}</th>
                  <th>{t("v31.speed")} (km/h)</th>
                  <th>X</th>
                  <th>Y</th>
                  <th>Z</th>
                  <th>{t("v31.yaw")}</th>
                </tr>
              </thead>
              <tbody>
                {telemetry.map((frame, index) => (
                  <tr key={`${frame.simulation_frame ?? index}`}>
                    <td className="num">{frame.simulation_frame ?? "—"}</td>
                    <td className="num">{frame.simulation_timestamp === undefined ? "—" : num(frame.simulation_timestamp, 2)}</td>
                    <td className="num">{num(frame.speed_kmh, 1)}</td>
                    <td className="num">{num(frame.x, 2)}</td>
                    <td className="num">{num(frame.y, 2)}</td>
                    <td className="num">{num(frame.z, 2)}</td>
                    <td className="num">{num(frame.yaw, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title={t("v31.events")} subtitle={`${events.length}`}>
        {events.length === 0 ? (
          <EmptyState title={t("common.none")} />
        ) : (
          <ul className="v31-event-list">
            {events.map((event, index) => (
              <li key={`${event.event}-${event.at}-${index}`}>
                <Badge tone={event.event === "session_started" ? "green" : "muted"}>{event.event}</Badge>
                <code>{new Date(event.at * 1000).toLocaleTimeString()}</code>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}