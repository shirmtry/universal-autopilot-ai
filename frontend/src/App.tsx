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
import { Simulator3DPage } from "./pages/Simulator3D";
import { SimulatorCameraPage } from "./pages/SimulatorCamera";
import { SimulatorLidarPage } from "./pages/SimulatorLidar";
import { SimulatorFusionPage } from "./pages/SimulatorFusion";
import { SimulatorCarlaPage } from "./pages/SimulatorCarla";
import { SimulatorCarlaVehiclesPage } from "./pages/SimulatorCarlaVehicles";
import { SimulatorCarlaCameraPage } from "./pages/SimulatorCarlaCamera";
import { SimulatorCarlaLidarPage } from "./pages/SimulatorCarlaLidar";
import { SimulatorCarlaSynchronizationPage } from "./pages/SimulatorCarlaSynchronization";
import { SimulatorCarlaTelemetryPage } from "./pages/SimulatorCarlaTelemetry";
import { SimulatorCarlaValidationPage } from "./pages/SimulatorCarlaValidation";
import { SystemHealthPage } from "./pages/SystemHealth";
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
        <Route path="/simulator/3d" element={<Simulator3DPage />} />
        <Route path="/simulator/camera" element={<SimulatorCameraPage />} />
        <Route path="/simulator/lidar" element={<SimulatorLidarPage />} />
        <Route path="/simulator/fusion" element={<SimulatorFusionPage />} />
        <Route path="/simulator/carla" element={<SimulatorCarlaPage />} />
        <Route path="/simulator/carla/vehicles" element={<SimulatorCarlaVehiclesPage />} />
        <Route path="/simulator/carla/camera" element={<SimulatorCarlaCameraPage />} />
        <Route path="/simulator/carla/lidar" element={<SimulatorCarlaLidarPage />} />
        <Route path="/simulator/carla/synchronization" element={<SimulatorCarlaSynchronizationPage />} />
        <Route path="/simulator/carla/telemetry" element={<SimulatorCarlaTelemetryPage />} />
        <Route path="/simulator/carla/validation" element={<SimulatorCarlaValidationPage />} />
        <Route path="/system-health" element={<SystemHealthPage />} />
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