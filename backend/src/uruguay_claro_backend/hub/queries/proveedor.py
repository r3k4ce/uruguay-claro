"""Proveedor directory and RUPE + ARCE profile query builders."""

from __future__ import annotations

import sqlite3

from uruguay_claro_backend.core.db import row_float, row_int, row_str
from uruguay_claro_backend.core.entity_ids import classify_provider_id, is_ci_query, norm_text
from uruguay_claro_backend.hub.queries.common import (
    PRIVACY_BLOCK_MSG,
    URLS,
    VALID_CURRENCIES,
    ProveedorListFilters,
    available_compras_years,
    equivalente_uyu_bcu,
    evolucion_anual_compras,
    meta_str,
    normalize_year_filter,
    parse_meta,
    safe_pct,
    scalar_int,
    sync_map,
    sync_ts,
    totals_by_currency,
)

_MAX_LIMIT = 100


def list_proveedores(
    conn: sqlite3.Connection,
    filters: ProveedorListFilters | None = None,
) -> dict[str, object]:
    """List ranked state suppliers by currency while blocking C.I. queries."""
    f = filters or ProveedorListFilters()
    if is_ci_query(f.q):
        return {
            "total": 0,
            "moneda": f.moneda,
            "blocked_privacy": True,
            "aviso": PRIVACY_BLOCK_MSG,
            "items": [],
        }

    lim = max(1, min(f.limit, _MAX_LIMIT))
    off = max(0, f.offset)
    cur = f.moneda.strip().upper()
    if cur not in VALID_CURRENCIES:
        cur = "UYU"
    anio_filtro = normalize_year_filter(f.anio)

    where = [
        "c.moneda = ?",
        "c.is_amount_anomaly = 0",
        "c.monto > 0",
        "e.entity_type = 'proveedor'",
    ]
    params: list[object] = [cur]
    if anio_filtro is not None:
        where.append("c.anio = ?")
        params.append(anio_filtro)
    if f.q.strip():
        where.append("(NORM(e.canonical_name) LIKE ? OR e.slug LIKE ?)")
        params.extend([f"%{norm_text(f.q)}%", f"%{f.q.strip()}%"])
    if f.departamento.strip():
        where.append("NORM(COALESCE(r.departamento, '')) = ?")
        params.append(norm_text(f.departamento))
    if f.estado.strip():
        where.append("UPPER(COALESCE(r.estado, '')) = ?")
        params.append(f.estado.strip().upper())

    where_sql = " AND ".join(where)
    order_sql = (
        "adjudicaciones DESC, total_monto DESC"
        if f.sort == "adjudicaciones"
        else "total_monto DESC, adjudicaciones DESC"
    )
    total = scalar_int(
        conn,
        f"""
        SELECT COUNT(DISTINCT e.entity_id)
        FROM compras_adjudicaciones c
        JOIN entities e ON e.entity_id = c.proveedor_entity_id
        LEFT JOIN rupe_proveedores r ON r.id_raw = e.slug AND r.id_tipo = 'RUT_UY'
        WHERE {where_sql}
        """,
        tuple(params),
    )
    rows = conn.execute(
        f"""
        SELECT e.slug, e.canonical_name, e.metadata_json,
               r.departamento, r.estado AS rupe_estado,
               COUNT(*) AS adjudicaciones,
               COUNT(DISTINCT c.organismo_entity_id) AS organismos_distintos,
               ROUND(SUM(COALESCE(c.monto, 0)), 2) AS total_monto
        FROM compras_adjudicaciones c
        JOIN entities e ON e.entity_id = c.proveedor_entity_id
        LEFT JOIN rupe_proveedores r ON r.id_raw = e.slug AND r.id_tipo = 'RUT_UY'
        WHERE {where_sql}
        GROUP BY e.entity_id
        ORDER BY {order_sql}
        LIMIT ? OFFSET ?
        """,
        [*params, lim, off],
    ).fetchall()
    return {
        "total": total,
        "moneda": cur,
        "items": [
            {
                "slug": row_str(r, "slug"),
                "rut": meta_str(
                    parse_meta(r["metadata_json"]),
                    "rut_12",
                    meta_str(parse_meta(r["metadata_json"]), "ext_id", row_str(r, "slug")),
                ),
                "id_tipo": meta_str(parse_meta(r["metadata_json"]), "id_tipo", "RUT_UY"),
                "canonical_name": row_str(r, "canonical_name"),
                "departamento": row_str(r, "departamento")
                or meta_str(parse_meta(r["metadata_json"]), "departamento"),
                "rupe_estado": row_str(r, "rupe_estado")
                or meta_str(parse_meta(r["metadata_json"]), "estado_rupe"),
                "moneda": cur,
                "adjudicaciones": row_int(r, "adjudicaciones"),
                "organismos_distintos": row_int(r, "organismos_distintos"),
                "total_monto": round(row_float(r, "total_monto"), 2),
            }
            for r in rows
        ],
    }


def _build_rupe_block(
    rupe_row: sqlite3.Row | None, smap: dict[str, dict[str, object]]
) -> dict[str, object]:
    block: dict[str, object] = {
        "disponible": rupe_row is not None,
        "motivo_brecha": (
            ""
            if rupe_row
            else "Este proveedor no figura en el corte local de RUPE "
            "(puede ser un proveedor extranjero o no activo)."
        ),
        "fuente": "ARCE - Registro Único de Proveedores del Estado (RUPE)",
        "url_fuente": URLS["rupe"],
        "actualizado_at": sync_ts(smap, "rupe"),
    }
    if rupe_row:
        block.update(
            {
                "denominacion": row_str(rupe_row, "denominacion"),
                "estado": row_str(rupe_row, "estado"),
                "pais": row_str(rupe_row, "pais"),
                "domicilio": row_str(rupe_row, "domicilio"),
                "localidad": row_str(rupe_row, "localidad"),
                "departamento": row_str(rupe_row, "departamento"),
                "corte_periodo": row_str(rupe_row, "corte_periodo"),
            }
        )
    return block


def _build_proveedor_awards(
    conn: sqlite3.Connection,
    eid: str,
    anio_filtro: int | None,
) -> tuple[
    dict[str, dict[str, int | float]],
    int,
    dict[str, list[dict[str, object]]],
    list[dict[str, object]],
    list[dict[str, object]],
    list[int],
    dict[str, object],
]:
    if not eid:
        empty_fx: dict[str, object] = {
            "disponible": False,
            "total_uyu_bcu": 0.0,
            "convertidos": 0,
            "total_con_monto": 0,
            "cobertura_pct": 0.0,
        }
        return ({}, 0, {}, [], [], [], empty_fx)

    anios_disp = available_compras_years(conn, "proveedor_entity_id = ?", (eid,))
    evol_anual = evolucion_anual_compras(conn, "proveedor_entity_id = ?", [eid])
    p_where = (
        "proveedor_entity_id = ? AND anio = ?"
        if anio_filtro is not None
        else "proveedor_entity_id = ?"
    )
    p_params: list[object] = [eid, anio_filtro] if anio_filtro is not None else [eid]
    p_where_c = (
        "c.proveedor_entity_id = ? AND c.anio = ?"
        if anio_filtro is not None
        else "c.proveedor_entity_id = ?"
    )
    totals_cur, anom_cnt = totals_by_currency(conn, p_where, p_params)
    equiv_bcu = equivalente_uyu_bcu(conn, p_where, p_params)
    conc_by_cur: dict[str, list[dict[str, object]]] = {}
    for cur, cinfo in totals_cur.items():
        cur_total = float(cinfo["total"])
        if cur_total <= 0:
            continue
        org_rows = conn.execute(
            f"""
            SELECT COALESCE(o.slug, '') AS org_slug,
                   COALESCE(o.canonical_name, c.organismo_raw, 'Organismo no resuelto') AS org_name,
                   COUNT(*) AS adjudicaciones,
                   ROUND(SUM(COALESCE(c.monto, 0)), 2) AS monto
            FROM compras_adjudicaciones c
            LEFT JOIN entities o ON o.entity_id = c.organismo_entity_id
            WHERE {p_where_c} AND c.moneda = ? AND c.is_amount_anomaly = 0 AND c.monto > 0
            GROUP BY COALESCE(c.organismo_entity_id, c.organismo_raw)
            ORDER BY monto DESC LIMIT 12
            """,
            [*p_params, cur],
        ).fetchall()
        conc_by_cur[cur] = [
            {
                "organismo_slug": row_str(r, "org_slug"),
                "organismo_nombre": row_str(r, "org_name"),
                "adjudicaciones": row_int(r, "adjudicaciones"),
                "monto": round(row_float(r, "monto"), 2),
                "pct_total": safe_pct(row_float(r, "monto"), cur_total),
            }
            for r in org_rows
        ]
    rows = conn.execute(
        f"""
        SELECT c.ocid, c.fecha, c.tipo_compra, c.titulo, c.moneda, c.monto,
               c.is_amount_anomaly, c.anomaly_reason, c.url_oficial,
               COALESCE(o.slug, '') AS org_slug,
               COALESCE(o.canonical_name, c.organismo_raw) AS org_nombre,
               COALESCE(ue.slug, '') AS ue_slug,
               COALESCE(ue.canonical_name, '') AS ue_nombre
        FROM compras_adjudicaciones c
        LEFT JOIN entities o ON o.entity_id = c.organismo_entity_id
        LEFT JOIN entities ue ON ue.entity_id = c.ue_entity_id
        WHERE {p_where_c}
        ORDER BY c.is_amount_anomaly DESC, c.fecha DESC, c.monto DESC LIMIT 40
        """,
        p_params,
    ).fetchall()
    adj_items: list[dict[str, object]] = [
        {
            "ocid": row_str(r, "ocid"),
            "fecha": row_str(r, "fecha"),
            "tipo_compra": row_str(r, "tipo_compra"),
            "titulo": row_str(r, "titulo"),
            "moneda": row_str(r, "moneda", "UYU"),
            "monto": round(row_float(r, "monto"), 2),
            "is_amount_anomaly": bool(row_int(r, "is_amount_anomaly")),
            "anomaly_reason": row_str(r, "anomaly_reason"),
            "organismo_slug": row_str(r, "org_slug"),
            "organismo_nombre": row_str(r, "org_nombre"),
            "ue_slug": row_str(r, "ue_slug"),
            "ue_nombre": row_str(r, "ue_nombre"),
            "url_oficial": row_str(r, "url_oficial") or URLS["arce"],
        }
        for r in rows
    ]
    return (totals_cur, anom_cnt, conc_by_cur, adj_items, evol_anual, anios_disp, equiv_bcu)


def get_proveedor_profile(
    conn: sqlite3.Connection, rut: str, anio: int | None = None
) -> dict[str, object] | None:
    """Return a supplier's RUPE record and multi-year ARCE history (never for C.I.)."""
    raw = rut.strip()
    if not raw or is_ci_query(raw):
        return None
    id_info = classify_provider_id(raw)
    if id_info["id_tipo"] == "CI_UY":
        return None

    lookup_rut = id_info["rut_12"]
    ent = (
        conn.execute(
            "SELECT * FROM entities WHERE slug = ? OR canonical_key = ?",
            (lookup_rut, f"rut:{lookup_rut}"),
        ).fetchone()
        if lookup_rut
        else None
    )
    if ent is None:
        ent = conn.execute(
            "SELECT * FROM entities WHERE slug = ? AND entity_type = 'proveedor'",
            (raw,),
        ).fetchone()
    rupe_row = (
        conn.execute(
            "SELECT * FROM rupe_proveedores WHERE rut_12 = ? AND id_tipo = 'RUT_UY' LIMIT 1",
            (lookup_rut,),
        ).fetchone()
        if lookup_rut
        else None
    )
    if ent is None and rupe_row is None:
        return None

    smap = sync_map(conn)
    eid = row_str(ent, "entity_id") if ent else ""
    meta = parse_meta(ent["metadata_json"]) if ent else {}
    slug = row_str(ent, "slug") if ent else lookup_rut
    canon_name = (
        row_str(rupe_row, "denominacion")
        if rupe_row
        else (row_str(ent, "canonical_name") if ent else raw)
    )
    anio_filtro = normalize_year_filter(anio)
    totals_cur, anom_cnt, conc_by_cur, adj_items, evol_anual, anios_disp, equiv_bcu = (
        _build_proveedor_awards(conn, eid, anio_filtro)
    )
    return {
        "identidad": {
            "entity_id": eid or f"rupe:{slug}",
            "slug": slug,
            "rut": lookup_rut or meta_str(meta, "ext_id"),
            "id_tipo": meta_str(meta, "id_tipo", "RUT_UY"),
            "canonical_name": canon_name,
        },
        "rupe": _build_rupe_block(rupe_row, smap),
        "totales_por_moneda": totals_cur,
        "anio_filtro": anio_filtro,
        "anios_disponibles": anios_disp,
        "evolucion_anual": evol_anual,
        "equivalente_uyu_bcu": equiv_bcu,
        "anomalias_excluidas_count": anom_cnt,
        "concentracion_por_moneda": conc_by_cur,
        "adjudicaciones": adj_items,
        "fuente_compras": {
            "fuente": "ARCE - Compras Estatales (OCDS)",
            "url_fuente": URLS["arce_ocds"],
            "actualizado_at": sync_ts(smap, "compras"),
        },
    }
