import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ProveedoresPage } from "./ProveedoresPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test("ProveedoresPage hydrates ?anio=, renders strict currency + RUPE badge, and preserves anio on links", async () => {
  const requestedUrls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      requestedUrls.push(String(input));
      return {
        ok: true,
        status: 200,
        json: async () => ({
          total: 1,
          moneda: "UYU",
          items: [
            {
              slug: "211337530015",
              rut: "211337530015",
              canonical_name: "Alfa S.A.",
              departamento: "Montevideo",
              rupe_estado: "ACTIVO",
              adjudicaciones: 8,
              organismos_distintos: 3,
              total_monto: 12_500_000,
            },
          ],
        }),
      };
    }) as unknown as typeof fetch,
  );

  const onNavigate = vi.fn();
  render(<ProveedoresPage search="?anio=2025" onNavigate={onNavigate} />);

  expect(await screen.findByText("Alfa S.A.")).toBeInTheDocument();
  const table = within(screen.getByRole("table"));
  expect(table.getByText("ACTIVO")).toBeInTheDocument();
  expect(table.getByText("211337530015")).toBeInTheDocument();
  expect(requestedUrls.some((u) => u.includes("anio=2025") && u.includes("moneda=UYU"))).toBe(true);

  fireEvent.click(screen.getByRole("link", { name: "Alfa S.A." }));
  expect(onNavigate).toHaveBeenCalledWith("/proveedor/211337530015?anio=2025");
});

test("ProveedoresPage handles currency/status/sort filters, C.I. privacy block, empty and error states", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const requestedUrls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      requestedUrls.push(url);
      if (url.includes("q=41234567")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            total: 0,
            moneda: "USD",
            blocked_privacy: true,
            aviso: "Bloqueado por Ley 18.331",
            items: [],
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ total: 0, moneda: "USD", items: [] }),
      };
    }) as unknown as typeof fetch,
  );

  const { rerender } = render(<ProveedoresPage search="" onNavigate={vi.fn()} />);
  fireEvent.change(screen.getByLabelText("Moneda"), { target: { value: "USD" } });
  fireEvent.change(screen.getByLabelText("Estado RUPE"), { target: { value: "SUSPENDIDO" } });
  fireEvent.change(screen.getByLabelText("Ordenar proveedores"), {
    target: { value: "adjudicaciones" },
  });
  expect(await screen.findByText(/Sin proveedores coincidentes en USD/)).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText("Buscar proveedor"), { target: { value: "41234567" } });
  await vi.advanceTimersByTimeAsync(220);
  expect(await screen.findByText("Bloqueado por Ley 18.331")).toBeInTheDocument();

  await waitFor(() => {
    expect(
      requestedUrls.some(
        (u) =>
          u.includes("moneda=USD") &&
          u.includes("estado=SUSPENDIDO") &&
          u.includes("sort=adjudicaciones"),
      ),
    ).toBe(true);
  });

  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 500,
      json: async () => ({ detail: "Fallo RUPE" }),
    })) as unknown as typeof fetch,
  );
  rerender(<ProveedoresPage search="?anio=2024" onNavigate={vi.fn()} />);
  fireEvent.change(screen.getByLabelText("Año"), { target: { value: "2024" } });
  expect(await screen.findByText("Fallo RUPE")).toBeInTheDocument();
});
