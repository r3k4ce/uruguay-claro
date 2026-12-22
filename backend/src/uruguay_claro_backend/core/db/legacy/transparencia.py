"""Legacy ARCE procurement, MSP health, and JUTEP SQLite queries with C.I. privacy guards."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from uruguay_claro_backend.core.db.connection import row_float, row_int, row_str, row_to_dict
from uruguay_claro_backend.core.db.text_utils import expand_uy_filter_variants, safe_fts_expr
from uruguay_claro_backend.core.entity_ids import classify_provider_id, is_ci_query, norm_text

_ARCE_SOURCE_URL = "https://data.open-contracting.org/es/publication/43"
_SALUD_SOURCE_URL = "https://catalogodatos.gub.uy/dataset/msp-a-tu-servicio"
_JUTEP_SOURCE_URL = (
    "https://www.gub.uy/junta-transparencia-etica-publica/"
    "politicas-y-gestion/publicacion-declaraciones-juradas-bienes-ingresos"
)
_CI_PRIVACY_MSG = (
    "Por protección de datos personales (Ley 18.331) no se permiten búsquedas "
    "por Cédula de Identidad."
)
_WORD_4_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{4,}")
_COMPRAS_GROUPS: dict[str, str] = {
    "organismo": "c.organismo",
    "proveedor": "c.proveedor",
    "tipo_compra": "c.tipo_compra",
    "moneda": "c.moneda",
}
_SALUD_CATS: frozenset[str] = frozenset({"espera", "tasas", "metas", "rrhh"})
_SALUD_ALIASES: dict[str, tuple[str, ...]] = {
    "espanola": ("asociacion espanola", "asesp", "espanola"),
    "asociacion espanola": ("asociacion espanola", "espanola"),
    "medica": ("medica uruguaya", "mucam"),
    "medica uruguaya": ("medica uruguaya", "mucam"),
    "mucam": ("medica uruguaya",),
    "casmu": ("casmu",),
    "asse": ("asse", "administracion de los servicios de salud"),
    "smi": ("smi", "servicio medico integral"),
    "cosem": ("cosem",),
    "universal": ("universal", "sociedad medica universal"),
    "mp": ("medicina personalizada",),
    "britanico": ("hospital britanico", "britanico"),
    "hospital britanico": ("hospital britanico", "britanico"),
    "evangelico": ("hospital evangelico", "evangelico"),
    "circulo": ("circulo catolico",),
    "circulo catolico": ("circulo catolico",),
    "catolico": ("circulo catolico",),
    "cudam": ("cudam",),
    "bluecross": ("blue cross",),
    "summum": ("summum",),
    "seuro": ("seguro americano",),
    "seguro americano": ("seguro americano",),
    "gremca": ("gremca",),
    "casa de galicia": ("casa de galicia",),
    "comepa": ("comepa",),
    "camcel": ("camcel",),
    "crame": ("crame",),
    "comta": ("comta",),
}


@dataclass(frozen=True)
class ComprasQuery:
    """Parameters for ``query_compras_estatales``."""

    query: str | None = None
    organismo: str | None = None
    proveedor: str | None = None
    tipo_compra: str | None = None
    agrupar_por: str | None = None
    ordenar_por: str = "monto"
    anio: int | None = None
    estado: str | None = None
    limit: int = 12


@dataclass(frozen=True)
class SaludQuery:
    """Parameters for ``query_salud_prestadores``."""

    prestadores: list[str] | None = None
    categoria: str = "all"
    indicador: str | None = None
    ordenar_por: str | None = None
    limit: int = 12


@dataclass(frozen=True)
class JutepSearchFilter:
    """Parameters for ``search_jutep``."""

    query: str = ""
    organismo: str = ""
    anio: int | None = None
    tipo: str = "todos"
    limit: int = 12


def _mask_provider_rut(raw_val: object) -> str:
    s = str(raw_val or "").strip()
    if not s:
        return ""
    info = classify_provider_id(s)
    if info["id_tipo"] == "CI_UY":
        return info["id_masked"]
    return s


def _compras_where(cfg: ComprasQuery) -> tuple[str, str, list[object]]:
    clauses: list[str] = []
    params: list[object] = []
    join_fts = False

    if cfg.anio:
        clauses.append("c.anio = ?")
        params.append(int(cfg.anio))
    estado_clean = (cfg.estado or "").strip().lower()
    if estado_clean in ("adjudicada", "vigente"):
        clauses.append("LOWER(COALESCE(c.estado, '')) = ?")
        params.append(estado_clean)
    if cfg.query and cfg.query.strip():
        q_clean = cfg.query.strip()
        fts_expr = safe_fts_expr(q_clean)
        if fts_expr:
            join_fts = True
            clauses.append("compras_fts MATCH ?")
            params.append(fts_expr)
        else:
            clauses.append(
                "NORM(COALESCE(c.titulo,'') || ' ' || COALESCE(c.organismo,'') || ' ' || "
                "COALESCE(c.proveedor,'')) LIKE ?"
            )
            params.append(f"%{norm_text(q_clean)}%")
    if cfg.organismo and cfg.organismo.strip():
        variants = expand_uy_filter_variants(cfg.organismo.strip(), max_variants=4)
        ors = " OR ".join(
            "NORM(COALESCE(c.organismo,'') || ' ' || COALESCE(c.unidad_compradora,'')) LIKE ?"
            for _ in variants
        )
        clauses.append(f"({ors})")
        params.extend(f"%{v}%" for v in variants)
    if cfg.proveedor and cfg.proveedor.strip():
        clauses.append(
            "NORM(COALESCE(c.proveedor,'') || ' ' || COALESCE(c.rut_proveedor,'')) LIKE ?"
        )
        params.append(f"%{norm_text(cfg.proveedor.strip())}%")
    if cfg.tipo_compra and cfg.tipo_compra.strip():
        clauses.append("NORM(COALESCE(c.tipo_compra,'')) LIKE ?")
        params.append(f"%{norm_text(cfg.tipo_compra.strip())}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    from_sql = (
        "FROM compras_fts f JOIN compras_estatales c ON c.id = f.rowid"
        if join_fts
        else "FROM compras_estatales c"
    )
    return from_sql, where_sql, params


@dataclass(frozen=True)
class _ComprasSqlParts:
    from_sql: str
    where_sql: str
    params: list[object]


def _compras_grouped_items(
    conn: sqlite3.Connection,
    sql_parts: _ComprasSqlParts,
    *,
    col_expr: str,
    ordenar_por: str,
    limit: int,
) -> list[dict[str, object]]:
    from_sql = sql_parts.from_sql
    where_sql = sql_parts.where_sql
    params = sql_parts.params
    extra = f"AND TRIM(COALESCE({col_expr}, '')) <> ''"
    if not where_sql:
        extra = f"WHERE TRIM(COALESCE({col_expr}, '')) <> ''"
    order_col = "COUNT(*) DESC" if ordenar_por == "cantidad" else "SUM(c.monto_uyu_est) DESC"
    grp_rows = conn.execute(
        f"SELECT {col_expr} AS grupo, COUNT(*) AS cantidad,"
        f" COALESCE(SUM(c.monto_uyu_est), 0) AS monto_uyu_est_ranking"
        f" {from_sql} {where_sql} {extra} GROUP BY {col_expr} ORDER BY {order_col} LIMIT ?",
        [*params, limit],
    ).fetchall()

    group_names = [row_str(r, "grupo") for r in grp_rows]
    sub_map: dict[str, dict[str, float]] = {g: {} for g in group_names}
    if group_names:
        placeholders = ",".join("?" for _ in group_names)
        sep = "AND" if where_sql else "WHERE"
        sub_rows = conn.execute(
            f"SELECT {col_expr} AS grupo,"
            " COALESCE(NULLIF(UPPER(TRIM(c.moneda)), ''), 'SIN_MONEDA') AS moneda,"
            f" COALESCE(SUM(c.monto), 0) AS total_monto"
            f" {from_sql} {where_sql} {sep} {col_expr} IN ({placeholders})"
            f" GROUP BY {col_expr}, moneda",
            [*params, *group_names],
        ).fetchall()
        for sr in sub_rows:
            g = row_str(sr, "grupo")
            sub_map.setdefault(g, {})[row_str(sr, "moneda")] = round(
                row_float(sr, "total_monto"),
                2,
            )

    return [
        {
            "grupo": row_str(r, "grupo"),
            "cantidad": row_int(r, "cantidad"),
            "totales_por_moneda": sub_map.get(row_str(r, "grupo"), {}),
        }
        for r in grp_rows
    ]


def query_compras_estatales(
    conn: sqlite3.Connection,
    params: ComprasQuery | None = None,
) -> dict[str, object]:
    """Query ARCE procurement awards keeping currencies strictly separate and masking C.I."""
    cfg = params or ComprasQuery()
    lim = max(1, min(int(cfg.limit or 12), 25))
    q_clean = (cfg.query or "").strip()
    prov_clean = (cfg.proveedor or "").strip()

    if is_ci_query(q_clean) or is_ci_query(prov_clean):
        return {
            "anio": int(cfg.anio) if cfg.anio else 2026,
            "fecha_desde": "",
            "fecha_mas_reciente": "",
            "total_coincidentes": 0,
            "totales_por_moneda": {},
            "items": [],
            "blocked_privacy": True,
            "aviso": _CI_PRIVACY_MSG,
            "url_fuente": _ARCE_SOURCE_URL,
        }

    bounds = conn.execute(
        "SELECT MIN(fecha) AS f_min, MAX(fecha) AS f_max, MAX(anio) AS a_max FROM compras_estatales"
    ).fetchone()
    fecha_desde = row_str(bounds, "f_min") if bounds else ""
    fecha_mas_reciente = row_str(bounds, "f_max") if bounds else ""
    anio_def = row_int(bounds, "a_max", 2026) if bounds else 2026
    anio_out = int(cfg.anio) if cfg.anio else anio_def

    from_sql, where_sql, sql_params = _compras_where(cfg)
    try:
        tot_row = conn.execute(
            f"SELECT COUNT(*) AS cnt {from_sql} {where_sql}",
            sql_params,
        ).fetchone()
        total_coincidentes = row_int(tot_row, "cnt") if tot_row else 0
    except sqlite3.OperationalError:
        return {
            "anio": anio_out,
            "fecha_desde": fecha_desde,
            "fecha_mas_reciente": fecha_mas_reciente,
            "total_coincidentes": 0,
            "totales_por_moneda": {},
            "items": [],
            "url_fuente": _ARCE_SOURCE_URL,
        }

    curr_rows = conn.execute(
        "SELECT COALESCE(NULLIF(UPPER(TRIM(c.moneda)), ''), 'SIN_MONEDA') AS moneda,"
        " COUNT(*) AS cantidad, COALESCE(SUM(c.monto), 0) AS total_monto"
        f" {from_sql} {where_sql} GROUP BY moneda ORDER BY COUNT(*) DESC LIMIT 8",
        sql_params,
    ).fetchall()
    totales_por_moneda = {
        row_str(r, "moneda"): {
            "cantidad": row_int(r, "cantidad"),
            "total": round(row_float(r, "total_monto"), 2),
        }
        for r in curr_rows
    }

    grp = (cfg.agrupar_por or "").strip().lower()
    if grp in _COMPRAS_GROUPS:
        return {
            "anio": anio_out,
            "fecha_desde": fecha_desde,
            "fecha_mas_reciente": fecha_mas_reciente,
            "agrupar_por": grp,
            "total_coincidentes": total_coincidentes,
            "totales_por_moneda": totales_por_moneda,
            "items": _compras_grouped_items(
                conn,
                _ComprasSqlParts(from_sql, where_sql, sql_params),
                col_expr=_COMPRAS_GROUPS[grp],
                ordenar_por=cfg.ordenar_por,
                limit=lim,
            ),
            "nota_monedas": (
                "Los montos están desglosados por moneda original sin mezclar $U con USD ni UI. "
                "El orden usa una conversión aproximada solo para ranking."
            ),
            "url_fuente": _ARCE_SOURCE_URL,
        }

    order_sql = (
        "c.fecha DESC, c.monto_uyu_est DESC"
        if cfg.ordenar_por == "fecha"
        else "c.monto_uyu_est DESC, c.fecha DESC"
    )
    rows = conn.execute(
        "SELECT c.ocid, c.fecha, c.estado, c.organismo, c.unidad_compradora, c.tipo_compra,"
        " c.titulo, c.proveedor, c.rut_proveedor, c.monto, c.moneda, c.url_oficial"
        f" {from_sql} {where_sql} ORDER BY {order_sql} LIMIT ?",
        [*sql_params, lim],
    ).fetchall()
    items_out: list[dict[str, object]] = []
    for r in rows:
        d = row_to_dict(r)
        d["rut_proveedor"] = _mask_provider_rut(d.get("rut_proveedor"))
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
        "url_fuente": _ARCE_SOURCE_URL,
    }


def get_recent_compras(conn: sqlite3.Connection, limit: int = 10) -> dict[str, object]:
    """Return the most recent significant public procurement awards."""
    lim = max(1, min(int(limit or 10), 25))
    max_row = conn.execute("SELECT MAX(fecha) AS f_max FROM compras_estatales").fetchone()
    fecha_max = row_str(max_row, "f_max") if max_row else ""

    rows = conn.execute(
        "SELECT ocid, fecha, estado, organismo, unidad_compradora, tipo_compra,"
        " titulo, proveedor, rut_proveedor, monto, moneda, url_oficial"
        " FROM compras_estatales"
        " WHERE LOWER(COALESCE(estado, '')) = 'adjudicada'"
        " AND monto > 0 AND fecha >= '2026-12-01'"
        " ORDER BY fecha DESC, monto_uyu_est DESC LIMIT ?",
        (lim,),
    ).fetchall()
    if len(rows) < lim:
        rows = conn.execute(
            "SELECT ocid, fecha, estado, organismo, unidad_compradora, tipo_compra,"
            " titulo, proveedor, rut_proveedor, monto, moneda, url_oficial"
            " FROM compras_estatales"
            " WHERE LOWER(COALESCE(estado, '')) = 'adjudicada' AND monto > 0"
            " ORDER BY fecha DESC, monto_uyu_est DESC LIMIT ?",
            (lim,),
        ).fetchall()

    items_out: list[dict[str, object]] = []
    for r in rows:
        d = row_to_dict(r)
        d["rut_proveedor"] = _mask_provider_rut(d.get("rut_proveedor"))
        items_out.append(d)
    return {"fecha_max": fecha_max, "items": items_out}


def _match_salud_ids(conn: sqlite3.Connection, prestadores: list[str] | None) -> list[str]:
    clean_list = [p.strip() for p in (prestadores or []) if p and p.strip()]
    if not clean_list:
        return []
    all_provs = conn.execute(
        "SELECT id_institucion, nombre, nombre_completo FROM salud_prestadores"
    ).fetchall()
    matched: list[str] = []
    for raw_p in clean_list:
        pn = norm_text(raw_p)
        terms = _SALUD_ALIASES.get(pn, (pn,))
        for pr in all_provs:
            hay = norm_text(f"{row_str(pr, 'nombre')} {row_str(pr, 'nombre_completo')}")
            pid = row_str(pr, "id_institucion")
            if any(t in hay for t in terms) and pid not in matched:
                matched.append(pid)
    return matched


def _salud_ranking(
    conn: sqlite3.Connection,
    cfg: SaludQuery,
    ind_clean: str,
    cat: str,
    limit: int,
) -> dict[str, object]:
    cat_clause = "AND i.categoria = ?" if cat in _SALUD_CATS else ""
    ind_params: list[object] = [f"%{ind_clean}%", f"%{ind_clean}%"]
    if cat_clause:
        ind_params.append(cat)
    order_dir = "DESC" if (cfg.ordenar_por or "").lower().endswith("desc") else "ASC"
    rows = conn.execute(
        "SELECT i.id_institucion, p.nombre AS prestador, p.total_usuarios,"
        " i.categoria, i.indicador, i.etiqueta, i.valor, i.unidad, i.anio, i.periodo"
        " FROM salud_indicadores i"
        " JOIN salud_prestadores p ON p.id_institucion = i.id_institucion"
        f" WHERE (NORM(i.etiqueta) LIKE ? OR NORM(i.indicador) LIKE ?) {cat_clause}"
        " AND i.valor IS NOT NULL AND i.valor >= 0"
        f" ORDER BY i.valor {order_dir} LIMIT ?",
        [*ind_params, limit],
    ).fetchall()
    return {
        "modo": "ranking_indicador",
        "indicador_buscado": cfg.indicador,
        "categoria": cat,
        "orden": "mayor_a_menor" if order_dir == "DESC" else "menor_a_mayor",
        "items": [row_to_dict(r) for r in rows],
        "url_fuente": _SALUD_SOURCE_URL,
    }


def query_salud_prestadores(
    conn: sqlite3.Connection,
    params: SaludQuery | None = None,
) -> dict[str, object]:
    """Query MSP 'A tu Servicio' healthcare providers and indicators."""
    cfg = params or SaludQuery()
    lim = max(1, min(int(cfg.limit or 12), 50))
    cat = cfg.categoria.strip().lower()
    ind_clean = norm_text(cfg.indicador or "")
    matched_ids = _match_salud_ids(conn, cfg.prestadores)

    if ind_clean and not matched_ids:
        return _salud_ranking(conn, cfg, ind_clean, cat, lim)

    cols = (
        "id_institucion, nombre, nombre_completo, tipo, web,"
        " usuarios_fonasa, usuarios_no_fonasa, total_usuarios,"
        " anio_datos, periodo_datos, vias_asignacion, recordatorio_cita, url_fuente"
    )
    if matched_ids:
        placeholders = ",".join("?" for _ in matched_ids)
        provs = conn.execute(
            f"SELECT {cols} FROM salud_prestadores"
            f" WHERE id_institucion IN ({placeholders})"
            " ORDER BY total_usuarios DESC LIMIT ?",
            [*matched_ids, lim],
        ).fetchall()
    else:
        provs = conn.execute(
            f"SELECT {cols} FROM salud_prestadores ORDER BY total_usuarios DESC LIMIT ?",
            (lim,),
        ).fetchall()

    results: list[dict[str, object]] = []
    for pr in provs:
        pid = row_str(pr, "id_institucion")
        ind_clauses = ["id_institucion = ?"]
        ind_params: list[object] = [pid]
        if cat in _SALUD_CATS:
            ind_clauses.append("categoria = ?")
            ind_params.append(cat)
        if ind_clean:
            ind_clauses.append("(NORM(etiqueta) LIKE ? OR NORM(indicador) LIKE ?)")
            ind_params.extend([f"%{ind_clean}%", f"%{ind_clean}%"])
        ind_rows = conn.execute(
            "SELECT categoria, indicador, etiqueta, valor, valor_texto, unidad, anio, periodo"
            f" FROM salud_indicadores WHERE {' AND '.join(ind_clauses)}"
            " ORDER BY categoria ASC, id ASC",
            ind_params,
        ).fetchall()
        grouped: dict[str, list[dict[str, object]]] = {}
        for ir in ind_rows:
            grouped.setdefault(row_str(ir, "categoria"), []).append(
                {
                    "indicador": ir["indicador"],
                    "etiqueta": ir["etiqueta"],
                    "valor": ir["valor"],
                    "unidad": ir["unidad"],
                    "anio": ir["anio"],
                    "periodo": ir["periodo"],
                }
            )
        entry = row_to_dict(pr)
        entry["indicadores"] = grouped
        results.append(entry)

    return {
        "modo": "comparacion" if matched_ids else "listado_prestadores",
        "total": len(results),
        "prestadores": results,
        "url_fuente": _SALUD_SOURCE_URL,
    }


def _jutep_like_declaraciones(
    conn: sqlite3.Connection,
    needle: str,
    cfg: JutepSearchFilter,
    *,
    include_pdf: bool,
    limit: int,
) -> list[dict[str, object]]:
    pdf_expr = " || ' ' || COALESCE(d.url_pdf,'')" if include_pdf else ""
    clauses = [
        "NORM(COALESCE(d.nombre,'') || ' ' || COALESCE(d.cargo,'') || ' ' || "
        f"COALESCE(d.organismo,'') || ' ' || COALESCE(d.titulo_pagina,''){pdf_expr}) LIKE ?"
    ]
    params: list[object] = [f"%{norm_text(needle)}%"]
    if cfg.organismo.strip():
        clauses.append("NORM(COALESCE(d.organismo,'') || ' ' || COALESCE(d.categoria,'')) LIKE ?")
        params.append(f"%{norm_text(cfg.organismo.strip())}%")
    if cfg.anio:
        clauses.append("d.anio = ?")
        params.append(int(cfg.anio))
    rows = conn.execute(
        "SELECT d.id, d.nombre, d.cargo, d.organismo, d.categoria, d.anio,"
        " d.tipo_declaracion, d.titulo_pagina, d.url_pagina, d.url_pdf"
        f" FROM jutep_declaraciones d WHERE {' AND '.join(clauses)}"
        " ORDER BY COALESCE(d.anio, 0) DESC, d.nombre ASC LIMIT ?",
        [*params, limit],
    ).fetchall()
    return [row_to_dict(r) for r in rows]


def _jutep_fts_candidates(
    conn: sqlite3.Connection,
    cfg: JutepSearchFilter,
) -> tuple[str, str, list[object], bool]:
    q_clean = cfg.query.strip()
    org_clean = cfg.organismo.strip()
    clauses: list[str] = []
    params: list[object] = []
    join_fts = False

    if q_clean:
        fts_expr = safe_fts_expr(q_clean)
        if fts_expr:
            join_fts = True
            clauses.append("jutep_declaraciones_fts MATCH ?")
            params.append(fts_expr)
        else:
            clauses.append(
                "NORM(COALESCE(d.nombre,'') || ' ' || COALESCE(d.cargo,'') || ' ' || "
                "COALESCE(d.organismo,'')) LIKE ?"
            )
            params.append(f"%{norm_text(q_clean)}%")
    if org_clean:
        clauses.append(
            "NORM(COALESCE(d.organismo,'') || ' ' || COALESCE(d.categoria,'') || ' ' || "
            "COALESCE(d.titulo_pagina,'')) LIKE ?"
        )
        params.append(f"%{norm_text(org_clean)}%")
    if cfg.anio:
        clauses.append("d.anio = ?")
        params.append(int(cfg.anio))

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    from_sql = (
        "FROM jutep_declaraciones_fts f JOIN jutep_declaraciones d ON d.id = f.rowid"
        if join_fts
        else "FROM jutep_declaraciones d"
    )
    return from_sql, where_sql, params, join_fts


def _jutep_surname_fallback(
    conn: sqlite3.Connection,
    q_clean: str,
    cfg: JutepSearchFilter,
    limit: int,
) -> list[dict[str, object]]:
    if len(q_clean.split()) < 2:
        return []
    toks = _WORD_4_RE.findall(q_clean)
    if not toks:
        return []
    cand_toks = [toks[-1]]
    longest = max(toks, key=len)
    if norm_text(longest) != norm_text(cand_toks[0]):
        cand_toks.append(longest)
    for tok in cand_toks:
        found = _jutep_like_declaraciones(conn, tok, cfg, include_pdf=True, limit=limit)
        if found:
            return found
    return []


def _search_jutep_declaraciones(
    conn: sqlite3.Connection,
    cfg: JutepSearchFilter,
    limit: int,
) -> tuple[list[dict[str, object]], bool]:
    q_clean = cfg.query.strip()
    from_sql, where_sql, params, join_fts = _jutep_fts_candidates(conn, cfg)
    try:
        rows = conn.execute(
            "SELECT d.id, d.nombre, d.cargo, d.organismo, d.categoria, d.anio,"
            " d.tipo_declaracion, d.titulo_pagina, d.url_pagina, d.url_pdf"
            f" {from_sql} {where_sql}"
            " ORDER BY COALESCE(d.anio, 0) DESC, d.nombre ASC LIMIT ?",
            [*params, limit],
        ).fetchall()
        declaraciones = [row_to_dict(r) for r in rows]
    except sqlite3.OperationalError:
        declaraciones = []

    if not declaraciones and q_clean and join_fts:
        declaraciones = _jutep_like_declaraciones(
            conn,
            q_clean,
            cfg,
            include_pdf=False,
            limit=limit,
        )

    if not declaraciones and q_clean:
        found = _jutep_surname_fallback(conn, q_clean, cfg, limit)
        if found:
            return found, True
    return declaraciones, False


def _search_jutep_omisos(
    conn: sqlite3.Connection,
    cfg: JutepSearchFilter,
    t_norm: str,
    limit: int,
) -> list[dict[str, object]]:
    clauses: list[str] = []
    params: list[object] = []
    if t_norm == "omisos":
        clauses.append("tipo_lista = 'funcionario_omiso'")
    elif t_norm == "candidatos":
        clauses.append("tipo_lista = 'candidato_incumplimiento'")
    if cfg.query.strip():
        clauses.append(
            "NORM(COALESCE(nombre,'') || ' ' || COALESCE(organismo_o_partido,'') || ' ' || "
            "COALESCE(cargo_o_departamento,'')) LIKE ?"
        )
        params.append(f"%{norm_text(cfg.query.strip())}%")
    if cfg.organismo.strip():
        clauses.append("NORM(COALESCE(organismo_o_partido,'')) LIKE ?")
        params.append(f"%{norm_text(cfg.organismo.strip())}%")
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        "SELECT tipo_lista, nombre, apellido, organismo_o_partido, cargo_o_departamento,"
        " anio, fecha_omision, detalle, ci_masked, url_fuente"
        f" FROM jutep_omisos {where_sql} ORDER BY id ASC LIMIT ?",
        [*params, limit],
    ).fetchall()
    return [row_to_dict(r) for r in rows]


def search_jutep(
    conn: sqlite3.Connection,
    params: JutepSearchFilter | None = None,
) -> dict[str, object]:
    """Search JUTEP sworn asset declarations and non-compliant officials/candidates."""
    cfg = params or JutepSearchFilter()
    lim = max(1, min(int(cfg.limit or 12), 25))
    t_norm = cfg.tipo.strip().lower()

    if cfg.query.strip() and is_ci_query(cfg.query.strip()):
        return {
            "blocked_privacy": True,
            "aviso": _CI_PRIVACY_MSG,
            "total_declaraciones_indice": 0,
            "total_omisos_indice": 0,
            "declaraciones": [],
            "omisos": [],
            "url_fuente": _JUTEP_SOURCE_URL,
        }

    total_dec_row = conn.execute("SELECT COUNT(*) AS c FROM jutep_declaraciones").fetchone()
    total_om_row = conn.execute("SELECT COUNT(*) AS c FROM jutep_omisos").fetchone()
    declaraciones: list[dict[str, object]] = []
    omisos: list[dict[str, object]] = []
    approx = False

    if t_norm in ("todos", "declaraciones", "ddjj", ""):
        declaraciones, approx = _search_jutep_declaraciones(conn, cfg, lim)
    if t_norm in ("todos", "omisos", "candidatos", ""):
        omisos = _search_jutep_omisos(conn, cfg, t_norm, lim)

    out: dict[str, object] = {
        "total_declaraciones_indice": row_int(total_dec_row, "c") if total_dec_row else 0,
        "total_omisos_indice": row_int(total_om_row, "c") if total_om_row else 0,
        "declaraciones": declaraciones,
        "omisos": omisos,
        "url_fuente": _JUTEP_SOURCE_URL,
    }
    if approx:
        out["busqueda_aproximada_apellido"] = True
    return out
