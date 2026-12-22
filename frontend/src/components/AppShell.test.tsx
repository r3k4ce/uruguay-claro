import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import AppShell from "./AppShell";

afterEach(() => {
  cleanup();
});

test("renders 7 Hub-first navigation links and marks Herramientas or Asistente IA active", () => {
  const { rerender } = render(
    <AppShell health={null} activeNavHref="/herramientas">
      <p>Contenido</p>
    </AppShell>,
  );

  const nav = screen.getByRole("navigation", { name: "Navegación principal" });
  const links = nav.querySelectorAll("a");
  expect(links).toHaveLength(7);
  expect(screen.getByRole("link", { name: "Herramientas" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(screen.getByRole("link", { name: "Asistente IA" })).not.toHaveAttribute("aria-current");

  rerender(
    <AppShell health={{ status: "ok", project: "uruguay-claro" }} activeNavHref="/asistente">
      <p>Contenido</p>
    </AppShell>,
  );
  expect(screen.getByRole("link", { name: "Asistente IA" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(screen.getByRole("link", { name: "Herramientas" })).not.toHaveAttribute("aria-current");
  expect(screen.getByText("Backend: uruguay-claro ok")).toBeInTheDocument();
});
