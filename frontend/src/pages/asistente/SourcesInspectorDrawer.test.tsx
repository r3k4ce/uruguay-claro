import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { SourcesInspectorDrawer } from "./SourcesInspectorDrawer";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("lists citations, focuses a single source, copies citation, asks, and triggers PDF summary", async () => {
  const writeText = vi.fn(async () => {});
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });
  const onClose = vi.fn();
  const onFocusChange = vi.fn();
  const onAsk = vi.fn();
  const onOpenPdfSummary = vi.fn();

  const citations = [
    {
      index: 1,
      title: "Informe Oficial PDF",
      url: "https://www.gub.uy/informe.pdf",
      tipo: "pdf",
      snippet: "Extracto oficial verificable",
    },
  ];

  const { rerender } = render(
    <SourcesInspectorDrawer
      open
      citations={citations}
      focusIdx={null}
      onClose={onClose}
      onFocusChange={onFocusChange}
      onAsk={onAsk}
      onOpenPdfSummary={onOpenPdfSummary}
    />,
  );

  expect(screen.getByText("Fuentes oficiales")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Resumir IA" }));
  expect(onOpenPdfSummary).toHaveBeenCalledWith({
    url: "https://www.gub.uy/informe.pdf",
    title: "Informe Oficial PDF",
    context: "Fuente citada en Asistente IA",
  });

  fireEvent.click(screen.getByRole("button", { name: "Leer completo" }));
  expect(onFocusChange).toHaveBeenCalledWith(1);

  rerender(
    <SourcesInspectorDrawer
      open
      citations={citations}
      focusIdx={1}
      onClose={onClose}
      onFocusChange={onFocusChange}
      onAsk={onAsk}
      onOpenPdfSummary={onOpenPdfSummary}
    />,
  );

  expect(screen.getByText("Fuente [1]")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Copiar cita" }));
  expect(writeText).toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Preguntar sobre esto" }));
  expect(onClose).toHaveBeenCalled();
  expect(onAsk).toHaveBeenCalledWith(expect.stringContaining("Informe Oficial PDF"));

  fireEvent.keyDown(document, { key: "Escape" });
  expect(onClose).toHaveBeenCalledTimes(2);
});
