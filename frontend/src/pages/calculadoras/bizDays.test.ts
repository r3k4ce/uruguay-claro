import { expect, test } from "vitest";
import {
  computeBusinessDays,
  computeLaborEstimate,
  dateKey,
  isFeriaJudicial,
  uyHolidays,
} from "./bizDays";

test("computes Uruguayan holidays including Carnaval and Semana de Turismo", () => {
  const hols = uyHolidays(2026);
  expect(hols.get("2026-01-01")).toBe("Año Nuevo");
  expect(hols.get("2026-07-18")).toBe("Jura de la Constitución");
  expect([...hols.values()]).toContain("Carnaval");
  expect([...hols.values()]).toContain("Semana de Turismo");
  expect(dateKey(new Date(2026, 0, 6))).toBe("2026-01-06");
});

test("detects judicial ferias and skips holidays/weekends", () => {
  expect(isFeriaJudicial(new Date(2026, 0, 15))).toBe("Feria Judicial Mayor");
  expect(isFeriaJudicial(new Date(2026, 6, 10))).toBe("Feria Judicial Menor");
  expect(isFeriaJudicial(new Date(2026, 3, 10))).toBeNull();

  const admin = computeBusinessDays("2026-07-15", 5, "administrativo");
  expect(admin?.calDays).toBeGreaterThanOrEqual(7);
  const judicial = computeBusinessDays("2026-07-01", 5, "judicial");
  expect(judicial?.feriaDays).toBeGreaterThan(0);
  expect(computeBusinessDays("bad", 5, "administrativo")).toBeNull();
});

test("computes Uruguayan labor estimate accurately", () => {
  const est = computeLaborEstimate(45000, 8, 6);
  expect(est.aguinaldo).toBe(22500);
  expect(est.diasLicencia).toBe(22);
  expect(est.despidoMensualidades).toBe(6);
  expect(est.despidoBase).toBe(270000);
});
