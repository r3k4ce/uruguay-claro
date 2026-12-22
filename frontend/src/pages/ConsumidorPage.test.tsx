import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ConsumidorPage } from "./ConsumidorPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders KPIs, SIPC products, MEF news, presets, and establishments table", async () => {
  const onNavigate = vi.fn();
  const onOpenDoc = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/consumidor/establecimientos")) {
        return {
          ok: true,
          json: async () => ({
            campos: ["Comercio", "Depto"],
            filas: [{ Comercio: "Disco", Depto: "Montevideo" }],
            total_registros: 1,
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          sipc: {
            total_productos_encontrados: 120,
            total_establecimientos_sipc: 930,
            productos: [{ nombre: "Aceite de girasol 900ml", producto: "Aceite", marca: "Óptimo" }],
          },
          noticias_mef: [{ titulo: "Alerta de consumo", url: "https://www.gub.uy/mef/alerta" }],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<ConsumidorPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />);
  expect(await screen.findByText("Aceite de girasol 900ml")).toBeInTheDocument();
  expect(screen.getByText("930")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Leer acá" }));
  expect(onOpenDoc).toHaveBeenCalledWith(expect.objectContaining({ url: "https://www.gub.uy/mef/alerta" }));
  fireEvent.click(screen.getByRole("button", { name: "Resumir →" }));
  fireEvent.click(screen.getByRole("button", { name: "Consultar precios →" }));
  fireEvent.click(screen.getByRole("button", { name: "Cómo hacer un reclamo →" }));
  expect(onNavigate).toHaveBeenCalledTimes(3);

  fireEvent.click(screen.getByRole("button", { name: "Arroz" }));
  fireEvent.change(screen.getByPlaceholderText(/Montevideo, Canelones/i), { target: { value: "Disco" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar locales" }));
  expect(await screen.findByText("Disco")).toBeInTheDocument();
});

test("handles empty and error states in Consumidor", async () => {
  let fail = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      if (fail) {
        return { ok: false, status: 500, json: async () => ({ detail: "fail" }) };
      }
      return { ok: true, json: async () => ({ sipc: { productos: [] }, noticias_mef: [] }) };
    }) as unknown as typeof fetch,
  );
  render(<ConsumidorPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText(/Sin productos encontrados/i)).toBeInTheDocument();
  expect(screen.getByText(/Sin comunicaciones recientes/i)).toBeInTheDocument();

  fail = true;
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText(/No se pudo consultar el catálogo SIPC/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Buscar locales" }));
  expect(await screen.findByText(/No se pudieron cargar los comercios/i)).toBeInTheDocument();
});
