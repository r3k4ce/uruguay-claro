import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { CalculadorasPage } from "./CalculadorasPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders all 8 calculator tabs and exercises each panel cleanly", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/presupuesto/resumen")) {
        return {
          ok: true,
          json: async () => ({
            areas: [{ grupo: "Educación", monto_uyu: 20e9, porcentaje_total: 20 }],
          }),
        };
      }
      if (url.includes("/api/calcular")) {
        return {
          ok: true,
          json: async () => ({
            sueldo_liquido: 61000,
            total_descuentos: 19000,
            tasa_efectiva_total_pct: 23.8,
            bps_jubilatorio: 12000,
            fonasa: 3600,
            tasa_fonasa_pct: 4.5,
            irpf: 3320,
            frl: 80,
            bpc_usada: 6864,
            tarifa_recomendada: "doble_horario",
            ahorro_mensual_uyu: 400,
            simple_total_uyu: 3200,
            doble_horario_total_uyu: 2800,
            edad_minima_comun: 65,
            anio_estimado_retiro: 2041,
            servicios_totales_computados: 25,
          }),
        };
      }
      if (url.includes("/api/economia")) {
        return {
          ok: true,
          json: async () => ({
            bcu: {
              fecha_cierre: "2026-12-21",
              cotizaciones: [{ iso: "UI", nombre: "Unidad Indexada", valor_uyu: 6.2 }],
            },
          }),
        };
      }
      if (url.includes("/api/parametros")) {
        return { ok: true, json: async () => ({ bps: { valores: { bpc: 6864, smn: 23604 } } }) };
      }
      return {
        ok: true,
        json: async () => ({
          prestadores: [
            {
              id_institucion: "p1",
              nombre: "Española",
              total_usuarios: 200000,
              usuarios_fonasa: 150000,
              espera: [{ indicador: "te_mg_sindisc_pres_telem", valor: 1.5 }],
              tasas: [{ indicador: "med_general_fonasa", valor: 350 }],
            },
            {
              id_institucion: "p2",
              nombre: "CASMU",
              total_usuarios: 180000,
              usuarios_fonasa: 140000,
              espera: [{ indicador: "te_mg_sindisc_pres_telem", valor: 2.1 }],
              tasas: [{ indicador: "med_general_fonasa", valor: 380 }],
            },
          ],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<CalculadorasPage onNavigate={vi.fn()} />);
  expect(await screen.findByText("Educación")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Sueldo líquido" }));
  expect(await screen.findByText("$U 61.000")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Días hábiles" }));
  expect(screen.getByText("Contador de días hábiles")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Laboral" }));
  expect(screen.getByText("Estimador laboral orientativo")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Alquiler y UTE" }));
  expect(await screen.findAllByText("Doble Horario")).not.toHaveLength(0);

  fireEvent.click(screen.getByRole("tab", { name: "Jubilación y Emprendedores" }));
  expect(await screen.findByText(/65 años/i)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Cotizaciones y valores" }));
  expect(await screen.findByText("Unidad Indexada")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Mutualistas" }));
  expect(await screen.findAllByText(/Española/i)).not.toHaveLength(0);
});

const MOCK_CALC_RESPONSES: Record<string, Record<string, unknown>> = {
  iass: { iass: 4500, bpc_usada: 6864 },
  reajuste_alquiler: { nuevo_alquiler_uyu: 26500, aumento_uyu: 1500, variacion_aplicada_pct: 6 },
  multa_sucive: {
    multa_uyu: 9500,
    ur_valor_uyu: 1900,
    patente: { pago_contado_anual_20pct_off_uyu: 19200, cuota_en_fecha_10pct_off_uyu: 3600 },
  },
  regimen_independiente: {
    regimen_sugerido: "Literal E",
    facturacion_anual_uyu: 900000,
    facturacion_anual_ui: 145000,
    comparativa: [
      { regimen: "Literal E", elegible: true, costo_mensual_estimado_uyu: 5200, detalle: "IVA mínimo" },
      { regimen: "Monotributo", elegible: false, costo_mensual_estimado_uyu: null, motivo_no_elegible: "Supera tope" },
    ],
  },
};

const DEFAULT_CALC_RESPONSE: Record<string, unknown> = {
  sueldo_liquido: 61000,
  total_descuentos: 19000,
  tasa_efectiva_total_pct: 23.8,
  bps_jubilatorio: 12000,
  fonasa: 3600,
  tasa_fonasa_pct: 4.5,
  irpf: 3320,
  frl: 80,
  bpc_usada: 6864,
  tarifa_recomendada: "simple",
  ahorro_mensual_uyu: 120,
  simple_total_uyu: 2800,
  doble_horario_total_uyu: 2920,
  edad_minima_comun: 65,
  anio_estimado_retiro: 2041,
  servicios_totales_computados: 25,
};

test("exercises calculator sub-tabs, inputs, presets, error states, and assistant links", async () => {
  let failCalc = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/presupuesto/resumen")) {
        return {
          ok: true,
          json: async () => ({
            areas: [{ grupo: "Educación", monto_uyu: 20e9, porcentaje_total: 20 }],
          }),
        };
      }
      if (url.includes("/api/calcular")) {
        if (failCalc) {
          return { ok: false, status: 500, json: async () => ({ detail: "fallo" }) };
        }
        const body = init?.body ? (JSON.parse(String(init.body)) as { tipo?: string }) : {};
        const key = body.tipo ?? "";
        return {
          ok: true,
          json: async () => MOCK_CALC_RESPONSES[key] ?? DEFAULT_CALC_RESPONSE,
        };
      }
      if (url.includes("/api/economia")) {
        return {
          ok: true,
          json: async () => ({
            bcu: {
              fecha_cierre: "2026-12-21",
              cotizaciones: [
                { iso: "UI", nombre: "Unidad Indexada", valor_uyu: 6.2 },
                { iso: "UR", nombre: "Unidad Reajustable", valor_uyu: 1900 },
                { iso: "USD", nombre: "Dólar USA", valor_uyu: 41.5 },
              ],
            },
          }),
        };
      }
      if (url.includes("/api/parametros")) {
        return {
          ok: true,
          json: async () => ({
            bps: { valores: { bpc: 6864, smn: 23604 } },
            combustibles: { ursea_ppi_consumidor: [{ producto: "Nafta Súper", precio_ppi_consumidor_uyu: 78.5 }] },
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          prestadores: [
            { id_institucion: "p1", nombre: "Española", total_usuarios: 200000, espera: [{ indicador: "te_mg_sindisc_pres_telem", valor: 1.5 }], tasas: [{ indicador: "med_general_fonasa", valor: 350 }] },
            { id_institucion: "p2", nombre: "CASMU", total_usuarios: 180000, espera: [{ indicador: "te_mg_sindisc_pres_telem", valor: null }], tasas: [] },
          ],
        }),
      };
    }) as unknown as typeof fetch,
  );

  const onNavigate = vi.fn();
  render(<CalculadorasPage search="?tab=impuestos" onNavigate={onNavigate} />);
  expect(await screen.findByText("Educación")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Anual" }));
  fireEvent.click(screen.getByRole("button", { name: "$U 15.000" }));
  fireEvent.change(screen.getByLabelText(/Aporte estimado/i), { target: { value: "20000" } });
  fireEvent.click(screen.getByRole("button", { name: "Mensual" }));
  fireEvent.click(screen.getByRole("button", { name: /Analizar el presupuesto 2026/i }));
  expect(onNavigate).toHaveBeenCalled();

  fireEvent.click(screen.getByRole("tab", { name: "Sueldo líquido" }));
  expect(await screen.findByText("$U 61.000")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Hijos a cargo/i), { target: { value: "2" } });
  fireEvent.change(screen.getByLabelText(/Cuota hipotecaria/i), { target: { value: "10000" } });
  fireEvent.click(screen.getByLabelText(/Cónyuge o concubino/i));
  fireEvent.click(screen.getByRole("button", { name: "$U 120.000" }));
  fireEvent.click(screen.getByRole("button", { name: "Jubilado (IASS)" }));
  expect(await screen.findByText("IASS mensual (Ley 20.124)")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Explicar mi recibo/i }));
  failCalc = true;
  fireEvent.change(screen.getByLabelText(/Jubilación nominal/i), { target: { value: "90000" } });
  expect(await screen.findByText(/No se pudo calcular en este momento/i)).toBeInTheDocument();
  failCalc = false;

  fireEvent.click(screen.getByRole("tab", { name: "Días hábiles" }));
  fireEvent.click(screen.getByRole("button", { name: "Judicial (con ferias)" }));
  fireEvent.change(screen.getByLabelText(/Fecha de presentación/i), { target: { value: "2026-12-20" } });
  fireEvent.click(screen.getByRole("button", { name: /40 días/i }));
  fireEvent.change(screen.getByLabelText(/Fecha de presentación/i), { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Administrativo" }));
  fireEvent.change(screen.getByLabelText(/Fecha de presentación/i), { target: { value: "2026-06-01" } });
  fireEvent.click(screen.getByRole("button", { name: /5 días/i }));
  fireEvent.click(screen.getByRole("button", { name: /Qué pasa si vence/i }));

  fireEvent.click(screen.getByRole("tab", { name: "Laboral" }));
  fireEvent.change(screen.getByLabelText(/Sueldo mensual nominal/i), { target: { value: "50000" } });
  fireEvent.change(screen.getByLabelText(/Años trabajados/i), { target: { value: "5" } });
  fireEvent.change(screen.getByLabelText(/Meses en el semestre/i), { target: { value: "1" } });
  fireEvent.click(screen.getByRole("button", { name: /Consultar mis derechos laborales/i }));

  fireEvent.click(screen.getByRole("tab", { name: "Alquiler y UTE" }));
  expect(await screen.findAllByText("Residencial Simple")).not.toHaveLength(0);
  fireEvent.change(screen.getByLabelText(/Consumo mensual/i), { target: { value: "500" } });
  fireEvent.change(screen.getByLabelText(/Potencia contratada/i), { target: { value: "4.6" } });
  fireEvent.change(screen.getByLabelText(/% consumo en Punta/i), { target: { value: "15" } });
  fireEvent.click(screen.getByRole("button", { name: "Reajuste de alquiler" }));
  expect(await screen.findByText("$U 26.500")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Alquiler actual/i), { target: { value: "30000" } });
  fireEvent.change(screen.getByLabelText(/Régimen del contrato/i), { target: { value: "luc_ipc" } });
  fireEvent.click(screen.getByRole("button", { name: "Multas y Patente" }));
  expect(await screen.findByText("$U 19.200")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Multa en UR/i), { target: { value: "6" } });
  fireEvent.change(screen.getByLabelText(/Patente anual/i), { target: { value: "30000" } });
  fireEvent.click(screen.getByRole("button", { name: /Explicar mi resultado/i }));

  fireEvent.click(screen.getByRole("tab", { name: "Jubilación y Emprendedores" }));
  fireEvent.change(screen.getByLabelText(/Año de nacimiento/i), { target: { value: "1980" } });
  fireEvent.change(screen.getByLabelText(/Años aportados/i), { target: { value: "20" } });
  fireEvent.change(screen.getByLabelText(/Hijos computables/i), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Independientes" }));
  expect(await screen.findByText("Literal E")).toBeInTheDocument();
  expect(screen.getByText(/Supera tope/i)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Facturación mensual/i), { target: { value: "90000" } });
  fireEvent.change(screen.getByLabelText(/Tipo de actividad/i), { target: { value: "servicios_personales" } });
  fireEvent.click(screen.getByRole("button", { name: /Consultar en detalle/i }));

  fireEvent.click(screen.getByRole("tab", { name: "Cotizaciones y valores" }));
  expect(await screen.findByText("Nafta Súper")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "10 UR" }));
  fireEvent.change(screen.getByLabelText(/Unidad o moneda/i), { target: { value: "UYU" } });
  expect(await screen.findByText(/UI · .* UR · US\$/i)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/^Monto$/i), { target: { value: "5000" } });
  fireEvent.click(screen.getByRole("button", { name: /Consultar sobre economía/i }));

  fireEvent.click(screen.getByRole("tab", { name: "Mutualistas" }));
  expect(await screen.findAllByText(/s\/d/i)).not.toHaveLength(0);
  fireEvent.change(screen.getByLabelText("Prestador 1"), { target: { value: "p2" } });
  fireEvent.click(screen.getByRole("button", { name: /Comparar en detalle/i }));
});

test("handles ImpuestosPanel presupuesto error cleanly", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({ ok: false, status: 500, json: async () => ({ detail: "boom" }) })) as unknown as typeof fetch,
  );
  render(<CalculadorasPage onNavigate={vi.fn()} />);
  expect(await screen.findByText(/No se pudieron cargar los datos del Presupuesto 2026/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Cotizaciones y valores" }));
  expect(await screen.findByText(/no disponibles en este momento/i)).toBeInTheDocument();
});
