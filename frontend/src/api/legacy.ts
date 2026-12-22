import { ApiError } from "./client";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    let detail = `Error HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: string; error?: string };
      if (payload.detail) {
        detail = payload.detail;
      } else if (payload.error) {
        detail = payload.error;
      }
    } catch {
      // Preserve HTTP status detail.
    }
    throw new ApiError(detail, response.status);
  }
  return (await response.json()) as T;
}

export interface NormaSummary {
  id: string;
  tipo: string;
  slug?: string;
  tipo_norma: string;
  nro_norma: string;
  anio_norma: string | number;
  nombre_norma: string;
  leyenda?: string;
  fecha_promulgacion?: string;
  fecha_publicacion?: string;
  url_oficial: string;
  articulos_count: number;
}

export interface NormaArticle {
  id?: string | number;
  norma_id?: string;
  nro_articulo: string;
  sec_articulo?: string;
  titulos_articulo?: string;
  titulo_articulo?: string;
  texto_articulo: string;
  url_articulo: string;
  notas_articulo?: string;
  tipo_norma?: string;
  nro_norma?: string;
  anio_norma?: string | number;
  nombre_norma?: string;
}

export interface BudgetGroupItem {
  grupo: string;
  monto_uyu: number;
  porcentaje_total: number;
}

export interface HeadcountGroupItem {
  grupo: string;
  ocupados: number;
  vacantes: number;
  importe_mensual_uyu: number;
}

export interface PresupuestoResumenResponse {
  anio: number;
  url_fuente?: string;
  totales_gastos: Record<string, number>;
  total_recursos_anio: number;
  areas: BudgetGroupItem[];
  instituciones: BudgetGroupItem[];
  tipos_gasto: BudgetGroupItem[];
  recursos_clases: BudgetGroupItem[];
  puestos_resumen: { total_puestos: number; ocupados: number; vacantes: number };
  puestos_instituciones: HeadcountGroupItem[];
}

export interface PresupuestoBuscarResponse {
  query: string;
  anio: number;
  gastos: { total_filtrado_uyu: number; items: BudgetGroupItem[] };
  puestos: { resumen: { ocupados: number; vacantes: number }; items: HeadcountGroupItem[] };
}

export interface CatalogResource {
  id?: string;
  name?: string;
  format?: string;
  url?: string;
  datastore_active?: boolean;
}

export interface CatalogDataset {
  title: string;
  organization?: string;
  notes?: string;
  metadata_modified?: string;
  url: string;
  resources?: CatalogResource[];
}

export interface CatalogResourceRows {
  campos: string[];
  filas: Array<Record<string, unknown>>;
  total_registros?: number;
  total_coincidencias_filtro?: number;
  es_total_filtrado?: boolean;
  url_oficial?: string;
}

export interface ParlSalaryItem {
  cargo: string;
  camara: string;
  ocupados: number;
  total_nominal: number;
  sueldo_basico: number;
  gastos_representacion: number;
}

export interface ParlPedidoItem {
  organismo?: string;
  fecha?: string;
  estado?: string;
  tema?: string;
  autores?: string;
  url_oficio?: string;
  url_contestacion?: string;
}

export interface ParlProyectoItem {
  tipo_proyecto?: string;
  asunto_nro?: string;
  fecha_ingreso?: string;
  titulo?: string;
  cuerpo?: string;
  ultima_actuacion?: string;
  url?: string;
}

export interface ParlDiputadoItem {
  nombre: string;
  partido?: string;
  departamento?: string;
  hoja_votacion?: string;
}

export interface ParlamentoResumenResponse {
  remuneraciones_politicas: ParlSalaryItem[];
  por_partido: Array<{ partido: string; cantidad: number }>;
  pedidos_total: number;
  pedidos_contestados: number;
  pedidos_recientes: ParlPedidoItem[];
  comisiones_vigentes: number;
}

export interface SemanaItem {
  nro_ley?: string;
  fecha?: string;
  fecha_promulgacion?: string;
  titulo?: string;
  url?: string;
  url_impo?: string;
  cuerpo?: string;
  asunto_nro?: string;
  numero?: string;
  id?: string;
  organismo?: string;
  unidad_compradora?: string;
  fecha_cierre?: string;
  salario?: string;
  seccion?: string;
  pagina?: string;
  resumen?: string;
  tipo_compra?: string;
  proveedor?: string;
  moneda?: string;
  monto?: number;
  url_oficial?: string;
  iniciante?: string;
}

export interface SemanaResponse {
  actualizado_en: string;
  leyes: SemanaItem[];
  llamados: SemanaItem[];
  pedidos: SemanaItem[];
  concursos: SemanaItem[];
  compras: SemanaItem[];
  compras_fecha_max?: string;
  diario_oficial?: {
    fecha_edicion?: string;
    url_pdf?: string;
    url_edicion?: string;
    items?: SemanaItem[];
  } | null;
}

export interface ConcursoDetailResponse {
  llamado: {
    estado?: string;
    salario?: string;
    descripcion_tareas?: string;
    requisitos?: string;
    regimen_incorporacion?: string;
    medio_postulacion?: string;
  };
}

export interface SaludIndicador {
  indicador: string;
  valor: number | null;
  anio?: string | number | null;
}

export interface SaludPrestador {
  id_institucion: string;
  nombre: string;
  total_usuarios: number;
  usuarios_fonasa: number;
  anio_datos?: string | number | null;
  espera: SaludIndicador[];
  tasas: SaludIndicador[];
}

export interface EconomiaResponse {
  bcu?: {
    fecha_cierre?: string;
    cotizaciones?: Array<{ iso: string; nombre: string; valor_uyu: number; fecha?: string }>;
  };
  ine?: { indicadores?: Array<{ texto: string }> };
  mef?: { resumen?: string };
}

export interface ParametrosResponse {
  bps?: {
    fecha_actualizacion?: string;
    valores?: { bpc?: number; smn?: number; cuota_mutual?: number; cpe?: number };
  };
  combustibles?: {
    ursea_ppi_consumidor?: Array<{
      producto?: string;
      precio_ppi_consumidor_uyu?: number;
      fecha_vigencia?: string;
      fecha_cierre?: string;
    }>;
  };
}

export interface EscritoPayload {
  tipo: string;
  organismo_o_empresa: string;
  departamento: string;
  nombre_solicitante: string;
  asunto: string;
  hechos: string;
  solicitud: string;
  sector?: string;
  sueldo_nominal_uyu?: number;
  anios_antiguedad?: number;
  meses_semestre?: number;
}

export interface EscritoResponse {
  titulo?: string;
  canal_presentacion?: string;
  texto_escrito?: string;
  borrador_texto?: string;
  texto?: string;
  marco_legal?: string[];
  siguientes_pasos?: string[];
  pasos_siguientes?: string[];
  pasos?: string[];
  plazos?: {
    vencimiento_base_texto?: string;
    plazo_base_habiles?: number;
    vencimiento_prorroga_texto?: string;
    plazo_prorroga_habiles?: number;
  };
}

export interface OfficialDocViewResponse {
  titulo?: string;
  url?: string;
  texto?: string;
  parrafos?: string[];
  html?: string;
  error?: string;
}

export interface OfficialDocTextResponse {
  texto?: string;
  error?: string;
}

export function fetchNormas(): Promise<{ normas: NormaSummary[] }> {
  return fetchJson("/api/normas");
}

export function searchNormas(
  q: string,
  limit = 18,
): Promise<{ articulos: NormaArticle[]; total: number }> {
  const params = new URLSearchParams({ q, limit: String(limit) });
  return fetchJson(`/api/normas/buscar?${params.toString()}`);
}

export function fetchNormaDetalle(
  id: string,
  q = "",
  limit = 120,
): Promise<{ norma: NormaSummary; articulos: NormaArticle[] }> {
  const params = new URLSearchParams({ id, limit: String(limit) });
  if (q) {
    params.set("q", q);
  }
  return fetchJson(`/api/normas/detalle?${params.toString()}`);
}

export function fetchPresupuestoResumen(anio = 2026): Promise<PresupuestoResumenResponse> {
  return fetchJson(`/api/presupuesto/resumen?anio=${anio}`);
}

export function searchPresupuesto(q: string, anio = 2026): Promise<PresupuestoBuscarResponse> {
  const params = new URLSearchParams({ q, anio: String(anio) });
  return fetchJson(`/api/presupuesto/buscar?${params.toString()}`);
}

export function searchCatalogo(
  q: string,
  transparencia: boolean,
  rows = 12,
): Promise<{ total: number; source: string; datasets: CatalogDataset[] }> {
  const params = new URLSearchParams({
    q,
    transparencia: transparencia ? "true" : "false",
    rows: String(rows),
  });
  return fetchJson(`/api/catalogo/buscar?${params.toString()}`);
}

export function fetchCatalogoRecurso(opts: {
  resourceId?: string;
  url?: string;
  q?: string;
  limit?: number;
}): Promise<CatalogResourceRows> {
  const params = new URLSearchParams({ limit: String(opts.limit ?? 20) });
  if (opts.resourceId) {
    params.set("resource_id", opts.resourceId);
  } else if (opts.url) {
    params.set("url", opts.url);
  }
  if (opts.q) {
    params.set("q", opts.q);
  }
  return fetchJson(`/api/catalogo/recurso?${params.toString()}`);
}

export function fetchParlamentoResumen(): Promise<ParlamentoResumenResponse> {
  return fetchJson("/api/parlamento/resumen");
}

export function searchParlamentoProyectos(
  q: string,
  limit = 8,
): Promise<{ proyectos: ParlProyectoItem[] }> {
  const params = new URLSearchParams({ q, limit: String(limit) });
  return fetchJson(`/api/parlamento/proyectos?${params.toString()}`);
}

export function searchParlamentoPedidos(
  q: string,
  limit = 12,
): Promise<{ total_coincidentes: number; contestados: number; items: ParlPedidoItem[] }> {
  const params = new URLSearchParams({ q, limit: String(limit) });
  return fetchJson(`/api/parlamento/pedidos?${params.toString()}`);
}

export function searchParlamentoDiputados(opts: {
  q?: string;
  partido?: string;
  limit?: number;
}): Promise<{ items: ParlDiputadoItem[] }> {
  const params = new URLSearchParams({ limit: String(opts.limit ?? 40) });
  if (opts.q) {
    params.set("q", opts.q);
  }
  if (opts.partido) {
    params.set("partido", opts.partido);
  }
  return fetchJson(`/api/parlamento/diputados?${params.toString()}`);
}

export function fetchSemana(refresh = false): Promise<SemanaResponse> {
  return fetchJson(`/api/semana${refresh ? "?refresh=1" : ""}`);
}

export function fetchConcursoDetail(id: string): Promise<ConcursoDetailResponse> {
  return fetchJson(`/api/concursos/${encodeURIComponent(id)}`);
}

export function runCalculo<T = Record<string, unknown>>(
  payload: Record<string, unknown>,
): Promise<T> {
  return fetchJson<T>("/api/calcular", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchEconomia(refresh = false): Promise<EconomiaResponse> {
  return fetchJson(`/api/economia${refresh ? "?refresh=1" : ""}`);
}

export function fetchParametros(categoria = "todos"): Promise<ParametrosResponse> {
  return fetchJson(`/api/parametros?categoria=${encodeURIComponent(categoria)}`);
}

export function fetchSaludPrestadores(
  limit = 60,
): Promise<{ prestadores: SaludPrestador[] }> {
  return fetchJson(`/api/salud/prestadores?limit=${limit}`);
}

export function generarEscrito(payload: EscritoPayload): Promise<EscritoResponse> {
  return fetchJson("/api/escritos/generar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchOfficialDocView(url: string): Promise<OfficialDocViewResponse> {
  return fetchJson(`/api/documento/vista?url=${encodeURIComponent(url)}`);
}

export function readOfficialDocText(
  url: string,
  query = "",
): Promise<OfficialDocTextResponse> {
  return fetchJson("/api/documento/leer", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url, query }),
  });
}

/* ==================== WAVE 3C TYPES & HELPERS ==================== */

export interface DigestoArticle {
  nro_articulo?: string;
  capitulo?: string;
  titulo_articulo?: string;
  texto?: string;
  url_articulo?: string;
  notas_vigencia?: string;
}

export interface DigestoResponse {
  error?: string;
  query?: string;
  url_portal?: string;
  tipo_norma?: string;
  nro_norma?: string;
  anio_norma?: string | number;
  nombre_norma?: string;
  leyenda?: string;
  fecha_publicacion?: string;
  url_oficial?: string;
  referencias_norma?: string;
  aviso?: string;
  total_articulos?: number;
  articulos?: DigestoArticle[];
}

export interface SalariosSubgrupo {
  titulo: string;
  url?: string;
}

export interface SalariosGrupo {
  grupo: number;
  titulo: string;
  url?: string;
  error?: string;
  subgrupos?: SalariosSubgrupo[];
  documentos?: SalariosSubgrupo[];
}

export interface SalariosResponse {
  grupos_encontrados?: SalariosGrupo[];
  detalle_grupos?: SalariosGrupo[];
}

export interface ConsumidorProducto {
  nombre?: string;
  producto?: string;
  marca?: string;
  especificacion?: string;
}

export interface ConsumidorNoticia {
  titulo: string;
  url?: string;
}

export interface ConsumidorResponse {
  sipc?: {
    total_productos_encontrados?: number;
    total_establecimientos_sipc?: number;
    productos?: ConsumidorProducto[];
  };
  noticias_mef?: ConsumidorNoticia[];
}

export interface TcrItem {
  titulo: string;
  fecha?: string;
  es_pdf?: boolean;
  url?: string;
}

export interface UaipItem {
  tipo?: string;
  titulo: string;
  extracto?: string;
  url?: string;
}

export interface UaipReservadaItem {
  organismo?: string;
  inciso?: string;
  anio_informe?: string | number;
  mes_informe?: string | number;
  resolucion?: string;
  contenido_tematico?: string;
  reserva?: string;
  comentarios?: string;
}

export interface UaipResponse {
  items?: UaipItem[];
  informacion_reservada?: UaipReservadaItem[];
  total_reservada?: number;
}

export interface BjnSentencia {
  sede?: string;
  numero?: string;
  fecha?: string;
  tipo?: string;
  materias?: string[];
  importancia?: string;
  tematizaciones?: string[];
  extracto?: string;
  texto_completo?: string;
  url?: string;
  ficha?: string;
  procedimiento?: string;
  firmantes?: string[];
  truncado?: boolean;
}

export interface JurisprudenciaResponse {
  error?: string;
  total?: number;
  total_aproximado?: boolean;
  sentencias?: BjnSentencia[];
}

export interface RupeProveedor {
  nombre?: string;
  estado?: string;
  rut_o_id?: string;
  departamento?: string;
  pais?: string;
  domicilio?: string;
  localidad?: string;
  compras_2026_count?: number;
  compras_2026_total_uyu?: number;
}

export interface RupeResponse {
  error?: string;
  total_coincidentes?: number;
  corte?: string;
  proveedores?: RupeProveedor[];
}

export interface FreshnessLiveItem {
  fuente: string;
}

export interface FreshnessSyncItem {
  fuente: string;
  estado?: string;
  registros?: number;
  cadencia?: string;
  ultima_actualizacion?: string;
}

export interface FreshnessResponse {
  auto_sync?: {
    enabled?: boolean;
    ultimo_chequeo?: string;
    intervalo_chequeo_min?: number;
  };
  compras_fecha_max?: string;
  en_vivo?: FreshnessLiveItem[];
  sincronizadas?: FreshnessSyncItem[];
}

function appendIf(params: URLSearchParams, key: string, val: string | number | boolean | undefined): void {
  if (val !== undefined && val !== "" && val !== false) {
    params.set(key, String(val));
  }
}

export function fetchDigestoVivo(opts: {
  q?: string;
  tipo?: string;
  nro?: string;
  anio?: string;
  articulo?: string;
}): Promise<DigestoResponse> {
  const params = new URLSearchParams();
  appendIf(params, "q", opts.q);
  appendIf(params, "tipo", opts.tipo);
  appendIf(params, "nro", opts.nro);
  appendIf(params, "anio", opts.anio);
  appendIf(params, "articulo", opts.articulo);
  return fetchJson(`/api/impo/vivo?${params.toString()}`);
}

export function fetchSalariosConsejos(opts: {
  q?: string;
  grupo?: number;
  limit?: number;
}): Promise<SalariosResponse> {
  const params = new URLSearchParams({ limit: String(opts.limit ?? 24) });
  appendIf(params, "q", opts.q);
  appendIf(params, "grupo", opts.grupo);
  return fetchJson(`/api/mtss/consejos?${params.toString()}`);
}

export function fetchConsumidor(q = "", limit = 12): Promise<ConsumidorResponse> {
  const params = new URLSearchParams({ limit: String(limit) });
  appendIf(params, "q", q);
  return fetchJson(`/api/consumidor?${params.toString()}`);
}

export function fetchConsumidorEstablecimientos(
  q = "",
  limit = 20,
): Promise<CatalogResourceRows> {
  const params = new URLSearchParams({ limit: String(limit) });
  appendIf(params, "q", q);
  return fetchJson(`/api/consumidor/establecimientos?${params.toString()}`);
}

export function fetchTcr(opts: {
  q?: string;
  organismo?: string;
  soloUrgente?: boolean;
  limit?: number;
}): Promise<{ items?: TcrItem[] }> {
  const params = new URLSearchParams({ limit: String(opts.limit ?? 15) });
  appendIf(params, "q", opts.q);
  appendIf(params, "organismo", opts.organismo);
  if (opts.soloUrgente) {
    params.set("solo_urgente", "true");
  }
  return fetchJson(`/api/tcr?${params.toString()}`);
}

export function fetchUaip(opts: {
  q?: string;
  tipo?: string;
  incluirReservada?: boolean;
  limit?: number;
}): Promise<UaipResponse> {
  const params = new URLSearchParams({ limit: String(opts.limit ?? 12) });
  appendIf(params, "q", opts.q);
  appendIf(params, "tipo", opts.tipo);
  if (opts.incluirReservada) {
    params.set("incluir_reservada", "true");
  }
  return fetchJson(`/api/uaip?${params.toString()}`);
}

export function fetchJurisprudencia(
  q: string,
  sede = "",
  limit = 8,
): Promise<JurisprudenciaResponse> {
  const params = new URLSearchParams({ q, limit: String(limit) });
  appendIf(params, "sede", sede);
  return fetchJson(`/api/jurisprudencia?${params.toString()}`);
}

export function fetchServicios<T = Record<string, unknown>>(
  query: Record<string, string | number | undefined>,
): Promise<T> {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    appendIf(params, k, v);
  }
  return fetchJson<T>(`/api/servicios?${params.toString()}`);
}

export function fetchRupe(opts: {
  q?: string;
  estado?: string;
  limit?: number;
}): Promise<RupeResponse> {
  const params = new URLSearchParams({ limit: String(opts.limit ?? 12) });
  appendIf(params, "q", opts.q);
  appendIf(params, "estado", opts.estado);
  return fetchJson(`/api/rupe?${params.toString()}`);
}

export function fetchFreshness(): Promise<FreshnessResponse> {
  return fetchJson("/api/freshness");
}
