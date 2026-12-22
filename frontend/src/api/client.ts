export interface HealthResponse {
  status: string;
  project: string;
  db_exists?: boolean;
  readonly_db?: boolean;
  openrouter_configured?: boolean;
  sync_sources_ok?: number;
}

export interface HubOverviewCounts {
  organismos: number;
  proveedores_con_adjudicaciones?: number;
  personas: number;
  jutep_declaraciones?: number;
}

export interface HubOverviewResponse {
  counts?: HubOverviewCounts;
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} al consultar ${path}`);
  }
  return (await response.json()) as Promise<T>;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return getJson<HealthResponse>("/api/health");
}

export async function fetchHubOverview(): Promise<HubOverviewResponse> {
  return getJson<HubOverviewResponse>("/api/hub/overview");
}
