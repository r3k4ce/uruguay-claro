import { useCallback, useEffect, useState } from "react";

export type HubRoute =
  | { name: "home" }
  | { name: "organismos" }
  | { name: "organismo"; slug: string }
  | { name: "proveedores" }
  | { name: "proveedor"; rut: string }
  | { name: "personas" }
  | { name: "persona"; slug: string }
  | { name: "jutep" };

export interface RouterState {
  route: HubRoute;
  pathname: string;
  search: string;
  navigate: (to: string) => void;
  replaceUrl: (to: string) => void;
}

const STATIC_ROUTES = new Map<string, HubRoute>([
  ["/", { name: "home" }],
  ["/organismos", { name: "organismos" }],
  ["/proveedores", { name: "proveedores" }],
  ["/personas", { name: "personas" }],
  ["/jutep", { name: "jutep" }],
]);

const DETAIL_PATTERNS: ReadonlyArray<{
  pattern: RegExp;
  build: (segment: string) => HubRoute;
}> = [
  { pattern: /^\/organismo\/([^/]+)$/, build: (slug) => ({ name: "organismo", slug }) },
  { pattern: /^\/proveedor\/([^/]+)$/, build: (rut) => ({ name: "proveedor", rut }) },
  { pattern: /^\/persona\/([^/]+)$/, build: (slug) => ({ name: "persona", slug }) },
];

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
