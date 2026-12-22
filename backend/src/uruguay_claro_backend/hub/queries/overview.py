"""Hub overview KPI and spotlight query builder."""

from __future__ import annotations

import sqlite3

from uruguay_claro_backend.core.db import row_float, row_int, row_str
from uruguay_claro_backend.hub.queries.common import (
    DIRECT_OR_EXC,
    available_compras_years,
    evolucion_anual_compras,
    fx_latest_map,
    meta_str,
    normalize_year_filter,
    parse_meta,
    safe_pct,
    scalar_int,
    sync_map,
    totals_by_currency,
)


def _fetch_counts(conn: sqlite3.Connection) -> dict[str, int]:
    type_rows = conn.execute(
        "SELECT entity_type, COUNT(*) AS cnt FROM entities GROUP BY entity_type"
    ).fetchall()
    by_type = {row_str(r, "entity_type"): row_int(r, "cnt") for r in type_rows}
    return {
        "organismos": by_type.get("organismo", 0),
        "ues": by_type.get("ue", 0),
        "proveedores_con_adjudicaciones": by_type.get("proveedor", 0),
        "rupe_total": scalar_int(conn, "SELECT COUNT(*) FROM rupe_proveedores"),
        "personas": by_type.get("persona", 0),
        "senadores": scalar_int(
            conn,
            "SELECT COUNT(*) FROM entities WHERE entity_type='persona' "
            "AND json_extract(metadata_json, '$.camara') = 'Cámara de Senadores'",
        ),
        "diputados": scalar_int(
            conn,
            "SELECT COUNT(*) FROM entities WHERE entity_type='persona' "
            "AND json_extract(metadata_json, '$.camara') = 'Cámara de Representantes'",
        ),
        "proyectos_ley": scalar_int(conn, "SELECT COUNT(*) FROM parlamento_proyectos"),
        "jutep_declaraciones": scalar_int(conn, "SELECT COUNT(*) FROM jutep_declaraciones"),
        "jutep_omisos": scalar_int(conn, "SELECT COUNT(*) FROM jutep_omisos"),
        "pedidos_informes": scalar_int(conn, "SELECT COUNT(*) FROM parlamento_pedidos"),
        "uaip_reservas": scalar_int(conn, "SELECT COUNT(*) FROM uaip_reservas"),
        "pendientes_revision": scalar_int(conn, "SELECT COUNT(*) FROM entity_match_review"),
    }


def _fetch_spotlights(conn: sqlite3.Connection) -> dict[str, list[dict[str, object]]]:
    top_dir = conn.execute(
        """
        SELECT e.slug, e.canonical_name, e.short_name,
               COUNT(*) AS total,
               SUM(CASE WHEN c.tipo_compra IN ('Compra Directa', 'Compra por Excepción')
                        THEN 1 ELSE 0 END) AS dir_exc
        FROM compras_adjudicaciones c
        JOIN entities e ON e.entity_id = c.organismo_entity_id
        WHERE c.tipo_compra IS NOT NULL AND c.tipo_compra != 'Adjudicación ARCE'
        GROUP BY e.entity_id
        HAVING COUNT(*) >= 25
        ORDER BY (CAST(dir_exc AS FLOAT) / COUNT(*)) DESC, dir_exc DESC
        LIMIT 5
        """
    ).fetchall()
    top_ped = conn.execute(
        """
        SELECT e.slug, e.canonical_name, e.short_name,
               COUNT(*) AS total,
               SUM(CASE WHEN UPPER(TRIM(p.estado)) IN ('VENCIDO', 'SIN CONTESTAR', 'NO ENTREGADO')
                        THEN 1 ELSE 0 END) AS sin_resp
        FROM entity_source_links l
        JOIN entities e ON e.entity_id = l.entity_id
        JOIN parlamento_pedidos p ON p.id = CAST(l.source_row_id AS INT)
        WHERE l.source_table = 'parlamento_pedidos'
        GROUP BY e.entity_id
        HAVING COUNT(*) >= 10
        ORDER BY (CAST(sin_resp AS FLOAT) / COUNT(*)) DESC, sin_resp DESC
        LIMIT 5
        """
    ).fetchall()
    top_prov = conn.execute(
        """
        SELECT e.slug, e.canonical_name, e.metadata_json,
               COUNT(*) AS adjudicaciones,
               COUNT(DISTINCT c.organismo_entity_id) AS organismos_distintos,
               ROUND(SUM(COALESCE(c.monto, 0)), 2) AS total_uyu
        FROM compras_adjudicaciones c
        JOIN entities e ON e.entity_id = c.proveedor_entity_id
        WHERE c.moneda = 'UYU' AND c.is_amount_anomaly = 0 AND c.monto > 0
          AND e.entity_type = 'proveedor'
        GROUP BY e.entity_id
        ORDER BY total_uyu DESC
        LIMIT 5
        """
    ).fetchall()
    return {
        "organismos_compra_directa": [
            {
                "slug": row_str(r, "slug"),
                "canonical_name": row_str(r, "canonical_name"),
                "short_name": row_str(r, "short_name"),
                "total_clasificados": row_int(r, "total"),
                "directas_y_excepciones": row_int(r, "dir_exc"),
                "pct": safe_pct(row_int(r, "dir_exc"), row_int(r, "total")),
            }
            for r in top_dir
        ],
        "organismos_pedidos_sin_respuesta": [
            {
                "slug": row_str(r, "slug"),
                "canonical_name": row_str(r, "canonical_name"),
                "short_name": row_str(r, "short_name"),
                "total_pedidos": row_int(r, "total"),
                "sin_respuesta": row_int(r, "sin_resp"),
                "pct": safe_pct(row_int(r, "sin_resp"), row_int(r, "total")),
            }
            for r in top_ped
        ],
        "top_proveedores_uyu": [
            {
                "slug": row_str(r, "slug"),
                "rut": meta_str(parse_meta(r["metadata_json"]), "rut_12", row_str(r, "slug")),
                "canonical_name": row_str(r, "canonical_name"),
                "adjudicaciones": row_int(r, "adjudicaciones"),
                "organismos_distintos": row_int(r, "organismos_distintos"),
                "total_uyu": round(row_float(r, "total_uyu"), 2),
            }
            for r in top_prov
        ],
    }


def _as_int(val: object) -> int:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return 0
    return int(val)


def get_hub_overview(conn: sqlite3.Connection, anio: int | None = None) -> dict[str, object]:
    """Return national counts, multi-year procurement breakdown, spotlights, and freshness."""
    smap = sync_map(conn)
    counts = _fetch_counts(conn)
    anio_filtro = normalize_year_filter(anio)
    ov_where = "anio = ?" if anio_filtro is not None else "1=1"
    ov_params: list[object] = [anio_filtro] if anio_filtro is not None else []
    totals, anom_cnt = totals_by_currency(conn, ov_where, ov_params)
    fecha_row = conn.execute(
        f"SELECT MIN(fecha) AS f_min, MAX(fecha) AS f_max "
        f"FROM compras_adjudicaciones WHERE {ov_where}",
        ov_params,
    ).fetchone()
    proc_rows = conn.execute(
        """
        SELECT tipo_compra, COUNT(*) AS cnt
        FROM compras_adjudicaciones
        WHERE tipo_compra IS NOT NULL AND TRIM(tipo_compra) != ''
          AND tipo_compra != 'Adjudicación ARCE'
        GROUP BY tipo_compra
        """
    ).fetchall()
    clasificados = sum(row_int(r, "cnt") for r in proc_rows)
    dir_exc = sum(
        row_int(r, "cnt") for r in proc_rows if row_str(r, "tipo_compra") in DIRECT_OR_EXC
    )
    try:
        ejec_cnt = scalar_int(conn, "SELECT COUNT(*) FROM presupuesto_ejecucion")
    except sqlite3.OperationalError:
        ejec_cnt = 0
    resolver_meta = smap.get("entity_resolver") or {}

    return {
        "counts": counts,
        "compras_fecha_desde": row_str(fecha_row, "f_min") if fecha_row else "",
        "compras_fecha_hasta": row_str(fecha_row, "f_max") if fecha_row else "",
        "compras_anio_filtro": anio_filtro,
        "compras_anios_disponibles": available_compras_years(conn),
        "compras_por_anio": evolucion_anual_compras(conn, "1=1", []),
        "fx_ultimo": fx_latest_map(conn),
        "ejecucion_2025_disponible": ejec_cnt > 0,
        "compras_totales_por_moneda": totals,
        "anomalias_excluidas_count": anom_cnt,
        "compras_directas_y_excepcion_pct": safe_pct(dir_exc, clasificados),
        "compras_procedimientos_clasificados": clasificados,
        "spotlights": _fetch_spotlights(conn),
        "cobertura": {
            "detalle": str(resolver_meta.get("detail") or ""),
            "actualizado_at": str(resolver_meta.get("last_success_at") or ""),
        },
        "frescura": [
            {
                "source": k,
                "status": str(v.get("status") or ""),
                "rows_after": _as_int(v.get("rows_after")),
                "last_success_at": str(v.get("last_success_at") or ""),
            }
            for k, v in smap.items()
        ],
    }
