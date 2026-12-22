import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import AppShell from "./AppShell";

afterEach(() => {
  cleanup();
  document.documentElement.removeAttribute("data-theme");
  window.localStorage.clear();
});

test("renders original topbar nav, Más herramientas menu, drawer, and dark/light theme toggle", () => {
  const onNavigate = vi.fn();
  render(
    <AppShell
      health={{ status: "ok", project: "uruguay-claro" }}
      activeNavHref="/herramientas"
      onNavigate={onNavigate}
    >
      <p>Contenido</p>
    </AppShell>,
  );

  const nav = screen.getByRole("navigation", { name: "Navegación principal" });
  expect(within(nav).getByRole("link", { name: "Asistente IA" })).toBeInTheDocument();
  expect(within(nav).getByRole("button", { name: /Más herramientas/i })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(screen.getByText("Backend: uruguay-claro ok")).toBeInTheDocument();

  // Open and navigate via Más herramientas menu
  const moreBtn = within(nav).getByRole("button", { name: /Más herramientas/i });
  fireEvent.click(moreBtn);
  const menu = screen.getByRole("menu", { name: "Más herramientas" });
  expect(menu).not.toHaveAttribute("hidden");
  fireEvent.click(within(menu).getByRole("menuitem", { name: /^Calculadoras/i }));
  expect(onNavigate).toHaveBeenCalledWith("/calculadoras");
  expect(menu).toHaveAttribute("hidden");

  // Open and close off-canvas drawer
  fireEvent.click(screen.getByRole("button", { name: "Abrir menú" }));
  expect(document.getElementById("app-shell")).toHaveClass("drawer-open");
  expect(screen.getByText("Consultas recientes")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Buscar…/i }));
  expect(document.getElementById("cmd-palette")).not.toHaveAttribute("hidden");
  fireEvent.keyDown(document, { key: "k", ctrlKey: true });
  expect(document.getElementById("cmd-palette")).toHaveAttribute("hidden");

  // Toggle dark/light theme
  const themeBtns = screen.getAllByRole("button", { name: "Cambiar tema claro/oscuro" });
  fireEvent.click(themeBtns[0] as HTMLElement);
  expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  expect(window.localStorage.getItem("uc_theme")).toBe("dark");
  fireEvent.click(themeBtns[0] as HTMLElement);
  expect(document.documentElement.getAttribute("data-theme")).toBeNull();
});
