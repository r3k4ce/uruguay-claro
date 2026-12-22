import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { parseHubRoute, routeToNavHref, useHubRouter } from "./router";

afterEach(() => {
  window.history.replaceState({}, "", "/");
  vi.restoreAllMocks();
});

test("parseHubRoute parses all 8 Hub routes, trailing slashes, and encoded params", () => {
  expect(parseHubRoute("/")).toEqual({ name: "home" });
  expect(parseHubRoute("/organismos/")).toEqual({ name: "organismos" });
  expect(parseHubRoute("/organismo/ministerio-de-salud%20publica")).toEqual({
    name: "organismo",
    slug: "ministerio-de-salud publica",
  });
  expect(parseHubRoute("/proveedores")).toEqual({ name: "proveedores" });
  expect(parseHubRoute("/proveedor/211337530015/")).toEqual({
    name: "proveedor",
    rut: "211337530015",
  });
  expect(parseHubRoute("/personas")).toEqual({ name: "personas" });
  expect(parseHubRoute("/persona/juan-perez")).toEqual({ name: "persona", slug: "juan-perez" });
  expect(parseHubRoute("/jutep")).toEqual({ name: "jutep" });
  expect(parseHubRoute("/ruta-inexistente")).toEqual({ name: "home" });
  expect(parseHubRoute("")).toEqual({ name: "home" });
});

test("routeToNavHref maps detail routes to their parent section nav link", () => {
  expect(routeToNavHref({ name: "home" })).toBe("/");
  expect(routeToNavHref({ name: "organismos" })).toBe("/organismos");
  expect(routeToNavHref({ name: "organismo", slug: "msp" })).toBe("/organismos");
  expect(routeToNavHref({ name: "proveedores" })).toBe("/proveedores");
  expect(routeToNavHref({ name: "proveedor", rut: "123" })).toBe("/proveedores");
  expect(routeToNavHref({ name: "personas" })).toBe("/personas");
  expect(routeToNavHref({ name: "persona", slug: "abc" })).toBe("/personas");
  expect(routeToNavHref({ name: "jutep" })).toBe("/jutep");
});

test("useHubRouter navigates with pushState, replaces URL, and reacts to popstate", () => {
  const scrollSpy = vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  const { result } = renderHook(() => useHubRouter());

  expect(result.current.route).toEqual({ name: "home" });

  act(() => {
    result.current.navigate("/organismo/asse?anio=2025");
  });
  expect(result.current.route).toEqual({ name: "organismo", slug: "asse" });
  expect(result.current.pathname).toBe("/organismo/asse");
  expect(result.current.search).toBe("?anio=2025");
  expect(scrollSpy).toHaveBeenCalledWith(0, 0);

  act(() => {
    result.current.replaceUrl("/organismo/asse?anio=2024");
  });
  expect(result.current.search).toBe("?anio=2024");

  act(() => {
    window.history.pushState({}, "", "/jutep?tab=omisos");
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  expect(result.current.route).toEqual({ name: "jutep" });
  expect(result.current.search).toBe("?tab=omisos");

  // Navigating to the exact same path+search avoids redundant pushState
  const pushSpy = vi.spyOn(window.history, "pushState");
  act(() => {
    result.current.navigate("/jutep?tab=omisos");
  });
  expect(pushSpy).not.toHaveBeenCalled();
});
