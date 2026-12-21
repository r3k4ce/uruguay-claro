"""Deterministic query layer for Uruguay Claro's Entity Hub (Phase 1).

100% SQLite-driven (zero LLM calls, compatible with READONLY_DB=1).
Enforces:
- Strict currency separation (never mixes UYU / USD / UI / EUR).
- Quarantined OCDS anomalies excluded from aggregate totals and rankings.
- Honest coverage flags (disponible=False + plain-Spanish motivo_brecha, never misleading 0).
- Platform-wide C.I. privacy (blocks C.I. search, never exposes full C.I.).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from typing import Any

from db import get_sync_metadata
from entity_ids import classify_provider_id, is_ci_query, norm_text

_URLS = {
    "arce": "https://www.comprasestatales.gub.uy/",
    "arce_ocds": "https://data.open-contracting.org/es/publication/43",
    "rupe": "https://catalogodatos.gub.uy/dataset/arce-registro-unico-de-proveedores-del-estado-rupe-2026",
    "presupuesto": "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029",
    "rc2025": "https://www.gub.uy/ministerio-economia-finanzas/datos-y-estadisticas/datos/rendicion-cuentas-balance-ejecucion-presupuestal-ejercicio-2025-datos",
    "bcu_fx": "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx",
    "parlamento_pedidos": "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-pedidos-de-informes-de-la-camara-de-representantes",
    "parlamento_diputados": "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-nomina-de-representantes-nacionales",
    "parlamento_senadores": "https://parlamento.gub.uy/camarasycomisiones/senadores/plenario/integracion",
    "parlamento_asistencias": "https://parlamento.gub.uy/camarasycomisiones/representantes/transparencia/datos-abiertos/asistencia-a-sesiones",
    "parlamento_asistencias_senado": "https://parlamento.gub.uy/camarasycomisiones/senadores/transparencia/datos-abiertos/asistencia-a-sesiones",
    "parlamento_proyectos": "https://parlamento.gub.uy/camarasycomisiones/senadores/transparencia/datos-abiertos/asuntos-entrados",
    "parlamento_remun": "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-remuneraciones-de-la-camara-de-representantes",
    "parlamento_remun_senado": "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-remuneraciones-de-la-camara-de-senadores",
    "jutep_ddjj": "https://www.gub.uy/junta-transparencia-etica-publica/politicas-y-gestion/publicacion-declaraciones-juradas-bienes-ingresos",
    "jutep_omisos": "https://catalogodatos.gub.uy/dataset/jutep-funcionarios_declarados_omisos",
    "jutep_candidatos": "https://catalogodatos.gub.uy/dataset/jutep-candidatos_a_elecciones_departamentales_2025_en_incumplimiento",
    "uaip": "https://catalogodatos.gub.uy/api/3/action/datastore_search?resource_id=d2f97ce8-6023-4f2a-92a0-7744a7075e15",
    "tramites": "https://www.gub.uy/tramites/",
    "catalogo": "https://catalogodatos.gub.uy/",
    "tcr": "https://www.gub.uy/tribunal-cuentas/",
}

_DIRECT_OR_EXC = ("Compra Directa", "Compra por Excepción")
_LICITACIONES = ("Licitación Pública", "Licitación Abreviada")
_NO_RESP_ESTADOS = ("VENCIDO", "SIN CONTESTAR", "NO ENTREGADO")


def _safe_pct(part: int | float, total: int | float) -> float:
    if not total or total <= 0:
        return 0.0
    return round((float(part) / float(total)) * 100.0, 1)


def _fts_expr(query: str) -> str:
    tokens = [t for t in norm_text(query).split() if len(t) >= 2][:8]
    if not tokens:
        return ""
    return " AND ".join(f'"{t}"*' for t in tokens)


def _sync_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    return {r["source"]: r for r in get_sync_metadata(conn)}


def _sync_ts(smap: dict[str, dict[str, Any]], key: str) -> str:
    row = smap.get(key)
    return str(row.get("last_success_at") or "") if row else ""


def _parse_meta(raw: Any) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        obj = json.loads(raw) if isinstance(raw, str) else raw
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _privacy_block_payload(q: str) -> dict[str, Any]:
    return {
        "query": q,
        "blocked_privacy": True,
        "aviso": "Por protección de datos personales (Ley 18.331) no se permiten búsquedas por Cédula de Identidad.",
        "organismos": [],
        "proveedores": [],
        "personas": [],
        "proyectos": [],
        "normas": [],
        "tramites": [],
    }


def _totals_by_currency(
    conn: sqlite3.Connection,
    where_sql: str,
    params: list[Any],
) -> tuple[dict[str, dict[str, Any]], int]:
    """Return (totales_por_moneda_excl_anomalias, anomalias_excluidas_count)."""
    cur_rows = conn.execute(
        f"""
        SELECT COALESCE(NULLIF(UPPER(TRIM(moneda)), ''), 'UYU') AS cur,
               COUNT(*) AS cnt,
               SUM(CASE WHEN COALESCE(monto, 0) > 0 THEN 1 ELSE 0 END) AS cnt_pos,
               SUM(CASE WHEN COALESCE(monto, 0) <= 0 THEN 1 ELSE 0 END) AS cnt_zero,
               ROUND(SUM(COALESCE(monto, 0)), 2) AS tot
        FROM compras_adjudicaciones
        WHERE {where_sql} AND is_amount_anomaly = 0
        GROUP BY cur
        ORDER BY cnt DESC
        """,
        params,
    ).fetchall()
    totals = {
        str(r["cur"]): {
            "cantidad": int(r["cnt"] or 0),
            "cantidad_con_monto": int(r["cnt_pos"] or 0),
            "cantidad_sin_monto": int(r["cnt_zero"] or 0),
            "total": round(float(r["tot"] or 0), 2),
        }
        for r in cur_rows
    }
    anom_row = conn.execute(
        f"SELECT COUNT(*) FROM compras_adjudicaciones WHERE {where_sql} AND is_amount_anomaly = 1",
        params,
    ).fetchone()
    return (totals, int(anom_row[0]) if anom_row else 0)


def _fx_latest_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    try:
        rows = conn.execute(
            """
            SELECT f.moneda, f.fecha, f.compra_uyu, f.venta_uyu, f.valor_uyu
            FROM fx_oficial_bcu f
            JOIN (SELECT moneda, MAX(fecha) AS mf FROM fx_oficial_bcu GROUP BY moneda) m
              ON m.moneda = f.moneda AND m.mf = f.fecha
            """
        ).fetchall()
        return {
            str(r["moneda"]): {
                "fecha": str(r["fecha"]),
                "compra_uyu": round(float(r["compra_uyu"] or 0), 4),
                "venta_uyu": round(float(r["venta_uyu"] or 0), 4),
                "valor_uyu": round(float(r["valor_uyu"] or 0), 4),
            }
            for r in rows
        }
    except sqlite3.OperationalError:
        return {}


def _evolucion_anual_compras(
    conn: sqlite3.Connection,
    where_sql: str,
    params: list[Any],
) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT anio, moneda,
               COUNT(*) AS cantidad,
               ROUND(SUM(COALESCE(monto, 0)), 2) AS total_monto,
               ROUND(SUM(COALESCE(monto_uyu_bcu, 0)), 2) AS total_uyu_bcu
        FROM compras_adjudicaciones
        WHERE {where_sql} AND is_amount_anomaly = 0 AND anio BETWEEN 2024 AND 2030
        GROUP BY anio, moneda
        ORDER BY anio DESC, cantidad DESC
        """,
        params,
    ).fetchall()
    by_yr: dict[int, dict[str, Any]] = {}
    for r in rows:
        yr = int(r["anio"])
        b = by_yr.setdefault(
            yr,
            {"anio": yr, "cantidad": 0, "totales_por_moneda": {}, "total_uyu_bcu": 0.0},
        )
        cur = str(r["moneda"] or "UYU").upper()
        cnt = int(r["cantidad"] or 0)
        b["cantidad"] += cnt
        b["totales_por_moneda"][cur] = {
            "cantidad": cnt,
            "total": round(float(r["total_monto"] or 0), 2),
        }
        b["total_uyu_bcu"] = round(b["total_uyu_bcu"] + float(r["total_uyu_bcu"] or 0), 2)
    return [by_yr[k] for k in sorted(by_yr.keys(), reverse=True)]


def _equivalente_uyu_bcu(
    conn: sqlite3.Connection,
    where_sql: str,
    params: list[Any],
) -> dict[str, Any]:
    row = conn.execute(
        f"""
        SELECT ROUND(SUM(CASE WHEN monto_uyu_bcu IS NOT NULL THEN monto_uyu_bcu ELSE 0 END), 2) AS tot,
               SUM(CASE WHEN monto_uyu_bcu IS NOT NULL THEN 1 ELSE 0 END) AS conv,
               COUNT(*) AS total
        FROM compras_adjudicaciones
        WHERE {where_sql} AND is_amount_anomaly = 0 AND COALESCE(monto, 0) > 0
        """,
        params,
    ).fetchone()
    tot = float(row["tot"] or 0) if row else 0.0
    conv = int(row["conv"] or 0) if row else 0
    total = int(row["total"] or 0) if row else 0
    return {
        "disponible": conv > 0,
        "total_uyu_bcu": round(tot, 2),
        "convertidos": conv,
        "total_con_monto": total,
        "cobertura_pct": _safe_pct(conv, total),
        "nota": "Conversión opcional a pesos uruguayos usando cotización oficial BCU de la fecha de adjudicación (o último día hábil previo). Excluye montos en cuarentena.",
        "url_fuente": _URLS["bcu_fx"],
    }


def _available_compras_years(conn: sqlite3.Connection) -> list[int]:
    rows = conn.execute(
        "SELECT DISTINCT anio FROM compras_adjudicaciones WHERE anio BETWEEN 2024 AND 2030 ORDER BY anio DESC"
    ).fetchall()
    return [int(r[0]) for r in rows]


# ==============================================================================
# Overview & Search
# ==============================================================================

def get_hub_overview(conn: sqlite3.Connection, anio: int | None = None) -> dict[str, Any]:
    smap = _sync_map(conn)
    type_rows = conn.execute("SELECT entity_type, COUNT(*) AS cnt FROM entities GROUP BY entity_type").fetchall()
    counts = {str(r["entity_type"]): int(r["cnt"]) for r in type_rows}
    rupe_cnt = conn.execute("SELECT COUNT(*) FROM rupe_proveedores").fetchone()[0]
    uaip_cnt = conn.execute("SELECT COUNT(*) FROM uaip_reservas").fetchone()[0]
    pedidos_cnt = conn.execute("SELECT COUNT(*) FROM parlamento_pedidos").fetchone()[0]
    review_cnt = conn.execute("SELECT COUNT(*) FROM entity_match_review").fetchone()[0]
    sen_cnt = conn.execute(
        "SELECT COUNT(*) FROM entities WHERE entity_type='persona' AND json_extract(metadata_json, '$.camara') = 'Cámara de Senadores'"
    ).fetchone()[0]
    dip_cnt = conn.execute(
        "SELECT COUNT(*) FROM entities WHERE entity_type='persona' AND json_extract(metadata_json, '$.camara') = 'Cámara de Representantes'"
    ).fetchone()[0]
    proy_cnt = conn.execute("SELECT COUNT(*) FROM parlamento_proyectos").fetchone()[0]
    jutep_dec_cnt = conn.execute("SELECT COUNT(*) FROM jutep_declaraciones").fetchone()[0]
    jutep_om_cnt = conn.execute("SELECT COUNT(*) FROM jutep_omisos").fetchone()[0]

    anio_filtro = int(anio) if (anio and 2015 <= int(anio) <= 2030) else None
    ov_where = "anio = ?" if anio_filtro else "1=1"
    ov_params: list[Any] = [anio_filtro] if anio_filtro else []
    totals, anom_cnt = _totals_by_currency(conn, ov_where, ov_params)
    fecha_row = conn.execute(f"SELECT MIN(fecha) AS f_min, MAX(fecha) AS f_max FROM compras_adjudicaciones WHERE {ov_where}", ov_params).fetchone()
    fecha_min = str(fecha_row["f_min"] or "") if fecha_row else ""
    fecha_max = str(fecha_row["f_max"] or "") if fecha_row else ""
    anios_disp = _available_compras_years(conn)
    compras_por_anio = _evolucion_anual_compras(conn, "1=1", [])
    fx_ultimo = _fx_latest_map(conn)
    try:
        ejec_cnt = int(conn.execute("SELECT COUNT(*) FROM presupuesto_ejecucion").fetchone()[0])
    except sqlite3.OperationalError:
        ejec_cnt = 0

    # Procedure breakdown national
    proc_rows = conn.execute(
        """
        SELECT tipo_compra, COUNT(*) AS cnt
        FROM compras_adjudicaciones
        WHERE tipo_compra IS NOT NULL AND TRIM(tipo_compra) != '' AND tipo_compra != 'Adjudicación ARCE'
        GROUP BY tipo_compra
        """
    ).fetchall()
    clasificados = sum(int(r["cnt"]) for r in proc_rows)
    dir_exc = sum(int(r["cnt"]) for r in proc_rows if str(r["tipo_compra"]) in _DIRECT_OR_EXC)

    # Top organismos by direct purchases (mapped entities only, min 25 classified awards)
    top_dir = conn.execute(
        """
        SELECT e.slug, e.canonical_name, e.short_name,
               COUNT(*) AS total,
               SUM(CASE WHEN c.tipo_compra IN ('Compra Directa', 'Compra por Excepción') THEN 1 ELSE 0 END) AS dir_exc
        FROM compras_adjudicaciones c
        JOIN entities e ON e.entity_id = c.organismo_entity_id
        WHERE c.tipo_compra IS NOT NULL AND c.tipo_compra != 'Adjudicación ARCE'
        GROUP BY e.entity_id
        HAVING COUNT(*) >= 25
        ORDER BY (CAST(dir_exc AS FLOAT) / COUNT(*)) DESC, dir_exc DESC
        LIMIT 5
        """
    ).fetchall()

    # Top organismos by unanswered pedidos
    top_ped = conn.execute(
        """
        SELECT e.slug, e.canonical_name, e.short_name,
               COUNT(*) AS total,
               SUM(CASE WHEN UPPER(TRIM(p.estado)) IN ('VENCIDO', 'SIN CONTESTAR', 'NO ENTREGADO') THEN 1 ELSE 0 END) AS sin_resp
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

    # Top clean UYU suppliers (excluding anomalies)
    top_prov_uyu = conn.execute(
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

    resolver_meta = smap.get("entity_resolver") or {}

    return {
        "counts": {
            "organismos": counts.get("organismo", 0),
            "ues": counts.get("ue", 0),
            "proveedores_con_adjudicaciones": counts.get("proveedor", 0),
            "rupe_total": int(rupe_cnt),
            "personas": counts.get("persona", 0),
            "senadores": int(sen_cnt),
            "diputados": int(dip_cnt),
            "proyectos_ley": int(proy_cnt),
            "jutep_declaraciones": int(jutep_dec_cnt),
            "jutep_omisos": int(jutep_om_cnt),
            "pedidos_informes": int(pedidos_cnt),
            "uaip_reservas": int(uaip_cnt),
            "pendientes_revision": int(review_cnt),
        },
        "compras_fecha_desde": fecha_min,
        "compras_fecha_hasta": fecha_max,
        "compras_anio_filtro": anio_filtro,
        "compras_anios_disponibles": anios_disp,
        "compras_por_anio": compras_por_anio,
        "fx_ultimo": fx_ultimo,
        "ejecucion_2025_disponible": ejec_cnt > 0,
        "compras_totales_por_moneda": totals,
        "anomalias_excluidas_count": anom_cnt,
        "compras_directas_y_excepcion_pct": _safe_pct(dir_exc, clasificados),
        "compras_procedimientos_clasificados": clasificados,
        "spotlights": {
            "organismos_compra_directa": [
                {
                    "slug": str(r["slug"]),
                    "canonical_name": str(r["canonical_name"]),
                    "short_name": str(r["short_name"] or ""),
                    "total_clasificados": int(r["total"]),
                    "directas_y_excepciones": int(r["dir_exc"]),
                    "pct": _safe_pct(int(r["dir_exc"]), int(r["total"])),
                }
                for r in top_dir
            ],
            "organismos_pedidos_sin_respuesta": [
                {
                    "slug": str(r["slug"]),
                    "canonical_name": str(r["canonical_name"]),
                    "short_name": str(r["short_name"] or ""),
                    "total_pedidos": int(r["total"]),
                    "sin_respuesta": int(r["sin_resp"]),
                    "pct": _safe_pct(int(r["sin_resp"]), int(r["total"])),
                }
                for r in top_ped
            ],
            "top_proveedores_uyu": [
                {
                    "slug": str(r["slug"]),
                    "rut": _parse_meta(r["metadata_json"]).get("rut_12") or str(r["slug"]),
                    "canonical_name": str(r["canonical_name"]),
                    "adjudicaciones": int(r["adjudicaciones"]),
                    "organismos_distintos": int(r["organismos_distintos"]),
                    "total_uyu": round(float(r["total_uyu"] or 0), 2),
                }
                for r in top_prov_uyu
            ],
        },
        "cobertura": {
            "detalle": str(resolver_meta.get("detail") or ""),
            "actualizado_at": str(resolver_meta.get("last_success_at") or ""),
        },
        "frescura": [
            {
                "source": k,
                "status": str(v.get("status") or ""),
                "rows_after": int(v.get("rows_after") or 0),
                "last_success_at": str(v.get("last_success_at") or ""),
            }
            for k, v in smap.items()
        ],
    }


def search_hub(
    conn: sqlite3.Connection,
    q: str,
    entity_type: str = "all",
    limit: int = 12,
) -> dict[str, Any]:
    q_clean = str(q or "").strip()
    if is_ci_query(q_clean):
        return _privacy_block_payload(q_clean)

    lim = max(1, min(int(limit or 12), 25))
    et = str(entity_type or "all").strip().lower()
    if not q_clean:
        return {
            "query": "",
            "blocked_privacy": False,
            "organismos": [],
            "proveedores": [],
            "personas": [],
            "proyectos": [],
            "normas": [],
            "tramites": [],
        }

    q_norm = norm_text(q_clean)
    q_digits = re.sub(r"\D+", "", q_clean)
    fts = _fts_expr(q_clean)

    org_map: dict[str, dict[str, Any]] = {}
    prov_map: dict[str, dict[str, Any]] = {}
    pers_map: dict[str, dict[str, Any]] = {}

    def _add_ent(row: sqlite3.Row, score: int) -> None:
        eid = str(row["entity_id"])
        etype = str(row["entity_type"])
        meta = _parse_meta(row["metadata_json"])
        item = {
            "entity_id": eid,
            "entity_type": etype,
            "slug": str(row["slug"]),
            "canonical_name": str(row["canonical_name"]),
            "short_name": str(row["short_name"] or ""),
            "subtitle": str(row["subtitle"] or ""),
            "rut": str(meta.get("rut_12") or ""),
            "en_rupe": bool(meta.get("en_rupe", False)),
            "_score": score,
        }
        if etype in ("organismo", "ue") and et in ("all", "organismo", "ue"):
            prev = org_map.get(eid)
            if prev is None or score > prev["_score"]:
                org_map[eid] = item
        elif etype == "proveedor" and et in ("all", "proveedor"):
            prev = prov_map.get(eid)
            if prev is None or score > prev["_score"]:
                prov_map[eid] = item
        elif etype == "persona" and et in ("all", "persona"):
            prev = pers_map.get(eid)
            if prev is None or score > prev["_score"]:
                pers_map[eid] = item

    # 1. Exact RUT lookup
    if len(q_digits) == 12 and et in ("all", "proveedor"):
        for r in conn.execute(
            "SELECT * FROM entities WHERE canonical_key = ? OR entity_id = ?",
            (f"rut:{q_digits}", f"prov:rut-{q_digits}"),
        ).fetchall():
            _add_ent(r, 100)

    # 2. Exact alias / short_name boost
    if q_norm:
        for r in conn.execute(
            """
            SELECT DISTINCT e.*
            FROM entity_aliases a
            JOIN entities e ON e.entity_id = a.entity_id
            WHERE a.alias_norm = ?
            LIMIT 10
            """,
            (q_norm,),
        ).fetchall():
            sc = 95 if str(r["entity_type"]) == "organismo" else 90
            _add_ent(r, sc)

    # 3. FTS5 search over entity_search_fts
    if fts:
        try:
            for r in conn.execute(
                """
                SELECT e.*, bm25(entity_search_fts) AS rank
                FROM entity_search_fts
                JOIN entities e ON e.rowid = entity_search_fts.rowid
                WHERE entity_search_fts MATCH ?
                ORDER BY
                    CASE e.entity_type WHEN 'organismo' THEN 0 WHEN 'ue' THEN 1 WHEN 'persona' THEN 2 ELSE 3 END,
                    rank
                LIMIT ?
                """,
                (fts, lim * 3),
            ).fetchall():
                base_sc = 70 if str(r["entity_type"]) == "organismo" else (60 if str(r["entity_type"]) == "ue" else 55)
                if norm_text(r["short_name"]) == q_norm:
                    base_sc = 98
                elif q_norm and norm_text(r["canonical_name"]).startswith(q_norm):
                    base_sc += 10
                _add_ent(r, base_sc)
        except sqlite3.OperationalError:
            pass

    # 4. RUPE fallback for suppliers without ARCE 2026 awards (exclude BAJA/inactive from noisy text matches)
    if et in ("all", "proveedor") and len(prov_map) < lim:
        seen_ruts = {v["rut"] for v in prov_map.values() if v.get("rut")}
        if len(q_digits) == 12 and q_digits not in seen_ruts:
            rr = conn.execute(
                "SELECT rut_12, denominacion, departamento, estado FROM rupe_proveedores WHERE rut_12 = ? AND id_tipo = 'RUT_UY' LIMIT 1",
                (q_digits,),
            ).fetchone()
            if rr:
                rut = str(rr["rut_12"])
                prov_map[f"rupe:{rut}"] = {
                    "entity_id": f"rupe:{rut}",
                    "entity_type": "proveedor",
                    "slug": rut,
                    "canonical_name": str(rr["denominacion"]),
                    "short_name": "",
                    "subtitle": f"RUT {rut} · {rr['departamento'] or ''} · {rr['estado'] or ''} · RUPE (sin adjudicaciones 2026)".replace(" ·  · ", " · "),
                    "rut": rut,
                    "en_rupe": True,
                    "_score": 85,
                }
                seen_ruts.add(rut)
        skip_rupe_text = et == "all" and q_norm in ("tramite", "tramites", "ley", "leyes", "decreto")
        if fts and not skip_rupe_text:
            try:
                for rr in conn.execute(
                    """
                    SELECT r.rut_12, r.denominacion, r.departamento, r.estado
                    FROM rupe_fts
                    JOIN rupe_proveedores r ON r.rowid = rupe_fts.rowid
                    WHERE rupe_fts MATCH ? AND r.id_tipo = 'RUT_UY' AND r.rut_12 != ''
                      AND UPPER(COALESCE(r.estado, '')) = 'ACTIVO'
                    LIMIT ?
                    """,
                    (fts, lim),
                ).fetchall():
                    rut = str(rr["rut_12"])
                    if rut in seen_ruts:
                        continue
                    seen_ruts.add(rut)
                    prov_map[f"rupe:{rut}"] = {
                        "entity_id": f"rupe:{rut}",
                        "entity_type": "proveedor",
                        "slug": rut,
                        "canonical_name": str(rr["denominacion"]),
                        "short_name": "",
                        "subtitle": f"RUT {rut} · {rr['departamento'] or 'Uruguay'} · ACTIVO en RUPE · Sin adjudicaciones 2026",
                        "rut": rut,
                        "en_rupe": True,
                        "_score": 30,
                    }
            except sqlite3.OperationalError:
                pass

    # 5. Direct matches in normas, tramites & proyectos (when searching 'all')
    normas_out: list[dict[str, Any]] = []
    tramites_out: list[dict[str, Any]] = []
    proyectos_out: list[dict[str, Any]] = []
    if et == "all" and fts:
        try:
            p_rows = conn.execute(
                """
                SELECT p.fecha, p.asunto, p.carpetas, p.titulo, p.url_ficha
                FROM parlamento_proyectos_fts
                JOIN parlamento_proyectos p ON p.id = parlamento_proyectos_fts.rowid
                WHERE parlamento_proyectos_fts MATCH ?
                ORDER BY p.fecha DESC
                LIMIT 5
                """,
                (fts,),
            ).fetchall()
            proyectos_out = [
                {
                    "fecha": str(r["fecha"] or ""),
                    "asunto": str(r["asunto"] or ""),
                    "carpetas": str(r["carpetas"] or ""),
                    "titulo": str(r["titulo"] or ""),
                    "url_ficha": str(r["url_ficha"] or ""),
                }
                for r in p_rows
            ]
        except sqlite3.OperationalError:
            pass
        try:
            n_rows = conn.execute(
                """
                SELECT a.norma_id, n.nombre_norma, n.url_oficial, a.nro_articulo, a.titulo_articulo,
                       SUBSTR(COALESCE(a.texto_articulo, ''), 1, 140) AS extracto
                FROM articulos_fts
                JOIN articulos a ON a.id = articulos_fts.rowid
                JOIN normas n ON n.id = a.norma_id
                WHERE articulos_fts MATCH ?
                LIMIT 4
                """,
                (fts,),
            ).fetchall()
            normas_out = [
                {
                    "norma_id": str(r["norma_id"]),
                    "nombre_norma": str(r["nombre_norma"]),
                    "nro_articulo": str(r["nro_articulo"]),
                    "titulo_articulo": str(r["titulo_articulo"] or ""),
                    "extracto": re.sub(r"\s+", " ", str(r["extracto"] or "")).strip(),
                    "url_oficial": str(r["url_oficial"]),
                }
                for r in n_rows
            ]
        except sqlite3.OperationalError:
            pass
        try:
            t_rows = conn.execute(
                """
                SELECT t.id, t.nombre, t.institucion, t.institucion_padre, t.url_tramite, t.url_online,
                       SUBSTR(COALESCE(t.que_es, ''), 1, 140) AS extracto
                FROM tramites_fts
                JOIN tramites_estado t ON t.rowid = tramites_fts.rowid
                WHERE tramites_fts MATCH ?
                ORDER BY bm25(tramites_fts)
                LIMIT 5
                """,
                (fts,),
            ).fetchall()
            tramites_out = [
                {
                    "id": str(r["id"]),
                    "nombre": str(r["nombre"]),
                    "institucion": str(r["institucion"] or r["institucion_padre"] or ""),
                    "extracto": re.sub(r"\s+", " ", str(r["extracto"] or "")).strip(),
                    "url_tramite": str(r["url_tramite"] or r["url_online"] or ""),
                }
                for r in t_rows
            ]
        except sqlite3.OperationalError:
            pass

    def _finalize(m: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        rows = sorted(m.values(), key=lambda x: (-x["_score"], x["canonical_name"]))[:lim]
        return [{k: v for k, v in x.items() if k != "_score"} for x in rows]

    return {
        "query": q_clean,
        "blocked_privacy": False,
        "organismos": _finalize(org_map),
        "proveedores": _finalize(prov_map),
        "personas": _finalize(pers_map),
        "proyectos": proyectos_out,
        "normas": normas_out,
        "tramites": tramites_out,
    }


# ==============================================================================
# Organismos Directory & Profile
# ==============================================================================

def list_organismos(
    conn: sqlite3.Connection,
    clasificacion: str = "",
    q: str = "",
    include_ues: bool = False,
    sort: str = "compras",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    lim = max(1, min(int(limit or 50), 150))
    off = max(0, int(offset or 0))
    types = ("organismo", "ue") if include_ues else ("organismo",)
    placeholders = ",".join("?" for _ in types)
    where = [f"e.entity_type IN ({placeholders})"]
    params: list[Any] = list(types)

    if q.strip():
        qn = f"%{norm_text(q)}%"
        where.append("(NORM(e.canonical_name) LIKE ? OR NORM(e.short_name) LIKE ?)")
        params.extend([qn, qn])
    if clasificacion.strip():
        where.append("NORM(e.subtitle) LIKE ?")
        params.append(f"%{norm_text(clasificacion)}%")

    where_sql = " AND ".join(where)
    rows = conn.execute(
        f"""
        SELECT
            e.entity_id, e.entity_type, e.slug, e.canonical_name, e.short_name, e.subtitle, e.metadata_json,
            (SELECT COUNT(*) FROM compras_adjudicaciones c WHERE c.organismo_entity_id = e.entity_id OR c.ue_entity_id = e.entity_id) AS compras_count,
            (SELECT ROUND(SUM(COALESCE(c.monto, 0)), 2) FROM compras_adjudicaciones c WHERE (c.organismo_entity_id = e.entity_id OR c.ue_entity_id = e.entity_id) AND c.moneda = 'UYU' AND c.is_amount_anomaly = 0) AS compras_uyu,
            (SELECT COUNT(*) FROM entity_source_links l WHERE l.entity_id = e.entity_id AND l.source_table = 'parlamento_pedidos') AS pedidos_count
        FROM entities e
        WHERE {where_sql}
        """,
        params,
    ).fetchall()

    # Budget totals keyed by inciso_cod (2-digit padded)
    bud_rows = conn.execute(
        """
        SELECT institucion_cod, SUM(COALESCE(monto_2026, 0)) AS m2026
        FROM presupuesto_gastos
        GROUP BY institucion_cod
        """
    ).fetchall()
    bud_by_inc: dict[str, float] = {}
    for br in bud_rows:
        ic = str(br["institucion_cod"] or "").strip()
        if ic.isdigit():
            bud_by_inc[str(int(ic)).zfill(2)] = round(float(br["m2026"] or 0), 2)

    items: list[dict[str, Any]] = []
    for r in rows:
        meta = _parse_meta(r["metadata_json"])
        inc_cod = str(meta.get("inciso_cod") or "")
        pres_2026 = bud_by_inc.get(inc_cod) if (r["entity_type"] == "organismo" and inc_cod) else None
        items.append(
            {
                "slug": str(r["slug"]),
                "entity_type": str(r["entity_type"]),
                "canonical_name": str(r["canonical_name"]),
                "short_name": str(r["short_name"] or ""),
                "clasificacion": str(meta.get("clasificacion") or ""),
                "inciso_cod": inc_cod,
                "compras_count": int(r["compras_count"] or 0),
                "compras_uyu": round(float(r["compras_uyu"] or 0), 2) if r["compras_uyu"] is not None else None,
                "pedidos_count": int(r["pedidos_count"] or 0),
                "presupuesto_2026_uyu": pres_2026,
            }
        )

    if sort == "presupuesto":
        items.sort(key=lambda x: (-(x["presupuesto_2026_uyu"] or 0), x["canonical_name"]))
    elif sort == "pedidos":
        items.sort(key=lambda x: (-x["pedidos_count"], x["canonical_name"]))
    elif sort == "nombre":
        items.sort(key=lambda x: x["canonical_name"])
    else:
        items.sort(key=lambda x: (-x["compras_count"], -(x["compras_uyu"] or 0), x["canonical_name"]))

    total = len(items)
    return {"total": total, "items": items[off : off + lim]}


def get_organismo_profile(conn: sqlite3.Connection, slug: str, anio: int | None = None) -> dict[str, Any] | None:
    ent = conn.execute(
        "SELECT * FROM entities WHERE slug = ? AND entity_type IN ('organismo', 'ue')",
        (str(slug or "").strip(),),
    ).fetchone()
    if not ent:
        return None

    eid = str(ent["entity_id"])
    etype = str(ent["entity_type"])
    meta = _parse_meta(ent["metadata_json"])
    inc_cod = str(meta.get("inciso_cod") or "")
    ue_cod = str(meta.get("ue_cod") or "")
    inc_sql_val = str(int(inc_cod)) if inc_cod.isdigit() else ""
    ue_sql_val = ue_cod
    smap = _sync_map(conn)

    # Parent & child UEs
    parent_obj = None
    if ent["parent_entity_id"]:
        pr = conn.execute(
            "SELECT slug, canonical_name, short_name FROM entities WHERE entity_id = ?",
            (ent["parent_entity_id"],),
        ).fetchone()
        if pr:
            parent_obj = {
                "slug": str(pr["slug"]),
                "canonical_name": str(pr["canonical_name"]),
                "short_name": str(pr["short_name"] or ""),
            }

    child_ues = []
    if etype == "organismo":
        for cr in conn.execute(
            """
            SELECT e.slug, e.canonical_name, e.short_name, e.metadata_json,
                   (SELECT COUNT(*) FROM compras_adjudicaciones c WHERE c.ue_entity_id = e.entity_id) AS compras_count
            FROM entities e
            WHERE e.parent_entity_id = ? AND e.entity_type = 'ue'
            ORDER BY compras_count DESC, e.canonical_name ASC
            """,
            (eid,),
        ).fetchall():
            cm = _parse_meta(cr["metadata_json"])
            child_ues.append(
                {
                    "slug": str(cr["slug"]),
                    "canonical_name": str(cr["canonical_name"]),
                    "short_name": str(cr["short_name"] or ""),
                    "ue_cod": str(cm.get("ue_cod") or ""),
                    "compras_count": int(cr["compras_count"] or 0),
                }
            )

    # 1. Presupuesto 2025-2029 (proyectado, NO ejecutado)
    pres_block: dict[str, Any] = {
        "disponible": False,
        "tipo": "Presupuestado 2025–2029 (no ejecutado)",
        "motivo_brecha": "Este organismo no integra el Presupuesto Nacional de Administración Central / Art. 220 publicado por MEF (o tiene presupuesto propio separado).",
        "fuente": "MEF — Presupuesto Nacional 2025–2029",
        "url_fuente": _URLS["presupuesto"],
        "actualizado_at": _sync_ts(smap, "presupuesto"),
    }
    if inc_sql_val:
        if etype == "ue" and ue_sql_val:
            bp_where = "institucion_cod = ? AND printf('%03d', CAST(unidad_ejecutora AS INT)) = ?"
            bp_params: list[Any] = [inc_sql_val, ue_sql_val]
        else:
            bp_where = "institucion_cod = ?"
            bp_params = [inc_sql_val]
        bp_row = conn.execute(
            f"""
            SELECT COUNT(*) AS filas,
                   ROUND(SUM(COALESCE(monto_2025, 0)), 2) AS m2025,
                   ROUND(SUM(COALESCE(monto_2026, 0)), 2) AS m2026,
                   ROUND(SUM(COALESCE(monto_2027, 0)), 2) AS m2027,
                   ROUND(SUM(COALESCE(monto_2028, 0)), 2) AS m2028,
                   ROUND(SUM(COALESCE(monto_2029, 0)), 2) AS m2029
            FROM presupuesto_gastos
            WHERE {bp_where}
            """,
            bp_params,
        ).fetchone()
        if bp_row and int(bp_row["filas"] or 0) > 0:
            prog_rows = conn.execute(
                f"""
                SELECT programa_desc, ROUND(SUM(COALESCE(monto_2026, 0)), 2) AS m2026
                FROM presupuesto_gastos
                WHERE {bp_where} AND programa_desc IS NOT NULL AND TRIM(programa_desc) != ''
                GROUP BY programa_desc
                ORDER BY m2026 DESC
                LIMIT 8
                """,
                bp_params,
            ).fetchall()
            raw_years = {
                "2025": round(float(bp_row["m2025"] or 0), 2),
                "2026": round(float(bp_row["m2026"] or 0), 2),
                "2027": round(float(bp_row["m2027"] or 0), 2),
                "2028": round(float(bp_row["m2028"] or 0), 2),
                "2029": round(float(bp_row["m2029"] or 0), 2),
            }
            # Omit unpopulated leading 2025=0 from the 2026-2029 projection CSV
            totales_por_anio = {k: v for k, v in raw_years.items() if not (k == "2025" and v == 0.0)}
            rango_lbl = "2026–2029" if "2025" not in totales_por_anio else "2025–2029"
            pres_block.update(
                {
                    "disponible": True,
                    "tipo": f"Presupuestado {rango_lbl} (no ejecutado)",
                    "motivo_brecha": "",
                    "moneda": "UYU",
                    "totales_por_anio": totales_por_anio,
                    "top_programas_2026": [
                        {"programa": str(pr["programa_desc"]), "monto_2026_uyu": round(float(pr["m2026"] or 0), 2)}
                        for pr in prog_rows
                    ],
                }
            )

    # 1b. Presupuesto EJECUTADO 2025 (Rendición de Cuentas MEF RC2025)
    ejec_block: dict[str, Any] = {
        "disponible": False,
        "anio": 2025,
        "motivo_brecha": "La Rendición de Cuentas de MEF (RC2025) solo publica ejecución presupuestal de Incisos de Administración Central, Poderes y organismos del Art. 220; los entes y servicios descentralizados del Art. 221 e Intendencias rinden presupuesto por separado.",
        "fuente": "MEF — Rendición de Cuentas 2025 (bal_gastos.csv)",
        "url_fuente": _URLS["rc2025"],
        "actualizado_at": _sync_ts(smap, "ejecucion"),
    }
    try:
        ej_where = "ue_entity_id = ?" if etype == "ue" else "organismo_entity_id = ?"
        ej_row = conn.execute(
            f"""
            SELECT COUNT(*) AS filas,
                   ROUND(SUM(COALESCE(credito_apertura, 0)), 2) AS cred_ap,
                   ROUND(SUM(COALESCE(modif_apertura, 0)), 2) AS modif,
                   ROUND(SUM(COALESCE(credito, 0)), 2) AS cred,
                   ROUND(SUM(COALESCE(obligado, 0)), 2) AS oblig,
                   ROUND(SUM(COALESCE(credito_anterior, 0)), 2) AS cred_ant,
                   ROUND(SUM(COALESCE(obligado_anterior, 0)), 2) AS oblig_ant
            FROM presupuesto_ejecucion
            WHERE {ej_where}
            """,
            (eid,),
        ).fetchone()
        if ej_row and int(ej_row["filas"] or 0) > 0:
            cred = float(ej_row["cred"] or 0)
            oblig = float(ej_row["oblig"] or 0)
            oblig_ant = float(ej_row["oblig_ant"] or 0)
            tg_rows = conn.execute(
                f"""
                SELECT COALESCE(NULLIF(tipo_gasto, ''), 'Otros') AS tg,
                       ROUND(SUM(COALESCE(credito, 0)), 2) AS cred,
                       ROUND(SUM(COALESCE(obligado, 0)), 2) AS oblig
                FROM presupuesto_ejecucion
                WHERE {ej_where}
                GROUP BY tg
                ORDER BY oblig DESC
                """,
                (eid,),
            ).fetchall()
            tp_rows = conn.execute(
                f"""
                SELECT programa_cod, prog_desc,
                       ROUND(SUM(COALESCE(credito, 0)), 2) AS cred,
                       ROUND(SUM(COALESCE(obligado, 0)), 2) AS oblig
                FROM presupuesto_ejecucion
                WHERE {ej_where} AND TRIM(COALESCE(prog_desc, '')) != ''
                GROUP BY programa_cod, prog_desc
                ORDER BY oblig DESC
                LIMIT 8
                """,
                (eid,),
            ).fetchall()
            ejec_block.update(
                {
                    "disponible": True,
                    "motivo_brecha": "",
                    "moneda": "UYU",
                    "credito_apertura": round(float(ej_row["cred_ap"] or 0), 2),
                    "modif_apertura": round(float(ej_row["modif"] or 0), 2),
                    "credito_vigente": round(cred, 2),
                    "obligado": round(oblig, 2),
                    "ejecucion_pct": _safe_pct(oblig, cred),
                    "credito_2024": round(float(ej_row["cred_ant"] or 0), 2),
                    "obligado_2024": round(oblig_ant, 2),
                    "variacion_obligado_pct": round(((oblig - oblig_ant) / oblig_ant) * 100.0, 1) if oblig_ant > 0 else None,
                    "por_tipo_gasto": [
                        {
                            "tipo_gasto": str(r["tg"]),
                            "credito": round(float(r["cred"] or 0), 2),
                            "obligado": round(float(r["oblig"] or 0), 2),
                            "ejecucion_pct": _safe_pct(float(r["oblig"] or 0), float(r["cred"] or 0)),
                        }
                        for r in tg_rows
                    ],
                    "top_programas": [
                        {
                            "programa_cod": str(r["programa_cod"] or ""),
                            "programa": str(r["prog_desc"] or ""),
                            "credito": round(float(r["cred"] or 0), 2),
                            "obligado": round(float(r["oblig"] or 0), 2),
                            "ejecucion_pct": _safe_pct(float(r["oblig"] or 0), float(r["cred"] or 0)),
                        }
                        for r in tp_rows
                    ],
                }
            )
    except sqlite3.OperationalError:
        pass

    # 2. Puestos de trabajo & Escalafones P/Q (solo Admin Central)
    puestos_block: dict[str, Any] = {
        "disponible": False,
        "motivo_brecha": "La nómina abierta de puestos y cargos políticos/confianza (P y Q) solo se publica para Incisos de Administración Central.",
        "fuente": "MEF — Puestos de Trabajo",
        "url_fuente": _URLS["presupuesto"],
        "actualizado_at": _sync_ts(smap, "presupuesto"),
    }
    if inc_sql_val:
        if etype == "ue" and ue_sql_val:
            pw_where = "CAST(inciso AS INT) = ? AND printf('%03d', CAST(unidad_ejecutora AS INT)) = ?"
            pw_params: list[Any] = [int(inc_sql_val), ue_sql_val]
        else:
            pw_where = "CAST(inciso AS INT) = ?"
            pw_params = [int(inc_sql_val)]
        pw_row = conn.execute(
            f"""
            SELECT MAX(anio) AS anio, COUNT(*) AS filas,
                   SUM(COALESCE(ocupado, 0)) AS ocupados,
                   SUM(COALESCE(vacante, 0)) AS vacantes,
                   ROUND(SUM(COALESCE(importe_tot, 0)), 2) AS importe_mensual_uyu
            FROM puestos_trabajo
            WHERE {pw_where}
            """,
            pw_params,
        ).fetchone()
        if pw_row and int(pw_row["filas"] or 0) > 0:
            pq_rows = conn.execute(
                f"""
                SELECT escalafon,
                       SUM(COALESCE(ocupado, 0)) AS ocupados,
                       SUM(COALESCE(vacante, 0)) AS vacantes,
                       ROUND(SUM(COALESCE(importe_tot, 0)), 2) AS importe_mensual_uyu
                FROM puestos_trabajo
                WHERE {pw_where} AND escalafon IN ('P', 'Q')
                GROUP BY escalafon
                """,
                pw_params,
            ).fetchall()
            pq_map = {str(r["escalafon"]): r for r in pq_rows}
            p_oc = int(pq_map["P"]["ocupados"]) if "P" in pq_map else 0
            q_oc = int(pq_map["Q"]["ocupados"]) if "Q" in pq_map else 0
            pq_imp = sum(float(r["importe_mensual_uyu"] or 0) for r in pq_rows)
            puestos_block.update(
                {
                    "disponible": True,
                    "motivo_brecha": "",
                    "anio": int(pw_row["anio"] or 2025),
                    "moneda": "UYU",
                    "total_ocupados": int(pw_row["ocupados"] or 0),
                    "total_vacantes": int(pw_row["vacantes"] or 0),
                    "importe_mensual_uyu": round(float(pw_row["importe_mensual_uyu"] or 0), 2),
                    "escalafones_pq": {
                        "politicos_p_ocupados": p_oc,
                        "confianza_q_ocupados": q_oc,
                        "total_ocupados": p_oc + q_oc,
                        "importe_mensual_uyu": round(pq_imp, 2),
                    },
                }
            )

    # 3. Compras Estatales ARCE (multi-year + optional year filter, consolidated at parent Inciso / scoped at UE)
    if etype == "ue":
        c_base_where = "ue_entity_id = ?"
    else:
        c_base_where = "organismo_entity_id = ?"
    c_base_params: list[Any] = [eid]

    anio_filtro = int(anio) if (anio and 2015 <= int(anio) <= 2030) else None
    anios_disp = [
        int(r[0])
        for r in conn.execute(
            f"SELECT DISTINCT anio FROM compras_adjudicaciones WHERE {c_base_where} AND anio BETWEEN 2024 AND 2030 ORDER BY anio DESC",
            c_base_params,
        ).fetchall()
    ]
    evol_anual = _evolucion_anual_compras(conn, c_base_where, c_base_params)

    c_where = f"{c_base_where} AND anio = ?" if anio_filtro else c_base_where
    c_params: list[Any] = [*c_base_params, anio_filtro] if anio_filtro else list(c_base_params)

    c_tot_rows = conn.execute(f"SELECT COUNT(*), MIN(fecha), MAX(fecha) FROM compras_adjudicaciones WHERE {c_where}", c_params).fetchone()
    c_total_rows = int(c_tot_rows[0] or 0) if c_tot_rows else 0
    c_min_f = str(c_tot_rows[1] or "") if c_tot_rows else ""
    c_max_f = str(c_tot_rows[2] or "") if c_tot_rows else ""

    totals_cur, anom_cnt = _totals_by_currency(conn, c_where, c_params)
    equiv_bcu = _equivalente_uyu_bcu(conn, c_where, c_params)

    proc_rows = conn.execute(
        f"""
        SELECT tipo_compra, COUNT(*) AS cnt
        FROM compras_adjudicaciones
        WHERE {c_where} AND tipo_compra IS NOT NULL AND TRIM(tipo_compra) != '' AND tipo_compra != 'Adjudicación ARCE'
        GROUP BY tipo_compra
        ORDER BY cnt DESC
        """,
        c_params,
    ).fetchall()
    clasif_cnt = sum(int(r["cnt"]) for r in proc_rows)
    dir_exc_cnt = sum(int(r["cnt"]) for r in proc_rows if str(r["tipo_compra"]) in _DIRECT_OR_EXC)
    lic_cnt = sum(int(r["cnt"]) for r in proc_rows if str(r["tipo_compra"]) in _LICITACIONES)

    top_prov_by_cur: dict[str, list[dict[str, Any]]] = {}
    for cur, cinfo in totals_cur.items():
        if cinfo["total"] <= 0:
            continue
        pr_rows = conn.execute(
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
            GROUP BY COALESCE(c.proveedor_entity_id, c.proveedor_id_masked || '|' || c.proveedor_nombre_raw)
            ORDER BY monto DESC
            LIMIT 8
            """,
            [*c_params, cur],
        ).fetchall()
        top_prov_by_cur[cur] = [
            {
                "nombre": str(pr["nombre"]),
                "rut": str(pr["proveedor_id_raw"]) if pr["proveedor_id_tipo"] == "RUT_UY" else "",
                "id_display": str(pr["proveedor_id_masked"] or pr["proveedor_id_raw"] or ""),
                "id_tipo": str(pr["proveedor_id_tipo"] or ""),
                "slug": str(pr["prov_slug"]) if (pr["prov_slug"] and pr["proveedor_id_tipo"] == "RUT_UY") else "",
                "adjudicaciones": int(pr["adjudicaciones"]),
                "monto": round(float(pr["monto"] or 0), 2),
                "pct_moneda": _safe_pct(float(pr["monto"] or 0), cinfo["total"]),
            }
            for pr in pr_rows
        ]

    rec_rows = conn.execute(
        f"""
        SELECT c.ocid, c.fecha, c.tipo_compra, c.titulo, c.moneda, c.monto,
               c.is_amount_anomaly, c.anomaly_reason, c.url_oficial,
               c.proveedor_id_raw, c.proveedor_id_tipo, c.proveedor_id_masked,
               COALESCE(e.canonical_name, c.proveedor_nombre_raw) AS prov_nombre,
               e.slug AS prov_slug,
               ue.slug AS ue_slug, ue.canonical_name AS ue_nombre
        FROM compras_adjudicaciones c
        LEFT JOIN entities e ON e.entity_id = c.proveedor_entity_id
        LEFT JOIN entities ue ON ue.entity_id = c.ue_entity_id
        WHERE {c_where}
        ORDER BY c.is_amount_anomaly DESC, c.fecha DESC, c.monto DESC
        LIMIT 25
        """,
        c_params,
    ).fetchall()

    compras_block = {
        "disponible": c_total_rows > 0,
        "anio_filtro": anio_filtro,
        "anios_disponibles": anios_disp,
        "evolucion_anual": evol_anual,
        "equivalente_uyu_bcu": equiv_bcu,
        "motivo_brecha": "" if c_total_rows > 0 else "No se registran adjudicaciones vinculadas en ARCE 2026 para este organismo/UE.",
        "fecha_desde": c_min_f,
        "fecha_hasta": c_max_f,
        "total_adjudicaciones": c_total_rows,
        "total_clasificados": clasif_cnt,
        "directa_y_excepcion_cantidad": dir_exc_cnt,
        "directa_y_excepcion_pct": _safe_pct(dir_exc_cnt, clasif_cnt),
        "licitaciones_cantidad": lic_cnt,
        "licitaciones_pct": _safe_pct(lic_cnt, clasif_cnt),
        "totales_por_moneda": totals_cur,
        "anio_filtro": anio_filtro,
        "anios_disponibles": anios_disp,
        "evolucion_anual": evol_anual,
        "equivalente_uyu_bcu": equiv_bcu,
        "anomalias_excluidas_count": anom_cnt,
        "desglose_por_tipo": [
            {"tipo_compra": str(r["tipo_compra"]), "cantidad": int(r["cnt"]), "porcentaje": _safe_pct(int(r["cnt"]), clasif_cnt)}
            for r in proc_rows
        ],
        "top_proveedores_por_moneda": top_prov_by_cur,
        "recientes": [
            {
                "ocid": str(r["ocid"]),
                "fecha": str(r["fecha"] or ""),
                "tipo_compra": str(r["tipo_compra"] or ""),
                "titulo": str(r["titulo"] or ""),
                "moneda": str(r["moneda"] or "UYU"),
                "monto": round(float(r["monto"] or 0), 2),
                "is_amount_anomaly": bool(r["is_amount_anomaly"]),
                "anomaly_reason": str(r["anomaly_reason"] or ""),
                "proveedor_nombre": str(r["prov_nombre"] or ""),
                "proveedor_id_display": str(r["proveedor_id_masked"] or ""),
                "proveedor_slug": str(r["prov_slug"]) if (r["prov_slug"] and r["proveedor_id_tipo"] == "RUT_UY") else "",
                "ue_slug": str(r["ue_slug"] or ""),
                "ue_nombre": str(r["ue_nombre"] or ""),
                "url_oficial": str(r["url_oficial"] or _URLS["arce"]),
            }
            for r in rec_rows
        ],
        "fuente": "ARCE — Compras Estatales (OCDS 2026)",
        "url_fuente": _URLS["arce_ocds"],
        "actualizado_at": _sync_ts(smap, "compras"),
    }

    # 4. Pedidos de informes parlamentarios recibidos
    ped_rows = conn.execute(
        """
        SELECT p.id, p.fecha, p.autores, p.tema, p.estado, p.url_oficio, p.url_contestacion, p.url_fuente
        FROM entity_source_links l
        JOIN parlamento_pedidos p ON p.id = CAST(l.source_row_id AS INT)
        WHERE l.entity_id = ? AND l.source_table = 'parlamento_pedidos'
        ORDER BY p.fecha DESC
        """,
        (eid,),
    ).fetchall()
    ped_total = len(ped_rows)
    ped_cont = sum(1 for r in ped_rows if str(r["estado"] or "").strip().upper() == "CONTESTADO")
    ped_sin = sum(1 for r in ped_rows if str(r["estado"] or "").strip().upper() in _NO_RESP_ESTADOS)

    ped_items: list[dict[str, Any]] = []
    if ped_rows:
        pids = [int(r["id"]) for r in ped_rows[:25]]
        ph = ",".join("?" for _ in pids)
        aut_rows = conn.execute(
            f"""
            SELECT pa.pedido_id, pa.autor_raw, e.slug, e.canonical_name
            FROM pedido_autores pa
            LEFT JOIN entities e ON e.entity_id = pa.persona_entity_id
            WHERE pa.pedido_id IN ({ph})
            """,
            pids,
        ).fetchall()
        aut_by_pid: dict[int, list[dict[str, str]]] = defaultdict(list)
        for ar in aut_rows:
            aut_by_pid[int(ar["pedido_id"])].append(
                {
                    "nombre": str(ar["canonical_name"] or ar["autor_raw"]),
                    "slug": str(ar["slug"] or ""),
                }
            )
        for r in ped_rows[:25]:
            ped_items.append(
                {
                    "id": int(r["id"]),
                    "fecha": str(r["fecha"] or ""),
                    "tema": str(r["tema"] or ""),
                    "estado": str(r["estado"] or "SIN DATO"),
                    "autores_raw": str(r["autores"] or ""),
                    "autores_resueltos": aut_by_pid.get(int(r["id"]), []),
                    "url_oficio": str(r["url_oficio"] or ""),
                    "url_contestacion": str(r["url_contestacion"] or ""),
                }
            )

    pedidos_block = {
        "disponible": ped_total > 0,
        "motivo_brecha": "" if ped_total > 0 else "No se registran pedidos de informes de Cámara de Representantes dirigidos directamente a este organismo en el dataset abierto actual (la Cámara solo registra pedidos hacia ministerios/Presidencia/Poder Judicial/TCR/Corte Electoral).",
        "total_pedidos": ped_total,
        "contestados": ped_cont,
        "sin_respuesta_o_vencidos": ped_sin,
        "tasa_no_respuesta_pct": _safe_pct(ped_sin, ped_total),
        "items": ped_items,
        "fuente": "Parlamento del Uruguay — Pedidos de Informes (Diputados)",
        "url_fuente": _URLS["parlamento_pedidos"],
        "actualizado_at": _sync_ts(smap, "parlamento"),
    }

    # 5. UAIP reservas (filter malformed non-year rows & deduplicate repeated upstream entries)
    u_all = conn.execute(
        """
        SELECT DISTINCT anio_informe, mes_informe, organismo_raw, reserva, contenido_tematico, resolucion, fecha_resolucion, url_fuente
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
        (eid, eid),
    ).fetchall()
    u_total = len(u_all)
    has_legacy_misaligned = any(str(r["anio_informe"]) in ("2016", "2017", "2018") for r in u_all)
    calidad_aviso = (
        "Advertencia de calidad en origen oficial: el CSV abierto publicado por UAIP en catalogodatos.gub.uy contiene filas duplicadas y registros del período 2016–2018 donde el contenido temático aparece desalineado respecto al organismo. Verificá siempre la resolución original antes de citar un ítem."
        if has_legacy_misaligned
        else ""
    )
    uaip_block = {
        "disponible": u_total > 0,
        "motivo_brecha": "" if u_total > 0 else "No figuran expedientes declarados reservados en el registro abierto de UAIP para este organismo.",
        "calidad_aviso": calidad_aviso,
        "total": u_total,
        "items": [dict(r) for r in u_all[:20]],
        "fuente": "UAIP — Registro de Información Reservada (CKAN)",
        "url_fuente": _URLS["uaip"],
        "actualizado_at": _sync_ts(smap, "uaip"),
    }

    # 6. Trámites gub.uy (match via canonical aliases)
    alias_norms = [
        str(r[0])
        for r in conn.execute("SELECT alias_norm FROM entity_aliases WHERE entity_id = ?", (eid,)).fetchall()
    ]
    tr_items: list[dict[str, Any]] = []
    tr_total = 0
    if alias_norms:
        ph = ",".join("?" for _ in alias_norms)
        tr_total = conn.execute(
            f"SELECT COUNT(*) FROM tramites_estado WHERE NORM(institucion_padre) IN ({ph}) OR NORM(institucion) IN ({ph})",
            alias_norms + alias_norms,
        ).fetchone()[0]
        tr_rows = conn.execute(
            f"""
            SELECT id, nombre, institucion, tiene_costo, canales, url_tramite, url_online
            FROM tramites_estado
            WHERE NORM(institucion_padre) IN ({ph}) OR NORM(institucion) IN ({ph})
            ORDER BY nombre ASC
            LIMIT 12
            """,
            alias_norms + alias_norms,
        ).fetchall()
        tr_items = [dict(r) for r in tr_rows]
    tramites_block = {
        "disponible": int(tr_total) > 0,
        "motivo_brecha": "" if int(tr_total) > 0 else "No se encontraron trámites asociados directamente en el catálogo de gub.uy.",
        "total": int(tr_total),
        "items": tr_items,
        "fuente": "AGESIC — Catálogo de Trámites y Servicios (gub.uy)",
        "url_fuente": _URLS["tramites"],
        "actualizado_at": _sync_ts(smap, "tramites"),
    }

    # 7. Datasets CKAN
    ds_items: list[dict[str, Any]] = []
    ds_total = 0
    if alias_norms:
        ph = ",".join("?" for _ in alias_norms)
        ds_total = conn.execute(
            f"SELECT COUNT(*) FROM datasets_catalogo WHERE NORM(organization) IN ({ph})",
            alias_norms,
        ).fetchone()[0]
        ds_rows = conn.execute(
            f"""
            SELECT id, title, organization, formats, metadata_modified, url
            FROM datasets_catalogo
            WHERE NORM(organization) IN ({ph})
            ORDER BY metadata_modified DESC
            LIMIT 10
            """,
            alias_norms,
        ).fetchall()
        ds_items = [dict(r) for r in ds_rows]
    datasets_block = {
        "disponible": int(ds_total) > 0,
        "motivo_brecha": "" if int(ds_total) > 0 else "No se encontraron datasets publicados bajo este organismo en catalogodatos.gub.uy.",
        "total": int(ds_total),
        "items": ds_items,
        "fuente": "Catálogo Nacional de Datos Abiertos (CKAN)",
        "url_fuente": _URLS["catalogo"],
        "actualizado_at": _sync_ts(smap, "catalogo"),
    }

    # 8. DDJJ de autoridades (JUTEP) vinculadas a este organismo o sus UEs
    j_total = conn.execute(
        """
        SELECT COUNT(*)
        FROM jutep_declaraciones
        WHERE organismo_entity_id = ?
           OR organismo_entity_id IN (SELECT entity_id FROM entities WHERE parent_entity_id = ?)
        """,
        (eid, eid),
    ).fetchone()[0]
    j_rows = conn.execute(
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
        ORDER BY COALESCE(d.anio, 0) DESC, d.nombre ASC
        LIMIT 25
        """,
        (eid, eid),
    ).fetchall()
    jutep_block = {
        "disponible": int(j_total) > 0,
        "motivo_brecha": "" if int(j_total) > 0 else "No se encontraron declaraciones juradas indexadas en JUTEP para este organismo.",
        "total": int(j_total),
        "items": [
            {
                "id": int(r["id"]),
                "nombre": str(r["persona_nombre"] or (f"{r['nombres_pdf']} {r['apellidos_pdf']}".strip()) or r["nombre"]),
                "cargo": str(r["cargo"] or ""),
                "organismo": str(r["organismo"] or ""),
                "anio": r["anio"],
                "tipo_declaracion": str(r["tipo_declaracion"] or ""),
                "metodo_extraccion": str(r["metodo_extraccion"] or ""),
                "match_confidence": str(r["match_confidence"] or ""),
                "persona_slug": str(r["persona_slug"] or ""),
                "url_pagina": str(r["url_pagina"] or _URLS["jutep_ddjj"]),
                "url_pdf": str(r["url_pdf"] or ""),
            }
            for r in j_rows
        ],
        "fuente": "JUTEP — Publicación de Declaraciones Juradas de Bienes e Ingresos",
        "url_fuente": _URLS["jutep_ddjj"],
        "actualizado_at": _sync_ts(smap, "jutep"),
    }

    return {
        "identidad": {
            "entity_id": eid,
            "entity_type": etype,
            "slug": str(ent["slug"]),
            "canonical_name": str(ent["canonical_name"]),
            "short_name": str(ent["short_name"] or ""),
            "subtitle": str(ent["subtitle"] or ""),
            "clasificacion": str(meta.get("clasificacion") or ""),
            "inciso_cod": inc_cod,
            "ue_cod": ue_cod,
            "parent": parent_obj,
            "child_ues": child_ues,
        },
        "presupuesto": pres_block,
        "presupuesto_ejecutado": ejec_block,
        "puestos": puestos_block,
        "compras": compras_block,
        "pedidos_informes": pedidos_block,
        "uaip_reservas": uaip_block,
        "declaraciones_jutep": jutep_block,
        "tramites": tramites_block,
        "datasets": datasets_block,
    }


# ==============================================================================
# Proveedores Directory & Profile
# ==============================================================================

def list_proveedores(
    conn: sqlite3.Connection,
    q: str = "",
    departamento: str = "",
    estado: str = "",
    moneda: str = "UYU",
    anio: int | None = None,
    sort: str = "monto",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    if is_ci_query(q):
        return {
            "total": 0,
            "moneda": moneda,
            "blocked_privacy": True,
            "aviso": "Por protección de datos personales (Ley 18.331) no se permiten búsquedas por Cédula de Identidad.",
            "items": [],
        }
    lim = max(1, min(int(limit or 50), 100))
    off = max(0, int(offset or 0))
    cur = str(moneda or "UYU").strip().upper()
    if cur not in ("UYU", "USD", "UI", "EUR"):
        cur = "UYU"
    anio_filtro = int(anio) if (anio and 2015 <= int(anio) <= 2030) else None

    where = ["c.moneda = ?", "c.is_amount_anomaly = 0", "c.monto > 0", "e.entity_type = 'proveedor'"]
    params: list[Any] = [cur]
    if anio_filtro:
        where.append("c.anio = ?")
        params.append(anio_filtro)
    if q.strip():
        qn = f"%{norm_text(q)}%"
        where.append("(NORM(e.canonical_name) LIKE ? OR e.slug LIKE ?)")
        params.extend([qn, f"%{q.strip()}%"])
    if departamento.strip():
        where.append("NORM(COALESCE(r.departamento, '')) = ?")
        params.append(norm_text(departamento))
    if estado.strip():
        where.append("UPPER(COALESCE(r.estado, '')) = ?")
        params.append(estado.strip().upper())

    where_sql = " AND ".join(where)
    order_sql = "adjudicaciones DESC, total_monto DESC" if sort == "adjudicaciones" else "total_monto DESC, adjudicaciones DESC"

    total = conn.execute(
        f"""
        SELECT COUNT(DISTINCT e.entity_id)
        FROM compras_adjudicaciones c
        JOIN entities e ON e.entity_id = c.proveedor_entity_id
        LEFT JOIN rupe_proveedores r ON r.id_raw = e.slug AND r.id_tipo = 'RUT_UY'
        WHERE {where_sql}
        """,
        params,
    ).fetchone()[0]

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

    items = []
    for r in rows:
        meta = _parse_meta(r["metadata_json"])
        items.append(
            {
                "slug": str(r["slug"]),
                "rut": str(meta.get("rut_12") or meta.get("ext_id") or r["slug"]),
                "id_tipo": str(meta.get("id_tipo") or "RUT_UY"),
                "canonical_name": str(r["canonical_name"]),
                "departamento": str(r["departamento"] or meta.get("departamento") or ""),
                "rupe_estado": str(r["rupe_estado"] or meta.get("estado_rupe") or ""),
                "moneda": cur,
                "adjudicaciones": int(r["adjudicaciones"]),
                "organismos_distintos": int(r["organismos_distintos"]),
                "total_monto": round(float(r["total_monto"] or 0), 2),
            }
        )
    return {"total": int(total), "moneda": cur, "items": items}


def get_proveedor_profile(conn: sqlite3.Connection, rut: str, anio: int | None = None) -> dict[str, Any] | None:
    raw = str(rut or "").strip()
    if not raw or is_ci_query(raw):
        return None
    id_info = classify_provider_id(raw)
    if id_info["id_tipo"] == "CI_UY":
        return None

    lookup_rut = id_info["rut_12"]
    ent = None
    if lookup_rut:
        ent = conn.execute(
            "SELECT * FROM entities WHERE slug = ? OR canonical_key = ?",
            (lookup_rut, f"rut:{lookup_rut}"),
        ).fetchone()
    if ent is None:
        ent = conn.execute(
            "SELECT * FROM entities WHERE slug = ? AND entity_type = 'proveedor'",
            (raw,),
        ).fetchone()

    rupe_row = None
    if lookup_rut:
        rupe_row = conn.execute(
            "SELECT * FROM rupe_proveedores WHERE rut_12 = ? AND id_tipo = 'RUT_UY' LIMIT 1",
            (lookup_rut,),
        ).fetchone()

    if ent is None and rupe_row is None:
        return None

    smap = _sync_map(conn)
    eid = str(ent["entity_id"]) if ent else ""
    canon_name = str(rupe_row["denominacion"]) if rupe_row else str(ent["canonical_name"])
    slug = lookup_rut or str(ent["slug"])
    meta = _parse_meta(ent["metadata_json"]) if ent else {"id_tipo": "RUT_UY", "rut_12": lookup_rut}

    rupe_block: dict[str, Any] = {
        "disponible": rupe_row is not None,
        "motivo_brecha": "" if rupe_row else "Este proveedor no figura en el corte local de RUPE (puede ser un proveedor extranjero o no activo).",
        "fuente": "ARCE — Registro Único de Proveedores del Estado (RUPE)",
        "url_fuente": _URLS["rupe"],
        "actualizado_at": _sync_ts(smap, "rupe"),
    }
    if rupe_row:
        rupe_block.update(
            {
                "denominacion": str(rupe_row["denominacion"]),
                "estado": str(rupe_row["estado"] or ""),
                "pais": str(rupe_row["pais"] or ""),
                "domicilio": str(rupe_row["domicilio"] or ""),
                "localidad": str(rupe_row["localidad"] or ""),
                "departamento": str(rupe_row["departamento"] or ""),
                "corte_periodo": str(rupe_row["corte_periodo"] or ""),
            }
        )

    totals_cur: dict[str, dict[str, Any]] = {}
    anom_cnt = 0
    conc_by_cur: dict[str, list[dict[str, Any]]] = {}
    adj_items: list[dict[str, Any]] = []
    evol_anual: list[dict[str, Any]] = []
    anios_disp: list[int] = []
    equiv_bcu: dict[str, Any] = {"disponible": False, "total_uyu_bcu": 0.0, "convertidos": 0, "total_con_monto": 0, "cobertura_pct": 0.0}
    anio_filtro = int(anio) if (anio and 2015 <= int(anio) <= 2030) else None

    if eid:
        anios_disp = [
            int(r[0])
            for r in conn.execute(
                "SELECT DISTINCT anio FROM compras_adjudicaciones WHERE proveedor_entity_id = ? AND anio BETWEEN 2024 AND 2030 ORDER BY anio DESC",
                (eid,),
            ).fetchall()
        ]
        evol_anual = _evolucion_anual_compras(conn, "proveedor_entity_id = ?", [eid])
        p_where = "proveedor_entity_id = ? AND anio = ?" if anio_filtro else "proveedor_entity_id = ?"
        p_params: list[Any] = [eid, anio_filtro] if anio_filtro else [eid]
        p_where_c = "c.proveedor_entity_id = ? AND c.anio = ?" if anio_filtro else "c.proveedor_entity_id = ?"

        totals_cur, anom_cnt = _totals_by_currency(conn, p_where, p_params)
        equiv_bcu = _equivalente_uyu_bcu(conn, p_where, p_params)
        for cur, cinfo in totals_cur.items():
            if cinfo["total"] <= 0:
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
                ORDER BY monto DESC
                LIMIT 12
                """,
                [*p_params, cur],
            ).fetchall()
            conc_by_cur[cur] = [
                {
                    "organismo_slug": str(r["org_slug"]),
                    "organismo_nombre": str(r["org_name"]),
                    "adjudicaciones": int(r["adjudicaciones"]),
                    "monto": round(float(r["monto"] or 0), 2),
                    "pct_total": _safe_pct(float(r["monto"] or 0), cinfo["total"]),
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
            ORDER BY c.is_amount_anomaly DESC, c.fecha DESC, c.monto DESC
            LIMIT 40
            """,
            p_params,
        ).fetchall()
        adj_items = [
            {
                "ocid": str(r["ocid"]),
                "fecha": str(r["fecha"] or ""),
                "tipo_compra": str(r["tipo_compra"] or ""),
                "titulo": str(r["titulo"] or ""),
                "moneda": str(r["moneda"] or "UYU"),
                "monto": round(float(r["monto"] or 0), 2),
                "is_amount_anomaly": bool(r["is_amount_anomaly"]),
                "anomaly_reason": str(r["anomaly_reason"] or ""),
                "organismo_slug": str(r["org_slug"]),
                "organismo_nombre": str(r["org_nombre"]),
                "ue_slug": str(r["ue_slug"]),
                "ue_nombre": str(r["ue_nombre"]),
                "url_oficial": str(r["url_oficial"] or _URLS["arce"]),
            }
            for r in rows
        ]

    return {
        "identidad": {
            "entity_id": eid or f"rupe:{slug}",
            "slug": slug,
            "rut": lookup_rut or str(meta.get("ext_id") or ""),
            "id_tipo": str(meta.get("id_tipo") or "RUT_UY"),
            "canonical_name": canon_name,
        },
        "rupe": rupe_block,
        "totales_por_moneda": totals_cur,
        "anio_filtro": anio_filtro,
        "anios_disponibles": anios_disp,
        "evolucion_anual": evol_anual,
        "equivalente_uyu_bcu": equiv_bcu,
        "anomalias_excluidas_count": anom_cnt,
        "concentracion_por_moneda": conc_by_cur,
        "adjudicaciones": adj_items,
        "fuente_compras": {
            "fuente": "ARCE — Compras Estatales (OCDS 2026)",
            "url_fuente": _URLS["arce_ocds"],
            "actualizado_at": _sync_ts(smap, "compras"),
        },
    }


# ==============================================================================
# Personas (Diputados + Senadores Leg. 50) Directory & Profile
# ==============================================================================

def list_personas(
    conn: sqlite3.Connection,
    partido: str = "",
    departamento: str = "",
    camara: str = "",
    q: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    lim = max(1, min(int(limit or 50), 200))
    off = max(0, int(offset or 0))
    where = ["e.entity_type = 'persona'"]
    params: list[Any] = []
    if q.strip():
        qn = f"%{norm_text(q)}%"
        where.append("(NORM(e.canonical_name) LIKE ? OR NORM(e.subtitle) LIKE ?)")
        params.extend([qn, qn])
    if partido.strip():
        where.append("NORM(COALESCE(json_extract(e.metadata_json, '$.partido'), '')) = ?")
        params.append(norm_text(partido))
    if departamento.strip():
        where.append("NORM(COALESCE(json_extract(e.metadata_json, '$.departamento'), '')) = ?")
        params.append(norm_text(departamento))
    cam_n = norm_text(camara)
    if cam_n:
        if "senad" in cam_n:
            where.append("json_extract(e.metadata_json, '$.camara') = 'Cámara de Senadores'")
        elif "diput" in cam_n or "repres" in cam_n:
            where.append("json_extract(e.metadata_json, '$.camara') = 'Cámara de Representantes'")

    where_sql = " AND ".join(where)
    total = conn.execute(f"SELECT COUNT(*) FROM entities e WHERE {where_sql}", params).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT e.slug, e.canonical_name, e.subtitle, e.metadata_json,
               (SELECT COUNT(DISTINCT pa.pedido_id) FROM pedido_autores pa WHERE pa.persona_entity_id = e.entity_id) AS pedidos_count,
               (SELECT COUNT(*) FROM jutep_declaraciones d WHERE d.persona_entity_id = e.entity_id) AS ddjj_count,
               (SELECT a.porcentaje_asistencias FROM parlamento_asistencias a WHERE a.persona_entity_id = e.entity_id ORDER BY a.citaciones DESC LIMIT 1) AS asistencia_pct,
               (SELECT a.citaciones FROM parlamento_asistencias a WHERE a.persona_entity_id = e.entity_id ORDER BY a.citaciones DESC LIMIT 1) AS citaciones
        FROM entities e
        WHERE {where_sql}
        ORDER BY pedidos_count DESC, ddjj_count DESC, e.canonical_name ASC
        LIMIT ? OFFSET ?
        """,
        [*params, lim, off],
    ).fetchall()

    items = []
    for r in rows:
        meta = _parse_meta(r["metadata_json"])
        cam_val = str(meta.get("camara") or "Cámara de Representantes")
        cargo_val = str(meta.get("cargo") or ("Senador/a" if "Senadores" in cam_val else "Diputado/a"))
        items.append(
            {
                "slug": str(r["slug"]),
                "canonical_name": str(r["canonical_name"]),
                "partido": str(meta.get("partido") or ""),
                "departamento": str(meta.get("departamento") or ""),
                "hoja_votacion": str(meta.get("hoja_votacion") or ""),
                "camara": cam_val,
                "cargo": cargo_val,
                "pedidos_count": int(r["pedidos_count"] or 0),
                "ddjj_count": int(r["ddjj_count"] or 0),
                "asistencia_pct": round(float(r["asistencia_pct"]), 1) if r["asistencia_pct"] is not None else None,
                "citaciones": int(r["citaciones"]) if r["citaciones"] is not None else None,
            }
        )
    return {"total": int(total), "items": items}


def get_persona_profile(conn: sqlite3.Connection, slug: str) -> dict[str, Any] | None:
    ent = conn.execute(
        "SELECT * FROM entities WHERE slug = ? AND entity_type = 'persona'",
        (str(slug or "").strip(),),
    ).fetchone()
    if not ent:
        return None
    eid = str(ent["entity_id"])
    meta = _parse_meta(ent["metadata_json"])
    smap = _sync_map(conn)
    camara = str(meta.get("camara") or "Cámara de Representantes")
    is_senado = "Senadores" in camara
    cargo_raw = str(meta.get("cargo") or "").strip()
    is_vp = is_senado and any(k in norm_text(cargo_raw) for k in ("president", "vicepresident"))

    # Role salary scale (NOT personal payslip)
    if is_vp:
        rem_row = conn.execute(
            """
            SELECT camara, escalafon, cargo, total_nominal, url_fuente
            FROM parlamento_remuneraciones
            WHERE camara = 'Cámara de Senadores'
              AND (cargo LIKE '%Vicepresident%' OR cargo LIKE '%President%')
            ORDER BY total_nominal DESC
            LIMIT 1
            """
        ).fetchone()
        cargo_scale_label = "Vicepresidente/a de la República (Presidencia del Senado)"
        fuente_rem = "Parlamento del Uruguay — Remuneraciones Cámara de Senadores"
        url_rem_default = _URLS["parlamento_remun_senado"]
    elif is_senado:
        rem_row = conn.execute(
            """
            SELECT camara, escalafon, cargo, total_nominal, url_fuente
            FROM parlamento_remuneraciones
            WHERE camara = 'Cámara de Senadores'
              AND cargo LIKE '%Senador%'
            ORDER BY total_nominal DESC
            LIMIT 1
            """
        ).fetchone()
        cargo_scale_label = "Senador/a de la República"
        fuente_rem = "Parlamento del Uruguay — Remuneraciones Cámara de Senadores"
        url_rem_default = _URLS["parlamento_remun_senado"]
    else:
        rem_row = conn.execute(
            """
            SELECT camara, escalafon, cargo, total_nominal, url_fuente
            FROM parlamento_remuneraciones
            WHERE camara = 'Cámara de Representantes'
              AND (cargo LIKE '%Representante%' OR cargo LIKE '%Diputad%')
            ORDER BY total_nominal DESC
            LIMIT 1
            """
        ).fetchone()
        cargo_scale_label = "Representante Nacional"
        fuente_rem = "Parlamento del Uruguay — Remuneraciones Cámara de Representantes"
        url_rem_default = _URLS["parlamento_remun"]

    escala_block: dict[str, Any] = {
        "disponible": rem_row is not None,
        "nota": f"Corresponde a la escala salarial oficial del cargo {cargo_scale_label} (no al recibo individual ni a eventuales descuentos).",
        "moneda": "UYU",
        "fuente": fuente_rem,
        "url_fuente": str(rem_row["url_fuente"]) if rem_row else url_rem_default,
        "actualizado_at": _sync_ts(smap, "parlamento"),
    }
    if rem_row:
        escala_block.update(
            {
                "cargo": str(rem_row["cargo"]),
                "escalafon": str(rem_row["escalafon"] or ""),
                "total_nominal": round(float(rem_row["total_nominal"] or 0), 2),
            }
        )

    # Asistencias a sesiones (Leg. 50)
    asist_row = conn.execute(
        """
        SELECT camara, legislatura, citaciones, asistencias, porcentaje_asistencias,
               faltas_con_aviso, porcentaje_faltas_aviso, faltas_sin_aviso,
               porcentaje_faltas_sin_aviso, no_citado_licencia, pasajes_presidente, url_fuente
        FROM parlamento_asistencias
        WHERE persona_entity_id = ?
        ORDER BY citaciones DESC
        LIMIT 1
        """,
        (eid,),
    ).fetchone()
    asist_block: dict[str, Any] = {
        "disponible": asist_row is not None,
        "motivo_brecha": "" if asist_row else "No hay registro único verificable de asistencia a sesiones para este/a legislador/a en la Legislatura 50.",
        "fuente": f"Parlamento del Uruguay — Asistencias a sesiones ({camara})",
        "url_fuente": str(asist_row["url_fuente"]) if asist_row else (_URLS["parlamento_asistencias_senado"] if is_senado else _URLS["parlamento_asistencias"]),
        "actualizado_at": _sync_ts(smap, "parlamento"),
    }
    if asist_row:
        asist_block.update(
            {
                "legislatura": str(asist_row["legislatura"] or "50"),
                "citaciones": int(asist_row["citaciones"] or 0),
                "asistencias": int(asist_row["asistencias"] or 0),
                "porcentaje_asistencias": round(float(asist_row["porcentaje_asistencias"] or 0), 2),
                "faltas_con_aviso": int(asist_row["faltas_con_aviso"] or 0),
                "porcentaje_faltas_aviso": round(float(asist_row["porcentaje_faltas_aviso"] or 0), 2),
                "faltas_sin_aviso": int(asist_row["faltas_sin_aviso"] or 0),
                "porcentaje_faltas_sin_aviso": round(float(asist_row["porcentaje_faltas_sin_aviso"] or 0), 2),
                "no_citado_licencia": int(asist_row["no_citado_licencia"] or 0),
                "pasajes_presidente": int(asist_row["pasajes_presidente"] or 0),
            }
        )

    # Declaraciones Juradas JUTEP vinculadas (verified_rule o curated_manual)
    ddjj_rows = conn.execute(
        """
        SELECT id, nombre, cargo, organismo, anio, tipo_declaracion, apellidos_pdf,
               nombres_pdf, metodo_extraccion, match_confidence, url_pagina, url_pdf
        FROM jutep_declaraciones
        WHERE persona_entity_id = ?
        ORDER BY COALESCE(anio, 0) DESC, id DESC
        """,
        (eid,),
    ).fetchall()
    ddjj_block = {
        "disponible": len(ddjj_rows) > 0,
        "motivo_brecha": "" if ddjj_rows else "No hay declaraciones juradas digitales de JUTEP vinculadas con certeza a este/a legislador/a (los PDFs escaneados sin texto digital se envían a revisión y no se vinculan automáticamente por apellido).",
        "total": len(ddjj_rows),
        "items": [
            {
                "id": int(r["id"]),
                "anio": r["anio"],
                "cargo": str(r["cargo"] or ""),
                "organismo": str(r["organismo"] or ""),
                "tipo_declaracion": str(r["tipo_declaracion"] or ""),
                "metodo_extraccion": str(r["metodo_extraccion"] or ""),
                "match_confidence": str(r["match_confidence"] or ""),
                "url_pagina": str(r["url_pagina"] or _URLS["jutep_ddjj"]),
                "url_pdf": str(r["url_pdf"] or ""),
            }
            for r in ddjj_rows
        ],
        "fuente": "JUTEP — Publicación de Declaraciones Juradas de Bienes e Ingresos",
        "url_fuente": _URLS["jutep_ddjj"],
        "actualizado_at": _sync_ts(smap, "jutep"),
    }

    # Pedidos de informes authored by this deputy (Diputados only in current open data)
    ped_rows = conn.execute(
        """
        SELECT DISTINCT p.id, p.organismo, p.fecha, p.autores, p.tema, p.estado,
               p.url_oficio, p.url_contestacion, p.url_fuente,
               (SELECT e.slug FROM entity_source_links l JOIN entities e ON e.entity_id = l.entity_id
                WHERE l.source_table = 'parlamento_pedidos' AND l.source_row_id = CAST(p.id AS TEXT)
                LIMIT 1) AS org_slug
        FROM pedido_autores pa
        JOIN parlamento_pedidos p ON p.id = pa.pedido_id
        WHERE pa.persona_entity_id = ?
        ORDER BY p.fecha DESC
        """,
        (eid,),
    ).fetchall()

    por_org: dict[str, dict[str, Any]] = {}
    sin_resp = 0
    contestados = 0
    for r in ped_rows:
        est = str(r["estado"] or "").strip().upper()
        if est == "CONTESTADO":
            contestados += 1
        elif est in _NO_RESP_ESTADOS:
            sin_resp += 1
        oname = str(r["organismo"] or "Sin especificar")
        entry = por_org.setdefault(
            oname,
            {"organismo_nombre": oname, "organismo_slug": str(r["org_slug"] or ""), "cantidad": 0},
        )
        entry["cantidad"] += 1

    if is_senado:
        ped_motivo = "El CSV abierto de pedidos de informes del Senado en parlamento.gub.uy presenta indisponibilidad/timeout en origen; actualmente solo están indexados los pedidos de Cámara de Representantes."
    else:
        ped_motivo = "" if ped_rows else "No se registran pedidos de informes firmados por este/a diputado/a en el corte actual de Cámara de Representantes."

    return {
        "identidad": {
            "entity_id": eid,
            "slug": str(ent["slug"]),
            "canonical_name": str(ent["canonical_name"]),
            "nombre_oficial": str(meta.get("nombre_oficial") or ""),
            "camara": camara,
            "cargo": cargo_raw or ("Senador/a" if is_senado else "Diputado/a"),
            "legislatura": str(meta.get("legislatura") or "50"),
            "partido": str(meta.get("partido") or ""),
            "departamento": str(meta.get("departamento") or ""),
            "hoja_votacion": str(meta.get("hoja_votacion") or ""),
            "sustituciones": str(meta.get("sustituciones") or ""),
            "genero": str(meta.get("genero") or ""),
            "edad": meta.get("edad"),
            "url_fuente": str(meta.get("url_fuente") or (_URLS["parlamento_senadores"] if is_senado else _URLS["parlamento_diputados"])),
            "actualizado_at": _sync_ts(smap, "parlamento"),
        },
        "escala_salarial_cargo": escala_block,
        "asistencias": asist_block,
        "declaraciones_jutep": ddjj_block,
        "pedidos_informes": {
            "disponible": len(ped_rows) > 0,
            "motivo_brecha": ped_motivo,
            "total_pedidos": len(ped_rows),
            "contestados": contestados,
            "sin_respuesta_o_vencidos": sin_resp,
            "por_organismo": sorted(por_org.values(), key=lambda x: -x["cantidad"]),
            "items": [
                {
                    "id": int(r["id"]),
                    "fecha": str(r["fecha"] or ""),
                    "organismo_nombre": str(r["organismo"] or ""),
                    "organismo_slug": str(r["org_slug"] or ""),
                    "tema": str(r["tema"] or ""),
                    "estado": str(r["estado"] or "SIN DATO"),
                    "autores_raw": str(r["autores"] or ""),
                    "url_oficio": str(r["url_oficio"] or ""),
                    "url_contestacion": str(r["url_contestacion"] or ""),
                }
                for r in ped_rows[:30]
            ],
            "fuente": "Parlamento del Uruguay — Pedidos de Informes (Diputados)",
            "url_fuente": _URLS["parlamento_pedidos"],
            "actualizado_at": _sync_ts(smap, "parlamento"),
        },
        "brechas_conocidas": [
            "Los PDFs escaneados de JUTEP (sin texto digital) no se vinculan automáticamente por apellido para evitar falsos positivos; pueden consultarse en /jutep.",
            "Los registros de omisos de JUTEP nunca se vinculan automáticamente por nombre a legisladores; deben consultarse por separado en /jutep.",
            "El CSV abierto de pedidos de informes del Senado presenta timeout en origen; los asuntos entrados/proyectos (Leg. 50) no publican columna de autores.",
            "Votaciones nominales parlamentarias no se publican en formato de datos abiertos estructurados en Uruguay.",
        ],
    }


# ==============================================================================
# JUTEP Explorer (Declaraciones Juradas + Omisos e Incumplimientos)
# ==============================================================================

def search_jutep_hub(
    conn: sqlite3.Connection,
    tab: str = "declaraciones",
    q: str = "",
    anio: str = "",
    tipo: str = "",
    limit: int = 40,
    offset: int = 0,
) -> dict[str, Any]:
    smap = _sync_map(conn)
    tab_n = (tab or "declaraciones").strip().lower()
    if tab_n not in ("declaraciones", "omisos"):
        tab_n = "declaraciones"
    q_clean = str(q or "").strip()
    lim = max(1, min(int(limit or 40), 100))
    off = max(0, int(offset or 0))

    if q_clean and is_ci_query(q_clean):
        return {
            "tab": tab_n,
            "query": q_clean,
            "blocked_privacy": True,
            "aviso": "Por protección de datos personales (Ley 18.331) no se permiten búsquedas por Cédula de Identidad.",
            "total": 0,
            "items": [],
            "actualizado_at": _sync_ts(smap, "jutep"),
        }

    if tab_n == "declaraciones":
        clauses: list[str] = []
        params: list[Any] = []
        if q_clean:
            ql = f"%{norm_text(q_clean)}%"
            clauses.append(
                "(NORM(COALESCE(d.nombre,'') || ' ' || COALESCE(d.apellidos_pdf,'') || ' ' || COALESCE(d.nombres_pdf,'') || ' ' || COALESCE(d.cargo,'') || ' ' || COALESCE(d.organismo,'') || ' ' || COALESCE(d.titulo_pagina,'')) LIKE ?)"
            )
            params.append(ql)
        if str(anio or "").strip().isdigit():
            clauses.append("d.anio = ?")
            params.append(int(anio))
        if str(tipo or "").strip():
            clauses.append("LOWER(COALESCE(d.tipo_declaracion, '')) = ?")
            params.append(str(tipo).strip().lower())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        total = conn.execute(f"SELECT COUNT(*) FROM jutep_declaraciones d {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT d.id, d.nombre, d.cargo, d.organismo, d.anio, d.tipo_declaracion,
                   d.apellidos_pdf, d.nombres_pdf, d.metodo_extraccion, d.match_confidence,
                   d.titulo_pagina, d.url_pagina, d.url_pdf,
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
        items = [
            {
                "id": int(r["id"]),
                "nombre": str(r["persona_canonical"] or (f"{r['nombres_pdf']} {r['apellidos_pdf']}".strip()) or r["nombre"]),
                "cargo": str(r["cargo"] or ""),
                "organismo": str(r["organismo_canonical"] or r["organismo"] or ""),
                "organismo_slug": str(r["organismo_slug"] or ""),
                "persona_slug": str(r["persona_slug"] or ""),
                "anio": r["anio"],
                "tipo_declaracion": str(r["tipo_declaracion"] or ""),
                "metodo_extraccion": str(r["metodo_extraccion"] or ""),
                "match_confidence": str(r["match_confidence"] or ""),
                "url_pagina": str(r["url_pagina"] or _URLS["jutep_ddjj"]),
                "url_pdf": str(r["url_pdf"] or ""),
            }
            for r in rows
        ]
        return {
            "tab": "declaraciones",
            "query": q_clean,
            "blocked_privacy": False,
            "total": int(total),
            "items": items,
            "fuente": "JUTEP — Declaraciones Juradas de Bienes e Ingresos",
            "url_fuente": _URLS["jutep_ddjj"],
            "actualizado_at": _sync_ts(smap, "jutep"),
        }

    # tab == "omisos" — NEVER return ci_hash, NEVER link by name to /persona/{slug}
    clauses_o: list[str] = []
    params_o: list[Any] = []
    if q_clean:
        ql = f"%{norm_text(q_clean)}%"
        clauses_o.append(
            "(NORM(COALESCE(nombre,'') || ' ' || COALESCE(apellido,'') || ' ' || COALESCE(organismo_o_partido,'') || ' ' || COALESCE(cargo_o_departamento,'')) LIKE ?)"
        )
        params_o.append(ql)
    if str(anio or "").strip().isdigit():
        clauses_o.append("anio = ?")
        params_o.append(str(anio).strip())
    if str(tipo or "").strip() in ("funcionario_omiso", "candidato_incumplimiento"):
        clauses_o.append("tipo_lista = ?")
        params_o.append(str(tipo).strip())
    where_o = f"WHERE {' AND '.join(clauses_o)}" if clauses_o else ""
    total_o = conn.execute(f"SELECT COUNT(*) FROM jutep_omisos {where_o}", params_o).fetchone()[0]
    rows_o = conn.execute(
        f"""
        SELECT id, tipo_lista, nombre, apellido, organismo_o_partido, cargo_o_departamento,
               anio, fecha_omision, detalle, ci_masked, url_fuente
        FROM jutep_omisos
        {where_o}
        ORDER BY COALESCE(fecha_omision, anio, '') DESC, nombre ASC
        LIMIT ? OFFSET ?
        """,
        [*params_o, lim, off],
    ).fetchall()
    items_o = [
        {
            "id": int(r["id"]),
            "tipo_lista": str(r["tipo_lista"]),
            "nombre": str(r["nombre"]),
            "apellido": str(r["apellido"] or ""),
            "organismo_o_partido": str(r["organismo_o_partido"] or ""),
            "cargo_o_departamento": str(r["cargo_o_departamento"] or ""),
            "anio": str(r["anio"] or ""),
            "fecha_omision": str(r["fecha_omision"] or ""),
            "ci_masked": str(r["ci_masked"] or ""),
            "detalle": str(r["detalle"] or ""),
            "url_fuente": str(r["url_fuente"] or _URLS["jutep_omisos"]),
        }
        for r in rows_o
    ]
    return {
        "tab": "omisos",
        "query": q_clean,
        "blocked_privacy": False,
        "total": int(total_o),
        "items": items_o,
        "nota_privacidad": "Las cédulas se muestran enmascaradas (***NNNN-D) según Ley 18.331. Los registros de omisos nunca se vinculan automáticamente por nombre a perfiles de legisladores.",
        "fuente": "JUTEP — Funcionarios Omisos y Candidatos en Incumplimiento (CKAN)",
        "url_fuente": _URLS["jutep_omisos"],
        "url_candidatos": _URLS["jutep_candidatos"],
        "actualizado_at": _sync_ts(smap, "jutep"),
    }
