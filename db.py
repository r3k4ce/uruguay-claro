"""Database layer and query helpers for Uruguay Claro."""

from __future__ import annotations

import html
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from env_loader import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path(os.environ.get("URUGUAY_CLARO_DB", str(DATA_DIR / "uruguay_claro.db")))

SPANISH_STOPWORDS = {
    "a", "al", "algo", "algunas", "algunos", "ante", "antes", "como", "con",
    "contra", "cual", "cuales", "cuando", "de", "del", "desde", "donde", "dos",
    "el", "ella", "ellas", "ellos", "en", "entre", "era", "es", "esa", "esas",
    "ese", "eso", "esos", "esta", "estaba", "estado", "estamos", "estan", "estas",
    "este", "esto", "estos", "fue", "fueron", "ha", "habia", "han", "hasta",
    "hay", "la", "las", "le", "les", "lo", "los", "mas", "me", "mi", "mis",
    "mucho", "muy", "ni", "no", "nos", "o", "para", "pero", "por", "porque",
    "puede", "pueden", "que", "quien", "quienes", "se", "sea", "segun", "ser",
    "si", "sin", "sobre", "solo", "son", "su", "sus", "tambien", "te", "tiene",
    "tienen", "todo", "todos", "tu", "un", "una", "unas", "uno", "unos", "y", "ya",
    "cuanto", "cuanta", "cuantos", "cuantas", "dice", "dijo", "pasa", "hacer",
    "hace", "hay", "son", "esta", "estan", "cual", "cuales", "art", "articulo",
    "ley", "nro", "numero", "uruguay", "uruguaya", "uruguayo",
}

PRESUPUESTO_GASTOS_SOURCE_URL = "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029"
IS_READONLY_DB = os.environ.get("READONLY_DB", "").strip().lower() in ("1", "true", "yes")

UY_ACRONYMS: dict[str, str] = {
    "msp": "ministerio de salud publica",
    "mef": "ministerio de economia y finanzas",
    "mec": "ministerio de educacion y cultura",
    "mtss": "ministerio de trabajo y seguridad social",
    "mides": "ministerio de desarrollo social",
    "miem": "ministerio de industria energia y mineria",
    "mgap": "ministerio de ganaderia agricultura y pesca",
    "mtop": "ministerio de transporte y obras publicas",
    "mvot": "ministerio de vivienda y ordenamiento territorial",
    "mrree": "ministerio de relaciones exteriores",
    "mdn": "ministerio de defensa nacional",
    "mint": "ministerio del interior",
    "mintur": "ministerio de turismo",
    "asse": "administracion de los servicios de salud del estado",
    "anep": "administracion nacional de educacion publica",
    "bps": "banco de prevision social",
    "dgi": "direccion general impositiva",
    "ute": "usinas y trasmisiones electricas",
    "ose": "obras sanitarias del estado",
    "antel": "administracion nacional de telecomunicaciones",
    "ancap": "administracion nacional de combustibles alcohol y portland",
    "inau": "instituto del nino y adolescente del uruguay",
    "jutep": "junta de transparencia y etica publica",
    "uaip": "unidad de acceso a la informacion publica",
    "arce": "agencia reguladora de compras estatales",
    "rupe": "registro unico de proveedores del estado",
    "luc": "ley de urgente consideracion 19889",
    "opp": "oficina de planeamiento y presupuesto",
    "bcu": "banco central del uruguay",
    "brou": "banco de la republica oriental del uruguay",
    "bhu": "banco hipotecario del uruguay",
    "udelar": "universidad de la republica",
}

UY_COLLOQUIAL_ALIASES: dict[str, list[str]] = {
    "policia": ["interior", "policial", "escalafon l"],
    "policial": ["interior", "policia"],
    "hospital": ["asse", "salud"],
    "hospitales": ["asse", "salud"],
    "escuela": ["anep", "educacion"],
    "escuelas": ["anep", "educacion"],
    "liceo": ["anep", "educacion"],
    "liceos": ["anep", "educacion"],
    "jubilacion": ["bps", "previsional", "20130"],
    "jubilaciones": ["bps", "previsional", "20130"],
    "msp": ["salud publica", "salud"],
    "mef": ["economia y finanzas"],
    "mtss": ["trabajo y seguridad social"],
    "mec": ["educacion y cultura"],
    "mdn": ["defensa nacional", "defensa"],
    "mint": ["interior"],
    "mides": ["desarrollo social"],
    "miem": ["industria"],
    "mgap": ["ganaderia"],
    "mtop": ["transporte y obras"],
    "mvot": ["vivienda"],
}


def _norm_text(val: Any) -> str:
    if val is None:
        return ""
    return _strip_accents(str(val)).lower()


def expand_uy_filter_variants(text: str, max_variants: int = 4) -> list[str]:
    """Return normalized search variants expanding Uruguayan acronyms and colloquial aliases."""
    base = _norm_text((text or "").strip())
    if not base:
        return []
    variants: list[str] = [base]

    def _add(v: str) -> None:
        vn = _norm_text(v.strip())
        if vn and vn not in variants and len(variants) < max_variants:
            variants.append(vn)

    if base in UY_ACRONYMS:
        _add(UY_ACRONYMS[base])
    if base in UY_COLLOQUIAL_ALIASES:
        for alias in UY_COLLOQUIAL_ALIASES[base]:
            _add(alias)

    # Expand embedded whole-word acronyms/aliases inside a multi-word filter
    words = re.findall(r"[a-z0-9]+", base)
    for w in words:
        if w in UY_ACRONYMS:
            _add(UY_ACRONYMS[w])
        if w in UY_COLLOQUIAL_ALIASES:
            for alias in UY_COLLOQUIAL_ALIASES[w][:2]:
                _add(alias)
    return variants[:max_variants]


def expand_query_for_search(query: str) -> str:
    """Append official full names for whole-word Uruguayan acronyms/aliases in a natural query."""
    cleaned = (query or "").strip()
    if not cleaned:
        return ""
    norm = _norm_text(cleaned)
    words = re.findall(r"[a-z0-9]+", norm)
    additions: list[str] = []
    for w in words:
        if w in UY_ACRONYMS and UY_ACRONYMS[w] not in norm:
            additions.append(UY_ACRONYMS[w])
    try:
        from mapa_estado import expand_legal_synonyms

        for syn in expand_legal_synonyms(cleaned, max_additions=4):
            sn = _norm_text(syn)
            if sn and sn not in norm and syn not in additions:
                additions.append(syn)
    except Exception:
        pass
    if not additions:
        return cleaned
    return f"{cleaned} ({'; '.join(additions[:5])})"


def get_db_file_signature(db_path: Path | str | None = None) -> tuple[int, int]:
    """Return (inode, mtime_ns) for detecting atomic DB file swaps."""
    target = Path(db_path) if db_path is not None else DB_PATH
    try:
        st = os.stat(target)
        return (int(st.st_ino), int(st.st_mtime_ns))
    except OSError:
        return (0, 0)


def get_conn(
    readonly: bool | None = None,
    db_path: Path | str | None = None,
) -> sqlite3.Connection:
    target = Path(db_path) if db_path is not None else DB_PATH
    ro = IS_READONLY_DB if readonly is None else readonly
    if ro and target.exists():
        conn = sqlite3.connect(f"file:{target}?mode=ro&immutable=1", uri=True, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON;")
        conn.create_function("NORM", 1, _norm_text)
        return conn
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.create_function("NORM", 1, _norm_text)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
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

        -- ====================================================================
        -- Hub determinista (Fase 1): Capa 2 (entidades) + Capa 3 (hechos)
        -- ====================================================================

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
        CREATE INDEX IF NOT EXISTS idx_cadj_org_cur ON compras_adjudicaciones(organismo_entity_id, moneda, is_amount_anomaly);
        CREATE INDEX IF NOT EXISTS idx_cadj_ue_cur ON compras_adjudicaciones(ue_entity_id, moneda, is_amount_anomaly);
        CREATE INDEX IF NOT EXISTS idx_cadj_prov_cur ON compras_adjudicaciones(proveedor_entity_id, moneda, is_amount_anomaly);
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

        -- ====================================================================
        -- Hub determinista (Fase 2): Senado, Asistencias, Proyectos, JUTEP PDF cache
        -- ====================================================================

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

        -- ====================================================================
        -- Hub determinista (Fase 3): FX oficial BCU + Presupuesto ejecutado RC2025
        -- ====================================================================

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
        CREATE INDEX IF NOT EXISTS idx_pejec_org_anio ON presupuesto_ejecucion(organismo_entity_id, anio);
        CREATE INDEX IF NOT EXISTS idx_pejec_ue_anio ON presupuesto_ejecucion(ue_entity_id, anio);
        CREATE INDEX IF NOT EXISTS idx_pejec_inc_ue ON presupuesto_ejecucion(inciso_cod, ue_cod);

        CREATE INDEX IF NOT EXISTS idx_cadj_anio ON compras_adjudicaciones(anio);
        CREATE INDEX IF NOT EXISTS idx_cadj_org_anio ON compras_adjudicaciones(organismo_entity_id, anio, moneda, is_amount_anomaly);
        CREATE INDEX IF NOT EXISTS idx_cadj_prov_anio ON compras_adjudicaciones(proveedor_entity_id, anio, moneda, is_amount_anomaly);
        """
    )
    for ddl in (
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
    ):
        try:
            conn.execute(ddl)
        except sqlite3.OperationalError:
            pass
    conn.commit()


def parse_uy_num(raw: Any) -> float:
    """Parse Uruguayan-formatted numbers like '62.691.731' or '12,34' or '-'."""
    if raw is None:
        return 0.0
    s = str(raw).strip()
    if not s or s == "-":
        return 0.0
    # Strip spaces or currency symbols if any
    s = s.replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    else:
        # Uruguayan thousands separator uses dots
        parts = s.split(".")
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            s = "".join(parts)
    try:
        return float(s)
    except ValueError:
        return 0.0


def clean_html(raw: str | None) -> str:
    """Convert IMPO HTML fragments to clean readable plain text."""
    if not raw:
        return ""
    s = str(raw)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</p\s*>", "\n\n", s, flags=re.I)
    s = re.sub(r"<p[^>]*>", "", s, flags=re.I)
    s = re.sub(r"</li\s*>", "\n", s, flags=re.I)
    s = re.sub(r"<li[^>]*>", "• ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n[ \t]+", "\n", s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def rebuild_articulos_fts(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO articulos_fts(articulos_fts) VALUES('delete-all');")
    conn.execute(
        """
        INSERT INTO articulos_fts(
            rowid, norma_id, nro_articulo, titulos_articulo,
            titulo_articulo, texto_articulo, nombre_norma, nro_norma
        )
        SELECT
            a.id, a.norma_id, a.nro_articulo, a.titulos_articulo,
            a.titulo_articulo, a.texto_articulo, n.nombre_norma, n.nro_norma
        FROM articulos a
        JOIN normas n ON n.id = a.norma_id;
        """
    )
    conn.commit()


def index_single_norma_fts(conn: sqlite3.Connection, norma_id: str) -> None:
    # Contentless FTS5 tables cannot DELETE by WHERE clause; full rebuild is <50ms.
    rebuild_articulos_fts(conn)


def rebuild_datasets_fts(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO datasets_fts(datasets_fts) VALUES('delete-all');")
    conn.execute(
        """
        INSERT INTO datasets_fts(rowid, dataset_id, title, organization, notes, groups)
        SELECT rowid, id, title, COALESCE(organization,''), COALESCE(notes,''), COALESCE(groups,'')
        FROM datasets_catalogo;
        """
    )
    conn.commit()


def _strip_accents(s: str) -> str:
    repl = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    return s.translate(repl)


def _extract_tokens(query: str, drop_stopwords: bool = True) -> list[str]:
    cleaned = _strip_accents(query or "").lower()
    raw_tokens = re.findall(r"[a-z0-9]{2,}", cleaned)
    if drop_stopwords:
        filtered = [t for t in raw_tokens if t not in SPANISH_STOPWORDS]
        return filtered if filtered else raw_tokens
    return raw_tokens


def _normalize_nro_norma(nro: str | None) -> str | None:
    if not nro:
        return None
    digits = re.sub(r"[^0-9]", "", str(nro))
    return digits or None


def search_articles(
    conn: sqlite3.Connection,
    query: str,
    nro_norma: str | None = None,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Safe FTS5 search over indexed IMPO articles with AND->OR fallback."""
    limit = max(1, min(int(limit or 8), 25))
    norm_nro = _normalize_nro_norma(nro_norma)

    # Also detect if query mentions a law number directly (e.g. 18.381 -> 18381)
    tokens = _extract_tokens(query, drop_stopwords=True)
    # Remove punctuation variants like 18.381 by keeping merged digits if present
    merged_nums = re.findall(r"\b\d{1,2}\.\d{3}\b", query or "")
    for mn in merged_nums:
        t = mn.replace(".", "")
        if t not in tokens:
            tokens.append(t)

    def _has_vigencia_cols() -> bool:
        try:
            a_cols = {r[1] for r in conn.execute("PRAGMA table_info(articulos)").fetchall()}
            n_cols = {r[1] for r in conn.execute("PRAGMA table_info(normas)").fetchall()}
            return ("notas_articulo" in a_cols) and ("referencias_norma" in n_cols)
        except sqlite3.OperationalError:
            return False

    has_vig = _has_vigencia_cols()
    vig_sql = (
        ", COALESCE(a.notas_articulo, '') AS notas_articulo, COALESCE(n.referencias_norma, '') AS referencias_norma"
        if has_vig
        else ", '' AS notas_articulo, '' AS referencias_norma"
    )

    def _run_fts(fts_expr: str) -> list[sqlite3.Row]:
        sql = f"""
            SELECT
                a.id, a.norma_id, a.nro_articulo, a.sec_articulo,
                a.titulos_articulo, a.titulo_articulo, a.texto_articulo, a.url_articulo,
                n.tipo_norma, n.nro_norma, n.anio_norma, n.nombre_norma,
                n.fecha_promulgacion, n.fecha_publicacion, n.url_oficial{vig_sql},
                bm25(articulos_fts, 1.0, 2.0, 1.8, 2.0, 1.2, 1.5, 2.5) AS score
            FROM articulos_fts
            JOIN articulos a ON a.id = articulos_fts.rowid
            JOIN normas n ON n.id = a.norma_id
            WHERE articulos_fts MATCH ?
        """
        params: list[Any] = [fts_expr]
        if norm_nro:
            sql += " AND n.nro_norma = ?"
            params.append(norm_nro)
        sql += " ORDER BY score LIMIT ?"
        params.append(limit)
        try:
            return conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError:
            return []

    rows: list[sqlite3.Row] = []
    if tokens:
        use_tokens = tokens[:8]
        and_expr = " AND ".join(f'"{t}"*' for t in use_tokens)
        rows = _run_fts(and_expr)
        if not rows and len(use_tokens) > 1:
            or_expr = " OR ".join(f'"{t}"*' for t in use_tokens)
            rows = _run_fts(or_expr)

    if not rows and norm_nro:
        rows = conn.execute(
            f"""
            SELECT
                a.id, a.norma_id, a.nro_articulo, a.sec_articulo,
                a.titulos_articulo, a.titulo_articulo, a.texto_articulo, a.url_articulo,
                n.tipo_norma, n.nro_norma, n.anio_norma, n.nombre_norma,
                n.fecha_promulgacion, n.fecha_publicacion, n.url_oficial{vig_sql},
                0.0 AS score
            FROM articulos a
            JOIN normas n ON n.id = a.norma_id
            WHERE n.nro_norma = ?
            ORDER BY CAST(a.nro_articulo AS INTEGER), a.id
            LIMIT ?
            """,
            (norm_nro, limit),
        ).fetchall()

    results = []
    for r in rows:
        item = {
            "id": r["id"],
            "norma_id": r["norma_id"],
            "tipo_norma": r["tipo_norma"],
            "nro_norma": r["nro_norma"],
            "anio_norma": r["anio_norma"],
            "nombre_norma": r["nombre_norma"],
            "fecha_promulgacion": r["fecha_promulgacion"],
            "fecha_publicacion": r["fecha_publicacion"],
            "url_oficial": r["url_oficial"],
            "nro_articulo": r["nro_articulo"],
            "sec_articulo": r["sec_articulo"] or "",
            "titulos_articulo": r["titulos_articulo"] or "",
            "titulo_articulo": r["titulo_articulo"] or f"Artículo {r['nro_articulo']}",
            "texto_articulo": r["texto_articulo"],
            "url_articulo": r["url_articulo"],
        }
        if r["notas_articulo"]:
            item["notas_vigencia"] = r["notas_articulo"]
        if r["referencias_norma"]:
            item["referencias_norma"] = r["referencias_norma"]
        results.append(item)
    return results


def search_articles_hybrid(
    conn: sqlite3.Connection,
    query: str,
    nro_norma: str | None = None,
    limit: int = 8,
    mode: str = "hybrid",
) -> list[dict[str, Any]]:
    """Hybrid BM25 + semantic vector search fused via Reciprocal Rank Fusion (RRF).

    Falls back gracefully to BM25 lexical search if embeddings are absent,
    OPENROUTER_API_KEY is unset, or the embedding API fails transiently.
    """
    limit = max(1, min(int(limit or 8), 60))
    mode_norm = (mode or "hybrid").strip().lower()
    if mode_norm not in ("hybrid", "lexical", "semantic"):
        mode_norm = "hybrid"

    cleaned = (query or "").strip()
    if not cleaned:
        return search_articles(conn, query, nro_norma=nro_norma, limit=limit)

    expanded = expand_query_for_search(cleaned)
    pool_size = max(limit * 3, 24)
    bm25_hits: list[dict[str, Any]] = []
    if mode_norm != "semantic":
        bm25_hits = search_articles(conn, cleaned, nro_norma=nro_norma, limit=pool_size)
        if len(bm25_hits) < 3 and expanded != cleaned:
            extra_hits = search_articles(conn, expanded, nro_norma=nro_norma, limit=pool_size)
            seen_ids = {int(h["id"]) for h in bm25_hits}
            for eh in extra_hits:
                if int(eh["id"]) not in seen_ids:
                    bm25_hits.append(eh)
                    seen_ids.add(int(eh["id"]))

    vec_hits: list[dict[str, Any]] = []
    if mode_norm != "lexical" and len(cleaned) >= 3:
        try:
            from embeddings import search_vector  # lazy import to avoid cycle

            vec_hits = search_vector(conn, expanded, nro_norma=nro_norma, limit=pool_size)
        except Exception:
            vec_hits = []

    if mode_norm == "semantic" and vec_hits:
        out: list[dict[str, Any]] = []
        for h in vec_hits[:limit]:
            item = dict(h)
            item["match_type"] = "semantico"
            out.append(item)
        return out

    if not vec_hits:
        out = []
        for h in bm25_hits[:limit]:
            item = dict(h)
            item["match_type"] = "lexico"
            out.append(item)
        return out

    # Reciprocal Rank Fusion (RRF)
    K = 60.0
    W_BM25 = 1.0
    W_VEC = 1.15

    fused: dict[int, dict[str, Any]] = {}
    scores: dict[int, float] = {}
    in_bm25: set[int] = set()
    in_vec: set[int] = set()
    sem_scores: dict[int, float] = {}

    for rank, h in enumerate(bm25_hits, start=1):
        aid = int(h["id"])
        fused[aid] = dict(h)
        scores[aid] = scores.get(aid, 0.0) + (W_BM25 / (K + rank))
        in_bm25.add(aid)

    for rank, h in enumerate(vec_hits, start=1):
        aid = int(h["id"])
        if aid not in fused:
            fused[aid] = dict(h)
        scores[aid] = scores.get(aid, 0.0) + (W_VEC / (K + rank))
        in_vec.add(aid)
        if "semantic_score" in h:
            sem_scores[aid] = float(h["semantic_score"])

    ranked_ids = sorted(
        fused.keys(),
        key=lambda aid: (scores[aid], sem_scores.get(aid, 0.0)),
        reverse=True,
    )

    results: list[dict[str, Any]] = []
    for aid in ranked_ids[:limit]:
        item = fused[aid]
        if aid in in_bm25 and aid in in_vec:
            item["match_type"] = "hibrido"
        elif aid in in_vec:
            item["match_type"] = "semantico"
        else:
            item["match_type"] = "lexico"
        item["rrf_score"] = round(scores[aid], 5)
        if aid in sem_scores:
            item["semantic_score"] = round(sem_scores[aid], 4)
        results.append(item)
    return results


def _year_col(anio: int | None) -> tuple[int, str]:
    yr = int(anio or 2026)
    if yr not in (2025, 2026, 2027, 2028, 2029):
        yr = 2026
    return yr, f"monto_{yr}"


def query_budget(
    conn: sqlite3.Connection,
    filtro: str | None = None,
    agrupar_por: str = "area",
    anio: int = 2026,
    tabla: str = "gastos",
    limit: int = 12,
    area: str | None = None,
) -> dict[str, Any]:
    """Exact SQL aggregation over presupuesto_gastos or presupuesto_recursos."""
    yr, col = _year_col(anio)
    limit = max(1, min(int(limit or 12), 40))
    tabla_norm = "recursos" if str(tabla).lower().startswith("rec") else "gastos"
    tipo_filtro = "sin_filtro"

    if tabla_norm == "gastos":
        group_map = {
            "area": "area_programatica",
            "area_programatica": "area_programatica",
            "institucion": "inst_desc",
            "inst_desc": "inst_desc",
            "tipo_gasto": "tipo_gasto",
            "tipo": "tipo_gasto",
            "programa": "programa_desc",
            "programa_desc": "programa_desc",
            "unidad_ejecutora": "ue_desc",
            "agrupador": "agrupador_desc",
        }
        group_col = group_map.get((agrupar_por or "area").lower(), "area_programatica")
        total_row = conn.execute(
            f"SELECT COALESCE(SUM({col}), 0) AS total FROM presupuesto_gastos"
        ).fetchone()
        grand_total = float(total_row["total"]) if total_row else 0.0

        area_rows = conn.execute(
            "SELECT DISTINCT area_programatica FROM presupuesto_gastos "
            "WHERE area_programatica IS NOT NULL AND area_programatica != ''"
        ).fetchall()
        area_map = {_norm_text(r["area_programatica"]): r["area_programatica"] for r in area_rows}

        concat_expr = (
            "NORM("
            "COALESCE(area_programatica,'') || ' ' || COALESCE(inst_desc,'') || ' ' || "
            "COALESCE(ue_desc,'') || ' ' || COALESCE(programa_desc,'') || ' ' || "
            "COALESCE(proyecto_desc,'') || ' ' || COALESCE(objgas_denominacion,'') || ' ' || "
            "COALESCE(tipo_gasto,'') || ' ' || COALESCE(agrupador_desc,'')"
            ")"
        )
        where_clauses: list[str] = []
        params: list[Any] = []
        area_clean = (area or "").strip()
        filtro_clean = (filtro or "").strip()

        if area_clean:
            norm_a = _norm_text(area_clean)
            if norm_a in area_map:
                where_clauses.append("NORM(COALESCE(area_programatica,'')) = ?")
                params.append(norm_a)
                tipo_filtro = "area_programatica_exacta"
            else:
                where_clauses.append("NORM(COALESCE(area_programatica,'')) LIKE ?")
                params.append(f"%{norm_a}%")
                tipo_filtro = "area_programatica_parcial"
            if filtro_clean:
                variants = expand_uy_filter_variants(filtro_clean, max_variants=4)
                where_clauses.append("(" + " OR ".join(f"{concat_expr} LIKE ?" for _ in variants) + ")")
                params.extend(f"%{v}%" for v in variants)
        elif filtro_clean:
            norm_f = _norm_text(filtro_clean)
            if norm_f in area_map:
                where_clauses.append("NORM(COALESCE(area_programatica,'')) = ?")
                params.append(norm_f)
                tipo_filtro = "area_programatica_exacta"
            else:
                variants = expand_uy_filter_variants(filtro_clean, max_variants=4)
                where_clauses.append("(" + " OR ".join(f"{concat_expr} LIKE ?" for _ in variants) + ")")
                params.extend(f"%{v}%" for v in variants)
                tipo_filtro = "texto_amplio"

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        agg_row = conn.execute(
            f"""
            SELECT
                COALESCE(SUM({col}), 0) AS total,
                COUNT(*) AS filas,
                COALESCE(SUM(monto_2026), 0) AS y2026,
                COALESCE(SUM(monto_2027), 0) AS y2027,
                COALESCE(SUM(monto_2028), 0) AS y2028,
                COALESCE(SUM(monto_2029), 0) AS y2029
            FROM presupuesto_gastos
            {where_sql}
            """,
            params,
        ).fetchone()
        filtered_total = float(agg_row["total"]) if agg_row else 0.0
        filtered_count = int(agg_row["filas"]) if agg_row else 0
        trends_row = agg_row

        rows = conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF({group_col}, ''), 'Sin especificar') AS grupo,
                SUM({col}) AS monto_anio,
                SUM(monto_2026) AS monto_2026,
                SUM(monto_2027) AS monto_2027,
                SUM(monto_2028) AS monto_2028,
                SUM(monto_2029) AS monto_2029,
                COUNT(*) AS filas
            FROM presupuesto_gastos
            {where_sql}
            GROUP BY grupo
            ORDER BY monto_anio DESC
            LIMIT ?
            """,
            params + [limit],
        ).fetchall()

    else:
        group_map = {
            "capitulo": "capitulo",
            "clase": "clase",
            "agrupador": "agrupador",
            "destino": "destino",
            "institucion": "desc_inciso_recaud",
            "area": "capitulo",
        }
        group_col = group_map.get((agrupar_por or "clase").lower(), "clase")
        total_row = conn.execute(
            f"SELECT COALESCE(SUM({col}), 0) AS total FROM presupuesto_recursos"
        ).fetchone()
        grand_total = float(total_row["total"]) if total_row else 0.0

        where_sql = ""
        params = []
        if filtro and filtro.strip():
            variants = expand_uy_filter_variants(filtro.strip(), max_variants=4)
            concat_expr = (
                "NORM("
                "COALESCE(capitulo,'') || ' ' || COALESCE(clase,'') || ' ' || "
                "COALESCE(desc_recurso,'') || ' ' || COALESCE(agrupador,'') || ' ' || "
                "COALESCE(destino,'') || ' ' || COALESCE(desc_inciso_recaud,'') || ' ' || "
                "COALESCE(desc_inst_tit,'')"
                ")"
            )
            where_sql = "WHERE (" + " OR ".join(f"{concat_expr} LIKE ?" for _ in variants) + ")"
            params = [f"%{v}%" for v in variants]
            tipo_filtro = "texto_amplio"

        agg_row = conn.execute(
            f"""
            SELECT
                COALESCE(SUM({col}), 0) AS total,
                COUNT(*) AS filas,
                COALESCE(SUM(monto_2026), 0) AS y2026,
                COALESCE(SUM(monto_2027), 0) AS y2027,
                COALESCE(SUM(monto_2028), 0) AS y2028,
                COALESCE(SUM(monto_2029), 0) AS y2029
            FROM presupuesto_recursos
            {where_sql}
            """,
            params,
        ).fetchone()
        filtered_total = float(agg_row["total"]) if agg_row else 0.0
        filtered_count = int(agg_row["filas"]) if agg_row else 0
        trends_row = agg_row

        rows = conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF({group_col}, ''), 'Sin especificar') AS grupo,
                SUM({col}) AS monto_anio,
                SUM(monto_2026) AS monto_2026,
                SUM(monto_2027) AS monto_2027,
                SUM(monto_2028) AS monto_2028,
                SUM(monto_2029) AS monto_2029,
                COUNT(*) AS filas
            FROM presupuesto_recursos
            {where_sql}
            GROUP BY grupo
            ORDER BY monto_anio DESC
            LIMIT ?
            """,
            params + [limit],
        ).fetchall()

    items = []
    for r in rows:
        amt = float(r["monto_anio"] or 0.0)
        items.append(
            {
                "grupo": r["grupo"],
                "monto_uyu": round(amt, 2),
                "porcentaje_total": round((amt / grand_total * 100.0), 2) if grand_total else 0.0,
                "porcentaje_filtro": round((amt / filtered_total * 100.0), 2) if filtered_total else 0.0,
                "serie": {
                    "2026": round(float(r["monto_2026"] or 0.0), 2),
                    "2027": round(float(r["monto_2027"] or 0.0), 2),
                    "2028": round(float(r["monto_2028"] or 0.0), 2),
                    "2029": round(float(r["monto_2029"] or 0.0), 2),
                },
                "filas": int(r["filas"]),
            }
        )

    return {
        "tabla": tabla_norm,
        "anio": yr,
        "agrupar_por": group_col,
        "filtro": filtro or "",
        "tipo_filtro": tipo_filtro,
        "moneda": "UYU (pesos uruguayos nominales según CSV oficial)",
        "total_general_uyu": round(grand_total, 2),
        "total_filtrado_uyu": round(filtered_total, 2),
        "filas_coincidentes": filtered_count,
        "tendencia_filtrada": {
            "2026": round(float(trends_row["y2026"] or 0.0), 2) if trends_row else 0.0,
            "2027": round(float(trends_row["y2027"] or 0.0), 2) if trends_row else 0.0,
            "2028": round(float(trends_row["y2028"] or 0.0), 2) if trends_row else 0.0,
            "2029": round(float(trends_row["y2029"] or 0.0), 2) if trends_row else 0.0,
        },
        "items": items,
        "url_fuente": PRESUPUESTO_GASTOS_SOURCE_URL,
    }


def query_headcount(
    conn: sqlite3.Connection,
    filtro: str | None = None,
    agrupar_por: str = "institucion",
    limit: int = 15,
    escalafon: str | None = None,
) -> dict[str, Any]:
    """Exact SQL aggregation over puestos_trabajo (2025 public-sector headcount)."""
    limit = max(1, min(int(limit or 15), 40))
    group_map = {
        "institucion": "institucion",
        "ue": "desc_ue",
        "unidad_ejecutora": "desc_ue",
        "programa": "desc_programa",
        "escalafon": "escalafon",
        "regimen": "desc_reg",
        "denominacion": "denominacion",
    }
    group_col = group_map.get((agrupar_por or "institucion").lower(), "institucion")

    clauses: list[str] = []
    params: list[Any] = []
    esc_clean = (escalafon or "").strip().upper()
    if esc_clean:
        clauses.append("UPPER(TRIM(escalafon)) = UPPER(?)")
        params.append(esc_clean)
    if filtro and filtro.strip():
        variants = expand_uy_filter_variants(filtro.strip(), max_variants=4)
        concat_expr = (
            "NORM("
            "COALESCE(institucion,'') || ' ' || COALESCE(desc_ue,'') || ' ' || "
            "COALESCE(desc_programa,'') || ' ' || COALESCE(denominacion,'') || ' ' || "
            "COALESCE(escalafon,'') || ' ' || COALESCE(desc_reg,'')"
            ")"
        )
        clauses.append("(" + " OR ".join(f"{concat_expr} LIKE ?" for _ in variants) + ")")
        params.extend(f"%{v}%" for v in variants)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_sql = (
        "ORDER BY importe_tot DESC, ocupados DESC"
        if group_col == "denominacion"
        else "ORDER BY ocupados DESC, importe_tot DESC"
    )

    tot = conn.execute(
        f"""
        SELECT
            COALESCE(SUM(ocupado), 0) AS ocupados,
            COALESCE(SUM(vacante), 0) AS vacantes,
            COALESCE(SUM(importe_tot), 0) AS importe_tot,
            COUNT(*) AS filas
        FROM puestos_trabajo
        {where_sql}
        """,
        params,
    ).fetchone()

    rows = conn.execute(
        f"""
        SELECT
            COALESCE(NULLIF({group_col}, ''), 'Sin especificar') AS grupo,
            SUM(ocupado) AS ocupados,
            SUM(vacante) AS vacantes,
            SUM(importe_tot) AS importe_tot
        FROM puestos_trabajo
        {where_sql}
        GROUP BY grupo
        {order_sql}
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()

    items = []
    for r in rows:
        occ = int(r["ocupados"] or 0)
        vac = int(r["vacantes"] or 0)
        imp = float(r["importe_tot"] or 0.0)
        items.append(
            {
                "grupo": r["grupo"],
                "ocupados": occ,
                "vacantes": vac,
                "total_puestos": occ + vac,
                "importe_mensual_uyu": round(imp, 2),
                "promedio_por_puesto_uyu": round(imp / (occ + vac), 2) if (occ + vac) else 0.0,
            }
        )

    occ_tot = int(tot["ocupados"] or 0) if tot else 0
    vac_tot = int(tot["vacantes"] or 0) if tot else 0
    imp_tot = float(tot["importe_tot"] or 0.0) if tot else 0.0
    return {
        "anio": 2025,
        "agrupar_por": group_col,
        "filtro": filtro or "",
        "escalafon": esc_clean,
        "nota": "Remuneración mensual bruta (IMPORTE_TOT) en pesos uruguayos ($U) según CSV Puestos_de_trabajo_2025.",
        "resumen": {
            "ocupados": occ_tot,
            "vacantes": vac_tot,
            "total_puestos": occ_tot + vac_tot,
            "importe_mensual_total_uyu": round(imp_tot, 2),
            "filas_coincidentes": int(tot["filas"] or 0) if tot else 0,
        },
        "items": items,
        "url_fuente": PRESUPUESTO_GASTOS_SOURCE_URL,
    }


def search_cached_catalog(
    conn: sqlite3.Connection,
    query: str = "",
    solo_transparencia: bool = False,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Fallback search over locally cached CKAN transparency datasets."""
    limit = max(1, min(int(limit or 12), 50))
    tokens = _extract_tokens(query, drop_stopwords=True) if query else []

    rows: list[sqlite3.Row] = []
    if tokens:
        expr = " OR ".join(f'"{t}"*' for t in tokens[:6])
        sql = """
            SELECT d.*
            FROM datasets_fts
            JOIN datasets_catalogo d ON d.rowid = datasets_fts.rowid
            WHERE datasets_fts MATCH ?
        """
        params: list[Any] = [expr]
        if solo_transparencia:
            sql += " AND d.groups LIKE ?"
            params.append("%transparencia%")
        sql += " ORDER BY bm25(datasets_fts), d.metadata_modified DESC LIMIT ?"
        params.append(limit)
        try:
            rows = conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError:
            rows = []
    else:
        sql = "SELECT * FROM datasets_catalogo"
        params = []
        if solo_transparencia:
            sql += " WHERE groups LIKE ?"
            params.append("%transparencia%")
        sql += " ORDER BY metadata_modified DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()

    import json as _json

    results = []
    for r in rows:
        try:
            resources = _json.loads(r["resources_json"] or "[]")
        except Exception:
            resources = []
        results.append(
            {
                "id": r["id"],
                "name": r["name"],
                "title": r["title"],
                "organization": r["organization"] or "",
                "notes": (r["notes"] or "")[:400],
                "metadata_modified": r["metadata_modified"] or "",
                "formats": [f for f in (r["formats"] or "").split(",") if f],
                "groups": [g for g in (r["groups"] or "").split(",") if g],
                "url": r["url"],
                "resources": resources[:8],
                "source": "cache_local",
            }
        )
    return results


def search_datasets_hybrid(
    conn: sqlite3.Connection,
    query: str = "",
    solo_transparencia: bool = False,
    limit: int = 12,
    rrf_k: int = 60,
    w_bm25: float = 1.0,
    w_vec: float = 1.15,
) -> list[dict[str, Any]]:
    """Hybrid BM25 (FTS5) + Semantic Cosine (RRF) search over all indexed catalog datasets."""
    import json as _json

    limit = max(1, min(int(limit or 12), 50))
    cleaned = (query or "").strip()
    if not cleaned:
        return search_cached_catalog(conn, query="", solo_transparencia=solo_transparencia, limit=limit)

    expanded = expand_query_for_search(cleaned)
    bm25_hits = search_cached_catalog(
        conn, query=expanded, solo_transparencia=solo_transparencia, limit=max(limit * 3, 24)
    )
    bm25_rank = {d["id"]: idx + 1 for idx, d in enumerate(bm25_hits)}

    vec_pairs: list[tuple[str, float]] = []
    try:
        from embeddings import search_dataset_vector

        vec_pairs = search_dataset_vector(
            conn, query=cleaned, solo_transparencia=solo_transparencia, limit=max(limit * 3, 24)
        )
    except Exception:
        vec_pairs = []

    if not vec_pairs:
        return bm25_hits[:limit]

    vec_rank = {did: idx + 1 for idx, (did, _sc) in enumerate(vec_pairs)}
    vec_score = {did: round(sc, 4) for did, sc in vec_pairs}
    all_ids = set(bm25_rank) | set(vec_rank)

    scored: list[tuple[str, float]] = []
    for did in all_ids:
        score = 0.0
        if did in bm25_rank:
            score += w_bm25 / (rrf_k + bm25_rank[did])
        if did in vec_rank:
            score += w_vec / (rrf_k + vec_rank[did])
        scored.append((did, score))
    scored.sort(key=lambda x: x[1], reverse=True)
    top_ids = [did for did, _ in scored[:limit]]

    by_id: dict[str, dict[str, Any]] = {d["id"]: d for d in bm25_hits}
    missing = [did for did in top_ids if did not in by_id]
    if missing:
        ph = ",".join("?" for _ in missing)
        rows = conn.execute(f"SELECT * FROM datasets_catalogo WHERE id IN ({ph})", missing).fetchall()
        for r in rows:
            try:
                resources = _json.loads(r["resources_json"] or "[]")
            except Exception:
                resources = []
            by_id[r["id"]] = {
                "id": r["id"],
                "name": r["name"],
                "title": r["title"],
                "organization": r["organization"] or "",
                "notes": (r["notes"] or "")[:400],
                "metadata_modified": r["metadata_modified"] or "",
                "formats": [f for f in (r["formats"] or "").split(",") if f],
                "groups": [g for g in (r["groups"] or "").split(",") if g],
                "url": r["url"],
                "resources": resources[:8],
                "source": "indice_local",
            }

    out: list[dict[str, Any]] = []
    for did in top_ids:
        item = by_id.get(did)
        if not item:
            continue
        item_copy = dict(item)
        if did in vec_score:
            item_copy["semantic_score"] = vec_score[did]
        item_copy["match_type"] = (
            "hibrido" if (did in bm25_rank and did in vec_rank)
            else "semantico" if did in vec_rank
            else "lexico"
        )
        out.append(item_copy)
    return out


def rebuild_tramites_fts(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO tramites_fts(tramites_fts) VALUES('delete-all');")
    conn.execute(
        """
        INSERT INTO tramites_fts(rowid, tramite_id, nombre, institucion, que_es, requisitos, como_se_hace)
        SELECT rowid, id, nombre, COALESCE(institucion,''), COALESCE(que_es,''),
               COALESCE(requisitos,''), COALESCE(como_se_hace,'')
        FROM tramites_estado;
        """
    )
    conn.commit()


def _row_to_tramite(r: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": r["id"],
        "nombre": r["nombre"],
        "institucion": r["institucion"] or "",
        "institucion_padre": r["institucion_padre"] or "",
        "que_es": (r["que_es"] or "")[:700],
        "requisitos": (r["requisitos"] or "")[:800],
        "tiene_costo": r["tiene_costo"] or "",
        "costo_detalle": (r["costo_detalle"] or "")[:400],
        "canales": r["canales"] or "",
        "como_se_hace": (r["como_se_hace"] or "")[:700],
        "direcciones": (r["direcciones"] or "")[:400],
        "url_tramite": r["url_tramite"] or "",
        "url_online": r["url_online"] or "",
        "email": r["email"] or "",
        "actualizado": r["actualizado"] or "",
    }


def search_tramites_fts(
    conn: sqlite3.Connection,
    query: str = "",
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Accent-insensitive FTS5 search over official gub.uy trámites with AND->OR fallback."""
    limit = max(1, min(int(limit or 8), 30))
    cleaned = (query or "").strip()
    if not cleaned:
        rows = conn.execute(
            "SELECT * FROM tramites_estado ORDER BY nombre LIMIT ?",
            (limit,),
        ).fetchall()
        return [_row_to_tramite(r) for r in rows]

    tokens = _extract_tokens(expand_query_for_search(cleaned), drop_stopwords=True)[:8]
    if not tokens:
        return []

    def _run_fts(expr: str) -> list[sqlite3.Row]:
        sql = """
            SELECT t.*
            FROM tramites_fts
            JOIN tramites_estado t ON t.rowid = tramites_fts.rowid
            WHERE tramites_fts MATCH ?
            ORDER BY bm25(tramites_fts, 0.0, 3.0, 1.5, 1.4, 1.0, 0.8)
            LIMIT ?
        """
        try:
            return conn.execute(sql, (expr, limit)).fetchall()
        except sqlite3.OperationalError:
            return []

    rows = _run_fts(" AND ".join(f'"{t}"*' for t in tokens))
    if not rows and len(tokens) > 1:
        rows = _run_fts(" OR ".join(f'"{t}"*' for t in tokens))
    return [_row_to_tramite(r) for r in rows]


def search_tramites_hybrid(
    conn: sqlite3.Connection,
    query: str = "",
    limit: int = 6,
    rrf_k: int = 60,
    w_bm25: float = 1.0,
    w_vec: float = 1.15,
) -> list[dict[str, Any]]:
    """Hybrid BM25 (FTS5) + semantic cosine (RRF) search over all indexed official trámites."""
    limit = max(1, min(int(limit or 6), 25))
    cleaned = (query or "").strip()
    if not cleaned:
        return search_tramites_fts(conn, query="", limit=limit)

    bm25_hits = search_tramites_fts(conn, query=cleaned, limit=max(limit * 3, 18))
    bm25_rank = {d["id"]: idx + 1 for idx, d in enumerate(bm25_hits)}

    vec_pairs: list[tuple[str, float]] = []
    try:
        from embeddings import search_tramite_vector

        vec_pairs = search_tramite_vector(conn, query=cleaned, limit=max(limit * 3, 18))
    except Exception:
        vec_pairs = []

    if not vec_pairs:
        return bm25_hits[:limit]

    vec_rank = {tid: idx + 1 for idx, (tid, _sc) in enumerate(vec_pairs)}
    vec_score = {tid: round(sc, 4) for tid, sc in vec_pairs}
    all_ids = set(bm25_rank) | set(vec_rank)

    scored: list[tuple[str, float]] = []
    for tid in all_ids:
        score = 0.0
        if tid in bm25_rank:
            score += w_bm25 / (rrf_k + bm25_rank[tid])
        if tid in vec_rank:
            score += w_vec / (rrf_k + vec_rank[tid])
        scored.append((tid, score))
    scored.sort(key=lambda x: x[1], reverse=True)
    top_ids = [tid for tid, _ in scored[:limit]]

    by_id: dict[str, dict[str, Any]] = {d["id"]: d for d in bm25_hits}
    missing = [tid for tid in top_ids if tid not in by_id]
    if missing:
        ph = ",".join("?" for _ in missing)
        rows = conn.execute(f"SELECT * FROM tramites_estado WHERE id IN ({ph})", missing).fetchall()
        for r in rows:
            by_id[r["id"]] = _row_to_tramite(r)

    out: list[dict[str, Any]] = []
    for tid in top_ids:
        item = by_id.get(tid)
        if not item:
            continue
        item_copy = dict(item)
        if tid in vec_score:
            item_copy["semantic_score"] = vec_score[tid]
        item_copy["match_type"] = (
            "hibrido" if (tid in bm25_rank and tid in vec_rank)
            else "semantico" if tid in vec_rank
            else "lexico"
        )
        out.append(item_copy)
    return out


def rebuild_pedidos_fts(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO parlamento_pedidos_fts(parlamento_pedidos_fts) VALUES('delete-all');")
    conn.execute(
        """
        INSERT INTO parlamento_pedidos_fts(rowid, organismo, autores, tema, estado)
        SELECT id, COALESCE(organismo,''), COALESCE(autores,''), COALESCE(tema,''), COALESCE(estado,'')
        FROM parlamento_pedidos;
        """
    )
    conn.commit()


def query_parlamento_remuneraciones(
    conn: sqlite3.Connection,
    filtro: str | None = None,
    camara: str | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Query official legislative salaries (Senate & Chamber of Representatives)."""
    limit = max(1, min(int(limit or 25), 60))
    clauses: list[str] = []
    params: list[Any] = []

    cam_norm = _norm_text(camara or "")
    if "senad" in cam_norm:
        clauses.append("NORM(camara) LIKE '%senad%'")
    elif "diput" in cam_norm or "repres" in cam_norm:
        clauses.append("NORM(camara) LIKE '%repres%'")

    if filtro and filtro.strip():
        like = f"%{_norm_text(filtro.strip())}%"
        clauses.append("NORM(COALESCE(camara,'') || ' ' || COALESCE(escalafon,'') || ' ' || COALESCE(cargo,'')) LIKE ?")
        params.append(like)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    tot = conn.execute(
        f"""
        SELECT COUNT(*) AS filas, COALESCE(SUM(ocupados), 0) AS ocupados, COALESCE(SUM(vacantes), 0) AS vacantes
        FROM parlamento_remuneraciones
        {where_sql}
        """,
        params,
    ).fetchone()

    rows = conn.execute(
        f"""
        SELECT camara, escalafon, cargo, plazas, ocupados, vacantes,
               sueldo_basico, dedicacion_especial, gastos_representacion,
               total_nominal, url_fuente
        FROM parlamento_remuneraciones
        {where_sql}
        ORDER BY total_nominal DESC, ocupados DESC
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()

    return {
        "resumen": {
            "filas": int(tot["filas"] or 0) if tot else 0,
            "ocupados": int(tot["ocupados"] or 0) if tot else 0,
            "vacantes": int(tot["vacantes"] or 0) if tot else 0,
        },
        "nota": "Montos nominales mensuales en pesos uruguayos ($U) según CSVs abiertos del Senado y Diputados.",
        "items": [dict(r) for r in rows],
    }


def search_parlamento_pedidos(
    conn: sqlite3.Connection,
    query: str = "",
    organismo: str | None = None,
    autor: str | None = None,
    estado: str | None = None,
    limit: int = 15,
) -> dict[str, Any]:
    """Full-text FTS5 search over Pedidos de Informes of Deputies (Legislatura 50)."""
    limit = max(1, min(int(limit or 15), 40))
    q_raw = (query or "").strip()
    q_norm = _norm_text(q_raw)
    if q_norm in UY_ACRONYMS:
        # Promote acronym query like "MSP" to also match organismo full name + expanded FTS
        if not organismo:
            organismo = q_raw
            q_raw = ""
        else:
            q_raw = UY_ACRONYMS[q_norm]
    tokens = _extract_tokens(q_raw, drop_stopwords=True) if q_raw else []

    extra_clauses: list[str] = []
    extra_params: list[Any] = []
    if organismo and organismo.strip():
        org_variants = expand_uy_filter_variants(organismo.strip(), max_variants=4)
        extra_clauses.append("(" + " OR ".join("NORM(p.organismo) LIKE ?" for _ in org_variants) + ")")
        extra_params.extend(f"%{v}%" for v in org_variants)
    if autor and autor.strip():
        extra_clauses.append("NORM(p.autores) LIKE ?")
        extra_params.append(f"%{_norm_text(autor.strip())}%")
    if estado and estado.strip():
        extra_clauses.append("NORM(p.estado) LIKE ?")
        extra_params.append(f"%{_norm_text(estado.strip())}%")

    rows: list[sqlite3.Row] = []
    total_match = 0
    contestados = 0

    if tokens:
        use_tokens = tokens[:8]
        for op in (" AND ", " OR "):
            expr = op.join(f'"{t}"*' for t in use_tokens)
            where_parts = ["parlamento_pedidos_fts MATCH ?"] + extra_clauses
            where_sql = "WHERE " + " AND ".join(where_parts)
            params = [expr] + extra_params
            try:
                cnt_row = conn.execute(
                    f"""
                    SELECT COUNT(*) AS c,
                           SUM(CASE WHEN UPPER(p.estado) LIKE '%CONTEST%' THEN 1 ELSE 0 END) AS ok
                    FROM parlamento_pedidos_fts
                    JOIN parlamento_pedidos p ON p.id = parlamento_pedidos_fts.rowid
                    {where_sql}
                    """,
                    params,
                ).fetchone()
                c_val = int(cnt_row["c"] or 0) if cnt_row else 0
                if c_val > 0 or op == " OR ":
                    total_match = c_val
                    contestados = int(cnt_row["ok"] or 0) if cnt_row else 0
                    rows = conn.execute(
                        f"""
                        SELECT p.id, p.organismo, p.fecha, p.autores, p.tema,
                               p.estado, p.url_oficio, p.url_contestacion, p.url_fuente
                        FROM parlamento_pedidos_fts
                        JOIN parlamento_pedidos p ON p.id = parlamento_pedidos_fts.rowid
                        {where_sql}
                        ORDER BY bm25(parlamento_pedidos_fts), p.fecha DESC
                        LIMIT ?
                        """,
                        params + [limit],
                    ).fetchall()
                    break
            except sqlite3.OperationalError:
                rows = []
    else:
        where_sql = f"WHERE {' AND '.join(extra_clauses)}" if extra_clauses else ""
        cnt_row = conn.execute(
            f"""
            SELECT COUNT(*) AS c,
                   SUM(CASE WHEN UPPER(p.estado) LIKE '%CONTEST%' THEN 1 ELSE 0 END) AS ok
            FROM parlamento_pedidos p
            {where_sql}
            """,
            extra_params,
        ).fetchone()
        total_match = int(cnt_row["c"] or 0) if cnt_row else 0
        contestados = int(cnt_row["ok"] or 0) if cnt_row else 0
        rows = conn.execute(
            f"""
            SELECT p.id, p.organismo, p.fecha, p.autores, p.tema,
                   p.estado, p.url_oficio, p.url_contestacion, p.url_fuente
            FROM parlamento_pedidos p
            {where_sql}
            ORDER BY p.fecha DESC, p.id DESC
            LIMIT ?
            """,
            extra_params + [limit],
        ).fetchall()

    return {
        "total_coincidentes": total_match,
        "contestados": contestados,
        "items": [dict(r) for r in rows],
    }


def query_parlamento_diputados(
    conn: sqlite3.Connection,
    filtro: str | None = None,
    partido: str | None = None,
    departamento: str | None = None,
    limit: int = 30,
) -> dict[str, Any]:
    """Search Legislatura 50 Deputies directory."""
    limit = max(1, min(int(limit or 30), 100))
    clauses: list[str] = []
    params: list[Any] = []

    if partido and partido.strip():
        clauses.append("NORM(partido) LIKE ?")
        params.append(f"%{_norm_text(partido.strip())}%")
    if departamento and departamento.strip():
        clauses.append("NORM(departamento) LIKE ?")
        params.append(f"%{_norm_text(departamento.strip())}%")
    if filtro and filtro.strip():
        like = f"%{_norm_text(filtro.strip())}%"
        clauses.append(
            "NORM(COALESCE(nombre,'') || ' ' || COALESCE(partido,'') || ' ' || "
            "COALESCE(departamento,'') || ' ' || COALESCE(hoja_votacion,'')) LIKE ?"
        )
        params.append(like)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    tot = conn.execute(f"SELECT COUNT(*) FROM parlamento_diputados {where_sql}", params).fetchone()
    por_partido = conn.execute(
        f"""
        SELECT COALESCE(NULLIF(partido, ''), 'Sin especificar') AS partido, COUNT(*) AS cantidad
        FROM parlamento_diputados
        {where_sql}
        GROUP BY partido
        ORDER BY cantidad DESC
        """,
        params,
    ).fetchall()
    rows = conn.execute(
        f"""
        SELECT nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente
        FROM parlamento_diputados
        {where_sql}
        ORDER BY nombre ASC
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()

    approx = False
    if not rows and filtro and len(filtro.strip().split()) >= 2:
        toks = [t for t in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{4,}", filtro.strip())]
        if toks:
            surname = toks[-1]
            fb_clauses = list(clauses[:-1])
            fb_params = list(params[:-1])
            fb_clauses.append("NORM(COALESCE(nombre,'') || ' ' || COALESCE(partido,'') || ' ' || COALESCE(departamento,'')) LIKE ?")
            fb_params.append(f"%{_norm_text(surname)}%")
            fb_where = f"WHERE {' AND '.join(fb_clauses)}"
            tot = conn.execute(f"SELECT COUNT(*) FROM parlamento_diputados {fb_where}", fb_params).fetchone()
            rows = conn.execute(
                f"""
                SELECT nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente
                FROM parlamento_diputados
                {fb_where}
                ORDER BY nombre ASC
                LIMIT ?
                """,
                fb_params + [limit],
            ).fetchall()
            if rows:
                approx = True

    out = {
        "total": int(tot[0] or 0) if tot else 0,
        "por_partido": [dict(r) for r in por_partido],
        "items": [dict(r) for r in rows],
    }
    if approx:
        out["busqueda_aproximada_apellido"] = True
    return out


def search_parlamento_diarios(
    conn: sqlite3.Connection,
    query: str = "",
    anio: int | None = None,
    limit: int = 15,
) -> dict[str, Any]:
    """Query Plenario session journals (Diarios de Sesiones) with PDF links."""
    limit = max(1, min(int(limit or 15), 40))
    clauses: list[str] = []
    params: list[Any] = []
    if anio:
        clauses.append("sesion_fecha LIKE ?")
        params.append(f"{int(anio)}%")
    if query and query.strip():
        like = f"%{_norm_text(query.strip())}%"
        clauses.append(
            "NORM(COALESCE(legislatura,'') || ' ' || COALESCE(tipo,'') || ' ' || "
            "COALESCE(sesion,'') || ' ' || COALESCE(sesion_fecha,'') || ' ' || COALESCE(diario,'')) LIKE ?"
        )
        params.append(like)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT legislatura, periodo, tipo, sesion, sesion_tipo, sesion_fecha, diario, url_pdf
        FROM parlamento_diarios
        {where_sql}
        ORDER BY sesion_fecha DESC, id DESC
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    return {"total": len(rows), "items": [dict(r) for r in rows]}


def query_parlamento_comisiones(
    conn: sqlite3.Connection,
    filtro: str | None = None,
    camara: str | None = None,
    solo_vigentes: bool = True,
    limit: int = 30,
) -> dict[str, Any]:
    """Query Senate & Deputies parliamentary committees."""
    limit = max(1, min(int(limit or 30), 80))
    clauses: list[str] = []
    params: list[Any] = []
    if solo_vigentes:
        clauses.append("(cese IS NULL OR TRIM(cese) = '')")
    cam_norm = _norm_text(camara or "")
    if "senad" in cam_norm:
        clauses.append("NORM(cuerpo) LIKE '%senad%'")
    elif "diput" in cam_norm or "repres" in cam_norm:
        clauses.append("NORM(cuerpo) LIKE '%repres%'")
    if filtro and filtro.strip():
        like = f"%{_norm_text(filtro.strip())}%"
        clauses.append("NORM(COALESCE(cuerpo,'') || ' ' || COALESCE(tipo,'') || ' ' || COALESCE(comision,'')) LIKE ?")
        params.append(like)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT codigo, cuerpo, tipo, comision, creacion, cese, url_fuente
        FROM parlamento_comisiones
        {where_sql}
        ORDER BY cuerpo ASC, comision ASC
        LIMIT ?
        """,
        params + [limit],
    ).fetchall()
    return {"total": len(rows), "items": [dict(r) for r in rows]}


def get_article_neighbors(
    conn: sqlite3.Connection,
    norma_id: str,
    articulo_id: int,
    max_chars: int = 450,
) -> dict[str, str]:
    """Return brief previous/next article snippets within the same norm for legal cross-reference context."""
    neighbors: dict[str, str] = {}
    prev_row = conn.execute(
        """
        SELECT titulo_articulo, nro_articulo, texto_articulo
        FROM articulos
        WHERE norma_id = ? AND id < ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (norma_id, articulo_id),
    ).fetchone()
    if prev_row and prev_row["texto_articulo"]:
        t_lbl = prev_row["titulo_articulo"] or f"Artículo {prev_row['nro_articulo']}"
        neighbors["anterior"] = f"{t_lbl}: {prev_row['texto_articulo'][:max_chars]}"

    next_row = conn.execute(
        """
        SELECT titulo_articulo, nro_articulo, texto_articulo
        FROM articulos
        WHERE norma_id = ? AND id > ?
        ORDER BY id ASC
        LIMIT 1
        """,
        (norma_id, articulo_id),
    ).fetchone()
    if next_row and next_row["texto_articulo"]:
        t_lbl = next_row["titulo_articulo"] or f"Artículo {next_row['nro_articulo']}"
        neighbors["siguiente"] = f"{t_lbl}: {next_row['texto_articulo'][:max_chars]}"

    return neighbors


# ==============================================================================
# v7.0: Compras Estatales (ARCE OCDS), Salud (MSP A tu Servicio), JUTEP
# ==============================================================================

def rebuild_compras_fts(conn: sqlite3.Connection) -> None:
    conn.execute("DROP TABLE IF EXISTS compras_fts;")
    conn.execute(
        """
        CREATE VIRTUAL TABLE compras_fts USING fts5(
            organismo,
            unidad_compradora,
            tipo_compra,
            titulo,
            proveedor,
            rut_proveedor,
            content='',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )
    conn.execute(
        """
        INSERT INTO compras_fts(rowid, organismo, unidad_compradora, tipo_compra, titulo, proveedor, rut_proveedor)
        SELECT id, COALESCE(organismo,''), COALESCE(unidad_compradora,''), COALESCE(tipo_compra,''),
               COALESCE(titulo,''), COALESCE(proveedor,''), COALESCE(rut_proveedor,'')
        FROM compras_estatales
        """
    )
    conn.commit()


def rebuild_jutep_fts(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO jutep_declaraciones_fts(jutep_declaraciones_fts) VALUES('delete-all');")
    conn.execute(
        """
        INSERT INTO jutep_declaraciones_fts(rowid, nombre, cargo, organismo, categoria, titulo_pagina)
        SELECT id, COALESCE(nombre,''), COALESCE(cargo,''), COALESCE(organismo,''),
               COALESCE(categoria,''), COALESCE(titulo_pagina,'')
        FROM jutep_declaraciones
        """
    )
    conn.commit()


def rebuild_proyectos_fts(conn: sqlite3.Connection) -> None:
    conn.execute("DROP TABLE IF EXISTS parlamento_proyectos_fts;")
    conn.execute(
        """
        CREATE VIRTUAL TABLE parlamento_proyectos_fts USING fts5(
            asunto UNINDEXED,
            carpetas,
            titulo,
            content='',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )
    conn.execute(
        """
        INSERT INTO parlamento_proyectos_fts(rowid, asunto, carpetas, titulo)
        SELECT id, COALESCE(asunto, ''), COALESCE(carpetas, ''), COALESCE(titulo, '')
        FROM parlamento_proyectos
        """
    )
    conn.commit()


def rebuild_entity_search_fts(conn: sqlite3.Connection) -> None:
    """Rebuild entity_search_fts from entities + concatenated entity_aliases."""
    conn.execute("DROP TABLE IF EXISTS entity_search_fts;")
    conn.execute(
        """
        CREATE VIRTUAL TABLE entity_search_fts USING fts5(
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
        """
    )
    conn.execute(
        """
        INSERT INTO entity_search_fts(
            rowid, entity_id, entity_type, canonical_name, short_name, aliases, canonical_key, subtitle
        )
        SELECT
            e.rowid,
            e.entity_id,
            e.entity_type,
            COALESCE(e.canonical_name, ''),
            COALESCE(e.short_name, ''),
            COALESCE((
                SELECT GROUP_CONCAT(a.alias_raw, ' ')
                FROM entity_aliases a
                WHERE a.entity_id = e.entity_id
            ), ''),
            COALESCE(e.canonical_key, ''),
            COALESCE(e.subtitle, '')
        FROM entities e
        """
    )
    conn.commit()


def rebuild_rupe_fts(conn: sqlite3.Connection) -> None:
    """Rebuild rupe_fts excluding any C.I. identifier for privacy."""
    conn.execute("DROP TABLE IF EXISTS rupe_fts;")
    conn.execute(
        """
        CREATE VIRTUAL TABLE rupe_fts USING fts5(
            id_raw UNINDEXED,
            rut_12,
            denominacion,
            departamento,
            estado,
            content='',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )
    conn.execute(
        """
        INSERT INTO rupe_fts(rowid, id_raw, rut_12, denominacion, departamento, estado)
        SELECT
            rowid,
            id_raw,
            COALESCE(rut_12, ''),
            COALESCE(denominacion, ''),
            COALESCE(departamento, ''),
            COALESCE(estado, '')
        FROM rupe_proveedores
        """
    )
    conn.commit()


def _mask_provider_rut_field(raw_val: Any) -> str:
    s = str(raw_val or "").strip()
    if not s:
        return ""
    from entity_ids import classify_provider_id

    info = classify_provider_id(s)
    if info["id_tipo"] == "CI_UY":
        return info["id_masked"]
    return s


def scrub_legacy_ci(conn: sqlite3.Connection) -> int:
    """Mask any plaintext Uruguayan C.I. stored in legacy compras_estatales and jutep_omisos."""
    from entity_ids import classify_provider_id, hash_ci, mask_ci

    total_scrubbed = 0
    rows = conn.execute(
        """
        SELECT id, rut_proveedor
        FROM compras_estatales
        WHERE rut_proveedor IS NOT NULL
          AND TRIM(rut_proveedor) != ''
          AND rut_proveedor NOT LIKE '***%'
          AND (
              UPPER(rut_proveedor) LIKE 'C%'
              OR (LENGTH(TRIM(rut_proveedor)) IN (7, 8) AND TRIM(rut_proveedor) GLOB '[0-9]*')
          )
        """
    ).fetchall()
    updates: list[tuple[str, int]] = []
    for r in rows:
        info = classify_provider_id(r["rut_proveedor"])
        if info["id_tipo"] == "CI_UY":
            updates.append((info["id_masked"], int(r["id"])))
    if updates:
        conn.executemany(
            "UPDATE compras_estatales SET rut_proveedor = ? WHERE id = ?",
            updates,
        )
        conn.commit()
        rebuild_compras_fts(conn)
        total_scrubbed += len(updates)

    # Scrub legacy shifted/raw C.I. rows in jutep_omisos
    try:
        om_rows = conn.execute(
            """
            SELECT id, nombre, organismo_o_partido, cargo_o_departamento, anio, detalle, ci_masked, ci_hash
            FROM jutep_omisos
            WHERE (nombre GLOB '[0-9]*' AND LENGTH(TRIM(nombre)) BETWEEN 6 AND 8)
               OR detalle LIKE '%Nro DOCUMENTO:%'
            """
        ).fetchall()
    except sqlite3.OperationalError:
        om_rows = []
    om_updates: list[tuple[str, str, str, str, str, int]] = []
    for r in om_rows:
        raw_nom = str(r["nombre"] or "").strip()
        raw_dig = str(r["organismo_o_partido"] or "").strip()
        raw_det = str(r["detalle"] or "")
        ci_full = ""
        m_doc = re.search(r"Nro\s+DOCUMENTO:\s*(\d{6,8})", raw_det, re.IGNORECASE)
        if m_doc:
            m_dg = re.search(r"DIGITO:\s*(\d)", raw_det, re.IGNORECASE)
            ci_full = m_doc.group(1) + (m_dg.group(1) if m_dg else "")
        elif raw_nom.isdigit() and 6 <= len(raw_nom) <= 8:
            ci_full = raw_nom + (raw_dig if len(raw_dig) == 1 and raw_dig.isdigit() else "")
        if not ci_full:
            continue
        masked = mask_ci(ci_full)
        chash = hash_ci(ci_full)
        new_nom = str(r["cargo_o_departamento"] or "").strip() if raw_nom.isdigit() else raw_nom
        new_org = "" if (len(raw_dig) == 1 and raw_dig.isdigit()) else raw_dig
        new_det = re.sub(
            r"Nro\s+DOCUMENTO:\s*\d{6,8}(?:\s*[·•,;-]\s*DIGITO:\s*\d)?",
            f"C.I.: {masked}",
            raw_det,
            flags=re.IGNORECASE,
        )
        new_det = re.sub(r"\b\d{7,8}\b", masked, new_det)
        om_updates.append((new_nom[:180], new_org[:180], new_det[:300], masked, chash, int(r["id"])))
    if om_updates:
        conn.executemany(
            """
            UPDATE jutep_omisos
            SET nombre = ?, organismo_o_partido = ?, detalle = ?, ci_masked = ?, ci_hash = ?
            WHERE id = ?
            """,
            om_updates,
        )
        conn.commit()
        total_scrubbed += len(om_updates)

    return total_scrubbed


def get_sync_metadata(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all sync_metadata rows safely (returns [] if table does not exist yet)."""
    try:
        rows = conn.execute(
            """
            SELECT source, tier, interval_hours, last_attempt_at, last_success_at,
                   status, rows_before, rows_after, duration_ms, detail
            FROM sync_metadata
            ORDER BY interval_hours ASC, source ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []


def _safe_fts_expr(query: str) -> str:
    tokens = _extract_tokens(query, drop_stopwords=True)
    if not tokens:
        tokens = _extract_tokens(query, drop_stopwords=False)
    cleaned = [re.sub(r"[^a-z0-9]", "", t) for t in tokens[:8]]
    cleaned = [t for t in cleaned if len(t) >= 2]
    if not cleaned:
        return ""
    return " AND ".join(f'"{t}"*' for t in cleaned)


def query_compras_estatales(
    conn: sqlite3.Connection,
    query: str | None = None,
    organismo: str | None = None,
    proveedor: str | None = None,
    tipo_compra: str | None = None,
    agrupar_por: str | None = None,
    ordenar_por: str = "monto",
    anio: int | None = None,
    estado: str | None = None,
    limit: int = 12,
) -> dict[str, Any]:
    """Query ARCE 2026 public procurement awards and open tenders keeping currencies strictly separate."""
    lim = max(1, min(int(limit or 12), 25))
    q_clean = (query or "").strip()
    org_clean = (organismo or "").strip()
    prov_clean = (proveedor or "").strip()
    tipo_clean = (tipo_compra or "").strip()
    estado_clean = (estado or "").strip().lower()
    grp = (agrupar_por or "").strip().lower()
    source_url = "https://data.open-contracting.org/es/publication/43"

    from entity_ids import is_ci_query

    if is_ci_query(q_clean) or is_ci_query(prov_clean):
        return {
            "anio": int(anio) if anio else 2026,
            "fecha_desde": "",
            "fecha_mas_reciente": "",
            "total_coincidentes": 0,
            "totales_por_moneda": {},
            "items": [],
            "blocked_privacy": True,
            "aviso": "Por protección de datos personales (Ley 18.331) no se permiten búsquedas por Cédula de Identidad.",
            "url_fuente": source_url,
        }

    bounds_row = conn.execute(
        "SELECT MIN(fecha) AS f_min, MAX(fecha) AS f_max, MAX(anio) AS a_max FROM compras_estatales"
    ).fetchone()
    fecha_desde = (bounds_row["f_min"] or "") if bounds_row else ""
    fecha_mas_reciente = (bounds_row["f_max"] or "") if bounds_row else ""
    anio_def = int(bounds_row["a_max"]) if (bounds_row and bounds_row["a_max"]) else 2026
    anio_out = int(anio) if anio else anio_def

    clauses: list[str] = []
    params: list[Any] = []
    join_fts = False

    if anio:
        clauses.append("c.anio = ?")
        params.append(int(anio))

    if estado_clean in ("adjudicada", "vigente"):
        clauses.append("LOWER(COALESCE(c.estado, '')) = ?")
        params.append(estado_clean)

    if q_clean:
        fts_expr = _safe_fts_expr(q_clean)
        if fts_expr:
            join_fts = True
            clauses.append("compras_fts MATCH ?")
            params.append(fts_expr)
        else:
            like = f"%{_norm_text(q_clean)}%"
            clauses.append("NORM(COALESCE(c.titulo,'') || ' ' || COALESCE(c.organismo,'') || ' ' || COALESCE(c.proveedor,'')) LIKE ?")
            params.append(like)

    if org_clean:
        variants = expand_uy_filter_variants(org_clean, max_variants=4)
        ors = " OR ".join("NORM(COALESCE(c.organismo,'') || ' ' || COALESCE(c.unidad_compradora,'')) LIKE ?" for _ in variants)
        clauses.append(f"({ors})")
        params.extend(f"%{v}%" for v in variants)

    if prov_clean:
        clauses.append("NORM(COALESCE(c.proveedor,'') || ' ' || COALESCE(c.rut_proveedor,'')) LIKE ?")
        params.append(f"%{_norm_text(prov_clean)}%")

    if tipo_clean:
        clauses.append("NORM(COALESCE(c.tipo_compra,'')) LIKE ?")
        params.append(f"%{_norm_text(tipo_clean)}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    from_sql = (
        "FROM compras_fts f JOIN compras_estatales c ON c.id = f.rowid"
        if join_fts
        else "FROM compras_estatales c"
    )

    try:
        tot_row = conn.execute(f"SELECT COUNT(*) AS cnt {from_sql} {where_sql}", params).fetchone()
        total_coincidentes = int(tot_row["cnt"] or 0) if tot_row else 0
    except sqlite3.OperationalError:
        return {
            "anio": anio_out,
            "fecha_desde": fecha_desde,
            "fecha_mas_reciente": fecha_mas_reciente,
            "total_coincidentes": 0,
            "totales_por_moneda": {},
            "items": [],
            "url_fuente": source_url,
        }

    # Totals strictly separated by currency (never mix USD with UYU)
    curr_rows = conn.execute(
        f"""
        SELECT COALESCE(NULLIF(UPPER(TRIM(c.moneda)), ''), 'SIN_MONEDA') AS moneda,
               COUNT(*) AS cantidad,
               COALESCE(SUM(c.monto), 0) AS total_monto
        {from_sql}
        {where_sql}
        GROUP BY moneda
        ORDER BY COUNT(*) DESC
        LIMIT 8
        """,
        params,
    ).fetchall()
    totales_por_moneda = {
        r["moneda"]: {"cantidad": int(r["cantidad"]), "total": round(float(r["total_monto"]), 2)}
        for r in curr_rows
    }

    grp_map = {
        "organismo": "c.organismo",
        "proveedor": "c.proveedor",
        "tipo_compra": "c.tipo_compra",
        "moneda": "c.moneda",
    }
    if grp in grp_map:
        col_expr = grp_map[grp]
        extra_clause = f"AND TRIM(COALESCE({col_expr}, '')) <> ''" if where_sql else f"WHERE TRIM(COALESCE({col_expr}, '')) <> ''"
        order_col = "COUNT(*) DESC" if ordenar_por == "cantidad" else "SUM(c.monto_uyu_est) DESC"
        grp_rows = conn.execute(
            f"""
            SELECT {col_expr} AS grupo,
                   COUNT(*) AS cantidad,
                   COALESCE(SUM(c.monto_uyu_est), 0) AS monto_uyu_est_ranking
            {from_sql}
            {where_sql} {extra_clause}
            GROUP BY {col_expr}
            ORDER BY {order_col}
            LIMIT ?
            """,
            params + [lim],
        ).fetchall()

        group_names = [r["grupo"] for r in grp_rows]
        sub_map: dict[str, dict[str, float]] = {g: {} for g in group_names}
        if group_names:
            placeholders = ",".join("?" for _ in group_names)
            sub_where = f"{where_sql} {'AND' if where_sql else 'WHERE'} {col_expr} IN ({placeholders})"
            sub_rows = conn.execute(
                f"""
                SELECT {col_expr} AS grupo,
                       COALESCE(NULLIF(UPPER(TRIM(c.moneda)), ''), 'SIN_MONEDA') AS moneda,
                       COALESCE(SUM(c.monto), 0) AS total_monto
                {from_sql}
                {sub_where}
                GROUP BY {col_expr}, moneda
                """,
                params + group_names,
            ).fetchall()
            for sr in sub_rows:
                sub_map.setdefault(sr["grupo"], {})[sr["moneda"]] = round(float(sr["total_monto"]), 2)

        items = [
            {
                "grupo": r["grupo"],
                "cantidad": int(r["cantidad"]),
                "totales_por_moneda": sub_map.get(r["grupo"], {}),
            }
            for r in grp_rows
        ]
        return {
            "anio": anio_out,
            "fecha_desde": fecha_desde,
            "fecha_mas_reciente": fecha_mas_reciente,
            "agrupar_por": grp,
            "total_coincidentes": total_coincidentes,
            "totales_por_moneda": totales_por_moneda,
            "items": items,
            "nota_monedas": "Los montos están desglosados por moneda original sin mezclar $U con USD ni UI. El orden usa una conversión aproximada solo para ranking.",
            "url_fuente": source_url,
        }

    order_sql = "c.fecha DESC, c.monto_uyu_est DESC" if ordenar_por == "fecha" else "c.monto_uyu_est DESC, c.fecha DESC"
    rows = conn.execute(
        f"""
        SELECT c.ocid, c.fecha, c.estado, c.organismo, c.unidad_compradora, c.tipo_compra,
               c.titulo, c.proveedor, c.rut_proveedor, c.monto, c.moneda, c.url_oficial
        {from_sql}
        {where_sql}
        ORDER BY {order_sql}
        LIMIT ?
        """,
        params + [lim],
    ).fetchall()
    items_out = []
    for r in rows:
        d = dict(r)
        d["rut_proveedor"] = _mask_provider_rut_field(d.get("rut_proveedor"))
        items_out.append(d)
    return {
        "anio": anio_out,
        "fecha_desde": fecha_desde,
        "fecha_mas_reciente": fecha_mas_reciente,
        "total_coincidentes": total_coincidentes,
        "totales_por_moneda": totales_por_moneda,
        "items": items_out,
        "nota_monedas": (
            f"Compras oficiales de ARCE {anio_out} (datos hasta {fecha_mas_reciente}). "
            "Cada compra muestra su moneda, monto y estado originales."
        ),
        "url_fuente": source_url,
    }


def get_recent_compras(conn: sqlite3.Connection, limit: int = 10) -> dict[str, Any]:
    """Return the most recent significant public procurement awards for 'Esta semana en Uruguay'."""
    lim = max(1, min(int(limit or 10), 25))
    max_row = conn.execute("SELECT MAX(fecha) AS f_max FROM compras_estatales").fetchone()
    fecha_max = (max_row["f_max"] or "") if max_row else ""

    rows = conn.execute(
        """
        SELECT ocid, fecha, estado, organismo, unidad_compradora, tipo_compra,
               titulo, proveedor, rut_proveedor, monto, moneda, url_oficial
        FROM compras_estatales
        WHERE LOWER(COALESCE(estado, '')) = 'adjudicada'
          AND monto > 0
          AND fecha >= '2026-12-01'
        ORDER BY fecha DESC, monto_uyu_est DESC
        LIMIT ?
        """,
        (lim,),
    ).fetchall()
    if len(rows) < lim:
        rows = conn.execute(
            """
            SELECT ocid, fecha, estado, organismo, unidad_compradora, tipo_compra,
                   titulo, proveedor, rut_proveedor, monto, moneda, url_oficial
            FROM compras_estatales
            WHERE LOWER(COALESCE(estado, '')) = 'adjudicada'
              AND monto > 0
            ORDER BY fecha DESC, monto_uyu_est DESC
            LIMIT ?
            """,
            (lim,),
        ).fetchall()
    items_out = []
    for r in rows:
        d = dict(r)
        d["rut_proveedor"] = _mask_provider_rut_field(d.get("rut_proveedor"))
        items_out.append(d)
    return {
        "fecha_max": fecha_max,
        "items": items_out,
    }


_SALUD_ALIASES: dict[str, list[str]] = {
    "espanola": ["asociacion espanola", "asesp", "espanola"],
    "asociacion espanola": ["asociacion espanola", "espanola"],
    "medica": ["medica uruguaya", "mucam"],
    "medica uruguaya": ["medica uruguaya", "mucam"],
    "mucam": ["medica uruguaya"],
    "casmu": ["casmu"],
    "asse": ["asse", "administracion de los servicios de salud"],
    "smi": ["smi", "servicio medico integral"],
    "cosem": ["cosem"],
    "universal": ["universal", "sociedad medica universal"],
    "mp": ["medicina personalizada"],
    "britanico": ["hospital britanico", "britanico"],
    "hospital britanico": ["hospital britanico", "britanico"],
    "evangelico": ["hospital evangelico", "evangelico"],
    "circulo": ["circulo catolico"],
    "circulo catolico": ["circulo catolico"],
    "catolico": ["circulo catolico"],
    "cudam": ["cudam"],
    "bluecross": ["blue cross"],
    "summum": ["summum"],
    "seuro": ["seguro americano"],
    "seguro americano": ["seguro americano"],
    "gremca": ["gremca"],
    "casa de galicia": ["casa de galicia"],
    "comepa": ["comepa"],
    "camcel": ["camcel"],
    "crame": ["crame"],
    "comta": ["comta"],
}


def query_salud_prestadores(
    conn: sqlite3.Connection,
    prestadores: list[str] | None = None,
    categoria: str = "all",
    indicador: str | None = None,
    ordenar_por: str | None = None,
    limit: int = 12,
) -> dict[str, Any]:
    """Query MSP 'A tu Servicio' healthcare providers, waiting times, fees, goals, and HR."""
    lim = max(1, min(int(limit or 12), 50))
    cat = (categoria or "all").strip().lower()
    ind_clean = _norm_text(indicador or "")
    prest_list = [p.strip() for p in (prestadores or []) if p and p.strip()]

    # Match requested providers by colloquial alias / normalized substring
    matched_ids: list[str] = []
    if prest_list:
        all_provs = conn.execute("SELECT id_institucion, nombre, nombre_completo FROM salud_prestadores").fetchall()
        for raw_p in prest_list:
            pn = _norm_text(raw_p)
            terms = _SALUD_ALIASES.get(pn, [pn])
            for pr in all_provs:
                hay = _norm_text(f"{pr['nombre']} {pr['nombre_completo'] or ''}")
                if any(t in hay for t in terms) and pr["id_institucion"] not in matched_ids:
                    matched_ids.append(pr["id_institucion"])

    # Ranking mode: specific indicator across all providers
    if ind_clean and not matched_ids:
        cat_clause = "AND i.categoria = ?" if cat in ("espera", "tasas", "metas", "rrhh") else ""
        ind_params: list[Any] = [f"%{ind_clean}%", f"%{ind_clean}%"]
        if cat_clause:
            ind_params.append(cat)
        order_dir = "DESC" if (ordenar_por or "").lower().endswith("desc") else "ASC"
        rows = conn.execute(
            f"""
            SELECT i.id_institucion, p.nombre AS prestador, p.total_usuarios,
                   i.categoria, i.indicador, i.etiqueta, i.valor, i.unidad, i.anio, i.periodo
            FROM salud_indicadores i
            JOIN salud_prestadores p ON p.id_institucion = i.id_institucion
            WHERE (NORM(i.etiqueta) LIKE ? OR NORM(i.indicador) LIKE ?)
              {cat_clause}
              AND i.valor IS NOT NULL AND i.valor >= 0
            ORDER BY i.valor {order_dir}
            LIMIT ?
            """,
            ind_params + [lim],
        ).fetchall()
        return {
            "modo": "ranking_indicador",
            "indicador_buscado": indicador,
            "categoria": cat,
            "orden": "mayor_a_menor" if order_dir == "DESC" else "menor_a_mayor",
            "items": [dict(r) for r in rows],
            "url_fuente": "https://catalogodatos.gub.uy/dataset/msp-a-tu-servicio",
        }

    # Provider list / comparison mode
    if matched_ids:
        placeholders = ",".join("?" for _ in matched_ids)
        provs = conn.execute(
            f"""
            SELECT id_institucion, nombre, nombre_completo, tipo, web,
                   usuarios_fonasa, usuarios_no_fonasa, total_usuarios,
                   anio_datos, periodo_datos, vias_asignacion, recordatorio_cita, url_fuente
            FROM salud_prestadores
            WHERE id_institucion IN ({placeholders})
            ORDER BY total_usuarios DESC
            LIMIT ?
            """,
            matched_ids + [lim],
        ).fetchall()
    else:
        provs = conn.execute(
            """
            SELECT id_institucion, nombre, nombre_completo, tipo, web,
                   usuarios_fonasa, usuarios_no_fonasa, total_usuarios,
                   anio_datos, periodo_datos, vias_asignacion, recordatorio_cita, url_fuente
            FROM salud_prestadores
            ORDER BY total_usuarios DESC
            LIMIT ?
            """,
            [lim],
        ).fetchall()

    results: list[dict[str, Any]] = []
    for pr in provs:
        pid = pr["id_institucion"]
        ind_clauses = ["id_institucion = ?"]
        ind_params2: list[Any] = [pid]
        if cat in ("espera", "tasas", "metas", "rrhh"):
            ind_clauses.append("categoria = ?")
            ind_params2.append(cat)
        if ind_clean:
            ind_clauses.append("(NORM(etiqueta) LIKE ? OR NORM(indicador) LIKE ?)")
            ind_params2.extend([f"%{ind_clean}%", f"%{ind_clean}%"])
        ind_rows = conn.execute(
            f"""
            SELECT categoria, indicador, etiqueta, valor, valor_texto, unidad, anio, periodo
            FROM salud_indicadores
            WHERE {' AND '.join(ind_clauses)}
            ORDER BY categoria ASC, id ASC
            """,
            ind_params2,
        ).fetchall()
        grouped: dict[str, list[dict[str, Any]]] = {}
        for ir in ind_rows:
            grouped.setdefault(ir["categoria"], []).append(
                {
                    "indicador": ir["indicador"],
                    "etiqueta": ir["etiqueta"],
                    "valor": ir["valor"],
                    "unidad": ir["unidad"],
                    "anio": ir["anio"],
                    "periodo": ir["periodo"],
                }
            )
        entry = dict(pr)
        entry["indicadores"] = grouped
        results.append(entry)

    return {
        "modo": "comparacion" if matched_ids else "listado_prestadores",
        "total": len(results),
        "prestadores": results,
        "url_fuente": "https://catalogodatos.gub.uy/dataset/msp-a-tu-servicio",
    }


def search_jutep(
    conn: sqlite3.Connection,
    query: str = "",
    organismo: str = "",
    anio: int | None = None,
    tipo: str = "todos",
    limit: int = 12,
) -> dict[str, Any]:
    """Search JUTEP sworn asset declarations (with PDF URLs) and non-compliant officials/candidates."""
    from entity_ids import is_ci_query

    lim = max(1, min(int(limit or 12), 25))
    q_clean = (query or "").strip()
    org_clean = (organismo or "").strip()
    t_norm = (tipo or "todos").strip().lower()

    if q_clean and is_ci_query(q_clean):
        return {
            "blocked_privacy": True,
            "aviso": "Por protección de datos personales (Ley 18.331) no se permiten búsquedas por Cédula de Identidad.",
            "total_declaraciones_indice": 0,
            "total_omisos_indice": 0,
            "declaraciones": [],
            "omisos": [],
            "url_fuente": "https://www.gub.uy/junta-transparencia-etica-publica/politicas-y-gestion/publicacion-declaraciones-juradas-bienes-ingresos",
        }

    declaraciones: list[dict[str, Any]] = []
    omisos: list[dict[str, Any]] = []
    total_dec = int(conn.execute("SELECT COUNT(*) FROM jutep_declaraciones").fetchone()[0])
    total_om = int(conn.execute("SELECT COUNT(*) FROM jutep_omisos").fetchone()[0])

    if t_norm in ("todos", "declaraciones", "ddjj", ""):
        clauses: list[str] = []
        params: list[Any] = []
        join_fts = False
        if q_clean:
            fts_expr = _safe_fts_expr(q_clean)
            if fts_expr:
                join_fts = True
                clauses.append("jutep_declaraciones_fts MATCH ?")
                params.append(fts_expr)
            else:
                like = f"%{_norm_text(q_clean)}%"
                clauses.append("NORM(COALESCE(d.nombre,'') || ' ' || COALESCE(d.cargo,'') || ' ' || COALESCE(d.organismo,'')) LIKE ?")
                params.append(like)
        if org_clean:
            clauses.append("NORM(COALESCE(d.organismo,'') || ' ' || COALESCE(d.categoria,'') || ' ' || COALESCE(d.titulo_pagina,'')) LIKE ?")
            params.append(f"%{_norm_text(org_clean)}%")
        if anio:
            clauses.append("d.anio = ?")
            params.append(int(anio))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        from_sql = (
            "FROM jutep_declaraciones_fts f JOIN jutep_declaraciones d ON d.id = f.rowid"
            if join_fts
            else "FROM jutep_declaraciones d"
        )
        try:
            rows = conn.execute(
                f"""
                SELECT d.id, d.nombre, d.cargo, d.organismo, d.categoria, d.anio,
                       d.tipo_declaracion, d.titulo_pagina, d.url_pagina, d.url_pdf
                {from_sql}
                {where_sql}
                ORDER BY COALESCE(d.anio, 0) DESC, d.nombre ASC
                LIMIT ?
                """,
                params + [lim],
            ).fetchall()
            declaraciones = [dict(r) for r in rows]
        except sqlite3.OperationalError:
            declaraciones = []

        # Fallback substring search if FTS returned 0 rows for a partial name
        if not declaraciones and q_clean and join_fts:
            like = f"%{_norm_text(q_clean)}%"
            fb_clauses = ["NORM(COALESCE(d.nombre,'') || ' ' || COALESCE(d.cargo,'') || ' ' || COALESCE(d.organismo,'') || ' ' || COALESCE(d.titulo_pagina,'')) LIKE ?"]
            fb_params: list[Any] = [like]
            if org_clean:
                fb_clauses.append("NORM(COALESCE(d.organismo,'') || ' ' || COALESCE(d.categoria,'')) LIKE ?")
                fb_params.append(f"%{_norm_text(org_clean)}%")
            if anio:
                fb_clauses.append("d.anio = ?")
                fb_params.append(int(anio))
            rows = conn.execute(
                f"""
                SELECT d.id, d.nombre, d.cargo, d.organismo, d.categoria, d.anio,
                       d.tipo_declaracion, d.titulo_pagina, d.url_pagina, d.url_pdf
                FROM jutep_declaraciones d
                WHERE {' AND '.join(fb_clauses)}
                ORDER BY COALESCE(d.anio, 0) DESC, d.nombre ASC
                LIMIT ?
                """,
                fb_params + [lim],
            ).fetchall()
            declaraciones = [dict(r) for r in rows]

        # Surname / longest-token fallback (e.g. "Víctor Aldaya" -> "Aldaya 2025 Diputado.pdf")
        approx_apellido = False
        if not declaraciones and q_clean and len(q_clean.split()) >= 2:
            toks = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{4,}", q_clean)
            if toks:
                cand_toks = [toks[-1]]
                longest = max(toks, key=len)
                if _norm_text(longest) != _norm_text(cand_toks[0]):
                    cand_toks.append(longest)
                for tok in cand_toks:
                    fb_clauses = ["NORM(COALESCE(d.nombre,'') || ' ' || COALESCE(d.cargo,'') || ' ' || COALESCE(d.organismo,'') || ' ' || COALESCE(d.titulo_pagina,'') || ' ' || COALESCE(d.url_pdf,'')) LIKE ?"]
                    fb_params = [f"%{_norm_text(tok)}%"]
                    if org_clean:
                        fb_clauses.append("NORM(COALESCE(d.organismo,'') || ' ' || COALESCE(d.categoria,'')) LIKE ?")
                        fb_params.append(f"%{_norm_text(org_clean)}%")
                    if anio:
                        fb_clauses.append("d.anio = ?")
                        fb_params.append(int(anio))
                    rows = conn.execute(
                        f"""
                        SELECT d.id, d.nombre, d.cargo, d.organismo, d.categoria, d.anio,
                               d.tipo_declaracion, d.titulo_pagina, d.url_pagina, d.url_pdf
                        FROM jutep_declaraciones d
                        WHERE {' AND '.join(fb_clauses)}
                        ORDER BY COALESCE(d.anio, 0) DESC, d.nombre ASC
                        LIMIT ?
                        """,
                        fb_params + [lim],
                    ).fetchall()
                    if rows:
                        declaraciones = [dict(r) for r in rows]
                        approx_apellido = True
                        break
    else:
        approx_apellido = False

    if t_norm in ("todos", "omisos", "candidatos", ""):
        om_clauses: list[str] = []
        om_params: list[Any] = []
        if t_norm == "omisos":
            om_clauses.append("tipo_lista = 'funcionario_omiso'")
        elif t_norm == "candidatos":
            om_clauses.append("tipo_lista = 'candidato_incumplimiento'")
        if q_clean:
            om_clauses.append("NORM(COALESCE(nombre,'') || ' ' || COALESCE(organismo_o_partido,'') || ' ' || COALESCE(cargo_o_departamento,'')) LIKE ?")
            om_params.append(f"%{_norm_text(q_clean)}%")
        if org_clean:
            om_clauses.append("NORM(COALESCE(organismo_o_partido,'')) LIKE ?")
            om_params.append(f"%{_norm_text(org_clean)}%")
        om_where = f"WHERE {' AND '.join(om_clauses)}" if om_clauses else ""
        om_rows = conn.execute(
            f"""
            SELECT tipo_lista, nombre, apellido, organismo_o_partido, cargo_o_departamento, anio, fecha_omision, detalle, ci_masked, url_fuente
            FROM jutep_omisos
            {om_where}
            ORDER BY id ASC
            LIMIT ?
            """,
            om_params + [lim],
        ).fetchall()
        omisos = [dict(r) for r in om_rows]

    out = {
        "total_declaraciones_indice": total_dec,
        "total_omisos_indice": total_om,
        "declaraciones": declaraciones,
        "omisos": omisos,
        "url_fuente": "https://www.gub.uy/junta-transparencia-etica-publica/politicas-y-gestion/publicacion-declaraciones-juradas-bienes-ingresos",
    }
    if approx_apellido:
        out["busqueda_aproximada_apellido"] = True
    return out

