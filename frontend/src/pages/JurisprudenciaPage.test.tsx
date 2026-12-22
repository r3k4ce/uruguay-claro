import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { JurisprudenciaPage } from "./JurisprudenciaPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("loads BJN sentences, opens inline sentence modal, switches presets, and handles sede filter", async () => {
  const onNavigate = vi.fn();
  const onOpenDoc = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({
        total: 120,
        total_aproximado: true,
        sentencias: [
          {
            sede: "Suprema Corte de Justicia",
            numero: "55/2026",
            fecha: "2026-10-01",
            tipo: "Definitiva",
            materias: ["Laboral"],
            importancia: "Alta",
            tematizaciones: ["Despido abusivo"],
            extracto: "La Corte analiza la procedencia del despido abusivo.",
            texto_completo: "VISTOS: texto completo de la sentencia.",
            url: "https://bjn.poderjudicial.gub.uy/s55",
            ficha: "1-2026",
            procedimiento: "Casación",
            firmantes: ["Ministro A"],
            truncado: true,
          },
        ],
      }),
    })) as unknown as typeof fetch,
  );

  render(<JurisprudenciaPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />);
  expect(await screen.findByText(/Sentencia 55\/2026/i)).toBeInTheDocument();
  expect(screen.getByText(/Más de 120 sentencias/i)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Leer sentencia" }));
  expect(onOpenDoc).toHaveBeenCalledWith(
    expect.objectContaining({
      title: "Sentencia 55/2026 · 2026-10-01",
      text: expect.stringContaining("VISTOS: texto completo"),
    }),
  );

  fireEvent.click(screen.getByRole("button", { name: "Explicar" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringContaining("/asistente?q="));

  fireEvent.click(screen.getByRole("button", { name: "Acción de amparo" }));
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "Suprema Corte de Justicia" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText(/Sentencia 55\/2026/i)).toBeInTheDocument();
});

test("handles BJN error response, empty list, and network failure", async () => {
  let mode: "empty" | "apierr" | "neterr" = "empty";
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      if (mode === "neterr") {
        return { ok: false, status: 500, json: async () => ({ detail: "fail" }) };
      }
      if (mode === "apierr") {
        return { ok: true, json: async () => ({ error: "BJN sin respuesta." }) };
      }
      return { ok: true, json: async () => ({ total: 0, sentencias: [] }) };
    }) as unknown as typeof fetch,
  );
  render(<JurisprudenciaPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText(/Sin sentencias para/i)).toBeInTheDocument();

  mode = "apierr";
  fireEvent.click(screen.getByRole("button", { name: "Daño moral" }));
  expect(await screen.findByText("BJN sin respuesta.")).toBeInTheDocument();

  mode = "neterr";
  fireEvent.click(screen.getByRole("button", { name: "Pensión alimenticia" }));
  expect(await screen.findByText(/No se pudo consultar la Base de Jurisprudencia/i)).toBeInTheDocument();
});

test("renders sparse sentence card and opens sentence on card click", async () => {
  const onOpenDoc = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({
        sentencias: [
          { extracto: "Extracto corto sin firmantes." },
          { sede: "TAC", numero: "9" },
        ],
      }),
    })) as unknown as typeof fetch,
  );
  render(<JurisprudenciaPage onNavigate={vi.fn()} onOpenDoc={onOpenDoc} />);
  const excerpt = await screen.findByText("Extracto corto sin firmantes.");
  fireEvent.click(excerpt.closest("article") as HTMLElement);
  expect(onOpenDoc).toHaveBeenCalled();
});
