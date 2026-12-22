import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { saveWatchedTopics } from "../../lib/assistantStorage";
import { WatchedTopicsBox } from "./WatchedTopicsBox";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

test("stays hidden when empty and renders pills, novedades, add, and remove when populated", async () => {
  const onAsk = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      json: async () => ({
        temas: [
          {
            tema: "OSE",
            total: 1,
            novedades: [
              {
                tipo: "IMPO",
                titulo: "Resolución tarifaria OSE",
                fecha: "2026-12-01",
                url: "https://www.impo.com.uy/res",
              },
            ],
          },
        ],
      }),
    })) as unknown as typeof fetch,
  );

  const { container, rerender } = render(<WatchedTopicsBox onAsk={onAsk} />);
  expect(container.querySelector("section")).toHaveAttribute("hidden");

  saveWatchedTopics(["OSE"]);
  rerender(<WatchedTopicsBox onAsk={onAsk} />);

  const pill = await screen.findByRole("button", { name: /^OSE/i });
  fireEvent.click(pill);
  expect(await screen.findByText("Resolución tarifaria OSE")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /Consultar novedades/i }));
  expect(onAsk).toHaveBeenCalledWith(expect.stringContaining("OSE"));

  fireEvent.click(screen.getByRole("button", { name: "+ Agregar" }));
  fireEvent.change(screen.getByPlaceholderText(/OSE, alquileres/i), {
    target: { value: "Alquileres" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Seguir" }));
  await waitFor(() => {
    expect(screen.getByRole("button", { name: /^Alquileres/i })).toBeInTheDocument();
  });

  fireEvent.click(screen.getByRole("button", { name: "Dejar de seguir OSE" }));
  expect(screen.queryByRole("button", { name: /^OSE/i })).not.toBeInTheDocument();
});
