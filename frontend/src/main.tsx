import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import { I18nProvider } from "./i18n";
import { TelemetryProvider } from "./hooks/telemetryContext";
import { V3SessionProvider } from "./hooks/v3Session";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <I18nProvider>
      <TelemetryProvider>
        <V3SessionProvider>
          <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
            <App />
          </BrowserRouter>
        </V3SessionProvider>
      </TelemetryProvider>
    </I18nProvider>
  </React.StrictMode>,
);