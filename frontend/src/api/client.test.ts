import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, isCooldownError, isNoDatasetError } from "./client";

describe("ApiError", () => {
  it("uses string detail", () => {
    expect(new ApiError(404, { detail: "Unknown activity" }).message).toBe("Unknown activity");
  });
  it("joins FastAPI 422 msg fields", () => {
    const e = new ApiError(422, {
      detail: [
        { loc: ["body", "cph"], msg: "Input should be >= 0", type: "greater_than_equal" },
        { loc: ["body", "extra_hours"], msg: "Input should be a valid number", type: "x" },
      ],
    });
    expect(e.message).toBe("Input should be >= 0; Input should be a valid number");
  });
  it("falls back to HTTP status", () => {
    expect(new ApiError(500, "boom").message).toBe("HTTP 500");
  });
});

describe("guards", () => {
  it("detects cooldown and no-dataset", () => {
    expect(isCooldownError(new ApiError(429, {}))).toBe(true);
    expect(isCooldownError(new ApiError(503, {}))).toBe(false);
    expect(isCooldownError(new Error("x"))).toBe(false);
    expect(isNoDatasetError(new ApiError(503, {}))).toBe(true);
    expect(isNoDatasetError(new ApiError(429, {}))).toBe(false);
    expect(isNoDatasetError(null)).toBe(false);
  });
});

describe("request headers", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("always sends X-Requested-With: cla", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ attempt_id: 1 }), { status: 202 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.refreshDataset();
    await api.setSettings("x", true);
    await api.dataset();
    for (const call of fetchMock.mock.calls) {
      const init = (call as unknown as [string, RequestInit])[1];
      expect((init.headers as Record<string, string>)["X-Requested-With"]).toBe("cla");
    }
    const put = (fetchMock.mock.calls[1] as unknown as [string, RequestInit])[1];
    expect((put.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });
});
