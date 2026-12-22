import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { PersonaPage } from "./PersonaPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const DIPUTADO_PROFILE = {
  identidad: {
    slug: "ana-gomez",
    canonical_name: "Ana Gómez",
    nombre_oficial: "GÓMEZ, Ana",
    sustituciones: "Titular",
    camara: "Cámara de Representantes",
    legislatura: "50",
    cargo: "Diputada",
    partido: "Nacional",
    departamento: "Canelones",
    hoja_votacion: "404",
  },
  escala_salarial_cargo: {
    disponible: true,
    total_nominal: 320_000,
    cargo: "Representante",
    nota: "Escala oficial del cargo, no recibo personal.",
    fuente: "Parlamento",
  },
  asistencias: {
    disponible: true,
    citaciones: 40,
    asistencias: 36,
    porcentaje_asistencias: 90,
    faltas_con_aviso: 3,
    porcentaje_faltas_aviso: 7.5,
    faltas_sin_aviso: 1,
    porcentaje_faltas_sin_aviso: 2.5,
    no_citado_licencia: 2,
    pasajes_presidente: 0,
    fuente: "Parlamento",
  },
  declaraciones_jutep: {
    disponible: true,
    total: 1,
    items: [
      {
        nombre: "Ana Gómez",
        anio: "2025",
        cargo: "Diputada",
        organismo: "Parlamento",
        tipo_declaracion: "inicio",
        match_confidence: "verified_rule",
        url_pdf: "https://www.gub.uy/ddjj-ana.pdf",
      },
    ],
    fuente: "JUTEP",
  },
  pedidos_informes: {
    disponible: true,
    total_pedidos: 1,
    contestados: 1,
    sin_respuesta_o_vencidos: 0,
    por_organismo: [{ organismo_slug: "msp", organismo_nombre: "MSP", cantidad: 1 }],
    items: [
      {
        fecha: "2026-03-10",
        organismo_slug: "msp",
        organismo_nombre: "MSP",
        tema: "Ambulancias Canelones",
        estado: "CONTESTADO",
        url_oficio: "https://parlamento.gub.uy/oficio.pdf",
        url_contestacion: "https://parlamento.gub.uy/resp.pdf",
      },
    ],
    fuente: "Parlamento",
  },
  brechas_conocidas: ["Sin votaciones nominales abiertas."],
};

test("PersonaPage renders Diputado profile and triggers Resumir PDF modal callbacks", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({ ok: true, status: 200, json: async () => DIPUTADO_PROFILE })) as unknown as typeof fetch,
  );
  const onNavigate = vi.fn();
  const onOpenPdfSummary = vi.fn();
  render(
    <PersonaPage
      slug="ana-gomez"
      onNavigate={onNavigate}
      onOpenPdfSummary={onOpenPdfSummary}
    />,
  );

  expect(await screen.findByRole("heading", { name: "Ana Gómez" })).toBeInTheDocument();
  expect(screen.getByText("Partido Nacional")).toBeInTheDocument();
  expect(screen.getByText("Lista 404")).toBeInTheDocument();
  expect(screen.getByText("Verificado")).toBeInTheDocument();
  expect(screen.getByText("Sin votaciones nominales abiertas.")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Resumir IA" }));
  expect(onOpenPdfSummary).toHaveBeenCalledWith({
    url: "https://www.gub.uy/ddjj-ana.pdf",
    title: "DDJJ Ana Gómez (2025)",
    context: "Diputada · Parlamento · inicio",
  });

  const iaButtons = screen.getAllByRole("button", { name: "IA" });
  fireEvent.click(iaButtons[0] as HTMLElement);
  fireEvent.click(iaButtons[1] as HTMLElement);
  expect(onOpenPdfSummary).toHaveBeenCalledTimes(3);

  fireEvent.click(screen.getByRole("link", { name: "MSP (1)" }));
  expect(onNavigate).toHaveBeenCalledWith("/organismo/msp");

  fireEvent.click(screen.getByRole("button", { name: "Explicar con Asistente IA" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringMatching(/^\/asistente\?q=/));
});

test("PersonaPage renders Senado gap states and 404 error view", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        identidad: {
          slug: "sen-1",
          canonical_name: "Senador Uno",
          camara: "Cámara de Senadores",
          legislatura: "50",
        },
        escala_salarial_cargo: { disponible: false, nota: "No disponible" },
        asistencias: { disponible: false, motivo_brecha: "Sin datos" },
        declaraciones_jutep: { disponible: false, total: 0, items: [], motivo_brecha: "Escaneadas" },
        pedidos_informes: { disponible: false, motivo_brecha: "Timeout origen" },
        brechas_conocidas: [],
      }),
    })) as unknown as typeof fetch,
  );

  const { rerender } = render(
    <PersonaPage slug="sen-1" onNavigate={vi.fn()} onOpenPdfSummary={vi.fn()} />,
  );
  expect(await screen.findByText("Sin dato abierto")).toBeInTheDocument();
  expect(screen.getByText("Timeout origen")).toBeInTheDocument();

  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 404,
      json: async () => ({ detail: "No encontrado" }),
    })) as unknown as typeof fetch,
  );
  rerender(<PersonaPage slug="no-existe" onNavigate={vi.fn()} onOpenPdfSummary={vi.fn()} />);
  expect(await screen.findByText("Legislador/a no encontrado/a")).toBeInTheDocument();
});

test("PersonaPage handles curated DDJJ, unlinked organism chip, and missing PDF urls", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        identidad: {
          slug: "dip-2",
          canonical_name: "Dip Dos",
          camara: "Cámara de Representantes",
          legislatura: "50",
          departamento: "Nacional",
        },
        escala_salarial_cargo: { disponible: false, nota: "Nota escala" },
        asistencias: { disponible: false },
        declaraciones_jutep: {
          disponible: true,
          total: 1,
          items: [{ nombre: "Dip Dos", match_confidence: "curated_manual" }],
        },
        pedidos_informes: {
          disponible: true,
          total_pedidos: 1,
          contestados: 0,
          sin_respuesta_o_vencidos: 1,
          por_organismo: [{ organismo_nombre: "Org Sin Slug", cantidad: 1 }],
          items: [{ organismo_nombre: "Org Sin Slug", tema: "Tema X", estado: "PENDIENTE" }],
        },
        brechas_conocidas: [],
      }),
    })) as unknown as typeof fetch,
  );
  render(<PersonaPage slug="dip-2" onNavigate={vi.fn()} onOpenPdfSummary={vi.fn()} />);
  expect(await screen.findByText("Curado")).toBeInTheDocument();
  expect(screen.getByText("Org Sin Slug (1)")).toBeInTheDocument();
  expect(screen.getByText("Tema X")).toBeInTheDocument();
});
