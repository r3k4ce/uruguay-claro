import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { OrganismoPage } from "./OrganismoPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const CHILD_UES = Array.from({ length: 26 }, (_, idx) => ({
  slug: `ue-${idx + 1}`,
  canonical_name: `UE ${idx + 1}`,
  short_name: `UE${idx + 1}`,
  compras_count: idx + 1,
}));

const SAMPLE_ORG = {
  identidad: {
    slug: "msp",
    canonical_name: "Ministerio de Salud Pública",
    short_name: "MSP",
    entity_type: "organismo",
    clasificacion: "Administración Central",
    inciso_cod: "12",
    child_ues: CHILD_UES,
  },
  compras: {
    disponible: true,
    anio_filtro: null,
    anios_disponibles: [2026, 2025],
    fecha_desde: "2025-01-01",
    fecha_hasta: "2026-04-01",
    anomalias_excluidas_count: 2,
    totales_por_moneda: { UYU: { total: 10_000_000, cantidad: 50 } },
    directa_y_excepcion_pct: 60,
    directa_y_excepcion_cantidad: 30,
    licitaciones_pct: 40,
    licitaciones_cantidad: 20,
    total_clasificados: 50,
    equivalente_uyu_bcu: { disponible: true, total_uyu_bcu: 11_000_000, cobertura_pct: 95 },
    evolucion_anual: [
      {
        anio: 2026,
        cantidad: 20,
        totales_por_moneda: { UYU: { total: 4_000_000, cantidad: 20 } },
        total_uyu_bcu: 4_000_000,
      },
      {
        anio: 2025,
        cantidad: 30,
        totales_por_moneda: { UYU: { total: 6_000_000, cantidad: 30 } },
        total_uyu_bcu: 7_000_000,
      },
    ],
    desglose_por_tipo: [{ tipo_compra: "Compra Directa", cantidad: 30, porcentaje: 60 }],
    top_proveedores_por_moneda: {
      UYU: [
        {
          slug: "211337530015",
          rut: "211337530015",
          nombre: "Alfa S.A.",
          id_display: "211337530015",
          adjudicaciones: 5,
          monto: 1_000_000,
          pct_moneda: 10,
        },
      ],
    },
    recientes: [
      {
        fecha: "2026-03-01",
        titulo: "Medicamentos <(>urgentes<)>",
        tipo_compra: "Compra Directa",
        ue_nombre: "UE 1",
        ue_slug: "ue-1",
        proveedor_nombre: "Alfa S.A.",
        proveedor_slug: "211337530015",
        proveedor_id_display: "211337530015",
        monto: 50_000,
        moneda: "UYU",
        url_oficial: "https://www.comprasestatales.gub.uy/1",
        is_amount_anomaly: true,
        anomaly_reason: "escala",
      },
    ],
    fuente: "ARCE",
    url_fuente: "https://www.comprasestatales.gub.uy/",
  },
  presupuesto_ejecutado: {
    disponible: true,
    credito_apertura: 100_000_000,
    credito_vigente: 110_000_000,
    obligado: 99_000_000,
    obligado_2024: 90_000_000,
    ejecucion_pct: 90,
    variacion_obligado_pct: 10,
    top_programas: [
      { programa: "Atención Primaria", credito: 50_000_000, obligado: 45_000_000, ejecucion_pct: 90 },
    ],
    fuente: "MEF RC2025",
  },
  presupuesto: {
    disponible: true,
    tipo: "Presupuesto Nacional",
    totales_por_anio: { "2026": 120_000_000, "2027": 125_000_000 },
    top_programas_2026: [{ programa: "Salud Digital", monto_2026_uyu: 15_000_000 }],
    fuente: "MEF",
  },
  puestos: {
    disponible: true,
    anio: 2026,
    total_ocupados: 5000,
    total_vacantes: 200,
    escalafones_pq: { politicos_p_ocupados: 5, confianza_q_ocupados: 18 },
    fuente: "ONSC",
  },
  pedidos_informes: {
    disponible: true,
    total_pedidos: 10,
    contestados: 6,
    sin_respuesta_o_vencidos: 4,
    tasa_no_respuesta_pct: 40,
    items: [
      {
        fecha: "2026-02-01",
        tema: "Vacunas",
        autores_resueltos: [{ nombre: "Ana Gómez", slug: "ana-gomez" }],
        estado: "VENCIDO",
        url_oficio: "https://parlamento.gub.uy/of.pdf",
        url_contestacion: "https://parlamento.gub.uy/resp.pdf",
      },
    ],
    fuente: "Parlamento",
  },
  uaip_reservas: {
    disponible: true,
    total: 1,
    calidad_aviso: "Etiquetado incompleto en origen",
    items: [
      {
        anio_informe: "2025",
        mes_informe: "08",
        contenido_tematico: "Contrato reservado",
        resolucion: "Res. 10/2025",
      },
    ],
    fuente: "UAIP",
  },
  declaraciones_jutep: {
    disponible: true,
    total: 1,
    items: [
      {
        nombre: "Ministra Demo",
        cargo: "Ministra",
        anio: "2025",
        tipo_declaracion: "inicio",
        persona_slug: "ministra-demo",
        url_pdf: "https://www.gub.uy/min.pdf",
      },
    ],
    fuente: "JUTEP",
  },
  tramites: {
    disponible: true,
    total: 1,
    items: [{ nombre: "Carné de salud", url_tramite: "https://www.gub.uy/t1" }],
    fuente: "gub.uy",
  },
  datasets: {
    disponible: true,
    total: 1,
    items: [{ title: "Datos MSP", formats: "CSV", url: "https://catalogodatos.gub.uy/d1" }],
    fuente: "CKAN",
  },
};

test("OrganismoPage renders all sections, expands UEs, handles FX toggle, lazy TCR, and PDF triggers", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/tcr")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            disponible: true,
            items: [{ titulo: "Resolución TCR 42", fecha: "2026-03-01", url: "https://www.tcr.gub.uy/42" }],
            fuente: "TCR",
          }),
        };
      }
      return { ok: true, status: 200, json: async () => SAMPLE_ORG };
    }) as unknown as typeof fetch,
  );

  const onNavigate = vi.fn();
  const onReplaceUrl = vi.fn();
  const onOpenPdfSummary = vi.fn();
  render(
    <OrganismoPage
      slug="msp"
      search=""
      onNavigate={onNavigate}
      onReplaceUrl={onReplaceUrl}
      onOpenPdfSummary={onOpenPdfSummary}
    />,
  );

  expect(
    await screen.findByRole("heading", { name: "Ministerio de Salud Pública" }),
  ).toBeInTheDocument();
  expect(screen.getByText("Inciso 12")).toBeInTheDocument();

  // Child UEs capped at 24 until expanded
  expect(screen.queryByText("UE26 (26)")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ver todas (26)" }));
  expect(screen.getByText("UE26 (26)")).toBeInTheDocument();

  // Procurement FX & year filter
  fireEvent.click(screen.getByLabelText(/Ver equivalente en UYU/i));
  expect(screen.getByText(/Equivalente referencial en UYU/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "2025" }));
  expect(onReplaceUrl).toHaveBeenCalledWith("/organismo/msp?anio=2025");

  // Budget, Puestos, UAIP, Lazy TCR
  expect(screen.getByText("Atención Primaria")).toBeInTheDocument();
  expect(screen.getByText("Salud Digital")).toBeInTheDocument();
  expect(screen.getByText("Etiquetado incompleto en origen")).toBeInTheDocument();
  expect(await screen.findByText(/Resolución TCR 42/)).toBeInTheDocument();

  // PDF summary buttons
  fireEvent.click(screen.getByRole("button", { name: "Resumir IA" }));
  expect(onOpenPdfSummary).toHaveBeenCalledWith({
    url: "https://www.gub.uy/min.pdf",
    title: "DDJJ Ministra Demo (2025)",
    context: "Ministra · Ministerio de Salud Pública · inicio",
  });
  const iaBtns = screen.getAllByRole("button", { name: "IA" });
  fireEvent.click(iaBtns[0] as HTMLElement);
  expect(onOpenPdfSummary).toHaveBeenCalledTimes(2);

  // Reconnected AI CTA navigates to /asistente?q=...
  fireEvent.click(screen.getByRole("button", { name: "Explicar con Asistente IA" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringMatching(/^\/asistente\?q=/));
});

test("OrganismoPage renders 404 screen on missing slug and handles TCR error gracefully", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/tcr")) {
        throw new Error("tcr down");
      }
      return { ok: false, status: 404, json: async () => ({ detail: "No encontrado" }) };
    }) as unknown as typeof fetch,
  );
  render(
    <OrganismoPage
      slug="inexistente"
      search=""
      onNavigate={vi.fn()}
      onReplaceUrl={vi.fn()}
      onOpenPdfSummary={vi.fn()}
    />,
  );
  expect(await screen.findByText("Organismo no encontrado")).toBeInTheDocument();
  expect(
    await screen.findByText("El portal del Tribunal de Cuentas no respondió en este momento.").catch(() => null),
  ).toBeNull();
});

test("OrganismoPage renders UE parent breadcrumb, unavailable gap sections, and TCR error/empty", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/tcr")) {
        throw new Error("tcr down");
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          identidad: {
            slug: "ue-maciel",
            canonical_name: "Hospital Maciel",
            entity_type: "ue",
            inciso_cod: "29",
            ue_cod: "001",
            parent: { slug: "asse", canonical_name: "ASSE", short_name: "ASSE" },
            child_ues: [],
          },
          compras: {
            disponible: false,
            anio_filtro: 2025,
            anios_disponibles: [2025],
            anomalias_excluidas_count: 0,
            totales_por_moneda: {},
            directa_y_excepcion_pct: 0,
            directa_y_excepcion_cantidad: 0,
            licitaciones_pct: 0,
            licitaciones_cantidad: 0,
            total_clasificados: 0,
            motivo_brecha: "Sin compras UE",
          },
          presupuesto_ejecutado: { disponible: false, motivo_brecha: "Sin ejecucion" },
          presupuesto: { disponible: false, motivo_brecha: "Sin presupuesto" },
          puestos: { disponible: false, motivo_brecha: "Sin puestos" },
          pedidos_informes: { disponible: false, motivo_brecha: "Sin pedidos" },
          uaip_reservas: { disponible: false, motivo_brecha: "Sin uaip" },
          declaraciones_jutep: { disponible: false, total: 0, items: [] },
          tramites: { disponible: false, total: 0, items: [], motivo_brecha: "Sin tramites" },
          datasets: { disponible: false, total: 0, items: [], motivo_brecha: "Sin datasets" },
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(
    <OrganismoPage
      slug="ue-maciel"
      search="?anio=2025"
      onNavigate={vi.fn()}
      onReplaceUrl={vi.fn()}
      onOpenPdfSummary={vi.fn()}
    />,
  );

  expect(await screen.findByRole("heading", { name: "Hospital Maciel" })).toBeInTheDocument();
  expect(screen.getByText("Unidad Ejecutora")).toBeInTheDocument();
  expect(screen.getByText("Inciso 29 · UE 001")).toBeInTheDocument();
  expect(screen.getByText("Sin compras UE")).toBeInTheDocument();
  expect(screen.getByText("Sin ejecucion")).toBeInTheDocument();
  expect(screen.getByText("Sin presupuesto")).toBeInTheDocument();
  expect(screen.getByText("Sin puestos")).toBeInTheDocument();
  expect(screen.getByText("Sin pedidos")).toBeInTheDocument();
  expect(screen.getByText("Sin uaip")).toBeInTheDocument();
  expect(
    await screen.findByText("El portal del Tribunal de Cuentas no respondió en este momento."),
  ).toBeInTheDocument();
});

test("OrganismoPage handles empty TCR results and curated JUTEP / author links", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/tcr")) {
        return { ok: true, status: 200, json: async () => ({ disponible: true, items: [] }) };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          identidad: { slug: "org-2", canonical_name: "Org Dos", entity_type: "organismo" },
          compras: {
            disponible: true,
            anios_disponibles: [2026],
            anomalias_excluidas_count: 0,
            totales_por_moneda: { UYU: { total: 500, cantidad: 1 } },
            directa_y_excepcion_pct: 100,
            directa_y_excepcion_cantidad: 1,
            licitaciones_pct: 0,
            licitaciones_cantidad: 0,
            total_clasificados: 1,
            recientes: [{ fecha: "2026-01-01", monto: 500, moneda: "UYU", proveedor_nombre: "Sin slug" }],
          },
          presupuesto_ejecutado: {
            disponible: true,
            credito_vigente: 100,
            obligado: 50,
            obligado_2024: 50,
            ejecucion_pct: 50,
            variacion_obligado_pct: null,
          },
          presupuesto: { disponible: true, totales_por_anio: { "2025": 10, "2026": 20 } },
          puestos: { disponible: true, total_ocupados: 10, total_vacantes: 1, escalafones_pq: { politicos_p_ocupados: 1, confianza_q_ocupados: 2 } },
          pedidos_informes: {
            disponible: true,
            total_pedidos: 1,
            contestados: 0,
            sin_respuesta_o_vencidos: 1,
            items: [{ tema: "Sin autor slug", autores_resueltos: [{ nombre: "Autor Libre" }], estado: "PENDIENTE" }],
          },
          uaip_reservas: { disponible: true, total: 1, items: [{ reserva: "Res 1" }] },
          declaraciones_jutep: {
            disponible: true,
            total: 1,
            items: [{ nombre: "Jefe Sin Slug" }],
          },
          tramites: { disponible: true, total: 0, items: [] },
          datasets: { disponible: true, total: 0, items: [] },
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(
    <OrganismoPage
      slug="org-2"
      search=""
      onNavigate={vi.fn()}
      onReplaceUrl={vi.fn()}
      onOpenPdfSummary={vi.fn()}
    />,
  );
  expect(await screen.findByText("Presupuesto Nacional 2025–2029")).toBeInTheDocument();
  expect(screen.getByText("Autor Libre")).toBeInTheDocument();
  expect(screen.getByText("Jefe Sin Slug")).toBeInTheDocument();
  expect(screen.getByText("Sin slug")).toBeInTheDocument();
  expect(
    await screen.findByText(/No aparecieron resoluciones recientes del TCR/),
  ).toBeInTheDocument();
});
