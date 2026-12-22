import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ProveedorPage } from "./ProveedorPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const SAMPLE_PROVEEDOR = {
  identidad: {
    slug: "211337530015",
    rut: "211337530015",
    id_tipo: "RUT_UY",
    canonical_name: "Alfa S.A.",
  },
  rupe: {
    disponible: true,
    estado: "ACTIVO",
    corte_periodo: "2026-03",
    departamento: "Montevideo",
    localidad: "Centro",
    domicilio: "Av. 18 de Julio 1234",
    fuente: "RUPE",
    url_fuente: "https://catalogodatos.gub.uy/rupe",
    actualizado_at: "2026-03-15",
  },
  anio_filtro: null,
  anios_disponibles: [2026, 2025],
  anomalias_excluidas_count: 1,
  equivalente_uyu_bcu: { disponible: true, total_uyu_bcu: 5_000_000, cobertura_pct: 98 },
  totales_por_moneda: {
    UYU: { total: 4_000_000, cantidad: 5 },
    USD: { total: 25_000, cantidad: 2 },
  },
  evolucion_anual: [
    {
      anio: 2026,
      cantidad: 3,
      totales_por_moneda: { UYU: { total: 2_000_000, cantidad: 3 } },
      total_uyu_bcu: 2_000_000,
    },
    {
      anio: 2025,
      cantidad: 4,
      totales_por_moneda: { UYU: { total: 2_000_000, cantidad: 4 } },
      total_uyu_bcu: 3_000_000,
    },
  ],
  concentracion_por_moneda: {
    UYU: [
      {
        organismo_slug: "msp",
        organismo_nombre: "MSP",
        adjudicaciones: 5,
        monto: 4_000_000,
        pct_total: 100,
      },
    ],
  },
  adjudicaciones: [
    {
      fecha: "2026-03-01",
      titulo: "Suministro <(>médico<)>",
      tipo_compra: "Compra Directa",
      organismo_nombre: "MSP",
      organismo_slug: "msp",
      ue_nombre: "UE 001",
      ue_slug: "msp-ue-001",
      monto: 1000,
      moneda: "UYU",
      url_oficial: "https://www.comprasestatales.gub.uy/1",
      is_amount_anomaly: true,
      anomaly_reason: "monto extremo",
    },
  ],
  fuente_compras: { fuente: "ARCE", url_fuente: "https://www.comprasestatales.gub.uy/" },
};

test("ProveedorPage renders RUPE, multi-year ARCE, quarantine, FX toggle, year filter, and links", async () => {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      urls.push(String(input));
      return { ok: true, status: 200, json: async () => SAMPLE_PROVEEDOR };
    }) as unknown as typeof fetch,
  );

  const onNavigate = vi.fn();
  const onReplaceUrl = vi.fn();
  render(
    <ProveedorPage
      rut="211337530015"
      search=""
      onNavigate={onNavigate}
      onReplaceUrl={onReplaceUrl}
    />,
  );

  expect(await screen.findByRole("heading", { name: "Alfa S.A." })).toBeInTheDocument();
  expect(screen.getByText("RUT 211337530015")).toBeInTheDocument();
  expect(screen.getByText("Av. 18 de Julio 1234")).toBeInTheDocument();
  expect(screen.getByText(/Cuarentena transparente:/)).toBeInTheDocument();
  expect(screen.getByText("Suministro médico")).toBeInTheDocument();
  expect(screen.getByText(/Monto atípico: monto extremo/)).toBeInTheDocument();

  // Toggle BCU FX equivalent
  const fxToggle = screen.getByLabelText(/Ver equivalente en UYU/i);
  expect(screen.queryByText(/Equivalente referencial en UYU/i)).not.toBeInTheDocument();
  fireEvent.click(fxToggle);
  expect(screen.getByText(/Equivalente referencial en UYU/i)).toBeInTheDocument();
  expect(within(screen.getByRole("region", { name: "Evolución anual de adjudicaciones" })).getByText(/Equiv\. UYU/)).toBeInTheDocument();

  // Filter year
  fireEvent.click(screen.getByRole("button", { name: "2025" }));
  expect(onReplaceUrl).toHaveBeenCalledWith("/proveedor/211337530015?anio=2025");

  // Navigate to organism
  fireEvent.click(screen.getAllByRole("link", { name: "MSP" })[0] as HTMLElement);
  expect(onNavigate).toHaveBeenCalledWith("/organismo/msp");

  fireEvent.click(screen.getByRole("button", { name: "Explicar con Asistente IA" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringMatching(/^\/asistente\?q=/));
});

test("ProveedorPage renders HTTP 400 Ley 18.331 privacy block and HTTP 404 screen", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 400,
      json: async () => ({ detail: "Bloqueado por Ley 18.331" }),
    })) as unknown as typeof fetch,
  );
  const { rerender } = render(
    <ProveedorPage rut="41234567" search="" onNavigate={vi.fn()} onReplaceUrl={vi.fn()} />,
  );
  expect(await screen.findByText("Consulta restringida por privacidad")).toBeInTheDocument();
  expect(screen.getByText("Bloqueado por Ley 18.331")).toBeInTheDocument();

  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 404,
      json: async () => ({ detail: "Proveedor no existe" }),
    })) as unknown as typeof fetch,
  );
  rerender(
    <ProveedorPage rut="000000000000" search="" onNavigate={vi.fn()} onReplaceUrl={vi.fn()} />,
  );
  expect(await screen.findByText("Proveedor no encontrado")).toBeInTheDocument();
});

test("ProveedorPage handles foreign provider without RUPE or adjudicaciones and year reset", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        identidad: {
          slug: "ext-1",
          rut: "",
          id_tipo: "EXTRANJERO",
          canonical_name: "Global Corp",
        },
        rupe: { disponible: false, motivo_brecha: "Sin RUPE" },
        anio_filtro: 2025,
        anios_disponibles: [2026, 2025],
        anomalias_excluidas_count: 0,
        totales_por_moneda: {},
        concentracion_por_moneda: {
          USD: [{ organismo_nombre: "Org Libre", adjudicaciones: 1, monto: 100, pct_total: 100 }],
        },
        adjudicaciones: [],
      }),
    })) as unknown as typeof fetch,
  );
  const onReplaceUrl = vi.fn();
  render(
    <ProveedorPage
      rut="ext-1"
      search="?anio=2025"
      onNavigate={vi.fn()}
      onReplaceUrl={onReplaceUrl}
    />,
  );
  expect(await screen.findByText("Proveedor extranjero")).toBeInTheDocument();
  expect(screen.getByText("Sin RUPE")).toBeInTheDocument();
  expect(screen.getByText("Org Libre")).toBeInTheDocument();
  expect(
    screen.getByText(/no tiene adjudicaciones registradas en ARCE/),
  ).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Todos \(2025–2026\)/ }));
  expect(onReplaceUrl).toHaveBeenCalledWith("/proveedor/ext-1");
});
