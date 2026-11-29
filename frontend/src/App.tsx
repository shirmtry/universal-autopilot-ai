import { Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { DashboardPage } from "./pages/Dashboard";
import { SimulatorPage } from "./pages/Simulator";
import { VehiclesPage } from "./pages/Vehicles";
import { AiLabPage } from "./pages/AiLab";
import { ScenariosPage } from "./pages/Scenarios";
import { AnalyticsPage } from "./pages/Analytics";
import { BenchmarksPage } from "./pages/Benchmarks";
import { TestReportsPage } from "./pages/TestReports";
import { SettingsPage } from "./pages/Settings";
import { Link } from "react-router-dom";

function NotFound() {
  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1 className="page-title">404</h1>
          <p className="page-subtitle">This dashboard route does not exist.</p>
        </div>
        <Link className="btn btn-primary" to="/dashboard">Dashboard</Link>
      </header>
    </div>
  );
}

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/simulator" element={<SimulatorPage />} />
        <Route path="/vehicles" element={<VehiclesPage />} />
        <Route path="/ai-lab" element={<AiLabPage />} />
        <Route path="/scenarios" element={<ScenariosPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/benchmarks" element={<BenchmarksPage />} />
        <Route path="/test-reports" element={<TestReportsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}