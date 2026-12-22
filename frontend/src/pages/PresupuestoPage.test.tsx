import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { PresupuestoPage } from "./PresupuestoPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders KPIs, evolution strip, bar charts, year switch, and program search", async () => {
  const onNavigate = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/presupuesto/resumen")) {
        return {
          ok: true,
          json: async () => ({
            anio: url.includes("2027") ? 2027 : 2026,
            totales_gastos: { "2026": 100e9, "2027": 105e9, "2028": 110e9, "2029": 115e9 },
            total_recursos_anio: 95e9,
            areas: [
              { grupo: "Educación", monto_uyu: 20e9, porcentaje_total: 20 },
              { grupo: "Salud", monto_uyu: 15e9, porcentaje_total: 15 },
            ],
            instituciones: [{ grupo: "ASSE", monto_uyu: 12e9, porcentaje_total: 12 }],
            tipos_gasto: [{ grupo: "Funcionamiento", monto_uyu: 80e9, porcentaje_total: 80 }],
            recursos_clases: [{ grupo: "IVA", monto_uyu: 40e9, porcentaje_total: 42 }],
            puestos_resumen: { total_puestos: 300000, ocupados: 280000, vacantes: 20000 },
            puestos_instituciones: [],
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          anio: 2027,
          gastos: {
            total_filtrado_uyu: 12e9,
            items: [{ grupo: "Atención primaria", monto_uyu: 12e9, porcentaje_total: 12 }],
          },
          puestos: {
            resumen: { ocupados: 1000, vacantes: 50 },
            items: [{ grupo: "ASSE", ocupados: 1000, vacantes: 50, importe_mensual_uyu: 2e9 }],
          },
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<PresupuestoPage onNavigate={onNavigate} />);
  expect(await screen.findByText("35.0%")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "2027" }));
  expect(await screen.findByText("Gasto total 2027")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /Educación/i }));
  expect(await screen.findByText("Atención primaria")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Explicar" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringContaining("/asistente?q="));
});
