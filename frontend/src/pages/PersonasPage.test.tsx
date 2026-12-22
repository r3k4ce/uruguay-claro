import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { PersonasPage } from "./PersonasPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test("PersonasPage distinguishes Senado and Diputados badges, DDJJ, pedidos, and navigates", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        total: 2,
        items: [
          {
            slug: "senadora-uno",
            canonical_name: "Senadora Uno",
            camara: "Cámara de Senadores",
            cargo: "Vicepresidenta",
            partido: "Frente Amplio",
            departamento: "Montevideo",
            asistencia_pct: 95,
            ddjj_count: 2,
            pedidos_count: 0,
          },
          {
            slug: "diputado-dos",
            canonical_name: "Diputado Dos",
            camara: "Cámara de Representantes",
            cargo: "Diputado/a",
            partido: "Nacional",
            departamento: "Canelones",
            asistencia_pct: null,
            ddjj_count: 0,
            pedidos_count: 7,
          },
        ],
      }),
    })) as unknown as typeof fetch,
  );

  const onNavigate = vi.fn();
  render(<PersonasPage onNavigate={onNavigate} />);

  expect(await screen.findByText("2 legisladores/suplentes")).toBeInTheDocument();
  const table = within(screen.getByRole("table"));
  expect(table.getByText("Senado")).toBeInTheDocument();
  expect(table.getByText("Vicepresidenta")).toBeInTheDocument();
  expect(table.getByText("Diputados")).toBeInTheDocument();
  expect(table.getByText("Partido Nacional")).toBeInTheDocument();
  expect(table.getByText("95%")).toBeInTheDocument();
  expect(table.getByText("7")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: "Diputado Dos" }));
  expect(onNavigate).toHaveBeenCalledWith("/persona/diputado-dos");
});

test("PersonasPage filters by camera, party, and debounced search and handles empty/error", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const requestedUrls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      requestedUrls.push(String(input));
      return { ok: true, status: 200, json: async () => ({ total: 0, items: [] }) };
    }) as unknown as typeof fetch,
  );

  render(<PersonasPage onNavigate={vi.fn()} />);
  expect(
    await screen.findByText("No se encontraron legisladores con esos filtros."),
  ).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText("Cámara"), { target: { value: "senadores" } });
  fireEvent.change(screen.getByLabelText("Partido"), { target: { value: "Frente Amplio" } });
  fireEvent.change(screen.getByLabelText("Buscar legislador"), { target: { value: "Gómez" } });
  await vi.advanceTimersByTimeAsync(220);

  await waitFor(() => {
    expect(
      requestedUrls.some(
        (u) =>
          u.includes("camara=senadores") &&
          u.includes("partido=Frente+Amplio") &&
          u.includes("q=G%C3%B3mez"),
      ),
    ).toBe(true);
  });

  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 500,
      json: async () => ({ detail: "Error Parlamento" }),
    })) as unknown as typeof fetch,
  );
  fireEvent.change(screen.getByLabelText("Cámara"), { target: { value: "diputados" } });
  expect(await screen.findByText("Error Parlamento")).toBeInTheDocument();
});
