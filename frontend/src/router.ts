import { useCallback, useEffect, useState } from "react";

export type ToolRouteName =
  | "semana"
  | "calculadoras"
  | "escritos"
  | "leyes"
  | "digesto"
  | "presupuesto"
  | "parlamento"
  | "salarios"
  | "consumidor"
  | "control"
  | "jurisprudencia"
  | "servicios"
  | "catalogo"
  | "fuentes";

export type HubRoute =
  | { name: "home" }
  | { name: "organismos" }
  | { name: "organismo"; slug: string }
  | { name: "proveedores" }
  | { name: "proveedor"; rut: string }
  | { name: "personas" }
  | { name: "persona"; slug: string }
  | { name: "jutep" }
  | { name: "herramientas" }
  | { name: "asistente" }
  | { name: ToolRouteName };

export interface RouterState {
  route: HubRoute;
  pathname: string;
  search: string;
  navigate: (to: string) => void;
  replaceUrl: (to: string) => void;
}

const TOOL_ROUTE_NAMES: ReadonlySet<string> = new Set<ToolRouteName>([
  "semana",
  "calculadoras",
  "escritos",
  "leyes",
  "digesto",
  "presupuesto",
  "parlamento",
  "salarios",
  "consumidor",
  "control",
  "jurisprudencia",
  "servicios",
  "catalogo",
  "fuentes",
]);

const STATIC_ROUTES = new Map<string, HubRoute>([
  ["/", { name: "home" }],
  ["/organismos", { name: "organismos" }],
  ["/proveedores", { name: "proveedores" }],
  ["/personas", { name: "personas" }],
  ["/jutep", { name: "jutep" }],
  ["/herramientas", { name: "herramientas" }],
  ["/asistente", { name: "asistente" }],
  ["/semana", { name: "semana" }],
  ["/calculadoras", { name: "calculadoras" }],
  ["/escritos", { name: "escritos" }],
  ["/leyes", { name: "leyes" }],
  ["/digesto", { name: "digesto" }],
  ["/presupuesto", { name: "presupuesto" }],
  ["/parlamento", { name: "parlamento" }],
  ["/salarios", { name: "salarios" }],
  ["/consumidor", { name: "consumidor" }],
  ["/control", { name: "control" }],
  ["/jurisprudencia", { name: "jurisprudencia" }],
  ["/servicios", { name: "servicios" }],
  ["/catalogo", { name: "catalogo" }],
  ["/fuentes", { name: "fuentes" }],
]);

const DETAIL_PATTERNS: ReadonlyArray<{
  pattern: RegExp;
  build: (segment: string) => HubRoute;
}> = [
  { pattern: /^\/organismo\/([^/]+)$/, build: (slug) => ({ name: "organismo", slug }) },
  { pattern: /^\/proveedor\/([^/]+)$/, build: (rut) => ({ name: "proveedor", rut }) },
  { pattern: /^\/persona\/([^/]+)$/, build: (slug) => ({ name: "persona", slug }) },
];

export function isToolRoute(route: HubRoute): route is { name: ToolRouteName } {
  return TOOL_ROUTE_NAMES.has(route.name);
}

export function buildAssistantHref(
  question: string,
  options?: string | { scope?: string; mode?: string },
): string {
  const opts = typeof options === "string" ? { scope: options } : options;
  const params = new URLSearchParams();
  const trimmed = question.trim();
  if (trimmed) {
    params.set("q", trimmed);
  }
  if (opts?.scope) {
    params.set("scope", opts.scope);
  }
  if (opts?.mode) {
    params.set("mode", opts.mode);
  }
  const qs = params.toString();
  return qs ? `/asistente?${qs}` : "/asistente";
}

export function parseHubRoute(pathname: string): HubRoute {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  const exact = STATIC_ROUTES.get(normalized);
  if (exact) {
    return exact;
  }
  for (const { pattern, build } of DETAIL_PATTERNS) {
    const match = pattern.exec(normalized);
    if (match?.[1]) {
      return build(decodeURIComponent(match[1]));
    }
  }
  return { name: "home" };
}

export function routeToNavHref(route: HubRoute): string {
  switch (route.name) {
    case "home":
      return "/";
    case "organismos":
    case "organismo":
      return "/organismos";
    case "proveedores":
    case "proveedor":
      return "/proveedores";
    case "personas":
    case "persona":
      return "/personas";
    case "jutep":
      return "/jutep";
    case "asistente":
      return "/asistente";
    default:
      return "/herramientas";
  }
}

function readLocation(): { pathname: string; search: string } {
  return {
    pathname: window.location.pathname,
    search: window.location.search,
  };
}

export function useHubRouter(): RouterState {
  const [loc, setLoc] = useState(readLocation);

  useEffect(() => {
    function handlePopState(): void {
      setLoc(readLocation());
    }
    window.addEventListener("popstate", handlePopState);
    return () => {
      window.removeEventListener("popstate", handlePopState);
    };
  }, []);

  const navigate = useCallback((to: string): void => {
    const current = `${window.location.pathname}${window.location.search}`;
    if (to === current) {
      return;
    }
    window.history.pushState({}, "", to);
    setLoc(readLocation());
    window.scrollTo(0, 0);
  }, []);

  const replaceUrl = useCallback((to: string): void => {
    window.history.replaceState({}, "", to);
    setLoc(readLocation());
  }, []);

  return {
    route: parseHubRoute(loc.pathname),
    pathname: loc.pathname,
    search: loc.search,
    navigate,
    replaceUrl,
  };
}
