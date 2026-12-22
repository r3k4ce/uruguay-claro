export interface HealthResponse {
  status: string;
  project: string;
  db_exists?: boolean;
  readonly_db?: boolean;
  openrouter_configured?: boolean;
  sync_sources_ok?: number;
}

export interface TraceMeta {
  fuente?: string;
  url_fuente?: string;
  actualizado_at?: string;
}

export interface CurrencyTotal {
  total: number;
  cantidad: number;
  cantidad_con_monto?: number;
  cantidad_sin_monto?: number;
}

export interface FxRateItem {
  fecha: string;
  valor_uyu: number;
}

export interface AnnualEvolutionItem {
  anio: number;
  cantidad: number;
  totales_por_moneda: Record<string, CurrencyTotal>;
  total_uyu_bcu: number;
}

export interface BcuEquivalenteInfo {
  disponible: boolean;
  total_uyu_bcu: number;
  cobertura_pct: number;
}

export interface HubOverviewCounts {
  organismos: number;
  ues?: number;
  proveedores_con_adjudicaciones?: number;
  rupe_total?: number;
  personas: number;
  senadores?: number;
  diputados?: number;
  proyectos_ley?: number;
  jutep_declaraciones?: number;
  jutep_omisos?: number;
  uaip_reservas?: number;
}

export interface SpotlightCompraDirecta {
  slug: string;
  canonical_name: string;
  short_name?: string;
  total_clasificados: number;
  directas_y_excepciones: number;
  pct: number;
}

export interface SpotlightPedidoSinRespuesta {
  slug: string;
  canonical_name: string;
  short_name?: string;
  total_pedidos: number;
  sin_respuesta: number;
  pct: number;
}

export interface SpotlightProveedorUyu {
  slug: string;
  rut: string;
  canonical_name: string;
  adjudicaciones: number;
  organismos_distintos: number;
  total_uyu: number;
}

export interface HubOverviewResponse {
  counts?: HubOverviewCounts;
  compras_fecha_desde?: string;
  compras_fecha_hasta?: string;
  compras_anio_filtro?: number | null;
  compras_anios_disponibles?: number[];
  compras_por_anio?: AnnualEvolutionItem[];
  fx_ultimo?: Record<string, FxRateItem>;
  ejecucion_2025_disponible?: boolean;
  compras_totales_por_moneda?: Record<string, CurrencyTotal>;
  anomalias_excluidas_count?: number;
  compras_directas_y_excepcion_pct?: number;
  compras_procedimientos_clasificados?: number;
  spotlights?: {
    organismos_compra_directa?: SpotlightCompraDirecta[];
    organismos_pedidos_sin_respuesta?: SpotlightPedidoSinRespuesta[];
    top_proveedores_uyu?: SpotlightProveedorUyu[];
  };
  cobertura?: {
    detalle?: string;
    actualizado_at?: string;
  };
}

export interface SearchEntityItem {
  entity_id?: string;
  entity_type?: string;
  slug: string;
  canonical_name: string;
  short_name?: string;
  subtitle?: string;
  rut?: string;
  en_rupe?: boolean;
}

export interface SearchProyectoItem {
  titulo: string;
  fecha?: string;
  carpetas?: string;
  url_ficha?: string;
}

export interface SearchTramiteItem {
  id: string;
  nombre: string;
  institucion?: string;
  extracto?: string;
  url_tramite?: string;
}

export interface SearchNormaItem {
  norma_id: string;
  nombre_norma: string;
  nro_articulo: string;
  titulo_articulo?: string;
  extracto?: string;
  url_oficial?: string;
}

export interface HubSearchResponse {
  query: string;
  blocked_privacy?: boolean;
  aviso?: string;
  organismos: SearchEntityItem[];
  proveedores: SearchEntityItem[];
  personas: SearchEntityItem[];
  proyectos: SearchProyectoItem[];
  normas: SearchNormaItem[];
  tramites: SearchTramiteItem[];
}

export interface HubRouteSuggestion {
  url: string;
  title: string;
  subtitle?: string;
}

export interface HubRouteResponse {
  query: string;
  blocked_privacy?: boolean;
  aviso?: string;
  routes: HubRouteSuggestion[];
  anio_detectado?: number | null;
}

export interface PdfSummaryResponse {
  url_pdf: string;
  titulo: string;
  paginas: number;
  metodo_lectura: string;
  extracto_literal: string;
  modo: "ia" | "extracto_sin_ia" | "escaneado_sin_ia" | "escaneado_sin_texto";
  resumen: string;
  modelo: string;
  aviso: string;
}

export interface OrganismoListItem {
  slug: string;
  canonical_name: string;
  short_name?: string;
  entity_type: string;
  clasificacion?: string;
  presupuesto_2026_uyu?: number | null;
  compras_count: number;
  pedidos_count: number;
}

export interface OrganismosListResponse {
  total: number;
  items: OrganismoListItem[];
}

export interface ProveedorListItem {
  slug: string;
  rut: string;
  canonical_name: string;
  departamento?: string;
  rupe_estado?: string;
  adjudicaciones: number;
  organismos_distintos: number;
  total_monto: number;
}

export interface ProveedoresListResponse {
  total: number;
  moneda: string;
  blocked_privacy?: boolean;
  aviso?: string;
  items: ProveedorListItem[];
}

export interface PersonaListItem {
  slug: string;
  canonical_name: string;
  camara: string;
  cargo?: string;
  partido?: string;
  departamento?: string;
  asistencia_pct?: number | null;
  ddjj_count: number;
  pedidos_count: number;
}

export interface PersonasListResponse {
  total: number;
  items: PersonaListItem[];
}

export interface JutepDeclaracionItem {
  id?: number;
  nombre: string;
  cargo?: string;
  organismo?: string;
  anio?: string;
  tipo_declaracion?: string;
  match_confidence?: string;
  metodo_extraccion?: string;
  persona_slug?: string;
  organismo_slug?: string;
  url_pdf?: string;
}

export interface JutepOmisoItem {
  id?: number;
  tipo_lista: string;
  nombre: string;
  apellido?: string;
  organismo_o_partido?: string;
  cargo_o_departamento?: string;
  anio?: string;
  fecha_omision?: string;
  ci_masked?: string;
  detalle?: string;
  url_fuente?: string;
}

export interface JutepSearchResponse extends TraceMeta {
  tab: "declaraciones" | "omisos";
  query: string;
  blocked_privacy?: boolean;
  aviso?: string;
  total: number;
  items: Array<JutepDeclaracionItem | JutepOmisoItem>;
  nota_privacidad?: string;
  url_candidatos?: string;
}

export interface OrganismoRef {
  slug: string;
  canonical_name: string;
  short_name?: string;
  compras_count?: number;
}

export interface OrganismoTcrItem {
  titulo?: string;
  fecha?: string;
  url?: string;
}

export interface OrganismoTcrResponse extends TraceMeta {
  disponible: boolean;
  items: OrganismoTcrItem[];
  motivo_brecha?: string;
}

export interface AdjudicacionItem {
  fecha?: string;
  titulo?: string;
  tipo_compra?: string;
  organismo_nombre?: string;
  organismo_slug?: string;
  ue_nombre?: string;
  ue_slug?: string;
  proveedor_nombre?: string;
  proveedor_slug?: string;
  proveedor_id_display?: string;
  monto: number;
  moneda: string;
  url_oficial?: string;
  is_amount_anomaly?: boolean;
  anomaly_reason?: string;
}

export interface OrganismoProfileResponse {
  identidad: {
    slug: string;
    canonical_name: string;
    short_name?: string;
    entity_type: string;
    clasificacion?: string;
    inciso_cod?: string;
    ue_cod?: string;
    parent?: OrganismoRef | null;
    child_ues?: OrganismoRef[];
  };
  compras: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    anio_filtro?: number | null;
    anios_disponibles?: number[];
    fecha_desde?: string;
    fecha_hasta?: string;
    anomalias_excluidas_count: number;
    totales_por_moneda: Record<string, CurrencyTotal>;
    directa_y_excepcion_pct: number;
    directa_y_excepcion_cantidad: number;
    licitaciones_pct: number;
    licitaciones_cantidad: number;
    total_clasificados: number;
    equivalente_uyu_bcu?: BcuEquivalenteInfo;
    evolucion_anual?: AnnualEvolutionItem[];
    desglose_por_tipo?: Array<{ tipo_compra: string; cantidad: number; porcentaje: number }>;
    top_proveedores_por_moneda?: Record<
      string,
      Array<{
        slug?: string;
        rut?: string;
        nombre: string;
        id_display?: string;
        adjudicaciones: number;
        monto: number;
        pct_moneda: number;
      }>
    >;
    recientes?: AdjudicacionItem[];
  };
  presupuesto_ejecutado?: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    credito_apertura?: number;
    credito_vigente?: number;
    obligado?: number;
    obligado_2024?: number;
    ejecucion_pct?: number;
    variacion_obligado_pct?: number | null;
    top_programas?: Array<{
      programa: string;
      credito: number;
      obligado: number;
      ejecucion_pct: number;
    }>;
  };
  presupuesto: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    tipo?: string;
    totales_por_anio?: Record<string, number>;
    top_programas_2026?: Array<{ programa: string; monto_2026_uyu: number }>;
  };
  puestos: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    anio?: number;
    total_ocupados?: number;
    total_vacantes?: number;
    escalafones_pq?: { politicos_p_ocupados: number; confianza_q_ocupados: number };
  };
  pedidos_informes: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    total_pedidos?: number;
    contestados?: number;
    sin_respuesta_o_vencidos?: number;
    tasa_no_respuesta_pct?: number;
    items?: Array<{
      fecha?: string;
      tema: string;
      autores_raw?: string;
      autores_resueltos?: Array<{ nombre: string; slug?: string }>;
      estado?: string;
      url_oficio?: string;
      url_contestacion?: string;
    }>;
  };
  uaip_reservas: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    total?: number;
    calidad_aviso?: string;
    items?: Array<{
      anio_informe?: string;
      mes_informe?: string;
      contenido_tematico?: string;
      reserva?: string;
      organismo_raw?: string;
      resolucion?: string;
      fecha_resolucion?: string;
    }>;
  };
  declaraciones_jutep?: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    total: number;
    items: JutepDeclaracionItem[];
  };
  tramites: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    total: number;
    items: Array<{ nombre: string; canales?: string; institucion?: string; url_tramite?: string; url_online?: string }>;
  };
  datasets: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    total: number;
    items: Array<{ title: string; formats?: string; metadata_modified?: string; url?: string }>;
  };
}

export interface ProveedorProfileResponse {
  identidad: {
    slug: string;
    rut: string;
    id_tipo?: string;
    canonical_name: string;
  };
  rupe: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    estado?: string;
    corte_periodo?: string;
    departamento?: string;
    localidad?: string;
    pais?: string;
    domicilio?: string;
  };
  anio_filtro?: number | null;
  anios_disponibles?: number[];
  anomalias_excluidas_count: number;
  equivalente_uyu_bcu?: BcuEquivalenteInfo;
  totales_por_moneda: Record<string, CurrencyTotal>;
  evolucion_anual?: AnnualEvolutionItem[];
  concentracion_por_moneda?: Record<
    string,
    Array<{
      organismo_slug?: string;
      organismo_nombre: string;
      adjudicaciones: number;
      monto: number;
      pct_total: number;
    }>
  >;
  adjudicaciones?: AdjudicacionItem[];
  fuente_compras?: TraceMeta;
}

export interface PersonaProfileResponse {
  identidad: {
    slug: string;
    canonical_name: string;
    nombre_oficial?: string;
    sustituciones?: string;
    camara: string;
    legislatura?: string | number;
    cargo?: string;
    partido?: string;
    departamento?: string;
    hoja_votacion?: string;
  };
  escala_salarial_cargo: TraceMeta & {
    disponible: boolean;
    total_nominal?: number;
    cargo?: string;
    nota?: string;
  };
  asistencias: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    citaciones?: number;
    asistencias?: number;
    porcentaje_asistencias?: number;
    faltas_con_aviso?: number;
    porcentaje_faltas_aviso?: number;
    faltas_sin_aviso?: number;
    porcentaje_faltas_sin_aviso?: number;
    no_citado_licencia?: number;
    pasajes_presidente?: number;
  };
  declaraciones_jutep: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    total: number;
    items: JutepDeclaracionItem[];
  };
  pedidos_informes: TraceMeta & {
    disponible: boolean;
    motivo_brecha?: string;
    total_pedidos?: number;
    contestados?: number;
    sin_respuesta_o_vencidos?: number;
    por_organismo?: Array<{ organismo_slug?: string; organismo_nombre: string; cantidad: number }>;
    items?: Array<{
      fecha?: string;
      organismo_slug?: string;
      organismo_nombre: string;
      tema: string;
      estado?: string;
      url_oficio?: string;
      url_contestacion?: string;
    }>;
  };
  brechas_conocidas?: string[];
}
