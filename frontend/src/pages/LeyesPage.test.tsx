import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { LeyesPage } from "./LeyesPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("loads norms, renders articles, filters globally, and links to Digesto and Asistente", async () => {
  const onNavigate = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/normas") {
        return {
          ok: true,
          json: async () => ({
            normas: [
              {
                id: "c1",
                tipo: "constitucion",
                tipo_norma: "Constitución",
                nro_norma: "1",
                anio_norma: 1967,
                nombre_norma: "Constitución Nacional",
                url_oficial: "https://www.impo.com.uy/bases/constitucion/1967-1967",
                articulos_count: 332,
              },
            ],
          }),
        };
      }
      if (url.startsWith("/api/normas/detalle")) {
        return {
          ok: true,
          json: async () => ({
            norma: {
              id: "c1",
              tipo: "constitucion",
              tipo_norma: "Constitución",
              nro_norma: "1",
              anio_norma: 1967,
              nombre_norma: "Constitución Nacional",
              url_oficial: "https://www.impo.com.uy/bases/constitucion/1967-1967",
              articulos_count: 332,
            },
            articulos: [
              {
                nro_articulo: "1",
                titulo_articulo: "Artículo 1",
                texto_articulo: "La República Oriental del Uruguay es la asociación política...",
                url_articulo: "https://www.impo.com.uy/bases/constitucion/1967-1967/1",
                notas_articulo: "Texto vigente.",
              },
              {
                nro_articulo: "2",
                titulos_articulo: "Capítulo I",
                texto_articulo: "Ella es y será para siempre libre.",
              },
            ],
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          total: 1,
          articulos: [
            {
              norma_id: "c1",
              tipo_norma: "Ley",
              nro_norma: "18381",
              anio_norma: 2008,
              nombre_norma: "Acceso",
              nro_articulo: "5",
              titulo_articulo: "Artículo 5",
              texto_articulo: "Derecho de acceso a la información pública.",
              url_articulo: "https://www.impo.com.uy/bases/leyes/18381-2008/5",
            },
          ],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<LeyesPage onNavigate={onNavigate} />);
  expect(await screen.findByText("Artículo 1")).toBeInTheDocument();
  expect(screen.getByText("Texto vigente.")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /Buscar en todo el Digesto IMPO/i }));
  expect(onNavigate).toHaveBeenCalledWith("/digesto");

  fireEvent.change(screen.getByPlaceholderText(/portabilidad/i), {
    target: { value: "acceso" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText(/1 artículo encontrados|artículo encontrado/i)).toBeInTheDocument();

  fireEvent.click(screen.getAllByRole("button", { name: "Explicar →" })[0] as HTMLElement);
  expect(onNavigate).toHaveBeenCalledWith(expect.stringContaining("/asistente?q="));

  fireEvent.click(screen.getByRole("button", { name: "Ver norma" }));
  fireEvent.click(screen.getByRole("button", { name: /Cerrar/i }));
  fireEvent.change(screen.getByPlaceholderText(/Filtrar por nombre/i), { target: { value: "Const" } });
  fireEvent.change(screen.getByPlaceholderText(/Buscar dentro de esta norma/i), { target: { value: "República" } });
  fireEvent.click(screen.getByRole("button", { name: "Filtrar" }));
  fireEvent.click(screen.getByRole("button", { name: "Todo" }));
  fireEvent.click((await screen.findAllByRole("button", { name: "Explicar →" }))[0] as HTMLElement);
  fireEvent.click(screen.getByRole("button", { name: /Todas las normas/i }));
  expect(await screen.findByText("Artículo 1")).toBeInTheDocument();
});

test("handles Leyes empty search and error states", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/normas") {
        return { ok: false, status: 500, json: async () => ({ detail: "sin red" }) };
      }
      return { ok: true, json: async () => ({ total: 0, articulos: [] }) };
    }) as unknown as typeof fetch,
  );

  render(<LeyesPage onNavigate={vi.fn()} />);
  expect(await screen.findByText(/No se pudieron cargar las normas/i)).toBeInTheDocument();
  fireEvent.change(screen.getByPlaceholderText(/portabilidad/i), { target: { value: "zzzz" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText(/Sin coincidencias/i)).toBeInTheDocument();
});

test("handles Leyes global search error and reader error", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/normas") {
        return {
          ok: true,
          json: async () => ({
            normas: [{ id: "l1", tipo: "ley", tipo_norma: "Ley", nro_norma: "18381", anio_norma: 2008, nombre_norma: "Acceso", url_oficial: "https://www.impo.com.uy/l1", articulos_count: 1 }],
          }),
        };
      }
      if (url.startsWith("/api/normas/detalle")) {
        return { ok: false, status: 500, json: async () => ({ detail: "detalle fail" }) };
      }
      return { ok: false, status: 500, json: async () => ({ detail: "search fail" }) };
    }) as unknown as typeof fetch,
  );
  render(<LeyesPage onNavigate={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: /Ley N° 18381/i }));
  fireEvent.change(screen.getByPlaceholderText(/portabilidad/i), { target: { value: "acceso" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText(/Error al buscar en las normas/i)).toBeInTheDocument();
});
