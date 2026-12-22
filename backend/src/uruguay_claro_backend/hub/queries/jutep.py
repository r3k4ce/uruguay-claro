"""JUTEP explorer query builder (Declaraciones Juradas and masked Omisos)."""

from __future__ import annotations

import sqlite3

from uruguay_claro_backend.core.db import row_int, row_str
from uruguay_claro_backend.core.entity_ids import is_ci_query, norm_text
from uruguay_claro_backend.hub.queries.common import (
    PRIVACY_BLOCK_MSG,
    URLS,
    JutepSearchFilters,
    scalar_int,
    sync_map,
    sync_ts,
)

_MAX_LIMIT = 100
_VALID_OMISO_TYPES: frozenset[str] = frozenset({"funcionario_omiso", "candidato_incumplimiento"})


def _search_declaraciones(
    conn: sqlite3.Connection,
    filters: JutepSearchFilters,
    bounds: tuple[int, int],
    smap: dict[str, dict[str, object]],
) -> dict[str, object]:
    lim, off = bounds
    q_clean = filters.q.strip()
    clauses: list[str] = []
    params: list[object] = []
    if q_clean:
        clauses.append(
            "(NORM(COALESCE(d.nombre,'') || ' ' || COALESCE(d.apellidos_pdf,'') || ' ' || "
            "COALESCE(d.nombres_pdf,'') || ' ' || COALESCE(d.cargo,'') || ' ' || "
            "COALESCE(d.organismo,'') || ' ' || COALESCE(d.titulo_pagina,'')) LIKE ?)"
        )
        params.append(f"%{norm_text(q_clean)}%")
    if filters.anio.strip().isdigit():
        clauses.append("d.anio = ?")
        params.append(int(filters.anio.strip()))
    if filters.tipo.strip():
        clauses.append("d.tipo_declaracion = ?")
        params.append(filters.tipo.strip().lower())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = scalar_int(
        conn, f"SELECT COUNT(*) FROM jutep_declaraciones d {where_sql}", tuple(params)
    )
    rows = conn.execute(
        f"""
        SELECT d.id, d.nombre, d.cargo, d.organismo, d.anio, d.tipo_declaracion,
               d.apellidos_pdf, d.nombres_pdf, d.metodo_extraccion, d.match_confidence,
               d.url_pagina, d.url_pdf,
               COALESCE(o.slug, '') AS organismo_slug,
               COALESCE(o.canonical_name, '') AS organismo_canonical,
               COALESCE(p.slug, '') AS persona_slug,
               COALESCE(p.canonical_name, '') AS persona_canonical
        FROM jutep_declaraciones d
        LEFT JOIN entities o ON o.entity_id = d.organismo_entity_id
        LEFT JOIN entities p ON p.entity_id = d.persona_entity_id
        {where_sql}
        ORDER BY COALESCE(d.anio, 0) DESC, d.nombre ASC
        LIMIT ? OFFSET ?
        """,
        [*params, lim, off],
    ).fetchall()
    return {
        "tab": "declaraciones",
        "query": q_clean,
        "blocked_privacy": False,
        "total": total,
        "items": [
            {
                "id": row_int(r, "id"),
                "nombre": (
                    row_str(r, "persona_canonical")
                    or f"{row_str(r, 'nombres_pdf')} {row_str(r, 'apellidos_pdf')}".strip()
                    or row_str(r, "nombre")
                ),
                "cargo": row_str(r, "cargo"),
                "organismo": row_str(r, "organismo_canonical") or row_str(r, "organismo"),
                "organismo_slug": row_str(r, "organismo_slug"),
                "persona_slug": row_str(r, "persona_slug"),
                "anio": r["anio"],
                "tipo_declaracion": row_str(r, "tipo_declaracion"),
                "metodo_extraccion": row_str(r, "metodo_extraccion"),
                "match_confidence": row_str(r, "match_confidence"),
                "url_pagina": row_str(r, "url_pagina") or URLS["jutep_ddjj"],
                "url_pdf": row_str(r, "url_pdf"),
            }
            for r in rows
        ],
        "fuente": "JUTEP - Declaraciones Juradas de Bienes e Ingresos",
        "url_fuente": URLS["jutep_ddjj"],
        "actualizado_at": sync_ts(smap, "jutep"),
    }


def _search_omisos(
    conn: sqlite3.Connection,
    filters: JutepSearchFilters,
    bounds: tuple[int, int],
    smap: dict[str, dict[str, object]],
) -> dict[str, object]:
    lim, off = bounds
    q_clean = filters.q.strip()
    clauses: list[str] = []
    params: list[object] = []
    if q_clean:
        clauses.append(
            "(NORM(COALESCE(nombre,'') || ' ' || COALESCE(apellido,'') || ' ' || "
            "COALESCE(organismo_o_partido,'') || ' ' || COALESCE(cargo_o_departamento,'')) LIKE ?)"
        )
        params.append(f"%{norm_text(q_clean)}%")
    if filters.anio.strip().isdigit():
        clauses.append("anio = ?")
        params.append(filters.anio.strip())
    if filters.tipo.strip() in _VALID_OMISO_TYPES:
        clauses.append("tipo_lista = ?")
        params.append(filters.tipo.strip())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = scalar_int(conn, f"SELECT COUNT(*) FROM jutep_omisos {where_sql}", tuple(params))
    rows = conn.execute(
        f"""
        SELECT id, tipo_lista, nombre, apellido, organismo_o_partido, cargo_o_departamento,
               anio, fecha_omision, detalle, ci_masked, url_fuente
        FROM jutep_omisos
        {where_sql}
        ORDER BY COALESCE(fecha_omision, anio, '') DESC, nombre ASC
        LIMIT ? OFFSET ?
        """,
        [*params, lim, off],
    ).fetchall()
    return {
        "tab": "omisos",
        "query": q_clean,
        "blocked_privacy": False,
        "total": total,
        "items": [
            {
                "id": row_int(r, "id"),
                "tipo_lista": row_str(r, "tipo_lista"),
                "nombre": row_str(r, "nombre"),
                "apellido": row_str(r, "apellido"),
                "organismo_o_partido": row_str(r, "organismo_o_partido"),
                "cargo_o_departamento": row_str(r, "cargo_o_departamento"),
                "anio": row_str(r, "anio"),
                "fecha_omision": row_str(r, "fecha_omision"),
                "ci_masked": row_str(r, "ci_masked"),
                "detalle": row_str(r, "detalle"),
                "url_fuente": row_str(r, "url_fuente") or URLS["jutep_omisos"],
            }
            for r in rows
        ],
        "nota_privacidad": (
            "Las cédulas se muestran enmascaradas (***NNNN-D) según Ley 18.331. "
            "Los registros de omisos nunca se vinculan automáticamente por nombre "
            "a perfiles de legisladores."
        ),
        "fuente": "JUTEP - Funcionarios Omisos y Candidatos en Incumplimiento (CKAN)",
        "url_fuente": URLS["jutep_omisos"],
        "url_candidatos": URLS["jutep_candidatos"],
        "actualizado_at": sync_ts(smap, "jutep"),
    }


def search_jutep_hub(
    conn: sqlite3.Connection,
    filters: JutepSearchFilters | None = None,
) -> dict[str, object]:
    """Search JUTEP declarations or masked omisos enforcing Ley 18.331 privacy."""
    f = filters or JutepSearchFilters()
    smap = sync_map(conn)
    tab_n = f.tab.strip().lower()
    if tab_n not in ("declaraciones", "omisos"):
        tab_n = "declaraciones"
    q_clean = f.q.strip()
    if q_clean and is_ci_query(q_clean):
        return {
            "tab": tab_n,
            "query": q_clean,
            "blocked_privacy": True,
            "aviso": PRIVACY_BLOCK_MSG,
            "total": 0,
            "items": [],
            "actualizado_at": sync_ts(smap, "jutep"),
        }
    bounds = (max(1, min(f.limit, _MAX_LIMIT)), max(0, f.offset))
    if tab_n == "declaraciones":
        return _search_declaraciones(conn, f, bounds, smap)
    return _search_omisos(conn, f, bounds, smap)
