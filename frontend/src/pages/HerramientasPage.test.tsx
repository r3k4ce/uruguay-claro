import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { TOOLS_CATALOG } from "../lib/toolsCatalog";
import { HerramientasPage } from "./HerramientasPage";

afterEach(() => {
  cleanup();
});

test("renders all 14 citizen tools grouped by category plus JUTEP and Asistente IA links", () => {
  const onNavigate = vi.fn();
  render(<HerramientasPage onNavigate={onNavigate} />);

  expect(screen.getByRole("heading", { name: "Herramientas ciudadanas" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Actualidad y Trámites" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Leyes y Estado" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Economía y Servicios" })).toBeInTheDocument();

  expect(TOOLS_CATALOG).toHaveLength(14);
  for (const tool of TOOLS_CATALOG) {
    const link = screen.getByRole("link", { name: new RegExp(tool.title, "i") });
    expect(link).toHaveAttribute("href", tool.href);
  }

  fireEvent.click(screen.getByRole("link", { name: /Calculadoras Uruguay/i }));
  expect(onNavigate).toHaveBeenCalledWith("/calculadoras");

  fireEvent.click(screen.getByRole("link", { name: /Ir a JUTEP/i }));
  expect(onNavigate).toHaveBeenCalledWith("/jutep");

  fireEvent.click(screen.getByRole("link", { name: /Abrir Asistente IA/i }));
  expect(onNavigate).toHaveBeenCalledWith("/asistente");
});
