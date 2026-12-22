export function computus(year: number): Date {
  const a = year % 19;
  const b = Math.floor(year / 100);
  const c = year % 100;
  const d = Math.floor(b / 4);
  const e = b % 4;
  const f = Math.floor((b + 8) / 25);
  const g = Math.floor((b - f + 1) / 3);
  const h = (19 * a + b - d - g + 15) % 30;
  const i = Math.floor(c / 4);
  const k = c % 4;
  const l = (32 + 2 * e + 2 * i - h - k) % 7;
  const m = Math.floor((a + 11 * h + 22 * l) / 451);
  const month = Math.floor((h + l - 7 * m + 114) / 31);
  const day = ((h + l - 7 * m + 114) % 31) + 1;
  return new Date(year, month - 1, day);
}

export function dateKey(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function addDays(d: Date, n: number): Date {
  const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  copy.setDate(copy.getDate() + n);
  return copy;
}

const FIXED_HOLIDAYS: ReadonlyArray<readonly [number, number, string]> = [
  [0, 1, "Año Nuevo"],
  [0, 6, "Día de los Niños (Reyes)"],
  [3, 19, "Desembarco de los 33 Orientales"],
  [4, 1, "Día de los Trabajadores"],
  [4, 18, "Batalla de Las Piedras"],
  [5, 19, "Natalicio de Artigas"],
  [6, 18, "Jura de la Constitución"],
  [7, 25, "Declaratoria de la Independencia"],
  [9, 12, "Día de la Diversidad Cultural"],
  [10, 2, "Día de los Difuntos"],
  [11, 25, "Día de la Familia (Navidad)"],
];

export function uyHolidays(year: number): Map<string, string> {
  const map = new Map<string, string>();
  for (const [m, day, name] of FIXED_HOLIDAYS) {
    map.set(dateKey(new Date(year, m, day)), name);
  }
  const easter = computus(year);
  map.set(dateKey(addDays(easter, -48)), "Carnaval");
  map.set(dateKey(addDays(easter, -47)), "Carnaval");
  for (let offset = -6; offset <= -2; offset += 1) {
    map.set(dateKey(addDays(easter, offset)), "Semana de Turismo");
  }
  return map;
}

export function isFeriaJudicial(d: Date): string | null {
  const m = d.getMonth();
  const day = d.getDate();
  if ((m === 11 && day >= 25) || (m === 0 && day <= 31)) {
    return "Feria Judicial Mayor";
  }
  if (m === 6 && day >= 1 && day <= 15) {
    return "Feria Judicial Menor";
  }
  return null;
}

export interface BusinessDaysResult {
  formattedDate: string;
  calDays: number;
  skippedCount: number;
  feriaDays: number;
  pills: string[];
  modeLabel: string;
}

function buildHolidayPills(seenFerias: Set<string>, skippedHols: string[]): string[] {
  const pills: string[] = [];
  seenFerias.forEach((f) => pills.push(`${f} (días hábiles inhábiles)`));
  pills.push(...skippedHols.slice(0, 6));
  if (skippedHols.length > 6) {
    pills.push(`+${skippedHols.length - 6} feriado${skippedHols.length - 6 === 1 ? "" : "s"} más`);
  }
  return pills;
}

function classifyNonWorkingDay(
  cur: Date,
  isJudicial: boolean,
  getHols: (yr: number) => Map<string, string>,
): { kind: "work" | "weekend" | "feria" | "holiday"; label: string } {
  const dow = cur.getDay();
  if (dow === 0 || dow === 6) {
    return { kind: "weekend", label: "" };
  }
  if (isJudicial) {
    const feria = isFeriaJudicial(cur);
    if (feria) {
      return { kind: "feria", label: feria };
    }
  }
  const hol = getHols(cur.getFullYear()).get(dateKey(cur));
  if (hol) {
    const lbl = cur.toLocaleDateString("es-UY", { day: "numeric", month: "short" });
    return { kind: "holiday", label: `${lbl} (${hol})` };
  }
  return { kind: "work", label: "" };
}

function stepBusinessDays(start: Date, days: number, isJudicial: boolean) {
  let cur = start;
  const cache = new Map<number, Map<string, string>>();
  const getHols = (yr: number): Map<string, string> => {
    const existing = cache.get(yr) ?? uyHolidays(yr);
    cache.set(yr, existing);
    return existing;
  };
  let counted = 0;
  let calDays = 0;
  let feriaDays = 0;
  const skippedHols: string[] = [];
  const seenFerias = new Set<string>();
  while (counted < days && calDays < 600) {
    cur = addDays(cur, 1);
    calDays += 1;
    const status = classifyNonWorkingDay(cur, isJudicial, getHols);
    if (status.kind === "feria") {
      feriaDays += 1;
      seenFerias.add(status.label);
    } else if (status.kind === "holiday") {
      skippedHols.push(status.label);
    } else if (status.kind === "work") {
      counted += 1;
    }
  }
  return { cur, calDays, feriaDays, skippedHols, seenFerias };
}

export function computeBusinessDays(
  startIso: string,
  rawDays: number,
  tipo: "administrativo" | "judicial",
): BusinessDaysResult | null {
  const [yy, mm, dd] = startIso.split("-").map(Number);
  if (!yy || !mm || !dd) {
    return null;
  }
  const days = Math.max(1, Math.min(180, Math.round(rawDays || 20)));
  const isJudicial = tipo === "judicial";
  const { cur, calDays, feriaDays, skippedHols, seenFerias } = stepBusinessDays(
    new Date(yy, mm - 1, dd),
    days,
    isJudicial,
  );
  const fmtDate = cur.toLocaleDateString("es-UY", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
  return {
    formattedDate: fmtDate.charAt(0).toUpperCase() + fmtDate.slice(1),
    calDays,
    skippedCount: skippedHols.length,
    feriaDays,
    pills: buildHolidayPills(seenFerias, skippedHols),
    modeLabel: isJudicial ? "judicial, excluye ferias" : "administrativo",
  };
}

export interface LaborEstimate {
  aguinaldo: number;
  diasLicencia: number;
  salarioVacacional: number;
  despidoMensualidades: number;
  despidoBase: number;
  despidoConInc: number;
}

export function computeLaborEstimate(
  rawSalary: number,
  rawYears: number,
  rawMonths: number,
): LaborEstimate {
  const salary = Math.max(0, rawSalary || 0);
  const years = Math.max(0, Math.min(50, rawYears || 0));
  const months = Math.max(1, Math.min(6, Math.round(rawMonths || 6)));
  const aguinaldo = (salary * months) / 12;
  const wholeYears = Math.floor(years);
  const diasLicencia = wholeYears >= 5 ? 20 + Math.floor(wholeYears / 4) : 20;
  const salarioVacacional = Math.round((salary / 30) * 0.8 * diasLicencia);
  const despidoMensualidades = years > 0 ? Math.min(6, Math.max(1, Math.ceil(years))) : 0;
  const despidoBase = despidoMensualidades * salary;
  const despidoConInc = Math.round(despidoBase * 1.233);
  return {
    aguinaldo,
    diasLicencia,
    salarioVacacional,
    despidoMensualidades,
    despidoBase,
    despidoConInc,
  };
}
