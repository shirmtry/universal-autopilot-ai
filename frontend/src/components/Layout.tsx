import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import { useTelemetryContext } from "../hooks/telemetryContext";
import { ErrorBoundary } from "./ErrorBoundary";
import { StatusBadge } from "./ui";

type IconName = "dashboard" | "simulator" | "vehicles" | "ailab" | "scenarios" | "analytics" | "reports" | "benchmark" | "settings" | "cube" | "camera" | "lidar" | "fusion" | "health";

const ICON_PATHS: Record<IconName, string[]> = {
  dashboard: ["M4 4h7v7H4z", "M13 4h7v4h-7z", "M13 10h7v10h-7z", "M4 13h7v7H4z"],
  simulator: ["M12 3a9 9 0 1 0 9 9", "M12 7v5l3 2", "M16 2l2 2-2 2", "M20 2v4h-4"],
  vehicles: ["M3 15l1.6-5.2A2 2 0 0 1 6.5 8.4h11a2 2 0 0 1 1.9 1.4L21 15", "M3 15h18v4h-2", "M5 19H3v-4", "M7 19h10", "M6.5 11h11"],
  ailab: ["M9 3h6v3h-6z", "M7 9h10v6H7z", "M5 12H3", "M21 12h-2", "M5 15v3", "M19 15v3", "M9 18h6"],
  scenarios: ["M5 4h14v16H5z", "M9 8h6", "M9 12h6", "M9 16h4"],
  analytics: ["M4 20V10", "M10 20V4", "M16 20v-7", "M22 20V7"],
  reports: ["M6 3h9l4 4v14H6z", "M14 3v5h5", "M9 13h7", "M9 17h5"],
  benchmark: ["M3 3v18h18", "M7 15l3-4 3 2 4-6", "M17 7h3v3"],
  settings: ["M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z", "M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.2 1a7 7 0 0 0-2-1.2L14.4 3h-4l-.4 2.7a7 7 0 0 0-2 1.2l-2.2-1-2 3.4 2 1.5A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.5 2 3.4 2.2-1a7 7 0 0 0 2 1.2l.4 2.7h4l.4-2.7a7 7 0 0 0 2-1.2l2.2 1 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z"],
  cube: ["M12 3l8 4.5v9L12 21l-8-4.5v-9z", "M12 12l8-4.5", "M12 12L4 7.5", "M12 12v9"],
  camera: ["M4 8h3l2-3h6l2 3h3v11H4z", "M12 11a3 3 0 1 0 0 6 3 3 0 0 0 0-6z"],
  lidar: ["M12 12v9", "M5 8l7 4 7-4", "M12 3v9", "M4 6l8-3 8 3", "M9 21h6"],
  fusion: ["M3 6h6l3 6", "M3 18h6l3-6", "M12 12h4", "M16 9h5", "M16 15h5", "M16 12h6"],
  health: ["M3 12h4l2-5 4 10 2-5h6"],
};

function Icon({ name }: { name: IconName }) {
  return (
    <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {ICON_PATHS[name].map((path) => (
        <path key={path} d={path} />
      ))}
    </svg>
  );
}

const NAV_GROUPS: Array<{ key: string; items: Array<{ to: string; key: string; icon: IconName }> }> = [
  {
    key: "nav.groupOperations",
    items: [
      { to: "/dashboard", key: "nav.dashboard", icon: "dashboard" },
      { to: "/simulator", key: "nav.simulator", icon: "simulator" },
      { to: "/scenarios", key: "nav.scenarios", icon: "scenarios" },
      { to: "/analytics", key: "nav.analytics", icon: "analytics" },
      { to: "/benchmarks", key: "nav.benchmarks", icon: "benchmark" },
      { to: "/test-reports", key: "nav.reports", icon: "reports" },
    ],
  },
  {
    key: "nav.groupV3",
    items: [
      { to: "/simulator/3d", key: "nav.simulator3d", icon: "cube" },
      { to: "/simulator/lidar", key: "nav.lidar", icon: "lidar" },
      { to: "/simulator/fusion", key: "nav.fusion", icon: "fusion" },
      { to: "/simulator/camera", key: "nav.camera", icon: "camera" },
      { to: "/system-health", key: "nav.systemHealth", icon: "health" },
    ],
  },
  {
    key: "nav.groupV31",
    items: [
      { to: "/simulator/carla", key: "nav.carla", icon: "simulator" },
      { to: "/simulator/carla/vehicles", key: "nav.carlaVehicles", icon: "vehicles" },
      { to: "/simulator/carla/camera", key: "nav.carlaCamera", icon: "camera" },
      { to: "/simulator/carla/lidar", key: "nav.carlaLidar", icon: "lidar" },
      { to: "/simulator/carla/synchronization", key: "nav.carlaSync", icon: "fusion" },
      { to: "/simulator/carla/telemetry", key: "nav.carlaTelemetry", icon: "health" },
      { to: "/simulator/carla/validation", key: "nav.carlaValidation", icon: "reports" },
    ],
  },
  {
    key: "nav.groupResearch",
    items: [
      { to: "/vehicles", key: "nav.vehicles", icon: "vehicles" },
      { to: "/ai-lab", key: "nav.ailab", icon: "ailab" },
      { to: "/settings", key: "nav.settings", icon: "settings" },
    ],
  },
];

const PAGE_KEYS: Record<string, string> = {
  "/dashboard": "nav.dashboard",
  "/simulator": "nav.simulator",
  "/simulator/3d": "nav.simulator3d",
  "/simulator/camera": "nav.camera",
  "/simulator/lidar": "nav.lidar",
  "/simulator/fusion": "nav.fusion",
  "/system-health": "nav.systemHealth",
  "/simulator/carla": "nav.carla",
  "/simulator/carla/vehicles": "nav.carlaVehicles",
  "/simulator/carla/camera": "nav.carlaCamera",
  "/simulator/carla/lidar": "nav.carlaLidar",
  "/simulator/carla/synchronization": "nav.carlaSync",
  "/simulator/carla/telemetry": "nav.carlaTelemetry",
  "/simulator/carla/validation": "nav.carlaValidation",
  "/vehicles": "nav.vehicles",
  "/ai-lab": "nav.ailab",
  "/scenarios": "nav.scenarios",
  "/analytics": "nav.analytics",
  "/benchmarks": "nav.benchmarks",
  "/test-reports": "nav.reports",
  "/settings": "nav.settings",
};

export function Layout() {
  const { t, lang, setLang } = useI18n();
  const { session, connected } = useTelemetryContext();
  const location = useLocation();
  const [navOpen, setNavOpen] = useState(false);
  const pageKey = PAGE_KEYS[location.pathname] ?? "nav.dashboard";

  return (
    <div className={`shell ${navOpen ? "nav-open" : ""}`}>
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <span />
            <span />
            <span />
          </span>
          <span className="brand-text">
            <strong>{t("app.name")}</strong>
            <small>{t("app.tagline")}</small>
          </span>
        </div>

        <nav className="nav">
          {NAV_GROUPS.map((group) => (
            <div className="nav-group" key={group.key}>
              <span className="nav-group-label">{t(group.key)}</span>
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/simulator" || item.to === "/simulator/carla"}
                  className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                  onClick={() => setNavOpen(false)}
                >
                  <Icon name={item.icon} />
                  {t(item.key)}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-foot">
          <div className="boundary-note">
            <span className="boundary-pill">{t("app.boundary")}</span>
            <p>
              No CAN, OBD-II, ECU or ROS 2 control interfaces. Simulator results are not proof of
              real-world safety.
            </p>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <button type="button" className="hamburger" onClick={() => setNavOpen((open) => !open)} aria-label="Toggle navigation">
            <span />
            <span />
            <span />
          </button>
          <div className="crumb">
            <span className="crumb-root">{t("app.name")}</span>
            <span className="crumb-sep">/</span>
            <span className="crumb-page">{t(pageKey)}</span>
          </div>
          <div className="topbar-right">
            <span className={`ws-pill ${connected ? "ws-on" : "ws-off"}`} title={connected ? t("topbar.connected") : t("topbar.disconnected")}>
              <span className="ws-dot" />
              {connected ? t("topbar.connected") : t("topbar.disconnected")}
            </span>
            <StatusBadge status={session?.status ?? "idle"} />
            {session?.run_id && <code className="run-chip">{session.run_id}</code>}
            <div className="lang-switch" role="group" aria-label={t("topbar.language")}>
              <button type="button" className={lang === "en" ? "active" : ""} onClick={() => setLang("en")}>EN</button>
              <button type="button" className={lang === "vi" ? "active" : ""} onClick={() => setLang("vi")}>VI</button>
            </div>
          </div>
        </header>

        <main className="content">
          <ErrorBoundary
            title={t("error.title")}
            message={t("error.message")}
            reloadLabel={t("error.reload")}
          >
            <Outlet />
          </ErrorBoundary>
        </main>

        <footer className="app-footer">
          <span>{t("app.name")} · v3.0.0 · Simulation-only research platform</span>
          <span>{t("topbar.language")}: {lang.toUpperCase()} · Local simulator · LiDAR-only V3</span>
        </footer>
      </div>
    </div>
  );
}