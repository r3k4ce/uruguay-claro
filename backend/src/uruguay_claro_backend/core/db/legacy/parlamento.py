"""Legacy Parliament SQLite queries (salaries, pedidos, deputies, diarios, committees)."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from uruguay_claro_backend.core.db.connection import row_int, row_to_dict
from uruguay_claro_backend.core.db.text_utils import (
    UY_ACRONYMS,
    expand_uy_filter_variants,
    extract_tokens,
)
from uruguay_claro_backend.core.entity_ids import norm_text

_WORD_4_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{4,}")


@dataclass(frozen=True)
class PedidosSearchFilter:
    """Parameters for ``search_parlamento_pedidos``."""

    query: str = ""
    organismo: str | None = None
    autor: str | None = None
    estado: str | None = None
    limit: int = 15


def _camara_clause(camara: str | None, col: str) -> str | None:
    cam_norm = norm_text(camara or "")
    if "senad" in cam_norm:
        return f"NORM({col}) LIKE '%senad%'"
    if "diput" in cam_norm or "repres" in cam_norm:
        return f"NORM({col}) LIKE '%repres%'"
    return None


def query_parlamento_remuneraciones(
    conn: sqlite3.Connection,
    *,
    filtro: str | None = None,
    camara: str | None = None,
    limit: int = 25,
) -> dict[str, object]:
    """Query official legislative salaries (Senate & Chamber of Representatives)."""
    lim = max(1, min(int(limit or 25), 60))
    clauses: list[str] = []
    params: list[object] = []

    cam_sql = _camara_clause(camara, "camara")
    if cam_sql:
        clauses.append(cam_sql)
    if filtro and filtro.strip():
        clauses.append(
            "NORM(COALESCE(camara,'') || ' ' || COALESCE(escalafon,'') || ' ' || "
            "COALESCE(cargo,'')) LIKE ?"
        )
        params.append(f"%{norm_text(filtro.strip())}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    tot = conn.execute(
        "SELECT COUNT(*) AS filas, COALESCE(SUM(ocupados), 0) AS ocupados,"
        f" COALESCE(SUM(vacantes), 0) AS vacantes FROM parlamento_remuneraciones {where_sql}",
        params,
    ).fetchone()
    rows = conn.execute(
        "SELECT camara, escalafon, cargo, plazas, ocupados, vacantes,"
        " sueldo_basico, dedicacion_especial, gastos_representacion,"
        f" total_nominal, url_fuente FROM parlamento_remuneraciones {where_sql}"
        " ORDER BY total_nominal DESC, ocupados DESC LIMIT ?",
        [*params, lim],
    ).fetchall()

    return {
        "resumen": {
            "filas": row_int(tot, "filas") if tot else 0,
            "ocupados": row_int(tot, "ocupados") if tot else 0,
            "vacantes": row_int(tot, "vacantes") if tot else 0,
        },
        "nota": (
            "Montos nominales mensuales en pesos uruguayos ($U) "
            "según CSVs abiertos del Senado y Diputados."
        ),
        "items": [row_to_dict(r) for r in rows],
    }


def _pedidos_extra_filters(cfg: PedidosSearchFilter) -> tuple[str, list[str], list[object]]:
    q_raw = cfg.query.strip()
    organismo = cfg.organismo
    q_norm = norm_text(q_raw)
    if q_norm in UY_ACRONYMS:
        if not organismo:
            organismo = q_raw
            q_raw = ""
        else:
            q_raw = UY_ACRONYMS[q_norm]

    clauses: list[str] = []
    params: list[object] = []
    if organismo and organismo.strip():
        variants = expand_uy_filter_variants(organismo.strip(), max_variants=4)
        clauses.append("(" + " OR ".join("NORM(p.organismo) LIKE ?" for _ in variants) + ")")
        params.extend(f"%{v}%" for v in variants)
    if cfg.autor and cfg.autor.strip():
        clauses.append("NORM(p.autores) LIKE ?")
        params.append(f"%{norm_text(cfg.autor.strip())}%")
    if cfg.estado and cfg.estado.strip():
        clauses.append("NORM(p.estado) LIKE ?")
        params.append(f"%{norm_text(cfg.estado.strip())}%")
    return q_raw, clauses, params


def _run_pedidos_fts(
    conn: sqlite3.Connection,
    tokens: list[str],
    extra_clauses: list[str],
    extra_params: list[object],
    limit: int,
) -> tuple[int, int, list[sqlite3.Row]]:
    use_tokens = tokens[:8]
    for op in (" AND ", " OR "):
        expr = op.join(f'"{t}"*' for t in use_tokens)
        where_sql = "WHERE " + " AND ".join(["parlamento_pedidos_fts MATCH ?", *extra_clauses])
        params: list[object] = [expr, *extra_params]
        try:
            cnt_row = conn.execute(
                "SELECT COUNT(*) AS c,"
                " SUM(CASE WHEN UPPER(p.estado) LIKE '%CONTEST%' THEN 1 ELSE 0 END) AS ok"
                " FROM parlamento_pedidos_fts"
                " JOIN parlamento_pedidos p ON p.id = parlamento_pedidos_fts.rowid"
                f" {where_sql}",
                params,
            ).fetchone()
            c_val = row_int(cnt_row, "c") if cnt_row else 0
            if c_val > 0 or op == " OR ":
                rows = conn.execute(
                    "SELECT p.id, p.organismo, p.fecha, p.autores, p.tema,"
                    " p.estado, p.url_oficio, p.url_contestacion, p.url_fuente"
                    " FROM parlamento_pedidos_fts"
                    " JOIN parlamento_pedidos p ON p.id = parlamento_pedidos_fts.rowid"
                    f" {where_sql} ORDER BY bm25(parlamento_pedidos_fts), p.fecha DESC LIMIT ?",
                    [*params, limit],
                ).fetchall()
                return c_val, row_int(cnt_row, "ok") if cnt_row else 0, rows
        except sqlite3.OperationalError:
            return 0, 0, []
    return 0, 0, []


def search_parlamento_pedidos(
    conn: sqlite3.Connection,
    params: PedidosSearchFilter | None = None,
) -> dict[str, object]:
    """Full-text FTS5 search over Pedidos de Informes of Deputies (Legislatura 50)."""
    cfg = params or PedidosSearchFilter()
    lim = max(1, min(int(cfg.limit or 15), 40))
    q_raw, extra_clauses, extra_params = _pedidos_extra_filters(cfg)
    tokens = extract_tokens(q_raw, drop_stopwords=True) if q_raw else []

    if tokens:
        total_match, contestados, rows = _run_pedidos_fts(
            conn,
            tokens,
            extra_clauses,
            extra_params,
            lim,
        )
    else:
        where_sql = f"WHERE {' AND '.join(extra_clauses)}" if extra_clauses else ""
        cnt_row = conn.execute(
            "SELECT COUNT(*) AS c,"
            " SUM(CASE WHEN UPPER(p.estado) LIKE '%CONTEST%' THEN 1 ELSE 0 END) AS ok"
            f" FROM parlamento_pedidos p {where_sql}",
            extra_params,
        ).fetchone()
        total_match = row_int(cnt_row, "c") if cnt_row else 0
        contestados = row_int(cnt_row, "ok") if cnt_row else 0
        rows = conn.execute(
            "SELECT p.id, p.organismo, p.fecha, p.autores, p.tema,"
            " p.estado, p.url_oficio, p.url_contestacion, p.url_fuente"
            f" FROM parlamento_pedidos p {where_sql}"
            " ORDER BY p.fecha DESC, p.id DESC LIMIT ?",
            [*extra_params, lim],
        ).fetchall()

    return {
        "total_coincidentes": total_match,
        "contestados": contestados,
        "items": [row_to_dict(r) for r in rows],
    }


def _fetch_diputados(
    conn: sqlite3.Connection,
    clauses: list[str],
    params: list[object],
    limit: int,
) -> tuple[int, list[sqlite3.Row], list[sqlite3.Row]]:
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    tot = conn.execute(
        f"SELECT COUNT(*) AS c FROM parlamento_diputados {where_sql}",
        params,
    ).fetchone()
    por_partido = conn.execute(
        "SELECT COALESCE(NULLIF(partido, ''), 'Sin especificar') AS partido,"
        f" COUNT(*) AS cantidad FROM parlamento_diputados {where_sql}"
        " GROUP BY partido ORDER BY cantidad DESC",
        params,
    ).fetchall()
    rows = conn.execute(
        "SELECT nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente"
        f" FROM parlamento_diputados {where_sql} ORDER BY nombre ASC LIMIT ?",
        [*params, limit],
    ).fetchall()
    return row_int(tot, "c") if tot else 0, por_partido, rows


def query_parlamento_diputados(
    conn: sqlite3.Connection,
    *,
    filtro: str | None = None,
    partido: str | None = None,
    departamento: str | None = None,
    limit: int = 30,
) -> dict[str, object]:
    """Search Legislatura 50 Deputies directory with optional surname fallback."""
    lim = max(1, min(int(limit or 30), 100))
    clauses: list[str] = []
    params: list[object] = []

    if partido and partido.strip():
        clauses.append("NORM(partido) LIKE ?")
        params.append(f"%{norm_text(partido.strip())}%")
    if departamento and departamento.strip():
        clauses.append("NORM(departamento) LIKE ?")
        params.append(f"%{norm_text(departamento.strip())}%")
    if filtro and filtro.strip():
        clauses.append(
            "NORM(COALESCE(nombre,'') || ' ' || COALESCE(partido,'') || ' ' || "
            "COALESCE(departamento,'') || ' ' || COALESCE(hoja_votacion,'')) LIKE ?"
        )
        params.append(f"%{norm_text(filtro.strip())}%")

    total, por_partido, rows = _fetch_diputados(conn, clauses, params, lim)
    approx = False
    if not rows and filtro and len(filtro.strip().split()) >= 2:
        toks = _WORD_4_RE.findall(filtro.strip())
        if toks:
            fb_clauses = [
                *clauses[:-1],
                "NORM(COALESCE(nombre,'') || ' ' || COALESCE(partido,'') || ' ' || "
                "COALESCE(departamento,'')) LIKE ?",
            ]
            fb_params: list[object] = [*params[:-1], f"%{norm_text(toks[-1])}%"]
            total, por_partido, rows = _fetch_diputados(conn, fb_clauses, fb_params, lim)
            approx = bool(rows)

    out: dict[str, object] = {
        "total": total,
        "por_partido": [row_to_dict(r) for r in por_partido],
        "items": [row_to_dict(r) for r in rows],
    }
    if approx:
        out["busqueda_aproximada_apellido"] = True
    return out


def search_parlamento_diarios(
    conn: sqlite3.Connection,
    *,
    query: str = "",
    anio: int | None = None,
    limit: int = 15,
) -> dict[str, object]:
    """Query Plenario session journals (Diarios de Sesiones) with PDF links."""
    lim = max(1, min(int(limit or 15), 40))
    clauses: list[str] = []
    params: list[object] = []
    if anio:
        clauses.append("sesion_fecha LIKE ?")
        params.append(f"{int(anio)}%")
    if query.strip():
        clauses.append(
            "NORM(COALESCE(legislatura,'') || ' ' || COALESCE(tipo,'') || ' ' || "
            "COALESCE(sesion,'') || ' ' || COALESCE(sesion_fecha,'') || ' ' || "
            "COALESCE(diario,'')) LIKE ?"
        )
        params.append(f"%{norm_text(query.strip())}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        "SELECT legislatura, periodo, tipo, sesion, sesion_tipo, sesion_fecha, diario, url_pdf"
        f" FROM parlamento_diarios {where_sql} ORDER BY sesion_fecha DESC, id DESC LIMIT ?",
        [*params, lim],
    ).fetchall()
    return {"total": len(rows), "items": [row_to_dict(r) for r in rows]}


def query_parlamento_comisiones(
    conn: sqlite3.Connection,
    *,
    filtro: str | None = None,
    camara: str | None = None,
    solo_vigentes: bool = True,
    limit: int = 30,
) -> dict[str, object]:
    """Query Senate & Deputies parliamentary committees."""
    lim = max(1, min(int(limit or 30), 80))
    clauses: list[str] = []
    params: list[object] = []
    if solo_vigentes:
        clauses.append("(cese IS NULL OR TRIM(cese) = '')")
    cam_sql = _camara_clause(camara, "cuerpo")
    if cam_sql:
        clauses.append(cam_sql)
    if filtro and filtro.strip():
        clauses.append(
            "NORM(COALESCE(cuerpo,'') || ' ' || COALESCE(tipo,'') || ' ' || "
            "COALESCE(comision,'')) LIKE ?"
        )
        params.append(f"%{norm_text(filtro.strip())}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        "SELECT codigo, cuerpo, tipo, comision, creacion, cese, url_fuente"
        f" FROM parlamento_comisiones {where_sql} ORDER BY cuerpo ASC, comision ASC LIMIT ?",
        [*params, lim],
    ).fetchall()
    return {"total": len(rows), "items": [row_to_dict(r) for r in rows]}
