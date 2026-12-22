import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  window.history.replaceState({}, "", "/");
  vi.unstubAllGlobals();
});

test("renders HomePage and navigates to real Organismos, Proveedores, Personas, and JUTEP pages with PDF modal", async () => {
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
      if (url.startsWith("/api/hub/organismos")) {
        return { ok: true, status: 200, json: async () => ({ total: 0, items: [] }) };
      }
      if (url.startsWith("/api/hub/proveedores")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ total: 0, moneda: "UYU", items: [] }),
        };
      }
      if (url.startsWith("/api/hub/personas")) {
        return { ok: true, status: 200, json: async () => ({ total: 0, items: [] }) };
      }
      if (url.startsWith("/api/hub/jutep")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            tab: "declaraciones",
            query: "",
            total: 1,
            items: [
              {
                nombre: "Ana Pérez",
                anio: "2025",
                url_pdf: "https://www.gub.uy/ana.pdf",
              },
            ],
          }),
        };
      }
      if (url === "/api/hub/pdf/resumir") {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            url_pdf: "https://www.gub.uy/ana.pdf",
            titulo: "DDJJ Ana Pérez (2025)",
            paginas: 1,
            metodo_lectura: "pypdf_digital",
            extracto_literal: "Texto literal",
            modo: "ia",
            resumen: "- Resumen desde App",
            modelo: "demo",
            aviso: "Verificá el PDF.",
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
  expect(await screen.findByText(/Backend: uruguay-claro ok/i)).toBeInTheDocument();
  expect(await screen.findByText("48")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: "Organismos" }));
  expect(
    await screen.findByRole("heading", { name: "Organismos públicos de Uruguay" }),
  ).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: "Proveedores" }));
  expect(
    await screen.findByRole("heading", { name: "Proveedores del Estado" }),
  ).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: "Personas" }));
  expect(
    await screen.findByRole("heading", { name: /Legisladores — Parlamento/i }),
  ).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: "JUTEP" }));
  expect(
    await screen.findByRole("heading", { name: /JUTEP — Declaraciones Juradas y Omisos/i }),
  ).toBeInTheDocument();
  fireEvent.click(await screen.findByRole("button", { name: "Resumir IA" }));
  expect(await screen.findByText("Resumen desde App")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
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

test("renders placeholder views for Wave 2c detail routes", async () => {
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
