import { createContext, useContext, type ReactNode } from "react";
import { useTelemetry } from "./useTelemetry";

type TelemetryValue = ReturnType<typeof useTelemetry>;

const TelemetryContext = createContext<TelemetryValue | null>(null);

export function TelemetryProvider({ children }: { children: ReactNode }) {
  const value = useTelemetry();
  return <TelemetryContext.Provider value={value}>{children}</TelemetryContext.Provider>;
}

export function useTelemetryContext(): TelemetryValue {
  const value = useContext(TelemetryContext);
  if (!value) throw new Error("useTelemetryContext must be used inside TelemetryProvider");
  return value;
}