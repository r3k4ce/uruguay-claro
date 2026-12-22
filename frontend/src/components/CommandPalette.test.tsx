import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { upsertThread } from "../lib/assistantStorage";
import { CommandPalette } from "./CommandPalette";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});

test("filters groups, navigates with keyboard, and runs hub/thread/theme actions", () => {
  upsertThread({
    id: "th-1",
    title: "Consulta sobre OSE",
    createdAt: 1,
    updatedAt: 2,
    turns: [],
  });
  const onClose = vi.fn();
  const onNavigate = vi.fn();
  const onToggleTheme = vi.fn();

  render(
    <CommandPalette
      open
      onClose={onClose}
      onNavigate={onNavigate}
      onToggleTheme={onToggleTheme}
    />,
  );

  const input = screen.getByPlaceholderText(/Buscá una ley/i);
  expect(screen.getByText("Consulta sobre OSE")).toBeInTheDocument();

  fireEvent.change(input, { target: { value: "OSE" } });
  fireEvent.keyDown(input, { key: "Enter" });
  expect(onNavigate).toHaveBeenCalledWith("/asistente?thread=th-1");
  expect(onClose).toHaveBeenCalledTimes(1);

  fireEvent.change(input, { target: { value: "tema claro" } });
  fireEvent.click(screen.getByRole("option", { name: /Cambiar tema claro/i }));
  expect(onToggleTheme).toHaveBeenCalledTimes(1);

  fireEvent.keyDown(input, { key: "Escape" });
  expect(onClose).toHaveBeenCalledTimes(3);
});
