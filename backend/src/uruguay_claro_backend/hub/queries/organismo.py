"""Organismo & Unidad Ejecutora directory and full cross-source profile query builders."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass

from uruguay_claro_backend.core.db import row_float, row_int, row_opt_str, row_str, row_to_dict
from uruguay_claro_backend.core.entity_ids import norm_text
from uruguay_claro_backend.hub.queries.common import (
    DIRECT_OR_EXC,
    LICITACIONES,
    NO_RESP_ESTADOS,
    URLS,
    OrganismoListFilters,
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

_MAX_LIMIT = 150


@dataclass(frozen=True)
class _OrgContext:
    conn: sqlite3.Connection
    eid: str
    etype: str
    inc_sql: str
    ue_sql: str
    smap: dict[str, dict[str, object]]
    anio_filtro: int | None


def list_organismos(
    conn: sqlite3.Connection,
    filters: OrganismoListFilters | None = None,
) -> dict[str, object]:
    """List canonical organisms (and optionally UEs) with procurement, budget, and pedido counts."""
    f = filters or OrganismoListFilters()
    lim = max(1, min(f.limit, _MAX_LIMIT))
    off = max(0, f.offset)
    types = ("organismo", "ue") if f.include_ues else ("organismo",)
    ph = ",".join("?" for _ in types)
    where = [f"e.entity_type IN ({ph})"]
    params: list[object] = list(types)

    if f.q.strip():
        qn = f"%{norm_text(f.q)}%"
        where.append("(NORM(e.canonical_name) LIKE ? OR NORM(e.short_name) LIKE ?)")
        params.extend([qn, qn])
    if f.clasificacion.strip():
        where.append("NORM(e.subtitle) LIKE ?")
        params.append(f"%{norm_text(f.clasificacion)}%")

    where_sql = " AND ".join(where)
    rows = conn.execute(
        f"""
        SELECT
            e.entity_id, e.entity_type, e.slug, e.canonical_name, e.short_name,
            e.subtitle, e.metadata_json,
            (SELECT COUNT(*) FROM compras_adjudicaciones c
             WHERE c.organismo_entity_id = e.entity_id OR c.ue_entity_id = e.entity_id)
                AS compras_count,
            (SELECT ROUND(SUM(COALESCE(c.monto, 0)), 2) FROM compras_adjudicaciones c
             WHERE (c.organismo_entity_id = e.entity_id OR c.ue_entity_id = e.entity_id)
               AND c.moneda = 'UYU' AND c.is_amount_anomaly = 0) AS compras_uyu,
            (SELECT COUNT(*) FROM entity_source_links l
             WHERE l.entity_id = e.entity_id AND l.source_table = 'parlamento_pedidos')
                AS pedidos_count
        FROM entities e
        WHERE {where_sql}
        """,
        params,
    ).fetchall()

    bud_by_inc: dict[str, float] = {}
    for br in conn.execute(
        "SELECT institucion_cod, SUM(COALESCE(monto_2026, 0)) AS m2026 "
        "FROM presupuesto_gastos GROUP BY institucion_cod"
    ).fetchall():
        ic = row_str(br, "institucion_cod").strip()
        if ic.isdigit():
            bud_by_inc[str(int(ic)).zfill(2)] = round(row_float(br, "m2026"), 2)

    items: list[dict[str, object]] = []
    for row in rows:
        meta = parse_meta(row["metadata_json"])
        inc_cod = meta_str(meta, "inciso_cod")
        etype = row_str(row, "entity_type")
        pres_2026 = bud_by_inc.get(inc_cod) if (etype == "organismo" and inc_cod) else None
        raw_uyu = row["compras_uyu"]
        items.append(
            {
                "slug": row_str(row, "slug"),
                "entity_type": etype,
                "canonical_name": row_str(row, "canonical_name"),
                "short_name": row_str(row, "short_name"),
                "clasificacion": meta_str(meta, "clasificacion"),
                "inciso_cod": inc_cod,
                "compras_count": row_int(row, "compras_count"),
                "compras_uyu": round(row_float(row, "compras_uyu"), 2)
                if raw_uyu is not None
                else None,
                "pedidos_count": row_int(row, "pedidos_count"),
                "presupuesto_2026_uyu": pres_2026,
            }
        )

    items = _sort_organismos(items, f.sort)
    return {"total": len(items), "items": items[off : off + lim]}


def _sort_organismos(items: list[dict[str, object]], sort: str) -> list[dict[str, object]]:
    if sort == "presupuesto":
        return sorted(
            items,
            key=lambda x: (
                -(
                    float(x["presupuesto_2026_uyu"])
                    if isinstance(x["presupuesto_2026_uyu"], (int, float))
                    else 0.0
                ),
                str(x["canonical_name"]),
            ),
        )
    if sort == "pedidos":
        return sorted(
            items,
            key=lambda x: (
                -(int(x["pedidos_count"]) if isinstance(x["pedidos_count"], int) else 0),
                str(x["canonical_name"]),
            ),
        )
    if sort == "nombre":
        return sorted(items, key=lambda x: str(x["canonical_name"]))
    return sorted(
        items,
        key=lambda x: (
            -(int(x["compras_count"]) if isinstance(x["compras_count"], int) else 0),
            -(float(x["compras_uyu"]) if isinstance(x["compras_uyu"], (int, float)) else 0.0),
            str(x["canonical_name"]),
        ),
    )


def _org_presupuesto(ctx: _OrgContext) -> dict[str, object]:
    block: dict[str, object] = {
        "disponible": False,
        "tipo": "Presupuestado 2025-2029 (no ejecutado)",
        "motivo_brecha": (
            "Este organismo no integra el Presupuesto Nacional de Administración Central / "
            "Art. 220 publicado por MEF (o tiene presupuesto propio separado)."
        ),
        "fuente": "MEF - Presupuesto Nacional 2025-2029",
        "url_fuente": URLS["presupuesto"],
        "actualizado_at": sync_ts(ctx.smap, "presupuesto"),
    }
    if not ctx.inc_sql:
        return block
    if ctx.etype == "ue" and ctx.ue_sql:
        where = "institucion_cod = ? AND printf('%03d', CAST(unidad_ejecutora AS INT)) = ?"
        params: list[object] = [ctx.inc_sql, ctx.ue_sql]
    else:
        where = "institucion_cod = ?"
        params = [ctx.inc_sql]
    bp_row = ctx.conn.execute(
        f"""
        SELECT COUNT(*) AS filas,
               ROUND(SUM(COALESCE(monto_2025, 0)), 2) AS m2025,
               ROUND(SUM(COALESCE(monto_2026, 0)), 2) AS m2026,
               ROUND(SUM(COALESCE(monto_2027, 0)), 2) AS m2027,
               ROUND(SUM(COALESCE(monto_2028, 0)), 2) AS m2028,
               ROUND(SUM(COALESCE(monto_2029, 0)), 2) AS m2029
        FROM presupuesto_gastos WHERE {where}
        """,
        params,
    ).fetchone()
    if not bp_row or row_int(bp_row, "filas") == 0:
        return block
    prog_rows = ctx.conn.execute(
        f"""
        SELECT programa_desc, ROUND(SUM(COALESCE(monto_2026, 0)), 2) AS m2026
        FROM presupuesto_gastos
        WHERE {where} AND programa_desc IS NOT NULL AND TRIM(programa_desc) != ''
        GROUP BY programa_desc ORDER BY m2026 DESC LIMIT 8
        """,
        params,
    ).fetchall()
    raw_years = {str(y): round(row_float(bp_row, f"m{y}"), 2) for y in range(2025, 2030)}
    totales = {k: v for k, v in raw_years.items() if not (k == "2025" and v == 0.0)}
    rango = "2026-2029" if "2025" not in totales else "2025-2029"
    block.update(
        {
            "disponible": True,
            "tipo": f"Presupuestado {rango} (no ejecutado)",
            "motivo_brecha": "",
            "moneda": "UYU",
            "totales_por_anio": totales,
            "top_programas_2026": [
                {
                    "programa": row_str(pr, "programa_desc"),
                    "monto_2026_uyu": round(row_float(pr, "m2026"), 2),
                }
                for pr in prog_rows
            ],
        }
    )
    return block


def _org_ejecucion(ctx: _OrgContext) -> dict[str, object]:
    block: dict[str, object] = {
        "disponible": False,
        "anio": 2025,
        "motivo_brecha": (
            "La Rendición de Cuentas de MEF (RC2025) solo publica ejecución presupuestal "
            "de Incisos de Administración Central, Poderes y organismos del Art. 220; los entes "
            "y servicios descentralizados del Art. 221 e Intendencias rinden por separado."
        ),
        "fuente": "MEF - Rendición de Cuentas 2025 (bal_gastos.csv)",
        "url_fuente": URLS["rc2025"],
        "actualizado_at": sync_ts(ctx.smap, "ejecucion"),
    }
    ej_where = "ue_entity_id = ?" if ctx.etype == "ue" else "organismo_entity_id = ?"
    try:
        ej_row = ctx.conn.execute(
            f"""
            SELECT COUNT(*) AS filas,
                   ROUND(SUM(COALESCE(credito_apertura, 0)), 2) AS cred_ap,
                   ROUND(SUM(COALESCE(modif_apertura, 0)), 2) AS modif,
                   ROUND(SUM(COALESCE(credito, 0)), 2) AS cred,
                   ROUND(SUM(COALESCE(obligado, 0)), 2) AS oblig,
                   ROUND(SUM(COALESCE(credito_anterior, 0)), 2) AS cred_ant,
                   ROUND(SUM(COALESCE(obligado_anterior, 0)), 2) AS oblig_ant
            FROM presupuesto_ejecucion WHERE {ej_where}
            """,
            (ctx.eid,),
        ).fetchone()
    except sqlite3.OperationalError:
        return block
    if not ej_row or row_int(ej_row, "filas") == 0:
        return block

    cred = row_float(ej_row, "cred")
    oblig = row_float(ej_row, "oblig")
    oblig_ant = row_float(ej_row, "oblig_ant")
    tg_rows = ctx.conn.execute(
        f"""
        SELECT COALESCE(NULLIF(tipo_gasto, ''), 'Otros') AS tg,
               ROUND(SUM(COALESCE(credito, 0)), 2) AS cred,
               ROUND(SUM(COALESCE(obligado, 0)), 2) AS oblig
        FROM presupuesto_ejecucion WHERE {ej_where}
        GROUP BY tg ORDER BY oblig DESC
        """,
        (ctx.eid,),
    ).fetchall()
    tp_rows = ctx.conn.execute(
        f"""
        SELECT programa_cod, prog_desc,
               ROUND(SUM(COALESCE(credito, 0)), 2) AS cred,
               ROUND(SUM(COALESCE(obligado, 0)), 2) AS oblig
        FROM presupuesto_ejecucion
        WHERE {ej_where} AND TRIM(COALESCE(prog_desc, '')) != ''
        GROUP BY programa_cod, prog_desc ORDER BY oblig DESC LIMIT 8
        """,
        (ctx.eid,),
    ).fetchall()
    block.update(
        {
            "disponible": True,
            "motivo_brecha": "",
            "moneda": "UYU",
            "credito_apertura": round(row_float(ej_row, "cred_ap"), 2),
            "modif_apertura": round(row_float(ej_row, "modif"), 2),
            "credito_vigente": round(cred, 2),
            "obligado": round(oblig, 2),
            "ejecucion_pct": safe_pct(oblig, cred),
            "credito_2024": round(row_float(ej_row, "cred_ant"), 2),
            "obligado_2024": round(oblig_ant, 2),
            "variacion_obligado_pct": (
                round(((oblig - oblig_ant) / oblig_ant) * 100.0, 1) if oblig_ant > 0 else None
            ),
            "por_tipo_gasto": [
                {
                    "tipo_gasto": row_str(r, "tg"),
                    "credito": round(row_float(r, "cred"), 2),
                    "obligado": round(row_float(r, "oblig"), 2),
                    "ejecucion_pct": safe_pct(row_float(r, "oblig"), row_float(r, "cred")),
                }
                for r in tg_rows
            ],
            "top_programas": [
                {
                    "programa_cod": row_str(r, "programa_cod"),
                    "programa": row_str(r, "prog_desc"),
                    "credito": round(row_float(r, "cred"), 2),
                    "obligado": round(row_float(r, "oblig"), 2),
                    "ejecucion_pct": safe_pct(row_float(r, "oblig"), row_float(r, "cred")),
                }
                for r in tp_rows
            ],
        }
    )
    return block


def _org_puestos(ctx: _OrgContext) -> dict[str, object]:
    block: dict[str, object] = {
        "disponible": False,
        "motivo_brecha": (
            "La nómina abierta de puestos y cargos políticos/confianza (P y Q) "
            "solo se publica para Incisos de Administración Central."
        ),
        "fuente": "MEF - Puestos de Trabajo",
        "url_fuente": URLS["presupuesto"],
        "actualizado_at": sync_ts(ctx.smap, "presupuesto"),
    }
    if not ctx.inc_sql:
        return block
    if ctx.etype == "ue" and ctx.ue_sql:
        pw_where = "CAST(inciso AS INT) = ? AND printf('%03d', CAST(unidad_ejecutora AS INT)) = ?"
        pw_params: list[object] = [int(ctx.inc_sql), ctx.ue_sql]
    else:
        pw_where = "CAST(inciso AS INT) = ?"
        pw_params = [int(ctx.inc_sql)]
    pw_row = ctx.conn.execute(
        f"""
        SELECT MAX(anio) AS anio, COUNT(*) AS filas,
               SUM(COALESCE(ocupado, 0)) AS ocupados,
               SUM(COALESCE(vacante, 0)) AS vacantes,
               ROUND(SUM(COALESCE(importe_tot, 0)), 2) AS importe_mensual_uyu
        FROM puestos_trabajo WHERE {pw_where}
        """,
        pw_params,
    ).fetchone()
    if not pw_row or row_int(pw_row, "filas") == 0:
        return block
    pq_rows = ctx.conn.execute(
        f"""
        SELECT escalafon, SUM(COALESCE(ocupado, 0)) AS ocupados,
               ROUND(SUM(COALESCE(importe_tot, 0)), 2) AS importe_mensual_uyu
        FROM puestos_trabajo WHERE {pw_where} AND escalafon IN ('P', 'Q')
        GROUP BY escalafon
        """,
        pw_params,
    ).fetchall()
    pq_map = {row_str(r, "escalafon"): r for r in pq_rows}
    p_oc = row_int(pq_map["P"], "ocupados") if "P" in pq_map else 0
    q_oc = row_int(pq_map["Q"], "ocupados") if "Q" in pq_map else 0
    pq_imp = sum(row_float(r, "importe_mensual_uyu") for r in pq_rows)
    block.update(
        {
            "disponible": True,
            "motivo_brecha": "",
            "anio": row_int(pw_row, "anio"),
            "ocupados": row_int(pw_row, "ocupados"),
            "vacantes": row_int(pw_row, "vacantes"),
            "importe_mensual_uyu": round(row_float(pw_row, "importe_mensual_uyu"), 2),
            "escalafones_pq": {
                "politicos_p_ocupados": p_oc,
                "confianza_q_ocupados": q_oc,
                "total_ocupados": p_oc + q_oc,
                "importe_mensual_uyu": round(pq_imp, 2),
            },
        }
    )
    return block


def _top_proveedores_por_moneda(
    ctx: _OrgContext,
    c_where: str,
    c_params: list[object],
    totals_cur: dict[str, dict[str, int | float]],
) -> dict[str, list[dict[str, object]]]:
    result: dict[str, list[dict[str, object]]] = {}
    for cur, cinfo in totals_cur.items():
        cur_total = float(cinfo["total"])
        if cur_total <= 0:
            continue
        rows = ctx.conn.execute(
            f"""
            SELECT c.proveedor_id_raw, c.proveedor_id_tipo, c.proveedor_id_masked,
                   COALESCE(e.canonical_name, c.proveedor_nombre_raw) AS nombre,
                   e.slug AS prov_slug,
                   COUNT(*) AS adjudicaciones,
                   ROUND(SUM(COALESCE(c.monto, 0)), 2) AS monto
            FROM compras_adjudicaciones c
            LEFT JOIN entities e ON e.entity_id = c.proveedor_entity_id
            WHERE {c_where} AND c.moneda = ? AND c.is_amount_anomaly = 0 AND c.monto > 0
              AND TRIM(COALESCE(c.proveedor_nombre_raw, '')) != ''
            GROUP BY COALESCE(c.proveedor_entity_id,
                              c.proveedor_id_masked || '|' || c.proveedor_nombre_raw)
            ORDER BY monto DESC LIMIT 8
            """,
            [*c_params, cur],
        ).fetchall()
        result[cur] = [
            {
                "nombre": row_str(pr, "nombre"),
                "rut": row_str(pr, "proveedor_id_raw")
                if row_str(pr, "proveedor_id_tipo") == "RUT_UY"
                else "",
                "id_display": row_str(pr, "proveedor_id_masked") or row_str(pr, "proveedor_id_raw"),
                "id_tipo": row_str(pr, "proveedor_id_tipo"),
                "slug": row_str(pr, "prov_slug")
                if row_str(pr, "prov_slug") and row_str(pr, "proveedor_id_tipo") == "RUT_UY"
                else "",
                "adjudicaciones": row_int(pr, "adjudicaciones"),
                "monto": round(row_float(pr, "monto"), 2),
                "pct_moneda": safe_pct(row_float(pr, "monto"), cur_total),
            }
            for pr in rows
        ]
    return result


def _org_compras(ctx: _OrgContext) -> dict[str, object]:
    base_where = "ue_entity_id = ?" if ctx.etype == "ue" else "organismo_entity_id = ?"
    base_params: list[object] = [ctx.eid]
    anios_disp = available_compras_years(ctx.conn, base_where, (ctx.eid,))
    evol_anual = evolucion_anual_compras(ctx.conn, base_where, base_params)

    c_where = f"{base_where} AND anio = ?" if ctx.anio_filtro is not None else base_where
    c_params: list[object] = (
        [*base_params, ctx.anio_filtro] if ctx.anio_filtro is not None else list(base_params)
    )
    tot_row = ctx.conn.execute(
        f"SELECT COUNT(*), MIN(fecha), MAX(fecha) FROM compras_adjudicaciones WHERE {c_where}",
        c_params,
    ).fetchone()
    c_total = int(tot_row[0]) if tot_row and tot_row[0] is not None else 0
    totals_cur, anom_cnt = totals_by_currency(ctx.conn, c_where, c_params)
    equiv_bcu = equivalente_uyu_bcu(ctx.conn, c_where, c_params)
    proc_rows = ctx.conn.execute(
        f"""
        SELECT tipo_compra, COUNT(*) AS cnt FROM compras_adjudicaciones
        WHERE {c_where} AND tipo_compra IS NOT NULL AND TRIM(tipo_compra) != ''
          AND tipo_compra != 'Adjudicación ARCE'
        GROUP BY tipo_compra ORDER BY cnt DESC
        """,
        c_params,
    ).fetchall()
    clasif_cnt = sum(row_int(r, "cnt") for r in proc_rows)
    dir_exc_cnt = sum(
        row_int(r, "cnt") for r in proc_rows if row_str(r, "tipo_compra") in DIRECT_OR_EXC
    )
    lic_cnt = sum(row_int(r, "cnt") for r in proc_rows if row_str(r, "tipo_compra") in LICITACIONES)
    rec_rows = ctx.conn.execute(
        f"""
        SELECT c.ocid, c.fecha, c.tipo_compra, c.titulo, c.moneda, c.monto,
               c.is_amount_anomaly, c.anomaly_reason, c.url_oficial,
               c.proveedor_id_tipo, c.proveedor_id_masked,
               COALESCE(e.canonical_name, c.proveedor_nombre_raw) AS prov_nombre,
               e.slug AS prov_slug, ue.slug AS ue_slug, ue.canonical_name AS ue_nombre
        FROM compras_adjudicaciones c
        LEFT JOIN entities e ON e.entity_id = c.proveedor_entity_id
        LEFT JOIN entities ue ON ue.entity_id = c.ue_entity_id
        WHERE {c_where}
        ORDER BY c.is_amount_anomaly DESC, c.fecha DESC, c.monto DESC LIMIT 25
        """,
        c_params,
    ).fetchall()
    return {
        "disponible": c_total > 0,
        "anio_filtro": ctx.anio_filtro,
        "anios_disponibles": anios_disp,
        "evolucion_anual": evol_anual,
        "equivalente_uyu_bcu": equiv_bcu,
        "motivo_brecha": (
            ""
            if c_total > 0
            else "No se registran adjudicaciones vinculadas en ARCE para este organismo/UE."
        ),
        "fecha_desde": str(tot_row[1] or "") if tot_row else "",
        "fecha_hasta": str(tot_row[2] or "") if tot_row else "",
        "total_adjudicaciones": c_total,
        "total_clasificados": clasif_cnt,
        "directa_y_excepcion_cantidad": dir_exc_cnt,
        "directa_y_excepcion_pct": safe_pct(dir_exc_cnt, clasif_cnt),
        "licitaciones_cantidad": lic_cnt,
        "licitaciones_pct": safe_pct(lic_cnt, clasif_cnt),
        "totales_por_moneda": totals_cur,
        "anomalias_excluidas_count": anom_cnt,
        "desglose_por_tipo": [
            {
                "tipo_compra": row_str(r, "tipo_compra"),
                "cantidad": row_int(r, "cnt"),
                "porcentaje": safe_pct(row_int(r, "cnt"), clasif_cnt),
            }
            for r in proc_rows
        ],
        "top_proveedores_por_moneda": _top_proveedores_por_moneda(
            ctx, c_where, c_params, totals_cur
        ),
        "recientes": [
            {
                "ocid": row_str(r, "ocid"),
                "fecha": row_str(r, "fecha"),
                "tipo_compra": row_str(r, "tipo_compra"),
                "titulo": row_str(r, "titulo"),
                "moneda": row_str(r, "moneda", "UYU"),
                "monto": round(row_float(r, "monto"), 2),
                "is_amount_anomaly": bool(row_int(r, "is_amount_anomaly")),
                "anomaly_reason": row_str(r, "anomaly_reason"),
                "proveedor_nombre": row_str(r, "prov_nombre"),
                "proveedor_id_display": row_str(r, "proveedor_id_masked"),
                "proveedor_slug": (
                    row_str(r, "prov_slug")
                    if row_str(r, "prov_slug") and row_str(r, "proveedor_id_tipo") == "RUT_UY"
                    else ""
                ),
                "ue_slug": row_str(r, "ue_slug"),
                "ue_nombre": row_str(r, "ue_nombre"),
                "url_oficial": row_str(r, "url_oficial") or URLS["arce"],
            }
            for r in rec_rows
        ],
        "fuente": "ARCE - Compras Estatales (OCDS)",
        "url_fuente": URLS["arce_ocds"],
        "actualizado_at": sync_ts(ctx.smap, "compras"),
    }


def _org_pedidos(ctx: _OrgContext) -> dict[str, object]:
    ped_rows = ctx.conn.execute(
        """
        SELECT p.id, p.fecha, p.autores, p.tema, p.estado,
               p.url_oficio, p.url_contestacion, p.url_fuente
        FROM entity_source_links l
        JOIN parlamento_pedidos p ON p.id = CAST(l.source_row_id AS INT)
        WHERE l.entity_id = ? AND l.source_table = 'parlamento_pedidos'
        ORDER BY p.fecha DESC
        """,
        (ctx.eid,),
    ).fetchall()
    ped_total = len(ped_rows)
    ped_cont = sum(1 for r in ped_rows if row_str(r, "estado").strip().upper() == "CONTESTADO")
    ped_sin = sum(1 for r in ped_rows if row_str(r, "estado").strip().upper() in NO_RESP_ESTADOS)

    ped_items: list[dict[str, object]] = []
    if ped_rows:
        pids = [row_int(r, "id") for r in ped_rows[:25]]
        ph = ",".join("?" for _ in pids)
        aut_by_pid: dict[int, list[dict[str, str]]] = defaultdict(list)
        for ar in ctx.conn.execute(
            f"""
            SELECT pa.pedido_id, pa.autor_raw, e.slug, e.canonical_name
            FROM pedido_autores pa
            LEFT JOIN entities e ON e.entity_id = pa.persona_entity_id
            WHERE pa.pedido_id IN ({ph})
            """,
            pids,
        ).fetchall():
            aut_by_pid[row_int(ar, "pedido_id")].append(
                {
                    "nombre": row_str(ar, "canonical_name") or row_str(ar, "autor_raw"),
                    "slug": row_str(ar, "slug"),
                }
            )
        ped_items = [
            {
                "id": row_int(r, "id"),
                "fecha": row_str(r, "fecha"),
                "tema": row_str(r, "tema"),
                "estado": row_str(r, "estado", "SIN DATO"),
                "autores_raw": row_str(r, "autores"),
                "autores_resueltos": aut_by_pid.get(row_int(r, "id"), []),
                "url_oficio": row_str(r, "url_oficio"),
                "url_contestacion": row_str(r, "url_contestacion"),
            }
            for r in ped_rows[:25]
        ]

    return {
        "disponible": ped_total > 0,
        "motivo_brecha": (
            ""
            if ped_total > 0
            else "No se registran pedidos de informes de Cámara de Representantes dirigidos "
            "directamente a este organismo en el dataset abierto actual."
        ),
        "total_pedidos": ped_total,
        "contestados": ped_cont,
        "sin_respuesta_o_vencidos": ped_sin,
        "tasa_no_respuesta_pct": safe_pct(ped_sin, ped_total),
        "items": ped_items,
        "fuente": "Parlamento del Uruguay - Pedidos de Informes (Diputados)",
        "url_fuente": URLS["parlamento_pedidos"],
        "actualizado_at": sync_ts(ctx.smap, "parlamento"),
    }


def _org_uaip_and_jutep(ctx: _OrgContext) -> tuple[dict[str, object], dict[str, object]]:
    u_all = ctx.conn.execute(
        """
        SELECT DISTINCT anio_informe, mes_informe, organismo_raw, reserva,
               contenido_tematico, resolucion, fecha_resolucion, url_fuente
        FROM uaip_reservas
        WHERE (
            organismo_entity_id = ?
            OR organismo_entity_id IN (SELECT entity_id FROM entities WHERE parent_entity_id = ?)
        )
        AND LENGTH(TRIM(COALESCE(anio_informe, ''))) = 4
        AND anio_informe GLOB '[0-9][0-9][0-9][0-9]'
        AND CAST(anio_informe AS INT) BETWEEN 2008 AND 2030
        ORDER BY anio_informe DESC, fecha_resolucion DESC
        """,
        (ctx.eid, ctx.eid),
    ).fetchall()
    has_legacy = any(row_str(r, "anio_informe") in ("2016", "2017", "2018") for r in u_all)
    uaip_block: dict[str, object] = {
        "disponible": len(u_all) > 0,
        "motivo_brecha": (
            "" if u_all else "No se registran reservas declaradas en UAIP para este organismo."
        ),
        "calidad_aviso": (
            "Advertencia de calidad en origen oficial: el CSV abierto de UAIP presenta "
            "filas con columnas desplazadas en algunos informes 2016-2018."
            if has_legacy
            else ""
        ),
        "total_reservas": len(u_all),
        "items": [row_to_dict(r) for r in u_all[:20]],
        "fuente": "UAIP - Registro de Información Reservada",
        "url_fuente": URLS["uaip"],
        "actualizado_at": sync_ts(ctx.smap, "uaip"),
    }

    j_total = scalar_int(
        ctx.conn,
        """
        SELECT COUNT(*) FROM jutep_declaraciones
        WHERE organismo_entity_id = ?
           OR organismo_entity_id IN (SELECT entity_id FROM entities WHERE parent_entity_id = ?)
        """,
        (ctx.eid, ctx.eid),
    )
    j_rows = ctx.conn.execute(
        """
        SELECT d.id, d.nombre, d.cargo, d.organismo, d.anio, d.tipo_declaracion,
               d.apellidos_pdf, d.nombres_pdf, d.metodo_extraccion, d.match_confidence,
               d.url_pagina, d.url_pdf,
               COALESCE(p.slug, '') AS persona_slug,
               COALESCE(p.canonical_name, '') AS persona_nombre
        FROM jutep_declaraciones d
        LEFT JOIN entities p ON p.entity_id = d.persona_entity_id
        WHERE d.organismo_entity_id = ?
           OR d.organismo_entity_id IN (SELECT entity_id FROM entities WHERE parent_entity_id = ?)
        ORDER BY COALESCE(d.anio, 0) DESC, d.nombre ASC LIMIT 25
        """,
        (ctx.eid, ctx.eid),
    ).fetchall()
    jutep_block: dict[str, object] = {
        "disponible": j_total > 0,
        "motivo_brecha": (
            ""
            if j_total > 0
            else "No se encontraron declaraciones juradas indexadas en JUTEP para este organismo."
        ),
        "total": j_total,
        "items": [
            {
                "id": row_int(r, "id"),
                "nombre": (
                    row_str(r, "persona_nombre")
                    or f"{row_str(r, 'nombres_pdf')} {row_str(r, 'apellidos_pdf')}".strip()
                    or row_str(r, "nombre")
                ),
                "cargo": row_str(r, "cargo"),
                "organismo": row_str(r, "organismo"),
                "anio": row_opt_str(r, "anio"),
                "tipo_declaracion": row_str(r, "tipo_declaracion"),
                "metodo_extraccion": row_str(r, "metodo_extraccion"),
                "match_confidence": row_str(r, "match_confidence"),
                "persona_slug": row_str(r, "persona_slug"),
                "url_pagina": row_str(r, "url_pagina") or URLS["jutep_ddjj"],
                "url_pdf": row_str(r, "url_pdf"),
            }
            for r in j_rows
        ],
        "fuente": "JUTEP - Publicación de Declaraciones Juradas de Bienes e Ingresos",
        "url_fuente": URLS["jutep_ddjj"],
        "actualizado_at": sync_ts(ctx.smap, "jutep"),
    }
    return (uaip_block, jutep_block)


def _org_tramites_and_datasets(ctx: _OrgContext) -> tuple[dict[str, object], dict[str, object]]:
    alias_norms = [
        row_str(r, "alias_norm")
        for r in ctx.conn.execute(
            "SELECT DISTINCT alias_norm FROM entity_aliases WHERE entity_id = ?", (ctx.eid,)
        ).fetchall()
        if row_str(r, "alias_norm")
    ]
    tr_total = 0
    tr_items: list[dict[str, object]] = []
    ds_total = 0
    ds_items: list[dict[str, object]] = []
    if alias_norms:
        ph = ",".join("?" for _ in alias_norms)
        tr_total = scalar_int(
            ctx.conn,
            f"SELECT COUNT(*) FROM tramites_estado "
            f"WHERE NORM(institucion) IN ({ph}) OR NORM(institucion_padre) IN ({ph})",
            (*alias_norms, *alias_norms),
        )
        tr_items = [
            row_to_dict(r)
            for r in ctx.conn.execute(
                f"SELECT id, nombre, institucion, que_es, tiene_costo, url_tramite, url_online "
                f"FROM tramites_estado "
                f"WHERE NORM(institucion) IN ({ph}) OR NORM(institucion_padre) IN ({ph}) "
                f"ORDER BY nombre ASC LIMIT 12",
                (*alias_norms, *alias_norms),
            ).fetchall()
        ]
        ds_total = scalar_int(
            ctx.conn,
            f"SELECT COUNT(*) FROM datasets_catalogo WHERE NORM(organization) IN ({ph})",
            tuple(alias_norms),
        )
        ds_items = [
            row_to_dict(r)
            for r in ctx.conn.execute(
                f"SELECT id, title, organization, formats, metadata_modified, url "
                f"FROM datasets_catalogo WHERE NORM(organization) IN ({ph}) "
                f"ORDER BY metadata_modified DESC LIMIT 10",
                tuple(alias_norms),
            ).fetchall()
        ]
    tramites_block: dict[str, object] = {
        "disponible": tr_total > 0,
        "motivo_brecha": (
            "" if tr_total > 0 else "No se encontraron trámites bajo este nombre en gub.uy."
        ),
        "total": tr_total,
        "items": tr_items,
        "fuente": "AGESIC - Catálogo de Trámites y Servicios (gub.uy)",
        "url_fuente": URLS["tramites"],
        "actualizado_at": sync_ts(ctx.smap, "tramites"),
    }
    datasets_block: dict[str, object] = {
        "disponible": ds_total > 0,
        "motivo_brecha": (
            ""
            if ds_total > 0
            else "No se encontraron datasets publicados bajo este organismo en CKAN."
        ),
        "total": ds_total,
        "items": ds_items,
        "fuente": "Catálogo Nacional de Datos Abiertos (CKAN)",
        "url_fuente": URLS["catalogo"],
        "actualizado_at": sync_ts(ctx.smap, "catalogo"),
    }
    return (tramites_block, datasets_block)


def get_organismo_profile(
    conn: sqlite3.Connection, slug: str, anio: int | None = None
) -> dict[str, object] | None:
    """Return the full cross-source profile for an organism or Unidad Ejecutora."""
    ent = conn.execute(
        "SELECT * FROM entities WHERE slug = ? AND entity_type IN ('organismo', 'ue')",
        (slug.strip(),),
    ).fetchone()
    if not ent:
        return None
    eid = row_str(ent, "entity_id")
    etype = row_str(ent, "entity_type")
    meta = parse_meta(ent["metadata_json"])
    inc_cod = meta_str(meta, "inciso_cod")
    ue_cod = meta_str(meta, "ue_cod")
    parent_obj: dict[str, str] | None = None
    parent_id = row_opt_str(ent, "parent_entity_id")
    if parent_id:
        pr = conn.execute(
            "SELECT slug, canonical_name, short_name FROM entities WHERE entity_id = ?",
            (parent_id,),
        ).fetchone()
        if pr:
            parent_obj = {
                "slug": row_str(pr, "slug"),
                "canonical_name": row_str(pr, "canonical_name"),
                "short_name": row_str(pr, "short_name"),
            }
    child_ues: list[dict[str, object]] = []
    if etype == "organismo":
        child_ues = [
            {
                "slug": row_str(cr, "slug"),
                "canonical_name": row_str(cr, "canonical_name"),
                "short_name": row_str(cr, "short_name"),
                "ue_cod": meta_str(parse_meta(cr["metadata_json"]), "ue_cod"),
                "compras_count": row_int(cr, "compras_count"),
            }
            for cr in conn.execute(
                """
                SELECT e.slug, e.canonical_name, e.short_name, e.metadata_json,
                       (SELECT COUNT(*) FROM compras_adjudicaciones c
                        WHERE c.ue_entity_id = e.entity_id) AS compras_count
                FROM entities e WHERE e.parent_entity_id = ? AND e.entity_type = 'ue'
                ORDER BY compras_count DESC, e.canonical_name ASC
                """,
                (eid,),
            ).fetchall()
        ]

    ctx = _OrgContext(
        conn=conn,
        eid=eid,
        etype=etype,
        inc_sql=str(int(inc_cod)) if inc_cod.isdigit() else "",
        ue_sql=ue_cod,
        smap=sync_map(conn),
        anio_filtro=normalize_year_filter(anio),
    )
    uaip_block, jutep_block = _org_uaip_and_jutep(ctx)
    tramites_block, datasets_block = _org_tramites_and_datasets(ctx)
    return {
        "identidad": {
            "entity_id": eid,
            "entity_type": etype,
            "slug": row_str(ent, "slug"),
            "canonical_name": row_str(ent, "canonical_name"),
            "short_name": row_str(ent, "short_name"),
            "subtitle": row_str(ent, "subtitle"),
            "clasificacion": meta_str(meta, "clasificacion"),
            "inciso_cod": inc_cod,
            "ue_cod": ue_cod,
            "parent": parent_obj,
            "child_ues": child_ues,
        },
        "presupuesto": _org_presupuesto(ctx),
        "presupuesto_ejecutado": _org_ejecucion(ctx),
        "puestos": _org_puestos(ctx),
        "compras": _org_compras(ctx),
        "pedidos_informes": _org_pedidos(ctx),
        "uaip_reservas": uaip_block,
        "declaraciones_jutep": jutep_block,
        "tramites": tramites_block,
        "datasets": datasets_block,
    }
