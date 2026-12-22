import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  window.history.replaceState({}, "", "/");
  vi.unstubAllGlobals();
});

test("renders backend status, hub nav links, HomePage overview, and SPA navigation", async () => {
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
          compras_anios_disponibles: [2026],
          compras_totales_por_moneda: { UYU: { total: 1000, cantidad: 1 } },
          spotlights: {},
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<App />);

  const status = await screen.findByRole("status");
  expect(status).toHaveAttribute("aria-live", "polite");
  expect(status).toHaveAttribute("aria-atomic", "true");
  expect(await screen.findByText(/Backend: uruguay-claro ok/i)).toBe(status);

  expect(screen.getByRole("link", { name: "Inicio" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: "Organismos" })).toHaveAttribute("href", "/organismos");
  expect(screen.getByRole("link", { name: "Proveedores" })).toHaveAttribute(
    "href",
    "/proveedores",
  );
  expect(screen.getByRole("link", { name: "Personas" })).toHaveAttribute("href", "/personas");
  expect(screen.getByRole("link", { name: "JUTEP" })).toHaveAttribute("href", "/jutep");
  expect(await screen.findByText("48")).toBeInTheDocument();
  expect(await screen.findByText("130")).toBeInTheDocument();

  // Navigate to Wave 2b/2c placeholder routes cleanly
  fireEvent.click(screen.getByRole("link", { name: "Organismos" }));
  expect(await screen.findByText(/Directorio de organismos/i)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Organismos" })).toHaveAttribute(
    "aria-current",
    "page",
  );

  fireEvent.click(screen.getByRole("link", { name: "JUTEP" }));
  expect(await screen.findByText(/Explorador JUTEP/i)).toBeInTheDocument();
});

test("renders offline status when backend health fetch rejects or returns 503", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new Error("network unavailable");
    }) as unknown as typeof fetch,
  );

  const view = render(<App />);
  expect(await screen.findByText("Backend: uruguay-claro offline")).toBeInTheDocument();
  view.unmount();

  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 503,
      json: async () => ({ detail: "Service unavailable" }),
    })) as unknown as typeof fetch,
  );

  render(<App />);
  expect(await screen.findByText("Backend: uruguay-claro offline")).toBeInTheDocument();
});

test("renders placeholder views for detail routes", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({ status: "ok", project: "uruguay-claro" }),
    })) as unknown as typeof fetch,
  );

  window.history.replaceState({}, "", "/organismo/asse");
  const v1 = render(<App />);
  expect(screen.getByText(/Ficha de organismo: asse/)).toBeInTheDocument();
  v1.unmount();

  window.history.replaceState({}, "", "/proveedor/211337530015");
  const v2 = render(<App />);
  expect(screen.getByText(/Ficha de proveedor: 211337530015/)).toBeInTheDocument();
  v2.unmount();

  window.history.replaceState({}, "", "/persona/ana-gomez");
  render(<App />);
  expect(screen.getByText(/Ficha de legislador: ana-gomez/)).toBeInTheDocument();
});
