import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ControlPage } from "./ControlPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("switches across TCR, UAIP, and Reservada tabs and invokes modal and assistant", async () => {
  const onNavigate = vi.fn();
  const onOpenDoc = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/tcr")) {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                titulo: "Resolución 123/2026",
                fecha: "2026-12-01",
                es_pdf: true,
                url: "https://www.tcr.gub.uy/r123.pdf",
              },
            ],
          }),
        };
      }
      if (url.includes("incluir_reservada=true")) {
        return {
          ok: true,
          json: async () => ({
            total_reservada: 1,
            informacion_reservada: [
              {
                organismo: "ANCAP",
                anio_informe: 2026,
                mes_informe: 11,
                resolucion: "45/26",
                contenido_tematico: "Contrato comercial",
                comentarios: "Reservado por 5 años",
              },
            ],
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          items: [
            {
              tipo: "Dictamen",
              titulo: "Dictamen 12/26",
              extracto: "Criterio sobre silencio positivo.",
              url: "https://www.gub.uy/uaip/d12",
            },
          ],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<ControlPage onNavigate={onNavigate} onOpenDoc={onOpenDoc} />);
  expect(await screen.findByText("Resolución 123/2026")).toBeInTheDocument();
  fireEvent.click(screen.getAllByRole("button", { name: "Leer acá" })[0] as HTMLElement);
  expect(onOpenDoc).toHaveBeenCalledWith(expect.objectContaining({ url: "https://www.tcr.gub.uy/r123.pdf" }));
  fireEvent.click(screen.getByRole("checkbox", { name: /Solo resoluciones urgentes/i }));
  fireEvent.click(await screen.findByRole("button", { name: "Explicar resolución →" }));
  fireEvent.click(screen.getByRole("button", { name: "Cómo funcionan las reiteraciones →" }));
  fireEvent.click(screen.getByRole("button", { name: "Cómo pedir información pública →" }));

  fireEvent.click(screen.getByRole("tab", { name: /UAIP/i }));
  expect(await screen.findByText("Dictamen 12/26")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Explicar en claro →" }));

  fireEvent.click(screen.getByRole("tab", { name: /Información reservada/i }));
  expect(await screen.findByText("Contrato comercial")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Consultar en el asistente →" }));
  expect(onNavigate).toHaveBeenCalled();
});

test("handles empty and error states in ControlPage", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/tcr")) {
        return { ok: true, json: async () => ({ items: [] }) };
      }
      return { ok: false, status: 500, json: async () => ({ detail: "fail" }) };
    }) as unknown as typeof fetch,
  );
  render(<ControlPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText(/Sin resoluciones coincidentes/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: /UAIP/i }));
  expect(await screen.findByText(/No se pudo consultar la UAIP/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: /Información reservada/i }));
  expect(await screen.findByText(/No se pudo cargar el registro/i)).toBeInTheDocument();
});

test("renders sparse ControlPage items and submits filters across tabs", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/tcr")) {
        return { ok: true, json: async () => ({ items: [{ titulo: "TCR sparse" }] }) };
      }
      if (url.includes("incluir_reservada=true")) {
        return { ok: true, json: async () => ({ informacion_reservada: [{ inciso: "05", reserva: "Res X" }] }) };
      }
      return { ok: true, json: async () => ({ items: [{ titulo: "UAIP sparse" }] }) };
    }) as unknown as typeof fetch,
  );
  render(<ControlPage onNavigate={vi.fn()} onOpenDoc={vi.fn()} />);
  expect(await screen.findByText("TCR sparse")).toBeInTheDocument();
  fireEvent.change(screen.getByPlaceholderText(/Tema o expediente/i), { target: { value: "licitación" } });
  fireEvent.change(screen.getByPlaceholderText(/Organismo \(opcional/i), { target: { value: "ANEP" } });
  fireEvent.submit(screen.getByPlaceholderText(/Tema o expediente/i).closest("form") as HTMLFormElement);
  expect(await screen.findByText("TCR sparse")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: /UAIP/i }));
  expect(await screen.findByText("UAIP sparse")).toBeInTheDocument();
  fireEvent.change(screen.getByPlaceholderText(/silencio positivo/i), { target: { value: "plazos" } });
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "dictamen" } });
  fireEvent.submit(screen.getByPlaceholderText(/silencio positivo/i).closest("form") as HTMLFormElement);
  expect(await screen.findByText("UAIP sparse")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: /Información reservada/i }));
  expect(await screen.findByText("Res X")).toBeInTheDocument();
  fireEvent.change(screen.getByPlaceholderText(/Ministerio del Interior/i), { target: { value: "05" } });
  fireEvent.submit(screen.getByPlaceholderText(/Ministerio del Interior/i).closest("form") as HTMLFormElement);
  expect(await screen.findByText("Res X")).toBeInTheDocument();
});
