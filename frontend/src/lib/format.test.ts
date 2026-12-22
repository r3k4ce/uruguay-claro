import { expect, test } from "vitest";
import {
  cleanText,
  fmtDate,
  fmtInt,
  fmtMoney,
  fmtPartido,
  pluralAdj,
  safeUrl,
  statusBadgeTone,
} from "./format";

test("safeUrl allows only http, https, and root-relative URLs", () => {
  expect(safeUrl("https://www.gub.uy/doc.pdf")).toBe("https://www.gub.uy/doc.pdf");
  expect(safeUrl("http://impo.com.uy/bases")).toBe("http://impo.com.uy/bases");
  expect(safeUrl("/organismo/msp")).toBe("/organismo/msp");
  expect(safeUrl("javascript:alert(1)")).toBe("#");
  expect(safeUrl("data:text/html,hi")).toBe("#");
  expect(safeUrl("")).toBe("#");
  expect(safeUrl(null)).toBe("#");
});

test("fmtInt and fmtMoney format strictly per currency with optional short units", () => {
  expect(fmtInt(1234)).toMatch(/1\.?234/);
  expect(fmtInt(null)).toBe("0");
  expect(fmtMoney(1500, "UYU", false)).toContain("$U");
  expect(fmtMoney(2_500_000_000, "USD", true)).toContain("mil M");
  expect(fmtMoney(3_400_000, "UI", true)).toContain("M");
  expect(fmtMoney(500, "XYZ", false)).toContain("XYZ");
  expect(fmtMoney(null, undefined, false)).toContain("$U 0");
});

test("fmtDate handles empty, ISO date, timestamp, and invalid strings", () => {
  expect(fmtDate("")).toBe("En vivo / sin caché");
  expect(fmtDate(null)).toBe("En vivo / sin caché");
  expect(fmtDate("2026-04-02")).toMatch(/02\/04\/2026/);
  expect(fmtDate("2026-04-02T15:30:00Z")).toMatch(/02\/04\/2026/);
  expect(fmtDate("fecha-invalida")).toBe("fecha-invalida");
});

test("cleanText, fmtPartido, pluralAdj, and statusBadgeTone normalize display values", () => {
  expect(cleanText("Hola <(>mundo<)>   oficial")).toBe("Hola mundo oficial");
  expect(cleanText(null)).toBe("");

  expect(fmtPartido("Nacional")).toBe("Partido Nacional");
  expect(fmtPartido("colorado")).toBe("Partido Colorado");
  expect(fmtPartido("INDEPENDIENTE")).toBe("Partido Independiente");
  expect(fmtPartido("Frente Amplio")).toBe("Frente Amplio");
  expect(fmtPartido("")).toBe("");

  expect(pluralAdj(1)).toBe("adjudicación");
  expect(pluralAdj(2)).toBe("adjudicaciones");
  expect(pluralAdj(0)).toBe("adjudicaciones");

  expect(statusBadgeTone("CONTESTADO")).toBe("ok");
  expect(statusBadgeTone("activo")).toBe("ok");
  expect(statusBadgeTone("VENCIDO")).toBe("danger");
  expect(statusBadgeTone("sin contestar")).toBe("danger");
  expect(statusBadgeTone("NO ENTREGADO")).toBe("danger");
  expect(statusBadgeTone("BAJA")).toBe("danger");
  expect(statusBadgeTone("PENDIENTE")).toBe("neutral");
  expect(statusBadgeTone(undefined)).toBe("neutral");
});
