// Simple History API router for Uruguay Claro Hub SPA routes.

export function parseHubRoute(pathname = window.location.pathname) {
  const path = String(pathname || "/").replace(/\/+$/, "") || "/";
  if (path === "/") return { name: "home" };
  if (path === "/organismos") return { name: "organismos" };
  if (path === "/proveedores") return { name: "proveedores" };
  if (path === "/personas") return { name: "personas" };
  if (path === "/jutep") return { name: "jutep" };

  let m = path.match(/^\/organismo\/([^/]+)$/);
  if (m) return { name: "organismo", slug: decodeURIComponent(m[1]) };

  m = path.match(/^\/proveedor\/([^/]+)$/);
  if (m) return { name: "proveedor", rut: decodeURIComponent(m[1]) };

  m = path.match(/^\/persona\/([^/]+)$/);
  if (m) return { name: "persona", slug: decodeURIComponent(m[1]) };

  return null;
}

export function routeToNavKey(route) {
  if (!route) return "";
  if (route.name === "home") return "hub";
  if (route.name === "organismos" || route.name === "organismo") return "hub-organismos";
  if (route.name === "proveedores" || route.name === "proveedor") return "hub-proveedores";
  if (route.name === "personas" || route.name === "persona") return "hub-personas";
  if (route.name === "jutep") return "hub-jutep";
  return "hub";
}
