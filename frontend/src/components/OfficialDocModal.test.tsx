import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { OfficialDocModal } from "./OfficialDocModal";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders web page view, handles errors, and asks assistant", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({ parrafos: ["Primer párrafo oficial.", "Segundo párrafo."] }),
    })) as unknown as typeof fetch,
  );
  const onClose = vi.fn();
  const onAsk = vi.fn();

  render(
    <OfficialDocModal
      request={{ url: "https://www.impo.com.uy/doc", title: "Ley Oficial", kicker: "IMPO", scope: "leyes" }}
      onClose={onClose}
      onAskAssistant={onAsk}
    />,
  );

  expect(await screen.findByText("Primer párrafo oficial.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Explicar →" }));
  expect(onClose).toHaveBeenCalled();
  expect(onAsk).toHaveBeenCalledWith(expect.stringContaining("Ley Oficial"), "leyes");

  fireEvent.keyDown(document, { key: "Escape" });
  expect(onClose).toHaveBeenCalledTimes(2);
});

test("renders PDF iframe and toggles to extracted text mode", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({ texto: "Texto extraído del PDF" }),
    })) as unknown as typeof fetch,
  );

  render(
    <OfficialDocModal
      request={{ url: "https://www.gub.uy/archivo.pdf", title: "Oficio PDF" }}
      onClose={vi.fn()}
      onAskAssistant={vi.fn()}
    />,
  );

  expect(await screen.findByTitle("Documento oficial PDF")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ver como texto" }));
  expect(await screen.findByText("Texto extraído del PDF")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ver el PDF" }));
  expect(screen.getByTitle("Documento oficial PDF")).toBeInTheDocument();
});

test("handles fetch error state, null request, and backdrop close", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 500,
      json: async () => ({ detail: "Error upstream" }),
    })) as unknown as typeof fetch,
  );
  const { rerender } = render(
    <OfficialDocModal request={null} onClose={vi.fn()} onAskAssistant={vi.fn()} />,
  );
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

  const onClose = vi.fn();
  rerender(
    <OfficialDocModal
      request={{ url: "https://www.impo.com.uy/err", title: "Doc Error" }}
      onClose={onClose}
      onAskAssistant={vi.fn()}
    />,
  );
  expect(await screen.findByText(/Error upstream|No se pudo/i)).toBeInTheDocument();
  const overlay = screen.getByRole("dialog");
  fireEvent.click(overlay);
  expect(onClose).toHaveBeenCalled();

  rerender(
    <OfficialDocModal
      request={{ url: "https://www.gub.uy/fail.pdf", title: "PDF Error" }}
      onClose={onClose}
      onAskAssistant={vi.fn()}
    />,
  );
  fireEvent.click(await screen.findByRole("button", { name: "Ver como texto" }));
  expect(await screen.findByText(/Error upstream|No se pudo/i)).toBeInTheDocument();
});

test("renders inline text directly without fetching", async () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock as unknown as typeof fetch);
  render(
    <OfficialDocModal
      request={{
        url: "https://bjn.poderjudicial.gub.uy/s1",
        title: "Sentencia 123",
        kicker: "SCJ",
        text: "Primer considerando.\n\nSegundo considerando.",
      }}
      onClose={vi.fn()}
      onAskAssistant={vi.fn()}
    />,
  );
  expect(await screen.findByText("Primer considerando.")).toBeInTheDocument();
  expect(screen.getByText("Segundo considerando.")).toBeInTheDocument();
  expect(fetchMock).not.toHaveBeenCalled();
});
