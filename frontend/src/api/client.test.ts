import { afterEach, expect, test, vi } from "vitest";
import { ApiError, fetchHealth, fetchHubOverview, hubApi } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
});

function mockJson(body: unknown, ok = true, status = 200) {
  return vi.fn(async () => ({
    ok,
    status,
    json: async () => body,
  })) as unknown as typeof fetch;
}

test("fetchHealth parses a successful JSON response", async () => {
  vi.stubGlobal(
    "fetch",
    mockJson({
      status: "ok",
      project: "uruguay-claro",
      readonly_db: true,
      db_exists: true,
    }),
  );

  const data = await fetchHealth();
  expect(data).toEqual({
    status: "ok",
    project: "uruguay-claro",
    readonly_db: true,
    db_exists: true,
  });
});

test("throws ApiError with detail and status on non-2xx HTTP status", async () => {
  vi.stubGlobal("fetch", mockJson({ detail: "Consulta bloqueada Ley 18.331" }, false, 400));

  try {
    await hubApi.proveedor("41234567");
    expect.unreachable("should have thrown ApiError");
  } catch (err) {
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(400);
    expect((err as ApiError).message).toBe("Consulta bloqueada Ley 18.331");
  }
});

test("throws ApiError with fallback message when error body is not JSON", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 503,
      json: async () => {
        throw new Error("invalid json");
      },
    })) as unknown as typeof fetch,
  );

  await expect(fetchHealth()).rejects.toThrow("HTTP 503");
});

test("hubApi builds query URLs omitting empty parameters", async () => {
  const fetchMock = mockJson({ items: [], total: 0 });
  vi.stubGlobal("fetch", fetchMock);

  await fetchHubOverview();
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/overview", {
    headers: { Accept: "application/json" },
  });

  await hubApi.overview(2025);
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/overview?anio=2025", {
    headers: { Accept: "application/json" },
  });

  await hubApi.search("ASSE", "all", 8);
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/search?q=ASSE&type=all&limit=8", {
    headers: { Accept: "application/json" },
  });

  await hubApi.route("compras msp 2025");
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/route?q=compras+msp+2025", {
    headers: { Accept: "application/json" },
  });

  await hubApi.organismos({ q: "MSP", clasificacion: "", include_ues: true, limit: 50 });
  expect(fetchMock).toHaveBeenLastCalledWith(
    "/api/hub/organismos?q=MSP&include_ues=true&limit=50",
    { headers: { Accept: "application/json" } },
  );

  await hubApi.organismo("salud publica", 2025);
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/organismo/salud%20publica?anio=2025", {
    headers: { Accept: "application/json" },
  });

  await hubApi.organismo("msp");
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/organismo/msp", {
    headers: { Accept: "application/json" },
  });

  await hubApi.organismoTcr("msp");
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/organismo/msp/tcr", {
    headers: { Accept: "application/json" },
  });

  await hubApi.proveedores({ moneda: "USD", q: "" });
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/proveedores?moneda=USD", {
    headers: { Accept: "application/json" },
  });

  await hubApi.proveedor("211337530015", 2026);
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/proveedor/211337530015?anio=2026", {
    headers: { Accept: "application/json" },
  });

  await hubApi.proveedor("211337530015");
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/proveedor/211337530015", {
    headers: { Accept: "application/json" },
  });

  await hubApi.personas({ camara: "senadores" });
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/personas?camara=senadores", {
    headers: { Accept: "application/json" },
  });

  await hubApi.persona("ana-perez");
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/persona/ana-perez", {
    headers: { Accept: "application/json" },
  });

  await hubApi.jutep({ tab: "omisos", q: "gomez" });
  expect(fetchMock).toHaveBeenLastCalledWith("/api/hub/jutep?tab=omisos&q=gomez", {
    headers: { Accept: "application/json" },
  });
});

test("hubApi.summarizePdf sends POST JSON and surfaces API errors", async () => {
  const fetchMock = mockJson({
    url_pdf: "https://www.gub.uy/doc.pdf",
    titulo: "DDJJ",
    paginas: 2,
    metodo_lectura: "pypdf_digital",
    extracto_literal: "Texto limpio",
    modo: "ia",
    resumen: "- Punto 1",
    modelo: "demo",
    aviso: "Verificá el PDF",
  });
  vi.stubGlobal("fetch", fetchMock);

  const res = await hubApi.summarizePdf("https://www.gub.uy/doc.pdf", "DDJJ", "MSP");
  expect(res.modo).toBe("ia");
  expect(fetchMock).toHaveBeenCalledWith("/api/hub/pdf/resumir", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({
      url_pdf: "https://www.gub.uy/doc.pdf",
      titulo: "DDJJ",
      contexto: "MSP",
    }),
  });

  vi.stubGlobal("fetch", mockJson({ detail: "URL no permitida" }, false, 400));
  await expect(hubApi.summarizePdf("https://evil.example/a.pdf")).rejects.toThrow(
    "URL no permitida",
  );
});
