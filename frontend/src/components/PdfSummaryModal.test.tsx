import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { PdfSummaryModal } from "./PdfSummaryModal";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function mockPdfResponse(body: unknown, ok = true, status = 200) {
  return vi.fn(async () => ({
    ok,
    status,
    json: async () => body,
  })) as unknown as typeof fetch;
}

test("renders AI summary mode with bullets, badges, collapsed literal extract, and safe PDF link", async () => {
  vi.stubGlobal(
    "fetch",
    mockPdfResponse({
      url_pdf: "https://www.gub.uy/ddjj.pdf",
      titulo: "DDJJ Demo",
      paginas: 3,
      metodo_lectura: "pypdf_digital",
      extracto_literal: "Texto original con C.I. ***456-7",
      modo: "ia",
      resumen: "Introducción oficial.\n- Primer punto\n* Segundo punto\nCierre.",
      modelo: "deepseek/demo",
      aviso: "Verificá siempre el PDF oficial.",
    }),
  );

  const onClose = vi.fn();
  const onAskAssistant = vi.fn();
  render(
    <PdfSummaryModal
      request={{ url: "https://www.gub.uy/ddjj.pdf", title: "DDJJ Demo", context: "MSP" }}
      onClose={onClose}
      onAskAssistant={onAskAssistant}
    />,
  );

  const dialog = document.querySelector("dialog");
  expect(dialog).not.toBeNull();
  expect(dialog).toHaveAttribute("open");
  expect(dialog).toHaveAttribute("closedby", "any");
  expect(dialog).not.toHaveAttribute("role");
  expect(dialog).not.toHaveAttribute("aria-modal");
  // Not visible while loading
  expect(screen.queryByRole("button", { name: /Seguir en Asistente IA/i })).not.toBeInTheDocument();

  expect(await screen.findByText("Resumen IA")).toBeInTheDocument();
  expect(screen.getByText("3 pág.")).toBeInTheDocument();
  expect(screen.getByText("deepseek/demo")).toBeInTheDocument();
  expect(screen.getByText("Introducción oficial.")).toBeInTheDocument();
  expect(screen.getByText("Primer punto")).toBeInTheDocument();
  expect(screen.getByText("Segundo punto")).toBeInTheDocument();
  expect(screen.getByText("Cierre.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Abrir PDF oficial/i })).toHaveAttribute(
    "href",
    "https://www.gub.uy/ddjj.pdf",
  );

  const details = screen.getByText(/Ver texto literal extraído/i).closest("details");
  expect(details).not.toHaveAttribute("open");

  fireEvent.click(screen.getByRole("button", { name: "Seguir en Asistente IA" }));
  expect(onAskAssistant).toHaveBeenCalledWith(
    "Analizá este documento oficial (DDJJ Demo): https://www.gub.uy/ddjj.pdf",
  );
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("auto-expands literal extract in extracto_sin_ia mode and shows scanned badge", async () => {
  vi.stubGlobal(
    "fetch",
    mockPdfResponse({
      url_pdf: "https://www.gub.uy/doc.pdf",
      titulo: "Oficio",
      paginas: 1,
      metodo_lectura: "pypdf_digital",
      extracto_literal: "Extracto literal disponible",
      modo: "extracto_sin_ia",
      resumen: "",
      modelo: "",
      aviso: "Sin OPENROUTER_API_KEY.",
    }),
  );

  const { rerender } = render(
    <PdfSummaryModal
      request={{ url: "https://www.gub.uy/doc.pdf", title: "Oficio" }}
      onClose={vi.fn()}
    />,
  );
  expect(await screen.findByText("Extracto literal sin IA")).toBeInTheDocument();
  const details = screen.getByText(/Ver texto literal extraído/i).closest("details");
  expect(details).toHaveAttribute("open");

  vi.stubGlobal(
    "fetch",
    mockPdfResponse({
      url_pdf: "https://www.gub.uy/scan.pdf",
      titulo: "Escaneado",
      paginas: 2,
      metodo_lectura: "sin_texto",
      extracto_literal: "",
      modo: "escaneado_sin_ia",
      resumen: "",
      modelo: "",
      aviso: "PDF escaneado sin texto.",
    }),
  );

  rerender(
    <PdfSummaryModal
      request={{ url: "https://www.gub.uy/scan.pdf", title: "Escaneado" }}
      onClose={vi.fn()}
    />,
  );
  expect(await screen.findByText("PDF escaneado")).toBeInTheDocument();
});

test("renders error state and sanitizes unsafe PDF URLs", async () => {
  vi.stubGlobal("fetch", mockPdfResponse({ detail: "URL no permitida" }, false, 400));

  render(
    <PdfSummaryModal
      request={{ url: "javascript:alert(1)", title: "" }}
      onClose={vi.fn()}
    />,
  );
  expect(await screen.findByText("No disponible")).toBeInTheDocument();
  expect(screen.getByText(/URL no permitida/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Abrir PDF oficial/i })).toHaveAttribute("href", "#");
});

test("supports pointer light-dismiss fallback outside dialog rect", async () => {
  vi.stubGlobal(
    "fetch",
    mockPdfResponse({
      url_pdf: "https://www.gub.uy/ddjj.pdf",
      titulo: "DDJJ",
      paginas: 1,
      metodo_lectura: "pypdf_digital",
      extracto_literal: "",
      modo: "ia",
      resumen: "",
      modelo: "",
      aviso: "",
    }),
  );

  const onClose = vi.fn();
  render(
    <PdfSummaryModal
      request={{ url: "https://www.gub.uy/ddjj.pdf", title: "DDJJ" }}
      onClose={onClose}
    />,
  );
  const dialog = document.querySelector("dialog");
  expect(dialog).not.toBeNull();
  vi.spyOn(dialog as HTMLDialogElement, "getBoundingClientRect").mockReturnValue({
    left: 100,
    top: 100,
    right: 500,
    bottom: 400,
    width: 400,
    height: 300,
    x: 100,
    y: 100,
    toJSON: () => ({}),
  });

  // Inside click does not close
  fireEvent.pointerDown(dialog as HTMLDialogElement, { clientX: 200, clientY: 200 });
  fireEvent.pointerUp(dialog as HTMLDialogElement, { clientX: 200, clientY: 200 });
  expect(onClose).not.toHaveBeenCalled();

  // Outside press + release closes via fallback (closedBy absent in jsdom)
  fireEvent.pointerDown(dialog as HTMLDialogElement, { clientX: 10, clientY: 10 });
  fireEvent.pointerUp(dialog as HTMLDialogElement, { clientX: 10, clientY: 10 });
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("stays closed when request is null and handles empty result cleanly", async () => {
  const { rerender } = render(<PdfSummaryModal request={null} onClose={vi.fn()} />);
  const dialog = document.querySelector("dialog");
  expect(dialog).not.toHaveAttribute("open");

  vi.stubGlobal(
    "fetch",
    mockPdfResponse({
      url_pdf: "https://www.gub.uy/vacio.pdf",
      titulo: "Vacío",
      paginas: 0,
      metodo_lectura: "pypdf_digital",
      extracto_literal: "",
      modo: "extracto_sin_ia",
      resumen: "",
      modelo: "",
      aviso: "",
    }),
  );
  rerender(
    <PdfSummaryModal
      request={{ url: "https://www.gub.uy/vacio.pdf", title: "Vacío" }}
      onClose={vi.fn()}
    />,
  );
  expect(await screen.findByText("No se obtuvo texto legible del documento.")).toBeInTheDocument();
});
