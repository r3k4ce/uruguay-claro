import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { JutepPage } from "./JutepPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test("JutepPage renders declaraciones with links, confidence badges, and Resumir IA trigger", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        tab: "declaraciones",
        query: "",
        total: 3,
        fuente: "JUTEP",
        url_fuente: "https://www.gub.uy/jutep",
        actualizado_at: "2026-04-01",
        items: [
          {
            nombre: "Ana Pérez",
            cargo: "Ministra",
            organismo: "MSP",
            anio: "2025",
            tipo_declaracion: "inicio",
            match_confidence: "curated_manual",
            persona_slug: "ana-perez",
            organismo_slug: "msp",
            url_pdf: "https://www.gub.uy/ddjj-ana.pdf",
          },
          {
            nombre: "Luis Gómez",
            anio: "2024",
            match_confidence: "verified_rule",
          },
          {
            nombre: "Marta Ríos",
            metodo_extraccion: "escaneado_sin_texto",
          },
        ],
      }),
    })) as unknown as typeof fetch,
  );

  const onNavigate = vi.fn();
  const onOpenPdfSummary = vi.fn();
  render(
    <JutepPage
      search=""
      onNavigate={onNavigate}
      onReplaceUrl={vi.fn()}
      onOpenPdfSummary={onOpenPdfSummary}
    />,
  );

  expect(await screen.findByText("Curado")).toBeInTheDocument();
  expect(screen.getByText("Verificado")).toBeInTheDocument();
  expect(screen.getByText("Escaneado")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("link", { name: "Ana Pérez" }));
  expect(onNavigate).toHaveBeenCalledWith("/persona/ana-perez");
  fireEvent.click(screen.getByRole("link", { name: "MSP" }));
  expect(onNavigate).toHaveBeenCalledWith("/organismo/msp");

  fireEvent.click(screen.getByRole("button", { name: "Resumir IA" }));
  expect(onOpenPdfSummary).toHaveBeenCalledWith({
    url: "https://www.gub.uy/ddjj-ana.pdf",
    title: "DDJJ Ana Pérez (2025)",
    context: "Ministra · MSP · inicio",
  });
});

test("JutepPage hydrates ?tab=omisos&q=demo, switches tabs with keyboard, and renders CKAN links", async () => {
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
            tab: "omisos",
            query: "41234567",
            blocked_privacy: true,
            aviso: "Bloqueado Ley 18.331",
            total: 0,
            items: [],
          }),
        };
      }
      if (url.includes("tab=omisos")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            tab: "omisos",
            query: "demo",
            total: 1,
            nota_privacidad: "Cédulas enmascaradas según Ley 18.331.",
            url_fuente: "https://catalogodatos.gub.uy/dataset/omisos",
            url_candidatos: "https://catalogodatos.gub.uy/dataset/candidatos",
            actualizado_at: "2026-04-01",
            items: [
              {
                tipo_lista: "funcionario_omiso",
                nombre: "Persona Omisa",
                ci_masked: "***456-7",
                organismo_o_partido: "MSP",
                cargo_o_departamento: "Director",
                fecha_omision: "2025-11-10",
              },
            ],
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          tab: "declaraciones",
          query: "",
          total: 0,
          items: [],
          fuente: "JUTEP",
          url_fuente: "https://www.gub.uy/jutep",
        }),
      };
    }) as unknown as typeof fetch,
  );

  const onReplaceUrl = vi.fn();
  render(
    <JutepPage
      search="?tab=omisos&q=demo"
      onNavigate={vi.fn()}
      onReplaceUrl={onReplaceUrl}
      onOpenPdfSummary={vi.fn()}
    />,
  );

  expect(await screen.findByText("Persona Omisa")).toBeInTheDocument();
  expect(screen.getByText("***456-7")).toBeInTheDocument();
  expect(screen.getByText("Funcionario omiso")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Funcionarios omisos \(CKAN\)/i })).toHaveAttribute(
    "href",
    "https://catalogodatos.gub.uy/dataset/omisos",
  );
  expect(
    screen.getByRole("link", { name: /Candidatos en incumplimiento \(CKAN\)/i }),
  ).toHaveAttribute("href", "https://catalogodatos.gub.uy/dataset/candidatos");

  // Privacy block on C.I.
  const searchInput = screen.getByLabelText("Buscar en JUTEP");
  fireEvent.change(searchInput, { target: { value: "41234567" } });
  await vi.advanceTimersByTimeAsync(220);
  expect(await screen.findByText("Bloqueado Ley 18.331")).toBeInTheDocument();

  // Clear search and switch back to Declaraciones tab via keyboard
  fireEvent.change(searchInput, { target: { value: "" } });
  await vi.advanceTimersByTimeAsync(220);
  const tabOm = screen.getByRole("tab", { name: "Omisos e incumplimientos" });
  fireEvent.keyDown(tabOm, { key: "ArrowLeft" });
  expect(onReplaceUrl).toHaveBeenCalledWith("/jutep");

  await waitFor(() => {
    expect(
      screen.getByText("No se encontraron registros de JUTEP con esos filtros."),
    ).toBeInTheDocument();
  });
  expect(requestedUrls.some((u) => u.includes("tab=declaraciones"))).toBe(true);
});
