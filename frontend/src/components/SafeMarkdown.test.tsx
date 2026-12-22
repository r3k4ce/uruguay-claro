import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { SafeMarkdown } from "./SafeMarkdown";

afterEach(() => {
  cleanup();
});

test("renders headings, lists, inline formatting, GFM tables, and safe citation links without HTML injection", () => {
  const markdown = [
    "# Título principal",
    "## Sección",
    "Texto con **negrita**, *cursiva*, `código`, [IMPO](https://www.impo.com.uy/ley) y [malo](javascript:alert(1)) [1] [2].",
    "- Primer item",
    "* Segundo item",
    "1. Paso uno",
    "2. Paso dos",
    "| Organismo | Monto |",
    "| --- | --- |",
    "| ASSE | $U 100 |",
  ].join("\n");

  render(
    <SafeMarkdown
      text={markdown}
      citations={[
        { index: 1, title: "Ley 18.381", url: "https://www.impo.com.uy/18381" },
        { index: 2, title: "Sin URL", url: "javascript:void(0)" },
      ]}
    />,
  );

  expect(screen.getByRole("heading", { name: "Título principal" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Sección" })).toBeInTheDocument();
  expect(screen.getByText("negrita").tagName).toBe("STRONG");
  expect(screen.getByText("cursiva").tagName).toBe("EM");
  expect(screen.getByText("código").tagName).toBe("CODE");

  expect(screen.getByRole("link", { name: "IMPO" })).toHaveAttribute(
    "href",
    "https://www.impo.com.uy/ley",
  );
  // Unsafe markdown link must be neutralized
  expect(screen.getByRole("link", { name: "malo" })).toHaveAttribute("href", "#");

  // Valid citation renders as external link; unsafe citation renders as plain badge
  expect(screen.getByRole("link", { name: "[1]" })).toHaveAttribute(
    "href",
    "https://www.impo.com.uy/18381",
  );
  expect(screen.queryByRole("link", { name: "[2]" })).not.toBeInTheDocument();
  expect(screen.getByText("[2]")).toBeInTheDocument();

  expect(screen.getByText("Primer item")).toBeInTheDocument();
  expect(screen.getByText("Paso uno")).toBeInTheDocument();

  const table = screen.getByRole("table");
  expect(within(table).getByText("Organismo")).toBeInTheDocument();
  expect(within(table).getByText("ASSE")).toBeInTheDocument();
  expect(within(table).getByText("$U 100")).toBeInTheDocument();
});
