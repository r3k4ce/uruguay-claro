import type { ChatScope } from "../../api/chat";
import { stripAccents } from "../../lib/assistantStorage";

export type SlashActionKind =
  | { type: "scope"; scope: ChatScope }
  | { type: "navigate"; href: string }
  | { type: "watch" }
  | { type: "new" }
  | { type: "theme" };

export interface SlashCommand {
  cmd: string;
  label: string;
  desc: string;
  badge: "Fuente" | "Herramienta" | "Sección" | "Acción";
  aliases: ReadonlyArray<string>;
  kind?: "arg";
  action: SlashActionKind;
}

export const SLASH_COMMANDS: ReadonlyArray<SlashCommand> = [
  { cmd: "todas", label: "Todas las fuentes", desc: "Busca en todo el Estado uruguayo", badge: "Fuente", aliases: ["all", "limpiar", "quitar"], action: { type: "scope", scope: "all" } },
  { cmd: "leyes", label: "Leyes e IMPO", desc: "Constitución, códigos y normativa vigente", badge: "Fuente", aliases: ["impo", "normas", "articulos", "decretos", "digesto"], action: { type: "scope", scope: "leyes" } },
  { cmd: "tramites", label: "Trámites", desc: "Requisitos, pasos y canales oficiales", badge: "Fuente", aliases: ["gub", "cedula", "pasaporte", "bps"], action: { type: "scope", scope: "tramites" } },
  { cmd: "presupuesto", label: "Presupuesto Nacional", desc: "Gastos, recursos y puestos públicos", badge: "Fuente", aliases: ["gasto", "mef", "incisos", "dinero"], action: { type: "scope", scope: "presupuesto" } },
  { cmd: "economia", label: "Economía (BCU / INE)", desc: "Dólar, UI, UR, inflación y parámetros", badge: "Fuente", aliases: ["bcu", "ine", "dolar", "bpc", "ipc", "cotizacion"], action: { type: "scope", scope: "economia" } },
  { cmd: "compras", label: "Compras del Estado", desc: "Licitaciones, compras directas y proveedores", badge: "Fuente", aliases: ["arce", "licitaciones", "rupe", "proveedores"], action: { type: "scope", scope: "compras" } },
  { cmd: "parlamento", label: "Parlamento", desc: "Proyectos, leyes promulgadas y pedidos de informes", badge: "Fuente", aliases: ["diputados", "senado", "pedidos", "legislativo"], action: { type: "scope", scope: "parlamento" } },
  { cmd: "salud", label: "Salud (Mutualistas)", desc: "Comparativa MSP de tiempos, metas y cuotas", badge: "Fuente", aliases: ["msp", "mutualistas", "prestadores", "asse"], action: { type: "scope", scope: "salud" } },
  { cmd: "empleo", label: "Empleo público", desc: "Llamados abiertos en Uruguay Concursa", badge: "Fuente", aliases: ["concursos", "trabajo", "onsc", "llamados"], action: { type: "scope", scope: "empleo" } },
  { cmd: "jurisprudencia", label: "Jurisprudencia", desc: "Sentencias del Poder Judicial", badge: "Fuente", aliases: ["bjn", "sentencias", "jueces", "fallos"], action: { type: "scope", scope: "jurisprudencia" } },
  { cmd: "jutep", label: "Declaraciones JUTEP", desc: "Bienes, ingresos y registro de omisos", badge: "Fuente", aliases: ["declaraciones", "omisos", "patrimonio"], action: { type: "scope", scope: "jutep" } },
  { cmd: "datos", label: "Datos abiertos", desc: "Catálogo de publicaciones oficiales", badge: "Fuente", aliases: ["catalogo", "archivos", "registros"], action: { type: "scope", scope: "catalogo" } },
  { cmd: "web", label: "Búsqueda web", desc: "Prensa local y contexto actualizado", badge: "Fuente", aliases: ["prensa", "noticias", "diarios", "internet"], action: { type: "scope", scope: "web" } },
  { cmd: "calculadoras", label: "Calculadoras ciudadanas", desc: "Sueldo líquido, UTE, alquiler, jubilación y multas", badge: "Herramienta", aliases: ["sueldo", "irpf", "ute", "alquiler", "jubilacion", "sucive", "multa"], action: { type: "navigate", href: "/calculadoras" } },
  { cmd: "escritos", label: "Escritos y reclamos", desc: "Redactá pedidos de acceso, reclamos o denuncias", badge: "Herramienta", aliases: ["reclamo", "borrador", "nota", "carta", "denuncia", "acceso"], action: { type: "navigate", href: "/escritos" } },
  { cmd: "semana", label: "Esta semana en Uruguay", desc: "Leyes nuevas, Diario Oficial y actividad reciente", badge: "Sección", aliases: ["novedades", "hoy", "diario", "actualidad"], action: { type: "navigate", href: "/semana" } },
  { cmd: "control", label: "TCR y UAIP", desc: "Observaciones de gasto y acceso público", badge: "Sección", aliases: ["tcr", "uaip", "tribunal", "reservas", "transparencia"], action: { type: "navigate", href: "/control" } },
  { cmd: "salarios", label: "Consejos de Salarios", desc: "Laudos y 24 grupos de actividad del MTSS", badge: "Sección", aliases: ["mtss", "laudos", "convenios", "grupos"], action: { type: "navigate", href: "/salarios" } },
  { cmd: "consumidor", label: "Precios y Consumidor", desc: "Precios de referencia y alertas del MEF", badge: "Sección", aliases: ["precios", "sipc", "supermercado", "defensa"], action: { type: "navigate", href: "/consumidor" } },
  { cmd: "servicios", label: "Servicios y País", desc: "Clima INUMET, UTE, salud, ANEP y seguridad", badge: "Sección", aliases: ["clima", "inumet", "anep", "escuelas", "seguridad"], action: { type: "navigate", href: "/servicios" } },
  { cmd: "fuentes", label: "Fuentes al día", desc: "Estado de actualización de fuentes oficiales", badge: "Sección", aliases: ["estado", "actualizacion"], action: { type: "navigate", href: "/fuentes" } },
  { cmd: "seguir", label: "Seguir un tema", desc: "Guardá un tema para ver novedades (ej.: /seguir OSE)", badge: "Acción", kind: "arg", aliases: ["alerta", "vigilar", "monitorear", "watch"], action: { type: "watch" } },
  { cmd: "nueva", label: "Nueva consulta", desc: "Empieza una conversación nueva", badge: "Acción", aliases: ["nuevo", "clear", "reset"], action: { type: "new" } },
  { cmd: "tema", label: "Cambiar tema", desc: "Alterna entre modo claro y oscuro", badge: "Acción", aliases: ["oscuro", "claro", "dark", "light", "noche"], action: { type: "theme" } },
];

export interface SlashTrigger {
  start: number;
  query: string;
}

export interface SlashMatch {
  item: SlashCommand;
  matchedAlias: string;
}

export function findSlashTrigger(value: string, caretPos?: number): SlashTrigger | null {
  const pos = typeof caretPos === "number" ? caretPos : value.length;
  const before = value.slice(0, pos);
  for (let idx = before.lastIndexOf("/"); idx >= 0; idx = before.lastIndexOf("/", idx - 1)) {
    const prev = idx === 0 ? undefined : before[idx - 1];
    if (prev !== undefined && !/\s/.test(prev)) {
      continue;
    }
    const token = before.slice(idx + 1);
    if (/\s/.test(token) || token.includes("/")) {
      return null;
    }
    return { start: idx, query: token };
  }
  return null;
}

function scoreCommand(item: SlashCommand, q: string): { score: number; matchedAlias: string } {
  const cn = stripAccents(item.cmd);
  if (cn === q) {
    return { score: 100, matchedAlias: "" };
  }
  if (cn.startsWith(q)) {
    return { score: 90, matchedAlias: "" };
  }
  if (cn.includes(q)) {
    return { score: 70, matchedAlias: "" };
  }
  const aliasHit = item.aliases.find((a) => stripAccents(a).includes(q));
  if (aliasHit) {
    const starts = stripAccents(aliasHit).startsWith(q);
    return { score: starts ? 65 : 55, matchedAlias: aliasHit };
  }
  if (stripAccents(item.label).includes(q)) {
    return { score: 50, matchedAlias: "" };
  }
  if (stripAccents(item.desc).includes(q)) {
    return { score: 30, matchedAlias: "" };
  }
  return { score: 0, matchedAlias: "" };
}

export function filterSlashCommands(query: string): SlashMatch[] {
  const q = stripAccents(query.trim());
  if (!q) {
    return SLASH_COMMANDS.map((item) => ({ item, matchedAlias: "" }));
  }
  const scored: Array<SlashMatch & { score: number }> = [];
  for (const item of SLASH_COMMANDS) {
    const hit = scoreCommand(item, q);
    if (hit.score > 0) {
      scored.push({ item, matchedAlias: hit.matchedAlias, score: hit.score });
    }
  }
  scored.sort((a, b) => b.score - a.score || a.item.cmd.localeCompare(b.item.cmd));
  return scored.map(({ item, matchedAlias }) => ({ item, matchedAlias }));
}

export function matchSlashSubmit(raw: string): { cmd: SlashCommand; rest: string } | null {
  const trimmed = raw.trim();
  const match = trimmed.match(/^\/([a-zA-Z0-9áéíóúüñ_-]+)(?:\s+([\s\S]*))?$/);
  if (!match || !match[1]) {
    return null;
  }
  const typed = stripAccents(match[1]);
  const rest = (match[2] ?? "").trim();
  const found = SLASH_COMMANDS.find(
    (c) => stripAccents(c.cmd) === typed || c.aliases.some((a) => stripAccents(a) === typed),
  );
  return found ? { cmd: found, rest } : null;
}
