"""Radiografía de incentivos y mecanismos de control en datos oficiales de Uruguay.

Módulo de solo lectura que cruza datos reales ya disponibles en Uruguay Claro:
- Compras Estatales (ARCE 2026): compras directas/excepción vs. licitaciones y
  concentración de proveedores estrictamente por moneda (sin mezclar UYU/USD/UI).
- Cargos políticos (escalafón P) y de particular confianza (escalafón Q).
- Pedidos de informes parlamentarios: tasa de no respuesta / vencimiento por organismo.
- Control y transparencia: omisos e incumplimientos JUTEP (parseados limpiamente),
  reservas de información UAIP en vivo y resoluciones recientes del TCR en vivo.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from mapa_estado import _norm

_DIRECT_OR_EXC = ("Compra Directa", "Compra por Excepción")
_LICITACIONES = ("Licitación Pública", "Licitación Abreviada")

_URLS = {
    "arce": "https://www.comprasestatales.gub.uy/",
    "presupuesto": "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029",
    "parlamento": "https://parlamento.gub.uy/actividad-parlamentaria/pedidos-de-informes",
    "jutep": "https://www.gub.uy/junta-transparencia-etica-publica/",
    "uaip": "https://www.gub.uy/unidad-acceso-informacion-publica/",
    "tcr": "https://www.gub.uy/tribunal-cuentas/",
}


def _safe_pct(part: int | float, total: int | float) -> float:
    if not total or total <= 0:
        return 0.0
    return round((float(part) / float(total)) * 100.0, 1)


_ORG_ACRONYMS: dict[str, str] = {
    "ose": "obras sanitarias del estado",
    "ute": "usinas y trasmisiones electricas",
    "bps": "prevision social",
    "mtop": "transporte y obras publicas",
    "miem": "industria energia y mineria",
    "mdn": "defensa nacional",
    "mef": "economia y finanzas",
    "msp": "salud publica",
    "mtss": "trabajo y seguridad social",
    "mgap": "ganaderia agricultura y pesca",
    "mec": "educacion y cultura",
    "mvot": "vivienda y ordenamiento territorial",
    "mides": "desarrollo social",
    "mi": "ministerio del interior",
    "rree": "relaciones exteriores",
    "mrree": "relaciones exteriores",
    "asse": "servicios de salud del estado",
    "anep": "educacion publica",
}


def _norm_sql_clause(conn: Any, col_expr: str, value: str) -> tuple[str, list[str]]:
    """Build accent-insensitive LIKE clause, expanding common UY acronyms cleanly."""
    v = _norm(value)
    if not v:
        return ("", [])
    v = _ORG_ACRONYMS.get(v, v)
    try:
        conn.execute("SELECT NORM('á')").fetchone()
        return (f"NORM({col_expr}) LIKE ?", [f"%{v}%"])
    except Exception:
        return (f"LOWER({col_expr}) LIKE ?", [f"%{v}%"])


def _parse_detalle_field(detalle: str, label: str) -> str:
    m = re.search(rf"{re.escape(label)}\s*:\s*([^·]+)", detalle or "", re.I)
    return m.group(1).strip() if m else ""


def _compras_discrecionalidad(conn: Any, organismo: str = "", limit: int = 8) -> dict[str, Any]:
    lim = max(1, min(int(limit or 8), 20))
    org_clean = (organismo or "").strip()

    where_org = ""
    params_org: list[str] = []
    if org_clean:
        c_sql, c_params = _norm_sql_clause(conn, "organismo", org_clean)
        if c_sql:
            where_org = f" AND {c_sql}"
            params_org = c_params

    meta_row = conn.execute(
        f"SELECT MAX(fecha) AS fecha_max, COUNT(*) AS total_filas FROM compras_estatales WHERE 1=1{where_org}",
        params_org,
    ).fetchone()
    fecha_max = str(meta_row["fecha_max"] or "") if meta_row else ""
    total_filas = int(meta_row["total_filas"] or 0) if meta_row else 0

    type_rows = conn.execute(
        f"""
        SELECT tipo_compra, COUNT(*) AS cnt
        FROM compras_estatales
        WHERE tipo_compra != 'Adjudicación ARCE' AND tipo_compra IS NOT NULL AND TRIM(tipo_compra) != ''{where_org}
        GROUP BY tipo_compra
        ORDER BY cnt DESC
        """,
        params_org,
    ).fetchall()

    clasificados = sum(int(r["cnt"] or 0) for r in type_rows)
    por_tipo: list[dict[str, Any]] = []
    dir_exc_cnt = 0
    lic_cnt = 0
    for r in type_rows:
        tipo = str(r["tipo_compra"] or "")
        cnt = int(r["cnt"] or 0)
        if tipo in _DIRECT_OR_EXC:
            dir_exc_cnt += cnt
        if tipo in _LICITACIONES:
            lic_cnt += cnt
        por_tipo.append(
            {
                "tipo_compra": tipo,
                "cantidad": cnt,
                "porcentaje": _safe_pct(cnt, clasificados),
            }
        )

    out: dict[str, Any] = {
        "enfoque": "compras_discrecionalidad",
        "alcance": org_clean or "Todo el Estado (ARCE 2026)",
        "fecha_mas_reciente": fecha_max,
        "total_registros": total_filas,
        "total_procedimientos_clasificados": clasificados,
        "directa_y_excepcion_cantidad": dir_exc_cnt,
        "directa_y_excepcion_pct": _safe_pct(dir_exc_cnt, clasificados),
        "licitaciones_cantidad": lic_cnt,
        "licitaciones_pct": _safe_pct(lic_cnt, clasificados),
        "desglose_por_tipo": por_tipo,
        "nota_metodologica": (
            "Los porcentajes se calculan sobre compras con procedimiento clasificado (excluye registros "
            "genéricos de adjudicación). Los montos siempre se informan separados por moneda original."
        ),
        "url_fuente": _URLS["arce"],
    }

    if not org_clean:
        org_rows = conn.execute(
            """
            SELECT
                organismo,
                COUNT(*) AS total_clasif,
                SUM(CASE WHEN tipo_compra IN ('Compra Directa', 'Compra por Excepción') THEN 1 ELSE 0 END) AS dir_exc,
                SUM(CASE WHEN tipo_compra IN ('Licitación Pública', 'Licitación Abreviada') THEN 1 ELSE 0 END) AS licitaciones
            FROM compras_estatales
            WHERE tipo_compra != 'Adjudicación ARCE'
              AND organismo IS NOT NULL AND TRIM(organismo) != ''
            GROUP BY organismo
            HAVING COUNT(*) >= 25
            ORDER BY (CAST(dir_exc AS FLOAT) / COUNT(*)) DESC, dir_exc DESC
            LIMIT ?
            """,
            (lim,),
        ).fetchall()
        out["top_organismos_mayor_compra_directa"] = [
            {
                "organismo": str(r["organismo"]),
                "procedimientos_clasificados": int(r["total_clasif"] or 0),
                "directas_y_excepciones": int(r["dir_exc"] or 0),
                "pct_directa_y_excepcion": _safe_pct(int(r["dir_exc"] or 0), int(r["total_clasif"] or 0)),
                "licitaciones": int(r["licitaciones"] or 0),
            }
            for r in org_rows
        ]
        # Top montos clasificados por moneda (sin mezclar)
        money_rows = conn.execute(
            """
            SELECT moneda, tipo_compra, COUNT(*) AS cnt, ROUND(SUM(COALESCE(monto, 0)), 2) AS total_monto
            FROM compras_estatales
            WHERE tipo_compra != 'Adjudicación ARCE'
              AND moneda IN ('UYU', 'USD', 'UI', 'EUR')
              AND COALESCE(monto, 0) > 0
            GROUP BY moneda, tipo_compra
            ORDER BY moneda, total_monto DESC
            """
        ).fetchall()
        by_cur: dict[str, list[dict[str, Any]]] = {}
        for r in money_rows:
            cur = str(r["moneda"])
            by_cur.setdefault(cur, []).append(
                {
                    "tipo_compra": str(r["tipo_compra"]),
                    "cantidad": int(r["cnt"] or 0),
                    "monto_total": round(float(r["total_monto"] or 0), 2),
                }
            )
        out["montos_por_moneda_y_procedimiento"] = by_cur
    else:
        # Concentración de proveedores estrictamente por moneda
        tot_cur_rows = conn.execute(
            f"""
            SELECT moneda, COUNT(*) AS cnt, SUM(COALESCE(monto, 0)) AS total_monto
            FROM compras_estatales
            WHERE 1=1{where_org}
              AND moneda IN ('UYU', 'USD', 'UI', 'EUR')
              AND COALESCE(monto, 0) > 0
            GROUP BY moneda
            ORDER BY cnt DESC
            """,
            params_org,
        ).fetchall()
        conc: dict[str, dict[str, Any]] = {}
        for cr in tot_cur_rows:
            cur = str(cr["moneda"])
            tot_m = float(cr["total_monto"] or 0)
            if tot_m <= 0:
                continue
            p_rows = conn.execute(
                f"""
                SELECT proveedor, rut_proveedor, COUNT(*) AS cnt, SUM(COALESCE(monto, 0)) AS monto_prov
                FROM compras_estatales
                WHERE 1=1{where_org}
                  AND moneda = ?
                  AND proveedor IS NOT NULL AND TRIM(proveedor) != ''
                  AND COALESCE(monto, 0) > 0
                GROUP BY proveedor, rut_proveedor
                ORDER BY monto_prov DESC
                LIMIT ?
                """,
                [*params_org, cur, min(lim, 6)],
            ).fetchall()
            top_p = [
                {
                    "proveedor": str(pr["proveedor"]),
                    "rut": str(pr["rut_proveedor"] or ""),
                    "adjudicaciones": int(pr["cnt"] or 0),
                    "monto": round(float(pr["monto_prov"] or 0), 2),
                    "pct_del_total_moneda": _safe_pct(float(pr["monto_prov"] or 0), tot_m),
                }
                for pr in p_rows
            ]
            conc[cur] = {
                "total_adjudicado_moneda": round(tot_m, 2),
                "total_compras_con_monto": int(cr["cnt"] or 0),
                "top_proveedores": top_p,
                "participacion_top3_pct": round(sum(x["pct_del_total_moneda"] for x in top_p[:3]), 1),
            }
        out["top_proveedores_por_moneda"] = conc

    return out


def _cargos_confianza(conn: Any, organismo: str = "", limit: int = 8) -> dict[str, Any]:
    lim = max(1, min(int(limit or 8), 20))
    org_clean = (organismo or "").strip()

    anio_row = conn.execute(
        "SELECT MAX(anio) AS max_anio FROM puestos_trabajo WHERE escalafon IN ('P', 'Q')"
    ).fetchone()
    anio = int(anio_row["max_anio"]) if (anio_row and anio_row["max_anio"]) else 2025

    where_org = ""
    params_org: list[Any] = [anio]
    if org_clean:
        c1, p1 = _norm_sql_clause(conn, "institucion", org_clean)
        c2, p2 = _norm_sql_clause(conn, "desc_ue", org_clean)
        if c1 and c2:
            where_org = f" AND ({c1} OR {c2})"
            params_org.extend(p1 + p2)

    tot_rows = conn.execute(
        f"""
        SELECT
            escalafon,
            COUNT(*) AS lineas,
            SUM(COALESCE(ocupado, 0)) AS ocupados,
            SUM(COALESCE(vacante, 0)) AS vacantes,
            ROUND(SUM(COALESCE(importe_tot, 0)), 2) AS importe_mensual_uyu
        FROM puestos_trabajo
        WHERE escalafon IN ('P', 'Q') AND anio = ?{where_org}
        GROUP BY escalafon
        ORDER BY escalafon
        """,
        params_org,
    ).fetchall()

    resumen_esc: dict[str, dict[str, Any]] = {}
    labels = {
        "P": "Escalafón P — Políticos (electivos o ministeriales)",
        "Q": "Escalafón Q — Particular confianza (designación directa)",
    }
    for r in tot_rows:
        esc_k = str(r["escalafon"])
        resumen_esc[esc_k] = {
            "descripcion": labels.get(esc_k, esc_k),
            "ocupados": int(r["ocupados"] or 0),
            "vacantes": int(r["vacantes"] or 0),
            "importe_mensual_uyu": round(float(r["importe_mensual_uyu"] or 0), 2),
        }

    inst_rows = conn.execute(
        f"""
        SELECT
            institucion,
            SUM(CASE WHEN escalafon = 'P' THEN COALESCE(ocupado, 0) ELSE 0 END) AS p_ocup,
            SUM(CASE WHEN escalafon = 'Q' THEN COALESCE(ocupado, 0) ELSE 0 END) AS q_ocup,
            SUM(COALESCE(ocupado, 0)) AS total_ocup,
            SUM(COALESCE(vacante, 0)) AS total_vac,
            ROUND(SUM(COALESCE(importe_tot, 0)), 2) AS importe_mensual_uyu
        FROM puestos_trabajo
        WHERE escalafon IN ('P', 'Q') AND anio = ?{where_org}
        GROUP BY institucion
        ORDER BY importe_mensual_uyu DESC, total_ocup DESC
        LIMIT ?
        """,
        [*params_org, lim],
    ).fetchall()

    return {
        "enfoque": "cargos_confianza",
        "alcance": org_clean or f"Presupuesto Nacional ({anio})",
        "anio": anio,
        "resumen_escalafones": resumen_esc,
        "total_ocupados_p_y_q": sum(v["ocupados"] for v in resumen_esc.values()),
        "total_vacantes_p_y_q": sum(v["vacantes"] for v in resumen_esc.values()),
        "importe_mensual_total_uyu": round(sum(v["importe_mensual_uyu"] for v in resumen_esc.values()), 2),
        "por_institucion": [
            {
                "institucion": str(r["institucion"] or "Sin especificar"),
                "politicos_p_ocupados": int(r["p_ocup"] or 0),
                "confianza_q_ocupados": int(r["q_ocup"] or 0),
                "total_ocupados": int(r["total_ocup"] or 0),
                "total_vacantes": int(r["total_vac"] or 0),
                "importe_mensual_uyu": round(float(r["importe_mensual_uyu"] or 0), 2),
            }
            for r in inst_rows
        ],
        "url_fuente": _URLS["presupuesto"],
    }


def _pedidos_sin_respuesta(conn: Any, organismo: str = "", limit: int = 8) -> dict[str, Any]:
    lim = max(1, min(int(limit or 8), 20))
    org_clean = (organismo or "").strip()

    where_org = ""
    params_org: list[str] = []
    if org_clean:
        c_sql, c_params = _norm_sql_clause(conn, "organismo", org_clean)
        if c_sql:
            where_org = f" AND {c_sql}"
            params_org = c_params

    est_rows = conn.execute(
        f"""
        SELECT COALESCE(NULLIF(TRIM(estado), ''), 'SIN DATO') AS estado, COUNT(*) AS cnt
        FROM parlamento_pedidos
        WHERE 1=1{where_org}
        GROUP BY estado
        ORDER BY cnt DESC
        """,
        params_org,
    ).fetchall()

    total = sum(int(r["cnt"] or 0) for r in est_rows)
    no_resp_estados = {"VENCIDO", "SIN CONTESTAR", "NO ENTREGADO"}
    no_resp_cnt = sum(int(r["cnt"] or 0) for r in est_rows if str(r["estado"]).upper() in no_resp_estados)

    por_estado = [
        {
            "estado": str(r["estado"]),
            "cantidad": int(r["cnt"] or 0),
            "porcentaje": _safe_pct(int(r["cnt"] or 0), total),
        }
        for r in est_rows
    ]

    org_rows = conn.execute(
        f"""
        SELECT
            organismo,
            COUNT(*) AS total,
            SUM(CASE WHEN UPPER(TRIM(estado)) = 'CONTESTADO' THEN 1 ELSE 0 END) AS contestados,
            SUM(CASE WHEN UPPER(TRIM(estado)) IN ('VENCIDO', 'SIN CONTESTAR', 'NO ENTREGADO') THEN 1 ELSE 0 END) AS sin_respuesta,
            SUM(CASE WHEN UPPER(TRIM(estado)) = 'VENCIDO' THEN 1 ELSE 0 END) AS vencidos
        FROM parlamento_pedidos
        WHERE organismo IS NOT NULL AND TRIM(organismo) != ''{where_org}
        GROUP BY organismo
        HAVING COUNT(*) >= ?
        ORDER BY (CAST(sin_respuesta AS FLOAT) / COUNT(*)) DESC, sin_respuesta DESC
        LIMIT ?
        """,
        [*params_org, 1 if org_clean else 10, lim],
    ).fetchall()

    return {
        "enfoque": "pedidos_sin_respuesta",
        "alcance": org_clean or "Todos los organismos (Cámara de Representantes)",
        "total_pedidos": total,
        "sin_respuesta_o_vencidos": no_resp_cnt,
        "tasa_no_respuesta_pct": _safe_pct(no_resp_cnt, total),
        "desglose_por_estado": por_estado,
        "top_organismos_sin_respuesta": [
            {
                "organismo": str(r["organismo"]),
                "total_pedidos": int(r["total"] or 0),
                "contestados": int(r["contestados"] or 0),
                "sin_respuesta_o_vencidos": int(r["sin_respuesta"] or 0),
                "vencidos": int(r["vencidos"] or 0),
                "tasa_no_respuesta_pct": _safe_pct(int(r["sin_respuesta"] or 0), int(r["total"] or 0)),
            }
            for r in org_rows
        ],
        "nota_metodologica": (
            "La tasa de no respuesta agrupa pedidos marcados como VENCIDO, SIN CONTESTAR o NO ENTREGADO "
            "sobre el total de pedidos registrados del organismo (mínimo 10 pedidos en la vista nacional)."
        ),
        "url_fuente": _URLS["parlamento"],
    }


def _control_y_transparencia(conn: Any, organismo: str = "", limit: int = 8) -> dict[str, Any]:
    lim = max(1, min(int(limit or 8), 15))
    org_clean = (organismo or "").strip()

    # 1. Local JUTEP omisos (parse clean cargo / partido from detalle)
    om_where = ""
    om_params: list[str] = []
    if org_clean:
        c_sql, c_params = _norm_sql_clause(conn, "detalle", org_clean)
        if c_sql:
            om_where = f" AND {c_sql}"
            om_params = c_params

    om_rows = conn.execute(
        f"""
        SELECT tipo_lista, detalle
        FROM jutep_omisos
        WHERE 1=1{om_where}
        """,
        om_params,
    ).fetchall()

    counts_tipo: Counter[str] = Counter()
    cargos_counter: Counter[str] = Counter()
    partidos_counter: Counter[str] = Counter()
    for r in om_rows:
        tl = str(r["tipo_lista"] or "omiso")
        det = str(r["detalle"] or "")
        counts_tipo[tl] += 1
        if tl == "funcionario_omiso":
            cargo = _parse_detalle_field(det, "DENOMINACION DEL CARGO")
            if cargo:
                cargos_counter[cargo.upper()] += 1
        elif tl == "candidato_incumplimiento":
            partido = _parse_detalle_field(det, "PARTIDO")
            if partido:
                partidos_counter[partido.upper()] += 1

    # 2. Live UAIP reservas + Live TCR resoluciones
    uaip_res: dict[str, Any] = {}
    tcr_res: dict[str, Any] = {}
    try:
        from fuentes_institucionales import search_tcr_live, search_uaip_live

        uaip_res = search_uaip_live(
            query=org_clean,
            incluir_reservada=True,
            tipo="reservada",
            limit=min(lim, 8),
        )
        tcr_res = search_tcr_live(organismo=org_clean, limit=min(lim, 6))
    except Exception:
        pass

    return {
        "enfoque": "control_y_transparencia",
        "alcance": org_clean or "Panorama nacional",
        "jutep_omisos": {
            "total_registros": sum(counts_tipo.values()),
            "por_tipo": dict(counts_tipo),
            "principales_cargos_omisos": [
                {"cargo": k, "cantidad": v} for k, v in cargos_counter.most_common(min(lim, 6))
            ],
            "partidos_con_candidatos_incumplidores": [
                {"partido": k, "cantidad": v} for k, v in partidos_counter.most_common(min(lim, 6))
            ],
            "url_fuente": _URLS["jutep"],
        },
        "uaip_informacion_reservada": {
            "total_reservada": uaip_res.get("total_reservada", 0),
            "muestra": (uaip_res.get("informacion_reservada") or [])[: min(lim, 6)],
            "url_fuente": _URLS["uaip"],
        },
        "tcr_actuaciones_recientes": {
            "items": (tcr_res.get("items") or [])[: min(lim, 6)],
            "url_fuente": _URLS["tcr"],
        },
    }


def analizar_incentivos_publicos(
    enfoque: str = "panoramica",
    organismo: str = "",
    limit: int = 8,
    conn: Any = None,
) -> dict[str, Any]:
    """Ejecuta una radiografía basada en datos oficiales sobre incentivos y control público."""
    enf = _norm(enfoque or "panoramica").replace(" ", "_")
    valid = (
        "panoramica",
        "compras_discrecionalidad",
        "cargos_confianza",
        "pedidos_sin_respuesta",
        "control_y_transparencia",
    )
    if enf not in valid:
        enf = "panoramica"

    own_conn = None
    db_conn = conn
    if db_conn is None:
        from db import get_conn

        own_conn = get_conn()
        db_conn = own_conn

    try:
        if enf == "compras_discrecionalidad":
            return _compras_discrecionalidad(db_conn, organismo=organismo, limit=limit)
        if enf == "cargos_confianza":
            return _cargos_confianza(db_conn, organismo=organismo, limit=limit)
        if enf == "pedidos_sin_respuesta":
            return _pedidos_sin_respuesta(db_conn, organismo=organismo, limit=limit)
        if enf == "control_y_transparencia":
            return _control_y_transparencia(db_conn, organismo=organismo, limit=limit)

        sub_lim = min(max(3, int(limit or 5)), 5)
        compras = _compras_discrecionalidad(db_conn, organismo=organismo, limit=sub_lim)
        cargos = _cargos_confianza(db_conn, organismo=organismo, limit=sub_lim)
        pedidos = _pedidos_sin_respuesta(db_conn, organismo=organismo, limit=sub_lim)
        control = _control_y_transparencia(db_conn, organismo=organismo, limit=sub_lim)

        resumen: list[str] = []
        if compras.get("total_procedimientos_clasificados"):
            resumen.append(
                f"Compras estatales ({compras.get('fecha_mas_reciente') or '2026'}): "
                f"{compras['directa_y_excepcion_pct']}% de los procedimientos clasificados "
                f"({compras['directa_y_excepcion_cantidad']:,} de {compras['total_procedimientos_clasificados']:,}) "
                f"fueron Compra Directa o por Excepción.".replace(",", ".")
            )
        if cargos.get("total_ocupados_p_y_q"):
            resumen.append(
                f"Cargos políticos y de particular confianza ({cargos['anio']}): "
                f"{cargos['total_ocupados_p_y_q']} ocupados y {cargos['total_vacantes_p_y_q']} vacantes "
                f"(masa mensual aprox. $U {cargos['importe_mensual_total_uyu']:,.0f}).".replace(",", ".")
            )
        if pedidos.get("total_pedidos"):
            resumen.append(
                f"Pedidos de informes parlamentarios: {pedidos['tasa_no_respuesta_pct']}% "
                f"({pedidos['sin_respuesta_o_vencidos']} de {pedidos['total_pedidos']}) figuran vencidos, "
                f"sin contestar o no entregados."
            )
        jutep_tot = (control.get("jutep_omisos") or {}).get("total_registros", 0)
        uaip_tot = (control.get("uaip_informacion_reservada") or {}).get("total_reservada", 0)
        if jutep_tot or uaip_tot:
            resumen.append(
                f"Control y transparencia: {jutep_tot:,} registros en nóminas de omisos/incumplimientos JUTEP "
                f"y {uaip_tot:,} registros de información declarada reservada ante UAIP.".replace(",", ".")
            )

        return {
            "enfoque": "panoramica",
            "alcance": (organismo or "").strip() or "Panorama general del Estado uruguayo",
            "resumen_ejecutivo": resumen,
            "compras_discrecionalidad": compras,
            "cargos_confianza": cargos,
            "pedidos_sin_respuesta": pedidos,
            "control_y_transparencia": control,
            "fuentes_oficiales": _URLS,
        }
    finally:
        if own_conn is not None:
            try:
                own_conn.close()
            except Exception:
                pass


__all__ = ["analizar_incentivos_publicos"]
