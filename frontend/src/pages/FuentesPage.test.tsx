import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { FuentesPage } from "./FuentesPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders live and synced sources, maps routes, and refreshes", async () => {
  const onNavigate = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({
        auto_sync: {
          enabled: true,
          ultimo_chequeo: "2026-12-22T03:00:00Z",
          intervalo_chequeo_min: 30,
        },
        compras_fecha_max: "2026-12-20",
        en_vivo: [
          { fuente: "Banco Central (BCU)" },
          { fuente: "Parlamento abierto" },
          { fuente: "Otra fuente" },
        ],
        sincronizadas: [
          { fuente: "ARCE", estado: "ok", registros: 5000, cadencia: "Diaria", ultima_actualizacion: "2026-12-21T10:00:00Z" },
          { fuente: "JUTEP", estado: "pendiente", registros: 0, cadencia: "Semanal" },
          { fuente: "IMPO", estado: "error", registros: 10, ultima_actualizacion: "invalida" },
        ],
      }),
    })) as unknown as typeof fetch,
  );

  render(<FuentesPage onNavigate={onNavigate} />);
  expect(await screen.findByText("Activa y funcionando")).toBeInTheDocument();
  expect(screen.getByText("Al día")).toBeInTheDocument();
  expect(screen.getByText("Pendiente")).toBeInTheDocument();
  expect(screen.getByText("En revisión")).toBeInTheDocument();

  fireEvent.click(screen.getAllByRole("button", { name: "Abrir sección →" })[0] as HTMLElement);
  expect(onNavigate).toHaveBeenCalledWith("/calculadoras");
  fireEvent.click(screen.getByRole("button", { name: "¿Qué información incluye? →" }));
  fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
  expect(await screen.findByText("Activa y funcionando")).toBeInTheDocument();
});

test("handles Fuentes fetch error cleanly", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({ ok: false, status: 500, json: async () => ({ detail: "fail" }) })) as unknown as typeof fetch,
  );
  render(<FuentesPage onNavigate={vi.fn()} />);
  expect(await screen.findByText(/No se pudo verificar el estado/i)).toBeInTheDocument();
});
