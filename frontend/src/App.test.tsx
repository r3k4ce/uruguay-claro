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

  fireEvent.click(screen.getAllByRole("link", { name: "Organismos" })[0] as HTMLElement);
  expect(
    await screen.findByRole("heading", { name: "Organismos públicos de Uruguay" }),
  ).toBeInTheDocument();

  fireEvent.click(screen.getAllByRole("link", { name: "Proveedores" })[0] as HTMLElement);
  expect(
    await screen.findByRole("heading", { name: "Proveedores del Estado" }),
  ).toBeInTheDocument();

  fireEvent.click(screen.getAllByRole("link", { name: "Legisladores" })[0] as HTMLElement);
  expect(
    await screen.findByRole("heading", { name: /Legisladores — Parlamento/i }),
  ).toBeInTheDocument();

  fireEvent.click(screen.getAllByRole("link", { name: "JUTEP" })[0] as HTMLElement);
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

test("renders real Organismo, Proveedor (including HTTP 400 privacy block), and Persona pages", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/health") {
        return { ok: true, status: 200, json: async () => ({ status: "ok", project: "uruguay-claro" }) };
      }
      if (url.endsWith("/tcr")) {
        return { ok: true, status: 200, json: async () => ({ disponible: false, items: [] }) };
      }
      if (url.startsWith("/api/hub/organismo/asse")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            identidad: { slug: "asse", canonical_name: "ASSE Live", entity_type: "organismo" },
            compras: {
              disponible: false,
              anomalias_excluidas_count: 0,
              totales_por_moneda: {},
              directa_y_excepcion_pct: 0,
              directa_y_excepcion_cantidad: 0,
              licitaciones_pct: 0,
              licitaciones_cantidad: 0,
              total_clasificados: 0,
            },
            presupuesto: { disponible: false },
            puestos: { disponible: false },
            pedidos_informes: { disponible: false },
            uaip_reservas: { disponible: false },
            tramites: { disponible: false, total: 0, items: [] },
            datasets: { disponible: false, total: 0, items: [] },
          }),
        };
      }
      if (url.startsWith("/api/presupuesto/resumen")) {
        return { ok: true, status: 200, json: async () => ({ areas: [{ grupo: "Educación", monto_uyu: 1000, porcentaje_total: 100 }] }) };
      }
      if (url.startsWith("/api/impo/vivo")) {
        return { ok: true, status: 200, json: async () => ({ tipo_norma: "Ley", nro_norma: "17250", anio_norma: 2000, nombre_norma: "Consumo", articulos: [] }) };
      }
      if (url.startsWith("/api/hub/proveedor/41234567")) {
        return {
          ok: false,
          status: 400,
          json: async () => ({ detail: "C.I. bloqueada Ley 18.331" }),
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          identidad: {
            slug: "ana-gomez",
            canonical_name: "Ana Gómez Live",
            camara: "Cámara de Representantes",
            legislatura: "50",
          },
          escala_salarial_cargo: { disponible: false, nota: "Nota" },
          asistencias: { disponible: false },
          declaraciones_jutep: { disponible: false, total: 0, items: [] },
          pedidos_informes: { disponible: false },
          brechas_conocidas: [],
        }),
      };
    }) as unknown as typeof fetch,
  );

  window.history.replaceState({}, "", "/organismo/asse");
  const v1 = render(<App />);
  expect(await screen.findByRole("heading", { name: "ASSE Live" })).toBeInTheDocument();
  v1.unmount();

  window.history.replaceState({}, "", "/proveedor/41234567");
  const v2 = render(<App />);
  expect(await screen.findByText("Consulta restringida por privacidad")).toBeInTheDocument();
  expect(screen.getByText("C.I. bloqueada Ley 18.331")).toBeInTheDocument();
  v2.unmount();

  window.history.replaceState({}, "", "/persona/ana-gomez");
  const v3 = render(<App />);
  expect(await screen.findByRole("heading", { name: "Ana Gómez Live" })).toBeInTheDocument();
  v3.unmount();

  window.history.replaceState({}, "", "/herramientas");
  const v4 = render(<App />);
  expect(await screen.findByRole("heading", { name: "Herramientas ciudadanas" })).toBeInTheDocument();
  v4.unmount();

  window.history.replaceState({}, "", "/calculadoras");
  const v5 = render(<App />);
  expect(await screen.findByRole("heading", { name: "Calculadoras" })).toBeInTheDocument();
  expect(await screen.findByText("¿A dónde van tus impuestos?")).toBeInTheDocument();
  v5.unmount();

  window.history.replaceState({}, "", "/digesto");
  const v6 = render(<App />);
  expect(await screen.findByRole("heading", { name: "Digesto IMPO en vivo" })).toBeInTheDocument();
  expect(await screen.findByText("Consumo")).toBeInTheDocument();
  v6.unmount();

  window.history.replaceState({}, "", "/asistente");
  render(<App />);
  expect(await screen.findByRole("heading", { name: "¿Qué querés saber hoy?" })).toBeInTheDocument();
});
