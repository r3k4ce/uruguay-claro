// Safe HTML escaping, URL sanitization, strict per-currency formatting, and shared UI blocks.

export function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function safeUrl(url) {
  const s = String(url || "").trim();
  if (s.startsWith("https://") || s.startsWith("http://") || s.startsWith("/")) {
    return s;
  }
  return "#";
}

export function fmtInt(n) {
  return Math.round(Number(n || 0)).toLocaleString("es-UY");
}

const CURRENCY_PREFIX = {
  UYU: "$U",
  USD: "USD",
  UI: "UI",
  EUR: "EUR",
  BRL: "BRL",
  ARS: "ARS",
  GBP: "GBP",
  CHF: "CHF",
};

export function fmtMoney(val, currency = "UYU", short = false) {
  const cur = String(currency || "UYU").toUpperCase();
  const prefix = CURRENCY_PREFIX[cur] || cur;
  const n = Number(val || 0);
  const abs = Math.abs(n);
  if (short) {
    if (abs >= 1e9) {
      return `${prefix} ${(n / 1e9).toLocaleString("es-UY", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} mil M`;
    }
    if (abs >= 1e6) {
      return `${prefix} ${(n / 1e6).toLocaleString("es-UY", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} M`;
    }
  }
  return `${prefix} ${Math.round(n).toLocaleString("es-UY")}`;
}

export function fmtDate(iso) {
  if (!iso) return "En vivo / sin caché";
  const s = String(iso).trim();
  const d = new Date(s.length === 10 ? `${s}T12:00:00Z` : s);
  if (Number.isNaN(d.getTime())) return s;
  return d.toLocaleDateString("es-UY", { day: "2-digit", month: "2-digit", year: "numeric" });
}

export function cleanText(str) {
  return String(str ?? "")
    .replace(/<\(>/g, "")
    .replace(/<\)>/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function fmtPartido(partido) {
  const p = String(partido || "").trim();
  if (!p) return "";
  if (p.toLowerCase() === "nacional") return "Partido Nacional";
  if (p.toLowerCase() === "colorado") return "Partido Colorado";
  if (p.toLowerCase() === "independiente") return "Partido Independiente";
  return p;
}

export function pluralAdj(n) {
  const k = Number(n || 0);
  return k === 1 ? "adjudicación" : "adjudicaciones";
}

export function renderTrace({ fuente, url_fuente, actualizado_at }) {
  const safeHref = safeUrl(url_fuente);
  const hasLink = safeHref !== "#";
  return `
    <div class="hub-trace">
      <span><strong>Fuente:</strong> ${esc(fuente || "Fuente oficial")} · <strong>Actualizado:</strong> ${esc(fmtDate(actualizado_at))}</span>
      ${hasLink ? `<a href="${esc(safeHref)}" target="_blank" rel="noopener noreferrer">Ver registro oficial ↗</a>` : ""}
    </div>
  `;
}

export function renderGapNotice(message) {
  return `<div class="hub-notice">${esc(message || "Este dato no está disponible en formato abierto para esta entidad.")}</div>`;
}

export function renderCurrencyPills(totalesPorMoneda) {
  const entries = Object.entries(totalesPorMoneda || {}).filter(([, v]) => (v?.cantidad || 0) > 0 || (v?.total || 0) > 0);
  if (!entries.length) {
    return `<span class="hub-badge">Sin montos monetarios registrados</span>`;
  }
  return entries
    .map(([cur, info]) => {
      const pos = info.cantidad_con_monto ?? info.cantidad ?? 0;
      const zero = info.cantidad_sin_monto ?? 0;
      const sub = zero > 0
        ? `${fmtInt(pos)} con monto (+ ${fmtInt(zero)} sin monto)`
        : `${fmtInt(info.cantidad)} ${pluralAdj(info.cantidad)} en ${cur}`;
      return `
        <div class="hub-kpi-card">
          <div class="hub-kpi-label">Adjudicado (${esc(cur)})</div>
          <div class="hub-kpi-val">${esc(fmtMoney(info.total, cur, true))}</div>
          <div class="hub-kpi-sub">${esc(sub)}</div>
        </div>
      `;
    })
    .join("");
}

export function statusBadgeClass(estado) {
  const e = String(estado || "").toUpperCase();
  if (e === "CONTESTADO" || e === "ACTIVO") return "hub-badge-ok";
  if (e === "VENCIDO" || e === "SIN CONTESTAR" || e === "NO ENTREGADO" || e === "BAJA") return "hub-badge-danger";
  return "";
}
