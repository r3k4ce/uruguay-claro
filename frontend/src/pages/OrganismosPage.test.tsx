import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { OrganismosPage } from "./OrganismosPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test("OrganismosPage loads directory, renders badges, handles No aplica budget, and navigates", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        total: 2,
        items: [
          {
            slug: "msp",
            canonical_name: "Ministerio de Salud Pública",
            short_name: "MSP",
            entity_type: "organismo",
            clasificacion: "Administración Central",
            presupuesto_2026_uyu: 25_000_000_000,
            compras_count: 140,
            pedidos_count: 12,
          },
          {
            slug: "hospital-maciel",
            canonical_name: "Hospital Maciel",
            entity_type: "ue",
            clasificacion: "Art. 220",
            presupuesto_2026_uyu: null,
            compras_count: 35,
            pedidos_count: 0,
          },
        ],
      }),
    })) as unknown as typeof fetch,
  );

  const onNavigate = vi.fn();
  render(<OrganismosPage onNavigate={onNavigate} />);

  expect(await screen.findByText("2 resultados")).toBeInTheDocument();
  expect(screen.getByText("MSP")).toBeInTheDocument();
  expect(screen.getByText("UE")).toBeInTheDocument();
  expect(screen.getByText("No aplica")).toBeInTheDocument();
  expect(screen.getByText("140")).toBeInTheDocument();
  expect(screen.getByText("—")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: "Ministerio de Salud Pública" }));
  expect(onNavigate).toHaveBeenCalledWith("/organismo/msp");
});

test("OrganismosPage re-fetches on search, clasificacion, sort, and include_ues filters", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const requestedUrls: string[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    requestedUrls.push(String(input));
    return {
      ok: true,
      status: 200,
      json: async () => ({ total: 0, items: [] }),
    };
  });
  vi.stubGlobal("fetch", fetchMock as unknown as typeof fetch);

  render(<OrganismosPage onNavigate={vi.fn()} />);
  expect(await screen.findByText("No se encontraron organismos con esos filtros.")).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText("Clasificación"), { target: { value: "Art. 221" } });
  fireEvent.change(screen.getByLabelText("Ordenar organismos"), { target: { value: "presupuesto" } });
  fireEvent.click(screen.getByLabelText("Incluir Unidades Ejecutoras"));
  fireEvent.change(screen.getByLabelText("Filtrar organismos"), { target: { value: "UTE" } });
  await vi.advanceTimersByTimeAsync(220);

  await waitFor(() => {
    expect(
      requestedUrls.some(
        (u) =>
          u.includes("q=UTE") &&
          u.includes("clasificacion=Art.+221") &&
          u.includes("sort=presupuesto") &&
          u.includes("include_ues=true"),
      ),
    ).toBe(true);
  });
});

test("OrganismosPage renders error notice when API fails", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 500,
      json: async () => ({ detail: "Error consultando organismos" }),
    })) as unknown as typeof fetch,
  );

  render(<OrganismosPage onNavigate={vi.fn()} />);
  expect(await screen.findByText("Error consultando organismos")).toBeInTheDocument();
});
