import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { CatalogoPage } from "./CatalogoPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("loads CKAN datasets, expands inline resource preview, and triggers assistant explain", async () => {
  const onNavigate = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/catalogo/buscar")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            source: "en_vivo",
            datasets: [
              {
                title: "Registro RUPE 2026",
                organization: "ARCE",
                notes: "Proveedores activos del Estado.",
                metadata_modified: "2026-12-01",
                url: "https://catalogodatos.gub.uy/dataset/rupe",
                resources: [
                  {
                    id: "res-1",
                    name: "Proveedores CSV",
                    format: "CSV",
                    datastore_active: true,
                    url: "https://catalogodatos.gub.uy/dataset/rupe.csv",
                  },
                  {
                    id: "res-2",
                    name: "Resumen JSON",
                    format: "JSON",
                    datastore_active: false,
                    url: "https://catalogodatos.gub.uy/dataset/rupe.json",
                  },
                ],
              },
            ],
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          campos: ["RUT", "Razon"],
          filas: [{ RUT: "211337530015", Razon: "ANTEL" }],
          total_registros: 1,
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<CatalogoPage onNavigate={onNavigate} />);
  expect(await screen.findByText("Registro RUPE 2026")).toBeInTheDocument();
  expect(screen.getByText("Actualizado")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Ver datos acá" }));
  expect(await screen.findByText("ANTEL")).toBeInTheDocument();
  fireEvent.change(screen.getByPlaceholderText(/Filtrar filas/i), { target: { value: "ANTEL" } });
  fireEvent.submit(screen.getByPlaceholderText(/Filtrar filas/i).closest("form") as HTMLFormElement);
  fireEvent.change(await screen.findByDisplayValue("Proveedores CSV"), { target: { value: "1" } });
  expect(await screen.findByText("ANTEL")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ocultar datos" }));
  fireEvent.click(screen.getByRole("button", { name: "Explicar" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringContaining("/asistente?q="));
  fireEvent.click(screen.getByRole("checkbox", { name: /Solo Transparencia/i }));
  expect(await screen.findByText("Registro RUPE 2026")).toBeInTheDocument();
});

test("handles Catalogo preview error, empty rows, and null/object cells", async () => {
  let mode: "empty" | "object" | "error" = "object";
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/catalogo/buscar")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            source: "cache",
            datasets: [
              {
                title: "Dataset Mixto",
                url: "https://catalogodatos.gub.uy/dataset/mixto",
                resources: [
                  {
                    id: "r1",
                    name: "Mixto CSV",
                    format: "CSV",
                    datastore_active: true,
                    url: "https://catalogodatos.gub.uy/dataset/mixto.csv",
                  },
                ],
              },
            ],
          }),
        };
      }
      if (mode === "error") {
        return { ok: false, status: 500, json: async () => ({ detail: "sin vista previa" }) };
      }
      if (mode === "empty") {
        return { ok: true, json: async () => ({ campos: ["A"], filas: [], es_total_filtrado: true, total_coincidencias_filtro: 0 }) };
      }
      return {
        ok: true,
        json: async () => ({
          campos: ["A", "B", "C"],
          filas: [{ A: null, B: { k: 1 }, C: "ok" }],
          total_registros: 1,
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<CatalogoPage onNavigate={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "Ver datos acá" }));
  expect(await screen.findByText('{"k":1}')).toBeInTheDocument();

  mode = "empty";
  fireEvent.submit(screen.getByPlaceholderText(/Filtrar filas/i).closest("form") as HTMLFormElement);
  expect(await screen.findByText("Sin filas coincidentes.")).toBeInTheDocument();

  mode = "error";
  fireEvent.submit(screen.getByPlaceholderText(/Filtrar filas/i).closest("form") as HTMLFormElement);
  expect(await screen.findByText(/sin vista previa|no permite vista previa/i)).toBeInTheDocument();
});

test("handles Catalogo search input, empty result, and error state", async () => {
  let fail = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      if (fail) {
        return { ok: false, status: 500, json: async () => ({ detail: "Error CKAN" }) };
      }
      return { ok: true, json: async () => ({ total: 0, source: "cache", datasets: [] }) };
    }) as unknown as typeof fetch,
  );

  render(<CatalogoPage onNavigate={vi.fn()} />);
  expect(await screen.findByText(/Sin publicaciones con ese criterio/i)).toBeInTheDocument();
  fail = true;
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "salud" } });
  fireEvent.submit(screen.getByRole("searchbox").closest("form") as HTMLFormElement);
  expect(await screen.findByText(/No se pudieron cargar las publicaciones/i)).toBeInTheDocument();
});
