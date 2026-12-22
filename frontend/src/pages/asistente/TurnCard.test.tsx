import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { createInitialTurn } from "./chatState";
import { TurnCard } from "./TurnCard";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("supports inline edit, copy, share menu, download, rewrite, watch, regen, feedback, and TTS success", async () => {
  const writeText = vi.fn(async () => {});
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
  const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);
  const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});
  const createObjectURL = vi.fn(() => "blob:mock");
  const revokeObjectURL = vi.fn();
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL, revokeObjectURL }));
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      blob: async () => new Blob(["wav"], { type: "audio/wav" }),
    })) as unknown as typeof fetch,
  );

  const onFollowUp = vi.fn();
  const onRewrite = vi.fn();
  const onOpenInspector = vi.fn();

  const turn = {
    ...createInitialTurn({
      id: "t1",
      question: "¿Cómo funciona el IRPF en Uruguay?",
      mode: "simple",
      scope: "all",
      depth: "auto",
    }),
    answer: "El IRPF grava ingresos [1].",
    streaming: false,
    steps: [{ id: "s1", label: "Consultar IMPO", status: "done", summary: "1 ley" }],
    citations: [{ index: 1, title: "Ley 18.083", url: "https://www.impo.com.uy/bases/leyes/18083-2006" }],
  };

  render(
    <TurnCard
      turn={turn}
      onNavigate={vi.fn()}
      onFollowUp={onFollowUp}
      onRewrite={onRewrite}
      onOpenInspector={onOpenInspector}
    />,
  );

  // Inline edit cancel & submit
  fireEvent.click(screen.getByRole("button", { name: "Editar pregunta" }));
  fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));
  fireEvent.click(screen.getByRole("button", { name: "Editar pregunta" }));
  fireEvent.change(screen.getByDisplayValue(turn.question), {
    target: { value: "Pregunta editada" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Consultar" }));
  expect(onFollowUp).toHaveBeenCalledWith("Pregunta editada");

  // Trace source trigger + citation button
  fireEvent.click(screen.getByRole("button", { name: /1 fuente$/i }));
  expect(onOpenInspector).toHaveBeenCalledWith("t1", null);
  fireEvent.click(screen.getByRole("button", { name: "[1]" }));
  expect(onOpenInspector).toHaveBeenCalledWith("t1", 1);

  // Copy, Share menu (WhatsApp, Copy WA, Print), Download
  fireEvent.click(screen.getByRole("button", { name: "Copiar respuesta" }));
  await waitFor(() => expect(writeText).toHaveBeenCalled());
  fireEvent.click(screen.getByRole("button", { name: "Compartir o guardar PDF" }));
  fireEvent.click(screen.getByRole("menuitem", { name: "Enviar por WhatsApp" }));
  expect(openSpy).toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Compartir o guardar PDF" }));
  fireEvent.click(screen.getByRole("menuitem", { name: "Copiar para WhatsApp" }));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Compartir o guardar PDF" })).toHaveAttribute(
      "aria-expanded",
      "false",
    ),
  );
  fireEvent.click(screen.getByRole("button", { name: "Compartir o guardar PDF" }));
  fireEvent.click(screen.getByRole("menuitem", { name: "Imprimir / Guardar PDF" }));
  expect(printSpy).toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Descargar texto" }));
  expect(createObjectURL).toHaveBeenCalled();

  // Rewrite, watch/unwatch, regenerate
  fireEvent.click(screen.getByRole("button", { name: "Ver en detalle" }));
  expect(onRewrite).toHaveBeenCalledWith(turn.question, "detallado");
  fireEvent.click(screen.getByRole("button", { name: "Seguir tema" }));
  expect(screen.getByRole("button", { name: "Siguiendo tema" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Siguiendo tema" }));
  fireEvent.click(screen.getByRole("button", { name: "Volver a consultar" }));
  expect(onRewrite).toHaveBeenCalledWith(turn.question, "simple");

  // Feedback up/down + reason chip
  fireEvent.click(screen.getByRole("button", { name: "Respuesta útil" }));
  fireEvent.click(screen.getByRole("button", { name: "Buenas fuentes" }));
  fireEvent.click(screen.getByRole("button", { name: "Se puede mejorar" }));
  expect(screen.getByText("¿Qué mejorarías?")).toBeInTheDocument();

  // TTS audio playback bar opens
  fireEvent.click(screen.getByRole("button", { name: "Escuchar" }));
  expect(await screen.findByLabelText("Posición del audio")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Cerrar audio" }));
});
