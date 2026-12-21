// Thin API client for /api/hub/* deterministic endpoints.

async function fetchJson(url) {
  const res = await fetch(url, { headers: { Accept: "application/json" } });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const err = new Error(data?.detail || `Error HTTP ${res.status}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export const hubApi = {
  overview: (anio = null) => fetchJson(anio ? `/api/hub/overview?anio=${encodeURIComponent(anio)}` : "/api/hub/overview"),
  search: (q, type = "all", limit = 10) => {
    const p = new URLSearchParams({ q, type, limit: String(limit) });
    return fetchJson(`/api/hub/search?${p.toString()}`);
  },
  route: (q) => fetchJson(`/api/hub/route?${new URLSearchParams({ q }).toString()}`),
  organismos: (params = {}) => {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
    }
    return fetchJson(`/api/hub/organismos?${p.toString()}`);
  },
  organismo: (slug, anio = null) =>
    fetchJson(`/api/hub/organismo/${encodeURIComponent(slug)}${anio ? `?anio=${encodeURIComponent(anio)}` : ""}`),
  organismoTcr: (slug) => fetchJson(`/api/hub/organismo/${encodeURIComponent(slug)}/tcr`),
  proveedores: (params = {}) => {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
    }
    return fetchJson(`/api/hub/proveedores?${p.toString()}`);
  },
  proveedor: (rut, anio = null) =>
    fetchJson(`/api/hub/proveedor/${encodeURIComponent(rut)}${anio ? `?anio=${encodeURIComponent(anio)}` : ""}`),
  personas: (params = {}) => {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
    }
    return fetchJson(`/api/hub/personas?${p.toString()}`);
  },
  persona: (slug) => fetchJson(`/api/hub/persona/${encodeURIComponent(slug)}`),
  jutep: (params = {}) => {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
    }
    return fetchJson(`/api/hub/jutep?${p.toString()}`);
  },
  summarizePdf: async (url_pdf, titulo = "", contexto = "") => {
    const res = await fetch("/api/hub/pdf/resumir", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ url_pdf, titulo, contexto }),
    });
    let data = null;
    try {
      data = await res.json();
    } catch {
      data = null;
    }
    if (!res.ok) {
      const err = new Error(data?.detail || `Error HTTP ${res.status}`);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  },
};
