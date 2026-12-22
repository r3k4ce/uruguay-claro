import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { SemanaPage } from "./SemanaPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders all 6 tabs, switches to concursos inline detail, and opens doc modal", async () => {
  const onOpenDoc = vi.fn();
  const onNavigate = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/concursos/c1")) {
        return {
          ok: true,
          json: async () => ({
            llamado: { descripcion_tareas: "Atención al ciudadano", requisitos: "Secundaria" },
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          actualizado_en: "2026-12-22T00:00:00Z",
          leyes: [{ nro_ley: "20446", titulo: "Ley de Presupuesto", url_impo: "https://www.impo.com.uy/20446" }],
          llamados: [{ organismo: "MS*", titulo: "Llamado ministro", fecha: "2026-12-20", url: "https://parlamento.gub.uy/ll1" }],
          pedidos: [{ organismo: "MEF", iniciante: "Dip. Silva", titulo: "Pedido deuda", fecha: "2026-12-19", url: "https://parlamento.gub.uy/pd1" }],
          concursos: [{ id: "c1", numero: "5001", titulo: "Administrativo", organismo: "BPS", fecha_cierre: "2026-12-30", salario: "$U 55.000", url: "https://www.uruguayconcursa.gub.uy/c1" }],
          compras: [
            { tipo_compra: "Licitación", titulo: "Ambulancias", organismo: "ASSE", monto: 100000, moneda: "UYU" },
            { titulo: "Equipamiento", unidad_compradora: "MSP", monto: 0, moneda: "USD" },
          ],
          diario_oficial: { fecha_edicion: "2026-12-21", url_edicion: "https://www.impo.com.uy/do", items: [{ resumen: "Aviso oficial" }] },
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<SemanaPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />);
  expect(await screen.findByText("Ley de Presupuesto")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Leer acá" }));
  expect(onOpenDoc).toHaveBeenCalled();

  fireEvent.click(screen.getByRole("tab", { name: /Empleo público/i }));
  fireEvent.click(await screen.findByRole("button", { name: "Ver requisitos acá" }));
  expect(await screen.findByText("Atención al ciudadano")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ocultar" }));

  fireEvent.click(screen.getByRole("tab", { name: /Compras/i }));
  expect(await screen.findByText("Ambulancias")).toBeInTheDocument();
  expect(screen.getByText(/Sin monto informado/i)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: /Diario Oficial/i }));
  expect(await screen.findByText("Aviso oficial")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: /Llamados/i }));
  expect(await screen.findByText("Llamado ministro")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: /Pedidos/i }));
  expect(await screen.findByText("Pedido deuda")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
  expect(await screen.findByText("Pedido deuda")).toBeInTheDocument();
});

test("handles Semana fetch error cleanly", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 500,
      json: async () => ({ detail: "sin conexión" }),
    })) as unknown as typeof fetch,
  );
  render(<SemanaPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText(/No se pudo cargar la actividad reciente/i)).toBeInTheDocument();
});

test("handles Concurso detail error cleanly", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/concursos/c9")) {
        return { ok: false, status: 500, json: async () => ({ detail: "error" }) };
      }
      return {
        ok: true,
        json: async () => ({
          leyes: [],
          llamados: [],
          pedidos: [],
          concursos: [{ id: "c9", numero: "9999", titulo: "Técnico", organismo: "ANTEL" }],
          compras: [],
          diario_oficial: { items: [] },
        }),
      };
    }) as unknown as typeof fetch,
  );
  render(<SemanaPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  fireEvent.click(screen.getByRole("tab", { name: /Empleo público/i }));
  fireEvent.click(await screen.findByRole("button", { name: "Ver requisitos acá" }));
  expect(await screen.findByText(/No se pudo abrir la ficha completa/i)).toBeInTheDocument();
});
