import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { AsistentePage } from "./AsistentePage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("submits a query, polls incremental events, opens sources drawer, widgets, follow-ups, and PDF summary", async () => {
  let pollCount = 0;
  const onNavigate = vi.fn();
  const onReplaceUrl = vi.fn();
  const onOpenPdfSummary = vi.fn();

  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/chat/jobs") {
        return { ok: true, status: 200, json: async () => ({ job_id: "j1" }) };
      }
      if (url.startsWith("/api/chat/jobs/j1")) {
        pollCount += 1;
        if (pollCount === 1) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              job_id: "j1",
              next_cursor: 3,
              done: false,
              cancelled: false,
              events: [
                { type: "phase", text: "Buscando en fuentes oficiales…" },
                { type: "step_start", step: { id: "s1", label: "Buscar normas" } },
                { type: "delta", content: "Respuesta " },
              ],
            }),
          };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            job_id: "j1",
            next_cursor: 5,
            done: true,
            cancelled: false,
            events: [
              { type: "step_done", step: { id: "s1", label: "Buscar normas", summary: "2 hallazgos" } },
              {
                type: "done",
                answer: "Respuesta final con cita [1].",
                citations: [
                  {
                    index: 1,
                    title: "Informe Oficial PDF",
                    url: "https://www.gub.uy/informe.pdf",
                    tipo: "pdf",
                  },
                ],
                widgets: [
                  { label: "Sueldo líquido", value: "$U 50.000", sub: "Estimado", view: "calculadoras" },
                ],
                followups: ["¿Cómo se calcula el IRPF?"],
                elapsed_ms: 120,
                model: "test-model",
              },
            ],
          }),
        };
      }
      return { ok: true, status: 200, json: async () => ({ status: "ok" }) };
    }) as unknown as typeof fetch,
  );

  render(
    <AsistentePage
      search=""
      onNavigate={onNavigate}
      onReplaceUrl={onReplaceUrl}
      onOpenPdfSummary={onOpenPdfSummary}
    />,
  );

  fireEvent.change(screen.getByLabelText("Escribí tu pregunta sobre Uruguay"), {
    target: { value: "¿Qué dice la ley?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enviar consulta" }));

  expect(await screen.findByText(/Respuesta final con cita/i)).toBeInTheDocument();
  expect(screen.getByText("$U 50.000")).toBeInTheDocument();

  // Expand sources chip to inspect citation and trigger Resumir IA
  fireEvent.click(screen.getByRole("button", { name: /1 fuente oficial/i }));
  fireEvent.click(screen.getByRole("button", { name: "Resumir IA" }));
  expect(onOpenPdfSummary).toHaveBeenCalledWith({
    url: "https://www.gub.uy/informe.pdf",
    title: "Informe Oficial PDF",
    context: "Fuente citada en Asistente IA",
  });

  fireEvent.click(screen.getByRole("link", { name: /Sueldo líquido/i }));
  expect(onNavigate).toHaveBeenCalledWith("/calculadoras");

  // Follow-up chip launches another query
  fireEvent.click(screen.getByRole("button", { name: /¿Cómo se calcula el IRPF\?/i }));
  expect(await screen.findAllByText("¿Cómo se calcula el IRPF?")).not.toHaveLength(0);

  // Close sources inspector drawer via close button
  fireEvent.click(screen.getByRole("button", { name: "Cerrar fuentes" }));
  expect(document.getElementById("inspector-drawer")).toHaveAttribute("hidden");
});

test("auto-launches query from URL search once and replaces URL", async () => {
  const onReplaceUrl = vi.fn();
  const createdBodies: string[] = [];

  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/chat/jobs") {
        createdBodies.push(String(init?.body ?? ""));
        return { ok: true, status: 200, json: async () => ({ job_id: "auto1" }) };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          job_id: "auto1",
          next_cursor: 1,
          done: true,
          cancelled: false,
          events: [{ type: "done", answer: "Resumen de ASSE listo." }],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(
    <AsistentePage
      search="?q=Presupuesto+ASSE&scope=presupuesto&mode=detallado"
      onNavigate={vi.fn()}
      onReplaceUrl={onReplaceUrl}
      onOpenPdfSummary={vi.fn()}
    />,
  );

  expect(await screen.findByText("Resumen de ASSE listo.")).toBeInTheDocument();
  expect(onReplaceUrl).toHaveBeenCalledWith("/asistente");
  expect(createdBodies).toHaveLength(1);
  expect(createdBodies[0]).toContain("Presupuesto ASSE");
  expect(createdBodies[0]).toContain("presupuesto");
});

test("supports cancelling a running job and handling create/TTS errors cleanly", async () => {
  const cancelCalls: string[] = [];
  const createObjectURL = vi.fn(() => "blob:mock-audio");
  const revokeObjectURL = vi.fn();
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL, revokeObjectURL }));

  let mode: "hang" | "done" | "fail" = "hang";
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/chat/jobs") {
        if (mode === "fail") {
          return { ok: false, status: 500, json: async () => ({ detail: "Servicio caído" }) };
        }
        return { ok: true, status: 200, json: async () => ({ job_id: "c1" }) };
      }
      if (url === "/api/chat/jobs/c1/cancel") {
        cancelCalls.push(url);
        return { ok: true, status: 200, json: async () => ({ status: "ok" }) };
      }
      if (url.startsWith("/api/chat/jobs/c1")) {
        if (mode === "hang") {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              job_id: "c1",
              next_cursor: 1,
              done: false,
              cancelled: false,
              events: [{ type: "phase", text: "Investigando…" }],
            }),
          };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            job_id: "c1",
            next_cursor: 1,
            done: true,
            cancelled: false,
            events: [{ type: "done", answer: "Texto para escuchar." }],
          }),
        };
      }
      if (url === "/api/tts") {
        return { ok: false, status: 503, json: async () => ({ detail: "TTS sin configurar" }) };
      }
      return { ok: true, status: 200, json: async () => ({}) };
    }) as unknown as typeof fetch,
  );

  render(
    <AsistentePage
      search=""
      onNavigate={vi.fn()}
      onReplaceUrl={vi.fn()}
      onOpenPdfSummary={vi.fn()}
    />,
  );

  fireEvent.change(screen.getByLabelText("Escribí tu pregunta sobre Uruguay"), {
    target: { value: "Consulta larga" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enviar consulta" }));

  const stopBtn = await screen.findByRole("button", { name: "Detener consulta" });
  fireEvent.click(stopBtn);
  await waitFor(() => {
    expect(cancelCalls).toContain("/api/chat/jobs/c1/cancel");
  });

  mode = "fail";
  fireEvent.change(screen.getByLabelText("Escribí tu pregunta sobre Uruguay"), {
    target: { value: "Fallo" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enviar consulta" }));
  expect(await screen.findByText("Servicio caído")).toBeInTheDocument();

  mode = "done";
  fireEvent.change(screen.getByLabelText("Escribí tu pregunta sobre Uruguay"), {
    target: { value: "Audio" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enviar consulta" }));
  expect(await screen.findByText("Texto para escuchar.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Escuchar" }));
  expect(await screen.findByText("TTS sin configurar")).toBeInTheDocument();
});

test("opens + scope popover, picks depth & scope chip, submits via Enter, and shows round notes/errors", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/chat/jobs") {
        return { ok: true, status: 200, json: async () => ({ job_id: "e1" }) };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          job_id: "e1",
          next_cursor: 4,
          done: true,
          cancelled: false,
          events: [
            { type: "round_note", round: 1, text: "Nota de ronda 1" },
            { type: "citations", citations: [{ index: 1, title: "IMPO", url: "https://www.impo.com.uy/" }] },
            { type: "widgets", widgets: [{ label: "Dato", value: "42" }] },
            { type: "error", detail: "Fallo del modelo" },
          ],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(
    <AsistentePage
      search=""
      onNavigate={vi.fn()}
      onReplaceUrl={vi.fn()}
      onOpenPdfSummary={vi.fn()}
    />,
  );

  fireEvent.click(screen.getByRole("button", { name: "Filtrar fuentes" }));
  expect(screen.getByRole("menu", { name: "Filtrar fuentes" })).toHaveClass("open-down");
  fireEvent.click(screen.getByRole("button", { name: "A fondo" }));
  fireEvent.click(screen.getByRole("menuitemradio", { name: "Leyes" }));
  expect(screen.getByRole("button", { name: /Leyes/i })).toBeInTheDocument();

  const textarea = screen.getByLabelText("Escribí tu pregunta sobre Uruguay");
  fireEvent.change(textarea, { target: { value: "Pregunta con error" } });
  fireEvent.keyDown(textarea, { key: "Enter", shiftKey: false });

  expect(await screen.findByText("Fallo del modelo")).toBeInTheDocument();
  expect(screen.getByText("42")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /0 pasos consultados/i }));
  expect(screen.getByText("Nota de ronda 1")).toBeInTheDocument();
});

test("supports slash commands popover, keyboard navigation, and direct submit", async () => {
  const onNavigate = vi.fn();
  render(
    <AsistentePage
      search=""
      onNavigate={onNavigate}
      onReplaceUrl={vi.fn()}
      onOpenPdfSummary={vi.fn()}
    />,
  );

  const textarea = screen.getByLabelText("Escribí tu pregunta sobre Uruguay");
  fireEvent.change(textarea, { target: { value: "/ley" } });
  const listbox = screen.getByRole("listbox", { name: "Comandos rápidos" });
  expect(listbox).not.toHaveAttribute("hidden");
  fireEvent.keyDown(textarea, { key: "ArrowDown" });
  fireEvent.keyDown(textarea, { key: "ArrowUp" });
  fireEvent.keyDown(textarea, { key: "Escape" });
  expect(listbox).toHaveAttribute("hidden");

  fireEvent.change(textarea, { target: { value: "/calculadoras" } });
  fireEvent.keyDown(textarea, { key: "Enter", shiftKey: false });
  expect(onNavigate).toHaveBeenCalledWith("/calculadoras");

  fireEvent.change(textarea, { target: { value: "/seguir OSE" } });
  fireEvent.submit(textarea.closest("form") as HTMLFormElement);
  expect(await screen.findByRole("button", { name: /^OSE/i })).toBeInTheDocument();

  fireEvent.change(textarea, { target: { value: "/tema" } });
  fireEvent.submit(textarea.closest("form") as HTMLFormElement);
  expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  fireEvent.change(textarea, { target: { value: "/tema" } });
  fireEvent.submit(textarea.closest("form") as HTMLFormElement);
  expect(document.documentElement.getAttribute("data-theme")).toBeNull();
});

test("resumes stored thread via ?thread= and clears via ?new=", async () => {
  const { upsertThread } = await import("../lib/assistantStorage");
  const { createInitialTurn } = await import("./asistente/chatState");
  upsertThread({
    id: "saved-1",
    title: "Consulta previa",
    createdAt: 1,
    updatedAt: 2,
    turns: [
      {
        ...createInitialTurn({
          id: "st1",
          question: "¿Qué es el BPS?",
          mode: "simple",
          scope: "all",
          depth: "auto",
        }),
        answer: "Banco de Previsión Social.",
        streaming: false,
      },
    ],
  });

  const { rerender } = render(
    <AsistentePage
      search="?thread=saved-1"
      onNavigate={vi.fn()}
      onReplaceUrl={vi.fn()}
      onOpenPdfSummary={vi.fn()}
    />,
  );
  expect(await screen.findByText("Banco de Previsión Social.")).toBeInTheDocument();

  rerender(
    <AsistentePage
      search="?new=123"
      onNavigate={vi.fn()}
      onReplaceUrl={vi.fn()}
      onOpenPdfSummary={vi.fn()}
    />,
  );
  expect(await screen.findByRole("heading", { name: "¿Qué querés saber hoy?" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Retomar: Consulta previa/i })).toBeInTheDocument();
});
