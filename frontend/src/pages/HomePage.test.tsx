import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { HomePage } from "./HomePage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const SAMPLE_OVERVIEW = {
  counts: {
    organismos: 48,
    ues: 210,
    proveedores_con_adjudicaciones: 9100,
    rupe_total: 150000,
    personas: 130,
    senadores: 31,
    diputados: 99,
    proyectos_ley: 420,
    jutep_declaraciones: 1279,
    jutep_omisos: 65,
    uaip_reservas: 312,
  },
  compras_fecha_desde: "2024-01-01",
  compras_fecha_hasta: "2026-04-02",
  compras_anios_disponibles: [2026, 2025, 2024],
  fx_ultimo: {
    USD: { fecha: "2026-04-01", valor_uyu: 40.5 },
    UI: { fecha: "2026-04-01", valor_uyu: 6.12 },
  },
  compras_totales_por_moneda: {
    UYU: { total: 4_500_000_000, cantidad: 12000 },
    USD: { total: 25_000_000, cantidad: 450 },
  },
  anomalias_excluidas_count: 7,
  compras_directas_y_excepcion_pct: 68.4,
  compras_procedimientos_clasificados: 11200,
  spotlights: {
    organismos_compra_directa: [
      {
        slug: "asse",
        canonical_name: "Administración de los Servicios de Salud del Estado",
        short_name: "ASSE",
        total_clasificados: 500,
        directas_y_excepciones: 400,
        pct: 80,
      },
    ],
    organismos_pedidos_sin_respuesta: [
      {
        slug: "msp",
        canonical_name: "Ministerio de Salud Pública",
        short_name: "MSP",
        total_pedidos: 40,
        sin_respuesta: 20,
        pct: 50,
      },
    ],
    top_proveedores_uyu: [
      {
        slug: "211337530015",
        rut: "211337530015",
        canonical_name: "Alfa S.A.",
        adjudicaciones: 12,
        organismos_distintos: 3,
        total_uyu: 120_000_000,
      },
    ],
  },
  cobertura: { actualizado_at: "2026-04-02T10:00:00Z" },
};

test("HomePage renders pillars, ARCE KPIs, BCU FX pill, quarantine badge, and 3 spotlights", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => SAMPLE_OVERVIEW,
    })) as unknown as typeof fetch,
  );
  const onNavigate = vi.fn();
  render(<HomePage onNavigate={onNavigate} />);

  expect(
    screen.getByRole("heading", { name: /Buscá y cruzá información oficial del Estado/i }),
  ).toBeInTheDocument();

  expect(await screen.findByText("48")).toBeInTheDocument();
  expect(screen.getByText(/1\.279|1279/)).toBeInTheDocument();
  expect(screen.getByText(/68\.4%/)).toBeInTheDocument();
  expect(screen.getByText(/USD \$40\.5/)).toBeInTheDocument();
  expect(screen.getByText(/UI \$6\.12/)).toBeInTheDocument();
  expect(screen.getByText(/7 montos atípicos en cuarentena/)).toBeInTheDocument();
  expect(screen.getByText("Alfa S.A.")).toBeInTheDocument();
  expect(screen.getByText("80%")).toBeInTheDocument();
  expect(screen.getByText("50%")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: /Organismos públicos/i }));
  expect(onNavigate).toHaveBeenCalledWith("/organismos");
});

test("GlobalSearch debounces queries, renders grouped results + natural route shortcuts, and clears", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.startsWith("/api/hub/overview")) {
      return { ok: true, status: 200, json: async () => SAMPLE_OVERVIEW };
    }
    if (url.startsWith("/api/hub/route")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          query: "compras msp 2025",
          routes: [{ url: "/organismo/msp?anio=2025", title: "MSP 2025", subtitle: "Ir a ARCE" }],
        }),
      };
    }
    return {
      ok: true,
      status: 200,
      json: async () => ({
        query: "compras msp 2025",
        organismos: [
          { slug: "msp", canonical_name: "MSP", short_name: "MSP", entity_type: "organismo" },
        ],
        proveedores: [
          { slug: "211337530015", rut: "211337530015", canonical_name: "Alfa S.A.", en_rupe: true },
        ],
        personas: [{ slug: "ana-gomez", canonical_name: "Ana Gómez", subtitle: "Diputados" }],
        proyectos: [
          { titulo: "Proyecto salud", fecha: "2026-03-01", url_ficha: "https://parlamento.gub.uy/p1" },
        ],
        tramites: [{ id: "t1", nombre: "Carné de salud", url_tramite: "https://www.gub.uy/t1" }],
        normas: [
          {
            norma_id: "leyes/18381",
            nombre_norma: "Ley 18.381",
            nro_articulo: "1",
            url_oficial: "https://www.impo.com.uy/bases/leyes/18381-2008",
          },
        ],
      }),
    };
  });
  vi.stubGlobal("fetch", fetchMock as unknown as typeof fetch);

  const onNavigate = vi.fn();
  render(<HomePage onNavigate={onNavigate} />);
  const input = screen.getByRole("textbox", {
    name: /Buscar organismos, proveedores, legisladores/i,
  });

  fireEvent.change(input, { target: { value: "compras msp 2025" } });
  await vi.advanceTimersByTimeAsync(220);

  expect(await screen.findByText("Atajos deterministas a tu pregunta")).toBeInTheDocument();
  expect(screen.getByText("MSP 2025")).toBeInTheDocument();
  expect(screen.getByText("RUPE")).toBeInTheDocument();
  expect(screen.getByText("Ana Gómez")).toBeInTheDocument();
  expect(screen.getByText(/Proyecto salud/)).toBeInTheDocument();
  expect(screen.getByText(/Carné de salud/)).toBeInTheDocument();
  expect(screen.getByText(/Ley 18\.381 — Art\. 1/)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: /MSP 2025/i }));
  expect(onNavigate).toHaveBeenCalledWith("/organismo/msp?anio=2025");

  // Clear button resets search
  fireEvent.click(screen.getByRole("button", { name: "Limpiar" }));
  expect(input).toHaveValue("");
  expect(screen.queryByText("Atajos deterministas a tu pregunta")).not.toBeInTheDocument();
});

test("GlobalSearch displays Ley 18.331 privacy block and supports suggestion chips + error state", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.startsWith("/api/hub/overview")) {
        return { ok: false, status: 500, json: async () => ({ detail: "Error de carga" }) };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          query: "41234567",
          blocked_privacy: true,
          aviso: "Bloqueado por Ley 18.331",
          organismos: [],
          proveedores: [],
          personas: [],
          proyectos: [],
          normas: [],
          tramites: [],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<HomePage onNavigate={vi.fn()} />);
  expect(await screen.findByText("Error de carga")).toBeInTheDocument();

  const input = screen.getByRole("textbox", {
    name: /Buscar organismos, proveedores, legisladores/i,
  });
  fireEvent.change(input, { target: { value: "41234567" } });
  await vi.advanceTimersByTimeAsync(220);
  expect(await screen.findByText("Bloqueado por Ley 18.331")).toBeInTheDocument();

  // Suggestion chip triggers immediate search
  fireEvent.click(screen.getByRole("button", { name: "Hospital Maciel" }));
  expect(input).toHaveValue("Hospital Maciel");
});
