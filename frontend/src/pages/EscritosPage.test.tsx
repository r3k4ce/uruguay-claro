import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { EscritosPage } from "./EscritosPage";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("switches draft tabs, generates official letter, copies, downloads, and refines", async () => {
  const writeText = vi.fn(async () => {});
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
  const createObjectURL = vi.fn(() => "blob:esc");
  const revokeObjectURL = vi.fn();
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL, revokeObjectURL }));
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({
        titulo: "Solicitud de Acceso (Ley 18.381)",
        canal_presentacion: "Mesa de entrada del organismo",
        texto_escrito: "Montevideo, 22 de diciembre de 2026.\nSolicito información.",
        marco_legal: ["Ley 18.381"],
        siguientes_pasos: ["Guardar copia sellada."],
        plazos: {
          vencimiento_base_texto: "20 de enero de 2027",
          plazo_base_habiles: 20,
        },
      }),
    })) as unknown as typeof fetch,
  );

  const onNavigate = vi.fn();
  render(<EscritosPage onNavigate={onNavigate} />);

  fireEvent.click(screen.getByRole("tab", { name: "Reclamo laboral (MTSS)" }));
  expect(screen.getByText(/Sueldo nominal mensual/i)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Reclamo ante regulador" }));
  expect(screen.getByText("Organismo regulador")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("tab", { name: "Acceso a la información" }));
  fireEvent.click(screen.getByRole("button", { name: "Generar borrador" }));

  expect(await screen.findByText("Solicitud de Acceso (Ley 18.381)")).toBeInTheDocument();
  expect(screen.getByText("20 de enero de 2027")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Copiar texto" }));
  await waitFor(() => expect(writeText).toHaveBeenCalled());
  fireEvent.click(screen.getByRole("button", { name: "Descargar .txt" }));
  expect(createObjectURL).toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Ajustar con el Asistente →" }));
  expect(onNavigate).toHaveBeenCalledWith(expect.stringContaining("/asistente?q="));
});

test("exercises laboral and regulador draft submission and error fallback", async () => {
  let fail = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      if (fail) {
        return { ok: false, status: 500, json: async () => ({ detail: "Error borrador" }) };
      }
      return {
        ok: true,
        json: async () => ({
          titulo: "Borrador oficial",
          canal_presentacion: "MTSS",
          texto_escrito: "Texto de prueba.",
          marco_legal: ["Ley 12.840"],
          siguientes_pasos: ["Presentar."],
        }),
      };
    }) as unknown as typeof fetch,
  );

  render(<EscritosPage onNavigate={vi.fn()} />);
  fireEvent.click(screen.getByRole("tab", { name: "Reclamo laboral (MTSS)" }));
  fireEvent.change(screen.getByLabelText(/razón social del empleador/i), { target: { value: "ACME SA" } });
  fireEvent.change(screen.getByLabelText(/Departamento/i), { target: { value: "Canelones" } });
  fireEvent.change(screen.getByLabelText(/Tu nombre/i), { target: { value: "Juan" } });
  fireEvent.change(screen.getByLabelText(/Sueldo nominal mensual/i), { target: { value: "50000" } });
  fireEvent.change(screen.getByLabelText(/Años trabajados/i), { target: { value: "4" } });
  fireEvent.change(screen.getByLabelText(/Meses del semestre/i), { target: { value: "5" } });
  fireEvent.change(screen.getByLabelText(/Asunto breve/i), { target: { value: "Despido" } });
  fireEvent.change(screen.getByLabelText(/Hechos o contexto/i), { target: { value: "Cesado" } });
  fireEvent.change(screen.getByLabelText(/¿Qué solicitás concretamente\?/i), { target: { value: "Liquidación" } });
  fireEvent.click(screen.getByRole("button", { name: "Generar borrador" }));
  expect(await screen.findByText("Borrador oficial")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Ayudame a redactarlo/i }));

  fireEvent.click(screen.getByRole("tab", { name: "Reclamo ante regulador" }));
  fireEvent.change(screen.getByLabelText(/Organismo regulador/i), { target: { value: "telecomunicaciones" } });
  fail = true;
  fireEvent.click(screen.getByRole("button", { name: "Generar borrador" }));
  expect(await screen.findByText(/Error borrador|No se pudo/i)).toBeInTheDocument();
});

test("renders Escrito result with no optional arrays or plazos text", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({
        titulo: "Petición simple",
        canal_presentacion: "",
        texto_escrito: "Texto mínimo.",
      }),
    })) as unknown as typeof fetch,
  );
  render(<EscritosPage onNavigate={vi.fn()} />);
  fireEvent.click(screen.getByRole("tab", { name: "Petición administrativa" }));
  fireEvent.click(screen.getByRole("button", { name: "Generar borrador" }));
  expect(await screen.findByText("Petición simple")).toBeInTheDocument();
});
