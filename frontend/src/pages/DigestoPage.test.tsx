import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { DigestoPage } from "./DigestoPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("loads default norm, renders articles and vigencia notes, switches presets, and asks assistant", async () => {
  const onNavigate = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({
        tipo_norma: "Ley",
        nro_norma: "17250",
        anio_norma: 2000,
        nombre_norma: "Relaciones de Consumo",
        leyenda: "Derechos básicos del consumidor.",
        fecha_publicacion: "2000-08-17",
        referencias_norma: "Modificada por leyes posteriores.",
        aviso: "Texto actualizado.",
        url_oficial: "https://www.impo.com.uy/bases/leyes/17250-2000",
        total_articulos: 50,
        articulos: [
          {
            nro_articulo: "6",
            capitulo: "Capítulo II",
            titulo_articulo: "Artículo 6",
            texto: "Son derechos básicos del consumidor...",
            url_articulo: "https://www.impo.com.uy/bases/leyes/17250-2000/6",
            notas_vigencia: "Redacción vigente.",
          },
          {
            nro_articulo: "7",
            texto: "La oferta obliga.",
          },
        ],
      }),
    })) as unknown as typeof fetch,
  );

  render(<DigestoPage onNavigate={onNavigate} />);
  expect(await screen.findByText("Artículo 6")).toBeInTheDocument();
  expect(screen.getByText("Redacción vigente.")).toBeInTheDocument();
  expect(screen.getByText("Artículo 7")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Explicar en claro →" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringContaining("/asistente?q="));
  fireEvent.click(screen.getAllByRole("button", { name: "Explicar →" })[0] as HTMLElement);

  fireEvent.click(screen.getByRole("button", { name: "Ley de Alquileres" }));
  expect(await screen.findByText("Artículo 6")).toBeInTheDocument();

  fireEvent.change(screen.getByPlaceholderText(/alquileres, LUC/i), { target: { value: "LUC" } });
  fireEvent.change(screen.getByLabelText(/Tipo de norma/i), { target: { value: "constitucion" } });
  fireEvent.change(screen.getByLabelText(/Número/i), { target: { value: "" } });
  fireEvent.change(screen.getByLabelText(/Año/i), { target: { value: "" } });
  fireEvent.change(screen.getByLabelText(/Artículo puntual/i), { target: { value: "5" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar en vivo" }));
  expect(await screen.findByText("Artículo 6")).toBeInTheDocument();
});

test("handles Constitution header, empty articles, API error payload, and network error", async () => {
  let mode: "const" | "notfound" | "fail" = "const";
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      if (mode === "fail") {
        return { ok: false, status: 500, json: async () => ({ detail: "boom" }) };
      }
      if (mode === "notfound") {
        return { ok: true, json: async () => ({ error: "No pudimos ubicar esa norma." }) };
      }
      return {
        ok: true,
        json: async () => ({
          tipo_norma: "Constitución",
          nombre_norma: "Constitución Nacional",
          articulos: [],
        }),
      };
    }) as unknown as typeof fetch,
  );
  const onNavigate = vi.fn();
  render(<DigestoPage onNavigate={onNavigate} />);
  expect(await screen.findByText(/No se encontraron artículos/i)).toBeInTheDocument();

  mode = "notfound";
  fireEvent.click(screen.getByRole("button", { name: "Código Civil" }));
  expect(await screen.findByText("No pudimos ubicar esa norma.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Consultar con el Asistente →" }));
  expect(onNavigate).toHaveBeenCalled();

  mode = "fail";
  fireEvent.click(screen.getByRole("button", { name: "Tránsito" }));
  expect(await screen.findByText(/No se pudo consultar IMPO/i)).toBeInTheDocument();
});
