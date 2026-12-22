export type BadgeTone = "neutral" | "accent" | "ok" | "warn" | "danger";

const CURRENCY_PREFIX = new Map<string, string>([
  ["UYU", "$U"],
  ["USD", "USD"],
  ["UI", "UI"],
  ["EUR", "EUR"],
  ["BRL", "BRL"],
  ["ARS", "ARS"],
  ["GBP", "GBP"],
  ["CHF", "CHF"],
]);

const PARTIDO_LABELS = new Map<string, string>([
  ["nacional", "Partido Nacional"],
  ["colorado", "Partido Colorado"],
  ["independiente", "Partido Independiente"],
]);

const OK_STATUSES = new Set(["CONTESTADO", "ACTIVO"]);
const DANGER_STATUSES = new Set(["VENCIDO", "SIN CONTESTAR", "NO ENTREGADO", "BAJA"]);

export function safeUrl(url: string | null | undefined): string {
  const trimmed = (url ?? "").trim();
  if (
    trimmed.startsWith("https://") ||
    trimmed.startsWith("http://") ||
    trimmed.startsWith("/")
  ) {
    return trimmed;
  }
  return "#";
}

export function fmtInt(value: number | null | undefined): string {
  return Math.round(Number(value ?? 0)).toLocaleString("es-UY");
}

export function fmtMoney(
  val: number | null | undefined,
  currency = "UYU",
  short = false,
): string {
  const cur = currency.toUpperCase();
  const prefix = CURRENCY_PREFIX.get(cur) ?? cur;
  const n = Number(val ?? 0);
  const abs = Math.abs(n);
  if (short && abs >= 1e9) {
    const scaled = (n / 1e9).toLocaleString("es-UY", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
    return `${prefix} ${scaled} mil M`;
  }
  if (short && abs >= 1e6) {
    const scaled = (n / 1e6).toLocaleString("es-UY", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
    return `${prefix} ${scaled} M`;
  }
  return `${prefix} ${Math.round(n).toLocaleString("es-UY")}`;
}

export function fmtUyuShort(val: number | null | undefined): string {
  return fmtMoney(val, "UYU", true);
}

export function fmtUyuExact(val: number | null | undefined): string {
  return fmtMoney(val, "UYU", false);
}

export function fmtDate(iso: string | null | undefined): string {
  const raw = (iso ?? "").trim();
  if (!raw) {
    return "En vivo / sin caché";
  }
  const date = new Date(raw.length === 10 ? `${raw}T12:00:00Z` : raw);
  if (Number.isNaN(date.getTime())) {
    return raw;
  }
  return date.toLocaleDateString("es-UY", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

export function cleanText(str: string | null | undefined): string {
  return (str ?? "").replace(/<\(>/g, "").replace(/<\)>/g, "").replace(/\s+/g, " ").trim();
}

export function fmtPartido(partido: string | null | undefined): string {
  const trimmed = (partido ?? "").trim();
  if (!trimmed) {
    return "";
  }
  return PARTIDO_LABELS.get(trimmed.toLowerCase()) ?? trimmed;
}

export function pluralAdj(count: number | null | undefined): string {
  return Number(count ?? 0) === 1 ? "adjudicación" : "adjudicaciones";
}

export function statusBadgeTone(estado: string | null | undefined): BadgeTone {
  const normalized = (estado ?? "").trim().toUpperCase();
  if (OK_STATUSES.has(normalized)) {
    return "ok";
  }
  if (DANGER_STATUSES.has(normalized)) {
    return "danger";
  }
  return "neutral";
}
