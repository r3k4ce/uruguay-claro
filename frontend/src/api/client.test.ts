import { afterEach, expect, test, vi } from "vitest";
import { fetchHealth, fetchHubOverview } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("fetchHealth parses a successful JSON response", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        status: "ok",
        project: "uruguay-claro",
        readonly_db: true,
        db_exists: true,
      }),
    })) as unknown as typeof fetch,
  );

  const data = await fetchHealth();
  expect(data).toEqual({
    status: "ok",
    project: "uruguay-claro",
    readonly_db: true,
    db_exists: true,
  });
});

test("fetchHealth throws on non-2xx HTTP status", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 503,
      json: async () => ({ detail: "unavailable" }),
    })) as unknown as typeof fetch,
  );

  await expect(fetchHealth()).rejects.toThrow("HTTP 503");
});

test("fetchHubOverview parses overview counts", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        counts: {
          organismos: 48,
          proveedores_con_adjudicaciones: 9100,
          personas: 130,
          jutep_declaraciones: 1279,
        },
      }),
    })) as unknown as typeof fetch,
  );

  const data = await fetchHubOverview();
  expect(data.counts?.organismos).toBe(48);
  expect(data.counts?.personas).toBe(130);
});
