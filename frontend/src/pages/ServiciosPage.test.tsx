import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ServiciosPage } from "./ServiciosPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const MOCK_BY_CAT: Record<string, unknown> = {
  clima: {
    activo: true,
    titulo: "Alerta amarilla",
    fecha_actualizacion: "2026-12-22",
    texto: "Vientos fuertes en costa.",
    url_pdf: "https://www.inumet.gub.uy/b.pdf",
    url_fuente: "https://www.inumet.gub.uy/",
  },
  tarifas: {
    ute: {
      vigencia: "2026",
      simple: { cargo_fijo: 250, cargo_potencia_kw: 70, tramo1_precio: 6.5 },
      doble_horario: { cargo_fijo: 300, fuera_punta_precio: 4.5, punta_precio: 11.2 },
    },
    sucive: { anio: 2026, cuotas: [{ cuota: "Cuota 1", fecha: "20/01/2026" }] },
    combustibles: { ursea_ppi_consumidor: [{ producto: "Nafta Súper", precio_ppi_consumidor_uyu: 78.5 }] },
    canales_oficiales: [{ organismo: "UTE", detalle: "Reclamos 1930", url: "https://www.ute.com.uy/" }],
  },
  cobertura_salud: {
    total_pias: 400,
    prestaciones: [{ nombre: "Resonancia", tipo: "Estudio", especialidad: "Imagenología", fnr_o_prestador: "https://www.fnr.gub.uy/" }],
    ftm_actualizaciones: [{ titulo: "Ordenanza 10/2026", url: "https://www.gub.uy/msp/o10.pdf" }],
  },
  educacion: {
    totales_por_subsistema: { dgeip: 1200 },
    centros: [{ nombre: "Escuela N° 1", subsistema: "DGEIP", departamento: "Montevideo", direccion: "18 de Julio", telefono: "29001122" }],
  },
  seguridad: {
    fuente: "Ministerio del Interior",
    total_registros: 350,
    departamento: "Todo el país",
    por_anio: [{ anio: 2025, cantidad: 350 }],
    por_departamento: [{ departamento: "Montevideo", cantidad: 180 }],
    muestra: [{ fecha: "2025-05-01", departamento: "Montevideo", lugar: "Centro", estado: "Esclarecido" }],
  },
};

test("exercises all 6 Servicios tabs with interactive actions and modals", async () => {
  const onNavigate = vi.fn();
  const onOpenDoc = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/rupe")) {
        return {
          ok: true,
          json: async () => ({
            total_coincidentes: 1,
            corte: "RUPE 2026",
            proveedores: [
              {
                nombre: "ANTEL",
                estado: "ACTIVO",
                rut_o_id: "211337530015",
                departamento: "Montevideo",
                domicilio: "Guatemala 1075",
                compras_2026_count: 10,
                compras_2026_total_uyu: 2500000,
              },
            ],
          }),
        };
      }
      const parsed = new URL(url, "http://localhost");
      const cat = parsed.searchParams.get("categoria") ?? "clima";
      return { ok: true, json: async () => MOCK_BY_CAT[cat] ?? {} };
    }) as unknown as typeof fetch,
  );

  render(<ServiciosPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />);
  expect(await screen.findByText("Alerta amarilla")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Leer boletín acá" }));
  expect(onOpenDoc).toHaveBeenCalledWith(expect.objectContaining({ url: "https://www.inumet.gub.uy/b.pdf" }));
  fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));

  fireEvent.click(screen.getByRole("tab", { name: "Tarifas UTE y SUCIVE" }));
  expect(await screen.findByText(/Cuota 1/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Simular mi factura UTE →" }));
  expect(onNavigate).toHaveBeenCalledWith("/calculadoras?tab=hogar");

  fireEvent.click(screen.getByRole("tab", { name: "Salud (PIAS / FTM)" }));
  expect(await screen.findByText("Resonancia")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Leer ordenanza acá" }));
  fireEvent.click(screen.getByRole("button", { name: "Consultar cobertura →" }));

  fireEvent.click(screen.getByRole("tab", { name: "Centros ANEP" }));
  expect(await screen.findByText("Escuela N° 1")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Seguridad (MI)" }));
  expect(await screen.findByText("350 registros")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Proveedores (RUPE)" }));
  expect(await screen.findByText("ANTEL")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ver compras y perfil →" }));
});

test("handles ?tab=rupe and panel errors cleanly", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({ ok: false, status: 500, json: async () => ({ detail: "fail" }) })) as unknown as typeof fetch,
  );
  render(<ServiciosPage search="?tab=rupe" onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText(/No se pudo consultar el registro RUPE/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Clima (INUMET)" }));
  expect(await screen.findByText(/No se pudo consultar INUMET/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Tarifas UTE y SUCIVE" }));
  expect(await screen.findByText(/No se pudieron cargar las tarifas/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Salud (PIAS / FTM)" }));
  expect(await screen.findByText(/No se pudo consultar la cobertura de salud/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Centros ANEP" }));
  expect(await screen.findByText(/No se pudieron cargar los centros ANEP/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Seguridad (MI)" }));
  expect(await screen.findByText(/No se pudieron consultar los datos de seguridad/i)).toBeInTheDocument();
});

test("renders sparse Servicios payloads, non-homicidios muestra, and search submits", async () => {
  const sparse: Record<string, unknown> = {
    clima: { activo: false },
    tarifas: { ute: {}, sucive: { cuotas: [{}] }, combustibles: { ursea_ppi_consumidor: [{}] }, canales_oficiales: [] },
    cobertura_salud: { total_pias: 0, prestaciones: [], ftm_actualizaciones: [] },
    educacion: { totales_por_subsistema: {}, centros: [] },
    seguridad: { total_registros: 2, muestra: [{ anio: 2025, total: 2 }] },
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/rupe")) {
        return { ok: true, json: async () => ({ total_coincidentes: 0, proveedores: [] }) };
      }
      const cat = new URL(url, "http://localhost").searchParams.get("categoria") ?? "clima";
      return { ok: true, json: async () => sparse[cat] ?? {} };
    }) as unknown as typeof fetch,
  );
  render(<ServiciosPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText("Sin advertencias activas")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Tarifas UTE y SUCIVE" }));
  expect(await screen.findAllByText(/— fijo/i)).not.toHaveLength(0);
  fireEvent.click(screen.getByRole("tab", { name: "Salud (PIAS / FTM)" }));
  expect(await screen.findByText(/Sin coincidencias en el PIAS/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Centros ANEP" }));
  expect(await screen.findByText(/Sin centros encontrados/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Seguridad (MI)" }));
  fireEvent.change(await screen.findByDisplayValue("Homicidios dolosos"), { target: { value: "delitos_sexuales" } });
  fireEvent.click(screen.getByRole("button", { name: "Consultar" }));
  expect(await screen.findByText(/anio: 2025/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Proveedores (RUPE)" }));
  expect(await screen.findByText(/Sin proveedores encontrados/i)).toBeInTheDocument();
});
