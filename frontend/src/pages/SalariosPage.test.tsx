import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { SalariosPage } from "./SalariosPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("loads groups, renders detail subgroups/docs, opens doc modal, and filters", async () => {
  const onNavigate = vi.fn();
  const onOpenDoc = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("grupo=10")) {
        return {
          ok: true,
          json: async () => ({
            detalle_grupos: [
              {
                grupo: 10,
                titulo: "10 Comercio en General",
                url: "https://www.gub.uy/mtss/g10",
                subgrupos: [],
                documentos: [],
              },
            ],
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          grupos_encontrados: [
            { grupo: 19, titulo: "19 Servicios Profesionales" },
            { grupo: 10, titulo: "10 Comercio en General" },
          ],
          detalle_grupos: [
            {
              grupo: 19,
              titulo: "19 Servicios Profesionales",
              url: "https://www.gub.uy/mtss/g19",
              subgrupos: [{ titulo: "Subgrupo 22 Informática", url: "https://www.gub.uy/mtss/s22" }],
              documentos: [{ titulo: "Acta ajuste 2026", url: "https://www.gub.uy/mtss/a26.pdf" }],
            },
          ],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<SalariosPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />);
  expect(await screen.findByText("Subgrupo 22 Informática")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Subgrupo 22 Informática" }));
  expect(onOpenDoc).toHaveBeenCalledWith(expect.objectContaining({ url: "https://www.gub.uy/mtss/s22" }));

  fireEvent.click(screen.getByRole("button", { name: "Acta ajuste 2026" }));
  expect(onOpenDoc).toHaveBeenCalledWith(expect.objectContaining({ url: "https://www.gub.uy/mtss/a26.pdf" }));

  fireEvent.click(screen.getByRole("button", { name: "Explicar en simple" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringContaining("/asistente?q="));
  fireEvent.click(screen.getByRole("button", { name: "¿Qué grupo me corresponde? →" }));

  fireEvent.click(screen.getByRole("button", { name: /Grupo 10/i }));
  expect(await screen.findByText(/no lista subgrupos separados/i)).toBeInTheDocument();

  fireEvent.change(screen.getByPlaceholderText(/comercio, software/i), { target: { value: "software" } });
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  fireEvent.click(screen.getByRole("button", { name: "Ver todos" }));
  expect(await screen.findByText("Subgrupo 22 Informática")).toBeInTheDocument();
});

test("handles empty search, group detail error, and catalog error", async () => {
  let mode: "empty" | "fail" = "empty";
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      if (mode === "fail") {
        return { ok: false, status: 500, json: async () => ({ detail: "boom" }) };
      }
      return { ok: true, json: async () => ({ grupos_encontrados: [] }) };
    }) as unknown as typeof fetch,
  );
  render(<SalariosPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText(/Sin grupos para/i)).toBeInTheDocument();

  mode = "fail";
  fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(await screen.findByText(/No se pudieron cargar los grupos/i)).toBeInTheDocument();
});
