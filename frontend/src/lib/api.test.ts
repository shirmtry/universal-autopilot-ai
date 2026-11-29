import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, errorMessage, exportUrl, reportFileUrl, telemetrySocketUrl, v3SocketUrl } from "./api";

function fakeResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(body),
  } as Response;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("api helpers", () => {
  it("builds export and report URLs with encoding", () => {
    expect(exportUrl("run/1", "csv", "metrics")).toBe(
      "/api/runs/run%2F1/export?format=csv&kind=metrics",
    );
    expect(reportFileUrl("run 1", "evidence.json")).toBe(
      "/api/reports/run%201/file/evidence.json",
    );
  });

  it("derives the telemetry websocket URL from the page origin", () => {
    expect(telemetrySocketUrl()).toMatch(/^ws:\/\/[^/]+\/ws\/telemetry$/);
  });

  it("builds session-scoped V3 websocket URLs", () => {
    expect(v3SocketUrl("sensors", "v3sim_1")).toMatch(
      /^ws:\/\/[^/]+\/ws\/v3\/sensors\/v3sim_1$/,
    );
  });

  it("posts a V3 start payload to the sessions endpoint", async () => {
    const fetchMock = vi.fn().mockResolvedValue(fakeResponse({ session_id: "v3sim_1", status: "running" }));
    vi.stubGlobal("fetch", fetchMock);
    await api.v3Start({ scenario_id: "scn_v3_multi_actor_tracking", real_time: true });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v3/sessions/start",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ scenario_id: "scn_v3_multi_actor_tracking", real_time: true }),
      }),
    );
  });

  it("formats ApiError details for display", () => {
    expect(errorMessage(new ApiError(422, "validation", "Invalid input", ["seed out of range"]))).toBe(
      "Invalid input seed out of range",
    );
    expect(errorMessage(new Error("boom"))).toBe("boom");
    expect(errorMessage("plain")).toBe("plain");
  });

  it("parses successful JSON responses", async () => {
    const fetchMock = vi.fn().mockResolvedValue(fakeResponse({ status: "ok", version: "0.2.0" }));
    vi.stubGlobal("fetch", fetchMock);
    const health = await api.health();
    expect(health).toMatchObject({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/health",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
  });

  it("maps error envelopes to ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        fakeResponse({ error: { code: "bad_request", message: "Bad seed", details: ["x"] } }, 400),
      ),
    );
    await expect(api.health()).rejects.toMatchObject({
      status: 400,
      code: "bad_request",
      message: "Bad seed",
    });
  });

  it("reports a timeout when the request is aborted", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url: string, init?: RequestInit) =>
          new Promise((_resolve, reject) => {
            init?.signal?.addEventListener("abort", () =>
              reject(new DOMException("Aborted", "AbortError")),
            );
          }),
      ),
    );
    const promise = api.health();
    const assertion = expect(promise).rejects.toMatchObject({ status: 0, code: "timeout" });
    await vi.advanceTimersByTimeAsync(20_000);
    await assertion;
  });
});