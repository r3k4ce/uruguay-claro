import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ParlamentoPage } from "./ParlamentoPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders salaries, proyectos, pedidos, diputados chips, and opens doc reader", async () => {
  const onOpenDoc = vi.fn();
  const onNavigate = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/parlamento/resumen")) {
        return {
          ok: true,
          json: async () => ({
            remuneraciones_politicas: [
              {
                cargo: "Senador",
                camara: "Senado",
                ocupados: 30,
                total_nominal: 400000,
                sueldo_basico: 300000,
                gastos_representacion: 100000,
              },
            ],
            por_partido: [{ partido: "Frente Amplio", cantidad: 48 }],
            pedidos_total: 10,
            pedidos_contestados: 4,
            pedidos_recientes: [
              {
                organismo: "ASSE",
                fecha: "2026-11-01",
                estado: "Contestado",
                tema: "Ambulancias",
                autores: "Dip. Pérez",
                url_oficio: "https://parlamento.gub.uy/oficio.pdf",
                url_contestacion: "https://parlamento.gub.uy/resp.pdf",
              },
            ],
            comisiones_vigentes: 18,
          }),
        };
      }
      if (url.includes("/api/parlamento/proyectos")) {
        return {
          ok: true,
          json: async () => ({
            proyectos: [
              {
                tipo_proyecto: "Proyecto",
                asunto_nro: "123",
                titulo: "Ley de salud digital",
                url: "https://parlamento.gub.uy/p123",
              },
            ],
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          items: [{ nombre: "Ana Gómez", partido: "Frente Amplio", departamento: "Montevideo" }],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<ParlamentoPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />);
  expect(await screen.findByText(/Senador \(30\)/i)).toBeInTheDocument();
  expect(await screen.findByText("Ley de salud digital")).toBeInTheDocument();
  expect(await screen.findByText("Ana Gómez")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Leer oficio" }));
  expect(onOpenDoc).toHaveBeenCalledWith(expect.objectContaining({ url: "https://parlamento.gub.uy/oficio.pdf" }));
  fireEvent.click(screen.getByRole("button", { name: "Leer contestación" }));
  expect(onOpenDoc).toHaveBeenCalledWith(expect.objectContaining({ url: "https://parlamento.gub.uy/resp.pdf" }));

  fireEvent.click(screen.getByRole("button", { name: /Frente Amplio \(48\)/i }));
  fireEvent.click(screen.getByRole("button", { name: "Explicar sueldos →" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringContaining("/asistente?q="));

  fireEvent.click(screen.getByRole("button", { name: "Leer ficha acá" }));
  expect(onOpenDoc).toHaveBeenCalledWith(expect.objectContaining({ url: "https://parlamento.gub.uy/p123" }));
  fireEvent.click(screen.getByRole("button", { name: /Pedidos sin respuesta y censura/i }));

  fireEvent.change(screen.getByPlaceholderText(/salud, educación/i), { target: { value: "educación" } });
  fireEvent.submit(screen.getByPlaceholderText(/salud, educación/i).closest("form") as HTMLFormElement);
  fireEvent.change(screen.getByPlaceholderText(/licencias, ASSE/i), { target: { value: "ASSE" } });
  fireEvent.submit(screen.getByPlaceholderText(/licencias, ASSE/i).closest("form") as HTMLFormElement);
  fireEvent.change(screen.getByPlaceholderText(/Montevideo, Canelones/i), { target: { value: "Canelones" } });
  fireEvent.submit(screen.getByPlaceholderText(/Montevideo, Canelones/i).closest("form") as HTMLFormElement);
  expect(await screen.findAllByRole("button", { name: "Explicar →" })).not.toHaveLength(0);
});

test("handles Parlamento error and filter states cleanly", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/parlamento/resumen")) {
        return { ok: false, status: 500, json: async () => ({ detail: "sin datos" }) };
      }
      if (url.includes("/api/parlamento/proyectos")) {
        return { ok: true, json: async () => ({ proyectos: [] }) };
      }
      return { ok: true, json: async () => ({ items: [] }) };
    }) as unknown as typeof fetch,
  );

  render(<ParlamentoPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText(/Sin coincidencias/i)).toBeInTheDocument();
  expect(screen.getByText(/Sin pedidos de informes para esa búsqueda/i)).toBeInTheDocument();
});

test("renders sparse pedido and proyecto fields without optional links", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/parlamento/resumen")) {
        return {
          ok: true,
          json: async () => ({
            remuneraciones_politicas: [
              { cargo: "Diputado", camara: "Representantes", ocupados: 99, total_nominal: 380000, sueldo_basico: 280000, gastos_representacion: 100000 },
            ],
            por_partido: [],
            pedidos_total: 1,
            pedidos_contestados: 0,
            pedidos_recientes: [{}],
            comisiones_vigentes: 10,
          }),
        };
      }
      if (url.includes("/api/parlamento/proyectos")) {
        return { ok: true, json: async () => ({ proyectos: [{ ultima_actuacion: "Comisión" }] }) };
      }
      return { ok: true, json: async () => ({ items: [{ nombre: "Luis", hoja_votacion: "71" }] }) };
    }) as unknown as typeof fetch,
  );
  render(<ParlamentoPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText(/Diputado \(99\)/i)).toBeInTheDocument();
  expect(await screen.findByText(/Lista 71/i)).toBeInTheDocument();
});
