"""Canonical SQLite DDL schema and idempotent column migrations."""

from __future__ import annotations

import sqlite3

_NORMAS_AND_BUDGET_DDL = """
CREATE TABLE IF NOT EXISTS normas (
    id TEXT PRIMARY KEY,
    tipo TEXT NOT NULL,
    slug TEXT NOT NULL,
    tipo_norma TEXT NOT NULL,
    nro_norma TEXT NOT NULL,
    anio_norma INTEGER,
    nombre_norma TEXT NOT NULL,
    leyenda TEXT,
    fecha_promulgacion TEXT,
    fecha_publicacion TEXT,
    url_oficial TEXT NOT NULL,
    url_json TEXT NOT NULL,
    articulos_count INTEGER DEFAULT 0,
    fetched_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS articulos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    norma_id TEXT NOT NULL,
    nro_articulo TEXT NOT NULL,
    sec_articulo TEXT,
    titulos_articulo TEXT,
    titulo_articulo TEXT,
    texto_articulo TEXT NOT NULL,
    url_articulo TEXT NOT NULL,
    UNIQUE(norma_id, nro_articulo, sec_articulo),
    FOREIGN KEY (norma_id) REFERENCES normas(id) ON DELETE CASCADE
);

CREATE VIRTUAL TABLE IF NOT EXISTS articulos_fts USING fts5(
    norma_id UNINDEXED,
    nro_articulo,
    titulos_articulo,
    titulo_articulo,
    texto_articulo,
    nombre_norma,
    nro_norma,
    content='',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS articulo_embeddings (
    articulo_id INTEGER PRIMARY KEY,
    model TEXT NOT NULL,
    dims INTEGER NOT NULL,
    text_hash TEXT NOT NULL,
    embedding BLOB NOT NULL,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (articulo_id) REFERENCES articulos(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_art_emb_model ON articulo_embeddings(model);

CREATE TABLE IF NOT EXISTS presupuesto_gastos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anio_base INTEGER,
    institucion_cod TEXT,
    inst_desc TEXT,
    clasificacion_inciso TEXT,
    unidad_ejecutora TEXT,
    ue_desc TEXT,
    area_programatica_cod TEXT,
    area_programatica TEXT,
    programa_cod TEXT,
    programa_desc TEXT,
    proyecto_cod TEXT,
    proyecto_desc TEXT,
    agrupador_desc TEXT,
    objeto_gasto TEXT,
    objgas_denominacion TEXT,
    financiamiento TEXT,
    tipo_gasto TEXT,
    monto_2025 REAL DEFAULT 0,
    monto_2026 REAL DEFAULT 0,
    monto_2027 REAL DEFAULT 0,
    monto_2028 REAL DEFAULT 0,
    monto_2029 REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_gastos_area ON presupuesto_gastos(area_programatica);
CREATE INDEX IF NOT EXISTS idx_gastos_inst ON presupuesto_gastos(inst_desc);
CREATE INDEX IF NOT EXISTS idx_gastos_tipo ON presupuesto_gastos(tipo_gasto);

CREATE TABLE IF NOT EXISTS presupuesto_recursos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anio_base INTEGER,
    inciso_recaud TEXT,
    desc_inciso_recaud TEXT,
    clasificacion_inciso_recaud TEXT,
    ue_recaud TEXT,
    desc_ue_recaud TEXT,
    capitulo TEXT,
    clase TEXT,
    recurso_cod TEXT,
    desc_recurso TEXT,
    financiamiento TEXT,
    desc_inst_tit TEXT,
    destino TEXT,
    agrupador TEXT,
    monto_2025 REAL DEFAULT 0,
    monto_2026 REAL DEFAULT 0,
    monto_2027 REAL DEFAULT 0,
    monto_2028 REAL DEFAULT 0,
    monto_2029 REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_recursos_cap ON presupuesto_recursos(capitulo);
CREATE INDEX IF NOT EXISTS idx_recursos_clase ON presupuesto_recursos(clase);
CREATE INDEX IF NOT EXISTS idx_recursos_dest ON presupuesto_recursos(destino);

CREATE TABLE IF NOT EXISTS puestos_trabajo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anio INTEGER,
    inciso TEXT,
    institucion TEXT,
    unidad_ejecutora TEXT,
    desc_ue TEXT,
    programa TEXT,
    desc_programa TEXT,
    desc_reg TEXT,
    escalafon TEXT,
    grado TEXT,
    denominacion TEXT,
    serie TEXT,
    ocupado INTEGER DEFAULT 0,
    vacante INTEGER DEFAULT 0,
    importe_tot REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_puestos_inst ON puestos_trabajo(institucion);
CREATE INDEX IF NOT EXISTS idx_puestos_denom ON puestos_trabajo(denominacion);

CREATE TABLE IF NOT EXISTS datasets_catalogo (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    title TEXT NOT NULL,
    organization TEXT,
    notes TEXT,
    metadata_modified TEXT,
    formats TEXT,
    groups TEXT,
    url TEXT NOT NULL,
    resources_json TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS datasets_fts USING fts5(
    dataset_id UNINDEXED,
    title,
    organization,
    notes,
    groups,
    content='',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS dataset_embeddings (
    dataset_id TEXT PRIMARY KEY,
    model TEXT NOT NULL,
    dims INTEGER NOT NULL,
    text_hash TEXT NOT NULL,
    embedding BLOB NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_ds_emb_model ON dataset_embeddings(model);

CREATE TABLE IF NOT EXISTS tramites_estado (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    institucion TEXT,
    institucion_padre TEXT,
    que_es TEXT,
    requisitos TEXT,
    tiene_costo TEXT,
    costo_detalle TEXT,
    canales TEXT,
    como_se_hace TEXT,
    direcciones TEXT,
    url_tramite TEXT,
    url_online TEXT,
    email TEXT,
    actualizado TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS tramites_fts USING fts5(
    tramite_id UNINDEXED,
    nombre,
    institucion,
    que_es,
    requisitos,
    como_se_hace,
    content='',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS tramite_embeddings (
    tramite_id TEXT PRIMARY KEY,
    model TEXT NOT NULL,
    dims INTEGER NOT NULL,
    text_hash TEXT NOT NULL,
    embedding BLOB NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_tr_emb_model ON tramite_embeddings(model);
"""

_PARLAMENTO_AND_TRANSPARENCIA_DDL = """
CREATE TABLE IF NOT EXISTS parlamento_remuneraciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    camara TEXT NOT NULL,
    escalafon TEXT,
    cargo TEXT NOT NULL,
    plazas INTEGER DEFAULT 0,
    ocupados INTEGER DEFAULT 0,
    vacantes INTEGER DEFAULT 0,
    sueldo_basico REAL DEFAULT 0,
    dedicacion_especial REAL DEFAULT 0,
    gastos_representacion REAL DEFAULT 0,
    total_nominal REAL DEFAULT 0,
    url_fuente TEXT
);
CREATE INDEX IF NOT EXISTS idx_parl_rem_camara ON parlamento_remuneraciones(camara);

CREATE TABLE IF NOT EXISTS parlamento_diputados (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    genero TEXT,
    edad INTEGER,
    partido TEXT,
    departamento TEXT,
    hoja_votacion TEXT,
    url_fuente TEXT
);
CREATE INDEX IF NOT EXISTS idx_parl_dip_partido ON parlamento_diputados(partido, departamento);

CREATE TABLE IF NOT EXISTS parlamento_pedidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organismo TEXT,
    fecha TEXT,
    autores TEXT,
    tema TEXT NOT NULL,
    estado TEXT,
    url_oficio TEXT,
    url_contestacion TEXT,
    url_fuente TEXT
);
CREATE INDEX IF NOT EXISTS idx_parl_ped_fecha ON parlamento_pedidos(fecha, organismo);

CREATE VIRTUAL TABLE IF NOT EXISTS parlamento_pedidos_fts USING fts5(
    organismo,
    autores,
    tema,
    estado,
    content='',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS parlamento_diarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    legislatura TEXT,
    periodo TEXT,
    tipo TEXT,
    sesion TEXT,
    sesion_tipo TEXT,
    sesion_fecha TEXT,
    diario TEXT,
    url_pdf TEXT
);
CREATE INDEX IF NOT EXISTS idx_parl_diario_fecha ON parlamento_diarios(sesion_fecha);

CREATE TABLE IF NOT EXISTS parlamento_comisiones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT,
    cuerpo TEXT,
    tipo TEXT,
    comision TEXT NOT NULL,
    creacion TEXT,
    cese TEXT,
    url_fuente TEXT
);

CREATE TABLE IF NOT EXISTS compras_estatales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ocid TEXT UNIQUE,
    anio INTEGER,
    fecha TEXT,
    organismo TEXT,
    unidad_compradora TEXT,
    tipo_compra TEXT,
    metodo TEXT,
    estado TEXT,
    titulo TEXT,
    proveedor TEXT,
    rut_proveedor TEXT,
    monto REAL DEFAULT 0,
    moneda TEXT,
    monto_uyu_est REAL DEFAULT 0,
    url_oficial TEXT
);
CREATE INDEX IF NOT EXISTS idx_compras_org ON compras_estatales(organismo);
CREATE INDEX IF NOT EXISTS idx_compras_prov ON compras_estatales(proveedor);
CREATE INDEX IF NOT EXISTS idx_compras_moneda ON compras_estatales(moneda);
CREATE INDEX IF NOT EXISTS idx_compras_monto ON compras_estatales(monto_uyu_est DESC);
CREATE INDEX IF NOT EXISTS idx_compras_fecha ON compras_estatales(fecha DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS compras_fts USING fts5(
    organismo,
    unidad_compradora,
    tipo_compra,
    titulo,
    proveedor,
    rut_proveedor,
    content='',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS salud_prestadores (
    id_institucion TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    nombre_completo TEXT,
    tipo TEXT,
    web TEXT,
    usuarios_fonasa INTEGER DEFAULT 0,
    usuarios_no_fonasa INTEGER DEFAULT 0,
    total_usuarios INTEGER DEFAULT 0,
    anio_datos INTEGER,
    periodo_datos TEXT,
    vias_asignacion TEXT,
    recordatorio_cita TEXT,
    url_fuente TEXT
);

CREATE TABLE IF NOT EXISTS salud_indicadores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_institucion TEXT NOT NULL,
    nombre_prestador TEXT NOT NULL,
    categoria TEXT NOT NULL,
    indicador TEXT NOT NULL,
    etiqueta TEXT NOT NULL,
    valor REAL,
    valor_texto TEXT,
    unidad TEXT,
    anio INTEGER,
    periodo TEXT,
    FOREIGN KEY (id_institucion) REFERENCES salud_prestadores(id_institucion) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_salud_ind_inst ON salud_indicadores(id_institucion, categoria);
CREATE INDEX IF NOT EXISTS idx_salud_ind_cat ON salud_indicadores(categoria, indicador);

CREATE TABLE IF NOT EXISTS jutep_declaraciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    cargo TEXT,
    organismo TEXT,
    categoria TEXT,
    anio INTEGER,
    tipo_declaracion TEXT,
    titulo_pagina TEXT,
    url_pagina TEXT,
    url_pdf TEXT UNIQUE NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jutep_org ON jutep_declaraciones(organismo);
CREATE INDEX IF NOT EXISTS idx_jutep_anio ON jutep_declaraciones(anio DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS jutep_declaraciones_fts USING fts5(
    nombre,
    cargo,
    organismo,
    categoria,
    titulo_pagina,
    content='',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS jutep_omisos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo_lista TEXT NOT NULL,
    nombre TEXT NOT NULL,
    organismo_o_partido TEXT,
    cargo_o_departamento TEXT,
    anio TEXT,
    detalle TEXT,
    url_fuente TEXT
);
CREATE INDEX IF NOT EXISTS idx_jutep_omisos_tipo ON jutep_omisos(tipo_lista);

CREATE TABLE IF NOT EXISTS sync_metadata (
    source TEXT PRIMARY KEY,
    tier TEXT NOT NULL,
    interval_hours REAL NOT NULL,
    last_attempt_at TEXT,
    last_success_at TEXT,
    status TEXT DEFAULT 'never',
    rows_before INTEGER DEFAULT 0,
    rows_after INTEGER DEFAULT 0,
    duration_ms INTEGER DEFAULT 0,
    detail TEXT DEFAULT ''
);
"""

_HUB_AND_FX_DDL = """
CREATE TABLE IF NOT EXISTS entities (
    entity_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL CHECK(entity_type IN ('organismo', 'ue', 'proveedor', 'persona')),
    slug TEXT UNIQUE NOT NULL,
    canonical_name TEXT NOT NULL,
    short_name TEXT DEFAULT '',
    canonical_key TEXT UNIQUE NOT NULL,
    parent_entity_id TEXT REFERENCES entities(entity_id),
    subtitle TEXT DEFAULT '',
    metadata_json TEXT DEFAULT '{}',
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entities_type_name ON entities(entity_type, canonical_name);
CREATE INDEX IF NOT EXISTS idx_entities_parent ON entities(parent_entity_id);

CREATE TABLE IF NOT EXISTS entity_aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id TEXT NOT NULL REFERENCES entities(entity_id) ON DELETE CASCADE,
    alias_raw TEXT NOT NULL,
    alias_norm TEXT NOT NULL,
    source TEXT NOT NULL,
    match_rule TEXT NOT NULL,
    UNIQUE(entity_id, alias_norm, source)
);
CREATE INDEX IF NOT EXISTS idx_entity_aliases_norm ON entity_aliases(alias_norm);

CREATE TABLE IF NOT EXISTS entity_source_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id TEXT NOT NULL REFERENCES entities(entity_id) ON DELETE CASCADE,
    source_table TEXT NOT NULL,
    source_row_id TEXT NOT NULL,
    role TEXT NOT NULL,
    confidence TEXT NOT NULL CHECK(confidence IN ('exact_key', 'verified_rule', 'curated_manual')),
    match_reason TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    source_updated_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_esl_entity_table ON entity_source_links(entity_id, source_table);
CREATE INDEX IF NOT EXISTS idx_esl_table_row ON entity_source_links(source_table, source_row_id);

CREATE TABLE IF NOT EXISTS entity_match_review (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_table TEXT NOT NULL,
    source_row_id TEXT NOT NULL,
    raw_label TEXT NOT NULL,
    candidate_entity_ids TEXT DEFAULT '[]',
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_emr_source ON entity_match_review(source_table);

CREATE VIRTUAL TABLE IF NOT EXISTS entity_search_fts USING fts5(
    entity_id UNINDEXED,
    entity_type UNINDEXED,
    canonical_name,
    short_name,
    aliases,
    canonical_key,
    subtitle,
    content='',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS compras_adjudicaciones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ocid TEXT NOT NULL,
    award_idx INTEGER DEFAULT 0,
    anio INTEGER,
    fecha TEXT,
    buyer_id_raw TEXT DEFAULT '',
    organismo_raw TEXT DEFAULT '',
    uc_raw TEXT DEFAULT '',
    organismo_entity_id TEXT,
    ue_entity_id TEXT,
    tipo_compra TEXT,
    metodo TEXT,
    estado TEXT,
    titulo TEXT,
    proveedor_nombre_raw TEXT DEFAULT '',
    proveedor_id_raw TEXT DEFAULT '',
    proveedor_id_tipo TEXT DEFAULT '',
    proveedor_id_masked TEXT DEFAULT '',
    proveedor_ci_hash TEXT DEFAULT '',
    proveedor_entity_id TEXT,
    moneda TEXT,
    monto REAL DEFAULT 0,
    monto_source TEXT DEFAULT '',
    is_amount_anomaly INTEGER DEFAULT 0,
    anomaly_reason TEXT DEFAULT '',
    url_oficial TEXT
);
CREATE INDEX IF NOT EXISTS idx_cadj_org_cur
    ON compras_adjudicaciones(organismo_entity_id, moneda, is_amount_anomaly);
CREATE INDEX IF NOT EXISTS idx_cadj_ue_cur
    ON compras_adjudicaciones(ue_entity_id, moneda, is_amount_anomaly);
CREATE INDEX IF NOT EXISTS idx_cadj_prov_cur
    ON compras_adjudicaciones(proveedor_entity_id, moneda, is_amount_anomaly);
CREATE INDEX IF NOT EXISTS idx_cadj_ocid ON compras_adjudicaciones(ocid);
CREATE INDEX IF NOT EXISTS idx_cadj_fecha ON compras_adjudicaciones(fecha DESC);
CREATE INDEX IF NOT EXISTS idx_cadj_prov_id ON compras_adjudicaciones(proveedor_id_raw);

CREATE TABLE IF NOT EXISTS rupe_proveedores (
    id_raw TEXT PRIMARY KEY,
    id_tipo TEXT NOT NULL,
    rut_12 TEXT DEFAULT '',
    id_masked TEXT DEFAULT '',
    ci_hash TEXT DEFAULT '',
    denominacion TEXT NOT NULL,
    pais TEXT DEFAULT '',
    domicilio TEXT DEFAULT '',
    localidad TEXT DEFAULT '',
    departamento TEXT DEFAULT '',
    estado TEXT DEFAULT '',
    corte_periodo TEXT DEFAULT '',
    url_fuente TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rupe_rut12 ON rupe_proveedores(rut_12);
CREATE INDEX IF NOT EXISTS idx_rupe_depto ON rupe_proveedores(departamento, estado);

CREATE VIRTUAL TABLE IF NOT EXISTS rupe_fts USING fts5(
    id_raw UNINDEXED,
    rut_12,
    denominacion,
    departamento,
    estado,
    content='',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS uaip_reservas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ckan_id TEXT UNIQUE,
    anio_informe TEXT,
    mes_informe TEXT,
    inciso_raw TEXT,
    organismo_raw TEXT,
    nombre_corto TEXT,
    grupo_organismos TEXT,
    organismo_entity_id TEXT,
    reserva TEXT,
    contenido_tematico TEXT,
    resolucion TEXT,
    fecha_resolucion TEXT,
    comentarios TEXT,
    url_fuente TEXT
);
CREATE INDEX IF NOT EXISTS idx_uaip_org_ent ON uaip_reservas(organismo_entity_id);

CREATE TABLE IF NOT EXISTS pedido_autores (
    pedido_id INTEGER NOT NULL,
    autor_raw TEXT NOT NULL,
    persona_entity_id TEXT,
    confidence TEXT DEFAULT '',
    PRIMARY KEY (pedido_id, autor_raw)
);
CREATE INDEX IF NOT EXISTS idx_ped_aut_persona ON pedido_autores(persona_entity_id);

CREATE TABLE IF NOT EXISTS parlamento_senadores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cuerpo TEXT DEFAULT 'Cámara de Senadores',
    cargo TEXT DEFAULT '',
    nombre TEXT NOT NULL,
    lema TEXT DEFAULT '',
    sustituciones TEXT DEFAULT '',
    url_fuente TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS parlamento_asistencias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    camara TEXT NOT NULL,
    legislatura TEXT DEFAULT '50',
    nombre TEXT NOT NULL,
    citaciones INTEGER DEFAULT 0,
    asistencias INTEGER DEFAULT 0,
    porcentaje_asistencias REAL DEFAULT 0,
    faltas_con_aviso INTEGER DEFAULT 0,
    porcentaje_faltas_aviso REAL DEFAULT 0,
    faltas_sin_aviso INTEGER DEFAULT 0,
    porcentaje_faltas_sin_aviso REAL DEFAULT 0,
    no_citado_licencia INTEGER DEFAULT 0,
    pasajes_presidente INTEGER DEFAULT 0,
    persona_entity_id TEXT,
    match_confidence TEXT DEFAULT '',
    url_fuente TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_parl_asist_persona ON parlamento_asistencias(persona_entity_id);
CREATE INDEX IF NOT EXISTS idx_parl_asist_camara ON parlamento_asistencias(camara);

CREATE TABLE IF NOT EXISTS parlamento_proyectos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT DEFAULT '',
    asunto TEXT UNIQUE,
    carpetas TEXT DEFAULT '',
    titulo TEXT NOT NULL,
    url_ficha TEXT DEFAULT '',
    url_fuente TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_parl_proy_fecha ON parlamento_proyectos(fecha DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS parlamento_proyectos_fts USING fts5(
    asunto UNINDEXED,
    carpetas,
    titulo,
    content='',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS jutep_pdf_meta (
    url_pdf TEXT PRIMARY KEY,
    paginas INTEGER DEFAULT 0,
    metodo_extraccion TEXT DEFAULT '',
    apellidos_pdf TEXT DEFAULT '',
    nombres_pdf TEXT DEFAULT '',
    tipo_declaracion_pdf TEXT DEFAULT '',
    fecha_valor TEXT DEFAULT '',
    error_detalle TEXT DEFAULT '',
    checked_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS fx_oficial_bcu (
    fecha TEXT NOT NULL,
    moneda TEXT NOT NULL,
    compra_uyu REAL DEFAULT 0,
    venta_uyu REAL DEFAULT 0,
    valor_uyu REAL NOT NULL,
    fuente TEXT DEFAULT 'BCU',
    PRIMARY KEY (fecha, moneda)
);
CREATE INDEX IF NOT EXISTS idx_fx_moneda_fecha ON fx_oficial_bcu(moneda, fecha DESC);

CREATE TABLE IF NOT EXISTS presupuesto_ejecucion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anio INTEGER NOT NULL,
    inciso_cod TEXT NOT NULL,
    inst_desc TEXT DEFAULT '',
    clasificacion TEXT DEFAULT '',
    ue_cod TEXT NOT NULL,
    ue_desc TEXT DEFAULT '',
    programa_cod TEXT DEFAULT '',
    prog_desc TEXT DEFAULT '',
    tipo_gasto TEXT DEFAULT '',
    credito_apertura REAL DEFAULT 0,
    modif_apertura REAL DEFAULT 0,
    credito REAL DEFAULT 0,
    obligado REAL DEFAULT 0,
    credito_anterior REAL DEFAULT 0,
    obligado_anterior REAL DEFAULT 0,
    organismo_entity_id TEXT,
    ue_entity_id TEXT,
    url_fuente TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_pejec_org_anio
    ON presupuesto_ejecucion(organismo_entity_id, anio);
CREATE INDEX IF NOT EXISTS idx_pejec_ue_anio
    ON presupuesto_ejecucion(ue_entity_id, anio);
CREATE INDEX IF NOT EXISTS idx_pejec_inc_ue
    ON presupuesto_ejecucion(inciso_cod, ue_cod);

CREATE INDEX IF NOT EXISTS idx_cadj_anio ON compras_adjudicaciones(anio);
CREATE INDEX IF NOT EXISTS idx_cadj_org_anio
    ON compras_adjudicaciones(organismo_entity_id, anio, moneda, is_amount_anomaly);
CREATE INDEX IF NOT EXISTS idx_cadj_prov_anio
    ON compras_adjudicaciones(proveedor_entity_id, anio, moneda, is_amount_anomaly);
"""

_COLUMN_MIGRATIONS: tuple[str, ...] = (
    "ALTER TABLE normas ADD COLUMN referencias_norma TEXT DEFAULT '';",
    "ALTER TABLE articulos ADD COLUMN notas_articulo TEXT DEFAULT '';",
    "ALTER TABLE jutep_declaraciones ADD COLUMN organismo_entity_id TEXT;",
    "ALTER TABLE jutep_declaraciones ADD COLUMN persona_entity_id TEXT;",
    "ALTER TABLE jutep_declaraciones ADD COLUMN match_confidence TEXT DEFAULT '';",
    "ALTER TABLE jutep_declaraciones ADD COLUMN apellidos_pdf TEXT DEFAULT '';",
    "ALTER TABLE jutep_declaraciones ADD COLUMN nombres_pdf TEXT DEFAULT '';",
    "ALTER TABLE jutep_declaraciones ADD COLUMN metodo_extraccion TEXT DEFAULT '';",
    "ALTER TABLE jutep_omisos ADD COLUMN ci_masked TEXT DEFAULT '';",
    "ALTER TABLE jutep_omisos ADD COLUMN ci_hash TEXT DEFAULT '';",
    "ALTER TABLE jutep_omisos ADD COLUMN apellido TEXT DEFAULT '';",
    "ALTER TABLE jutep_omisos ADD COLUMN fecha_omision TEXT DEFAULT '';",
    "ALTER TABLE compras_adjudicaciones ADD COLUMN monto_uyu_bcu REAL;",
    "ALTER TABLE compras_adjudicaciones ADD COLUMN fx_fecha TEXT DEFAULT '';",
    "ALTER TABLE compras_adjudicaciones ADD COLUMN fx_valor REAL;",
)


def _apply_schema_migrations(conn: sqlite3.Connection) -> None:
    for ddl in _COLUMN_MIGRATIONS:
        try:
            conn.execute(ddl)
        except sqlite3.OperationalError:
            continue


def init_db(conn: sqlite3.Connection) -> None:
    """Create canonical tables, FTS5 indexes, and apply idempotent column migrations."""
    conn.executescript(_NORMAS_AND_BUDGET_DDL)
    conn.executescript(_PARLAMENTO_AND_TRANSPARENCIA_DDL)
    conn.executescript(_HUB_AND_FX_DDL)
    _apply_schema_migrations(conn)
    conn.commit()
