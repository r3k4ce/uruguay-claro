import type {
  HealthResponse,
  HubOverviewResponse,
  HubRouteResponse,
  HubSearchResponse,
  JutepSearchResponse,
  OrganismoProfileResponse,
  OrganismosListResponse,
  OrganismoTcrResponse,
  PdfSummaryResponse,
  PersonaProfileResponse,
  PersonasListResponse,
  ProveedoresListResponse,
  ProveedorProfileResponse,
} from "./types";

export type { HealthResponse, HubOverviewCounts, HubOverviewResponse } from "./types";

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

type QueryParams = Record<string, string | number | boolean | null | undefined>;

function buildQuery(params: QueryParams): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: unknown } | null;
    if (data && typeof data.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
  } catch {
    // Non-JSON error bodies fall back to HTTP status text below.
  }
  return `HTTP ${response.status} al consultar la API`;
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return (await response.json()) as Promise<T>;
}

async function postJson<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return (await response.json()) as Promise<T>;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return getJson<HealthResponse>("/api/health");
}

export async function fetchHubOverview(anio?: number | null): Promise<HubOverviewResponse> {
  const qs = buildQuery({ anio });
  return getJson<HubOverviewResponse>(`/api/hub/overview${qs}`);
}

export const hubApi = {
  overview: fetchHubOverview,
  search: (q: string, type = "all", limit = 10): Promise<HubSearchResponse> =>
    getJson<HubSearchResponse>(`/api/hub/search${buildQuery({ q, type, limit })}`),
  route: (q: string): Promise<HubRouteResponse> =>
    getJson<HubRouteResponse>(`/api/hub/route${buildQuery({ q })}`),
  organismos: (params: QueryParams = {}): Promise<OrganismosListResponse> =>
    getJson<OrganismosListResponse>(`/api/hub/organismos${buildQuery(params)}`),
  organismo: (slug: string, anio?: number | null): Promise<OrganismoProfileResponse> =>
    getJson<OrganismoProfileResponse>(
      `/api/hub/organismo/${encodeURIComponent(slug)}${buildQuery({ anio })}`,
    ),
  organismoTcr: (slug: string): Promise<OrganismoTcrResponse> =>
    getJson<OrganismoTcrResponse>(`/api/hub/organismo/${encodeURIComponent(slug)}/tcr`),
  proveedores: (params: QueryParams = {}): Promise<ProveedoresListResponse> =>
    getJson<ProveedoresListResponse>(`/api/hub/proveedores${buildQuery(params)}`),
  proveedor: (rut: string, anio?: number | null): Promise<ProveedorProfileResponse> =>
    getJson<ProveedorProfileResponse>(
      `/api/hub/proveedor/${encodeURIComponent(rut)}${buildQuery({ anio })}`,
    ),
  personas: (params: QueryParams = {}): Promise<PersonasListResponse> =>
    getJson<PersonasListResponse>(`/api/hub/personas${buildQuery(params)}`),
  persona: (slug: string): Promise<PersonaProfileResponse> =>
    getJson<PersonaProfileResponse>(`/api/hub/persona/${encodeURIComponent(slug)}`),
  jutep: (params: QueryParams = {}): Promise<JutepSearchResponse> =>
    getJson<JutepSearchResponse>(`/api/hub/jutep${buildQuery(params)}`),
  summarizePdf: (
    urlPdf: string,
    titulo = "",
    contexto = "",
  ): Promise<PdfSummaryResponse> =>
    postJson<PdfSummaryResponse>("/api/hub/pdf/resumir", {
      url_pdf: urlPdf,
      titulo,
      contexto,
    }),
};
