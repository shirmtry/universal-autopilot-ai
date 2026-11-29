import { describe, expect, it } from "vitest";
import { bytes, clockTime, hasMetrics, int, num, pct, severityOrder, shortTime, titleCase } from "./format";

describe("format helpers", () => {
  it("formats numbers with fixed precision and handles missing values", () => {
    expect(num(12.345, 1)).toBe("12.3");
    expect(num(12, 2)).toBe("12.00");
    expect(num(null)).toBe("—");
    expect(num(undefined)).toBe("—");
    expect(num(Number.NaN)).toBe("—");
  });

  it("formats percentages", () => {
    expect(pct(82.456, 1)).toBe("82.5%");
    expect(pct(null)).toBe("—");
  });

  it("formats integers with locale grouping", () => {
    expect(int(1234)).toBe((1234).toLocaleString());
    expect(int(null)).toBe("—");
  });

  it("formats durations as mm:ss.s", () => {
    expect(clockTime(0)).toBe("00:00.0");
    expect(clockTime(65.25)).toBe("01:05.3");
    expect(clockTime(null)).toBe("00:00.0");
  });

  it("formats byte sizes", () => {
    expect(bytes(512)).toBe("512 B");
    expect(bytes(2048)).toBe("2.0 KB");
    expect(bytes(3 * 1024 * 1024)).toBe("3.0 MB");
    expect(bytes(null)).toBe("—");
  });

  it("turns identifiers into titles", () => {
    expect(titleCase("lane_keeping-basic")).toBe("Lane Keeping Basic");
  });

  it("orders severities with critical first", () => {
    expect(severityOrder("critical")).toBeLessThan(severityOrder("warning"));
    expect(severityOrder("error")).toBeLessThan(severityOrder("info"));
    expect(severityOrder("unknown")).toBe(3);
  });

  it("returns a fallback for unparseable timestamps", () => {
    expect(shortTime(null)).toBe("—");
    expect(shortTime("not-a-date")).toBe("not-a-date");
    expect(shortTime("2026-01-02T03:04:05Z")).not.toBe("—");
  });

  it("detects whether a run summary carries metrics", () => {
    expect(hasMetrics({ metrics: { collisions: 0 } })).toBe(true);
    expect(hasMetrics({ metrics: {} })).toBe(false);
    expect(hasMetrics(null)).toBe(false);
  });
});