import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders backend status, hub nav links, and overview summary", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/health") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            status: "ok",
            project: "uruguay-claro",
            db_exists: true,
            readonly_db: true,
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          counts: {
            organismos: 48,
            proveedores_con_adjudicaciones: 12500,
            personas: 130,
            jutep_declaraciones: 1279,
          },
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<App />);

  const status = await screen.findByRole("status");
  expect(status).toHaveAttribute("aria-live", "polite");
  expect(status).toHaveAttribute("aria-atomic", "true");
  expect(await screen.findByText(/Backend: uruguay-claro ok/i)).toBe(status);

  expect(screen.getByRole("link", { name: "Inicio" })).toHaveAttribute("href", "/");
  expect(screen.getByRole("link", { name: "Organismos" })).toHaveAttribute("href", "/organismos");
  expect(screen.getByRole("link", { name: "Proveedores" })).toHaveAttribute(
    "href",
    "/proveedores",
  );
  expect(screen.getByRole("link", { name: "Personas" })).toHaveAttribute("href", "/personas");
  expect(screen.getByRole("link", { name: "JUTEP" })).toHaveAttribute("href", "/jutep");
  expect(await screen.findByText("48")).toBeInTheDocument();
  expect(await screen.findByText("130")).toBeInTheDocument();
});

test("renders offline status when backend health fetch rejects", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new Error("network unavailable");
    }) as unknown as typeof fetch,
  );

  render(<App />);

  const status = await screen.findByRole("status");
  expect(status).toHaveAttribute("aria-live", "polite");
  expect(status).toHaveAttribute("aria-atomic", "true");
  expect(await screen.findByText("Backend: uruguay-claro offline")).toBe(status);
});

test("renders offline status when backend health returns non-2xx HTTP status", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 503,
      json: async () => ({ detail: "Service unavailable" }),
    })) as unknown as typeof fetch,
  );

  render(<App />);

  const status = await screen.findByRole("status");
  expect(status).toHaveAttribute("aria-live", "polite");
  expect(status).toHaveAttribute("aria-atomic", "true");
  expect(await screen.findByText("Backend: uruguay-claro offline")).toBe(status);
});

test("handles optional missing overview counts and unmount cleanly", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      if (String(input) === "/api/health") {
        return {
          ok: true,
          status: 200,
          json: async () => ({ status: "ok", project: "uruguay-claro" }),
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ counts: { organismos: 5, personas: 2 } }),
      };
    }) as unknown as typeof fetch,
  );

  const view = render(<App />);
  expect(await screen.findByText("5")).toBeInTheDocument();
  expect(screen.getAllByText("0")).toHaveLength(2);
  view.unmount();

  let rejectFetch: ((err: Error) => void) | null = null;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      () =>
        new Promise((_resolve, reject) => {
          rejectFetch = reject;
        }),
    ) as unknown as typeof fetch,
  );
  const pending = render(<App />);
  pending.unmount();
  if (rejectFetch) {
    (rejectFetch as (err: Error) => void)(new Error("aborted"));
  }
});
