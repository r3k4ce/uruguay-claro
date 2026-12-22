"""Read-only radiografía of public incentives and oversight mechanisms in Uruguay."""

from __future__ import annotations

import re
import sqlite3
import urllib.error
from collections import Counter
from typing import cast

from uruguay_claro_backend.core.db import get_conn, row_float, row_int, row_str
from uruguay_claro_backend.core.entity_ids import classify_provider_id, norm_text

_DIRECT_OR_EXC = frozenset({"Compra Directa", "Compra por Excepción"})
_LICITACIONES = frozenset({"Licitación Pública", "Licitación Abreviada"})

_URLS: dict[str, str] = {
    "arce": "https://www.comprasestatales.gub.uy/",
    "presupuesto": "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029",
    "parlamento": "https://parlamento.gub.uy/actividad-parlamentaria/pedidos-de-informes",
    "jutep": "https://www.gub.uy/junta-transparencia-etica-publica/",
    "uaip": "https://www.gub.uy/unidad-acceso-informacion-publica/",
    "tcr": "https://www.gub.uy/tribunal-cuentas/",
}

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


def _safe_pct(part: float, total: float) -> float:
    return round((part / total) * 100.0, 1) if total > 0 else 0.0


def _norm_sql_clause(conn: sqlite3.Connection, col_expr: str, value: str) -> tuple[str, list[str]]:
    v = norm_text(value)
    if not v:
        return ("", [])
    v = _ORG_ACRONYMS.get(v, v)
    try:
        conn.execute("SELECT NORM('á')").fetchone()
    except sqlite3.OperationalError:
        return (f"LOWER({col_expr}) LIKE ?", [f"%{v}%"])
    return (f"NORM({col_expr}) LIKE ?", [f"%{v}%"])


def _parse_detalle_field(detalle: str, label: str) -> str:
    match = re.search(rf"{re.escape(label)}\s*:\s*([^·]+)", detalle or "", re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _safe_provider_id(raw_id: str) -> str:
    if not raw_id:
        return ""
    info = classify_provider_id(raw_id)
    if info["id_tipo"] == "CI_UY":
        return str(info["id_masked"])
    return str(info["rut_12"] or info["id_clean"])


def _compras_top_orgs_and_money(
    conn: sqlite3.Connection, lim: int
) -> tuple[list[dict[str, object]], dict[str, list[dict[str, object]]]]:
    org_rows = conn.execute(
        """
        SELECT
            organismo,
            COUNT(*) AS total_clasif,
            SUM(CASE WHEN tipo_compra IN ('Compra Directa', 'Compra por Excepción')
                THEN 1 ELSE 0 END) AS dir_exc,
            SUM(CASE WHEN tipo_compra IN ('Licitación Pública', 'Licitación Abreviada')
                THEN 1 ELSE 0 END) AS licitaciones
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
    top_orgs: list[dict[str, object]] = [
        {
            "organismo": row_str(r, "organismo"),
            "procedimientos_clasificados": row_int(r, "total_clasif"),
            "directas_y_excepciones": row_int(r, "dir_exc"),
            "pct_directa_y_excepcion": _safe_pct(row_int(r, "dir_exc"), row_int(r, "total_clasif")),
            "licitaciones": row_int(r, "licitaciones"),
        }
        for r in org_rows
    ]
    money_rows = conn.execute(
        """
        SELECT moneda, tipo_compra, COUNT(*) AS cnt, ROUND(SUM(COALESCE(monto, 0)), 2) AS tot
        FROM compras_estatales
        WHERE tipo_compra != 'Adjudicación ARCE'
          AND moneda IN ('UYU', 'USD', 'UI', 'EUR')
          AND COALESCE(monto, 0) > 0
        GROUP BY moneda, tipo_compra
        ORDER BY moneda, tot DESC
        """
    ).fetchall()
    by_cur: dict[str, list[dict[str, object]]] = {}
    for r in money_rows:
        by_cur.setdefault(row_str(r, "moneda"), []).append(
            {
                "tipo_compra": row_str(r, "tipo_compra"),
                "cantidad": row_int(r, "cnt"),
                "monto_total": round(row_float(r, "tot"), 2),
            }
        )
    return top_orgs, by_cur


def _compras_org_concentration(
    conn: sqlite3.Connection,
    where_org: str,
    params_org: list[str],
    lim: int,
) -> dict[str, dict[str, object]]:
    tot_rows = conn.execute(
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
    conc: dict[str, dict[str, object]] = {}
    for cr in tot_rows:
        cur = row_str(cr, "moneda")
        tot_m = row_float(cr, "total_monto")
        if tot_m <= 0:
            continue
        p_rows = conn.execute(
            f"""
            SELECT proveedor, rut_proveedor, COUNT(*) AS cnt,
                   SUM(COALESCE(monto, 0)) AS monto_prov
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
                "proveedor": row_str(pr, "proveedor"),
                "rut": _safe_provider_id(row_str(pr, "rut_proveedor")),
                "adjudicaciones": row_int(pr, "cnt"),
                "monto": round(row_float(pr, "monto_prov"), 2),
                "pct_del_total_moneda": _safe_pct(row_float(pr, "monto_prov"), tot_m),
            }
            for pr in p_rows
        ]
        conc[cur] = {
            "total_adjudicado_moneda": round(tot_m, 2),
            "total_compras_con_monto": row_int(cr, "cnt"),
            "top_proveedores": top_p,
            "participacion_top3_pct": round(
                sum(float(cast("float", x["pct_del_total_moneda"])) for x in top_p[:3]), 1
            ),
        }
    return conc


def _compras_discrecionalidad(
    conn: sqlite3.Connection, organismo: str = "", limit: int = 8
) -> dict[str, object]:
    lim = max(1, min(int(limit or 8), 20))
    org_clean = organismo.strip()
    where_org = ""
    params_org: list[str] = []
    if org_clean:
        c_sql, c_params = _norm_sql_clause(conn, "organismo", org_clean)
        if c_sql:
            where_org = f" AND {c_sql}"
            params_org = c_params

    meta_row = conn.execute(
        f"SELECT MAX(fecha) AS fecha_max, COUNT(*) AS total_filas "
        f"FROM compras_estatales WHERE 1=1{where_org}",
        params_org,
    ).fetchone()
    fecha_max = row_str(meta_row, "fecha_max") if meta_row else ""
    total_filas = row_int(meta_row, "total_filas") if meta_row else 0

    type_rows = conn.execute(
        f"""
        SELECT tipo_compra, COUNT(*) AS cnt
        FROM compras_estatales
        WHERE tipo_compra != 'Adjudicación ARCE'
          AND tipo_compra IS NOT NULL AND TRIM(tipo_compra) != ''{where_org}
        GROUP BY tipo_compra
        ORDER BY cnt DESC
        """,
        params_org,
    ).fetchall()

    clasificados = sum(row_int(r, "cnt") for r in type_rows)
    por_tipo: list[dict[str, object]] = []
    dir_exc_cnt = 0
    lic_cnt = 0
    for r in type_rows:
        tipo = row_str(r, "tipo_compra")
        cnt = row_int(r, "cnt")
        if tipo in _DIRECT_OR_EXC:
            dir_exc_cnt += cnt
        if tipo in _LICITACIONES:
            lic_cnt += cnt
        por_tipo.append(
            {"tipo_compra": tipo, "cantidad": cnt, "porcentaje": _safe_pct(cnt, clasificados)}
        )

    out: dict[str, object] = {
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
            "Los porcentajes se calculan sobre compras con procedimiento clasificado "
            "(excluye registros genéricos de adjudicación). Los montos siempre se informan "
            "separados por moneda original."
        ),
        "url_fuente": _URLS["arce"],
    }
    if not org_clean:
        top_orgs, by_cur = _compras_top_orgs_and_money(conn, lim)
        out["top_organismos_mayor_compra_directa"] = top_orgs
        out["montos_por_moneda_y_procedimiento"] = by_cur
    else:
        out["top_proveedores_por_moneda"] = _compras_org_concentration(
            conn, where_org, params_org, lim
        )
    return out


def _cargos_confianza(
    conn: sqlite3.Connection, organismo: str = "", limit: int = 8
) -> dict[str, object]:
    lim = max(1, min(int(limit or 8), 20))
    org_clean = organismo.strip()
    anio_row = conn.execute(
        "SELECT MAX(anio) AS max_anio FROM puestos_trabajo WHERE escalafon IN ('P', 'Q')"
    ).fetchone()
    anio = row_int(anio_row, "max_anio") if (anio_row and anio_row["max_anio"]) else 2025

    where_org = ""
    params_org: list[object] = [anio]
    if org_clean:
        c1, p1 = _norm_sql_clause(conn, "institucion", org_clean)
        c2, p2 = _norm_sql_clause(conn, "desc_ue", org_clean)
        if c1 and c2:
            where_org = f" AND ({c1} OR {c2})"
            params_org.extend([*p1, *p2])

    tot_rows = conn.execute(
        f"""
        SELECT escalafon, SUM(COALESCE(ocupado, 0)) AS ocupados,
               SUM(COALESCE(vacante, 0)) AS vacantes,
               ROUND(SUM(COALESCE(importe_tot, 0)), 2) AS importe_mensual_uyu
        FROM puestos_trabajo
        WHERE escalafon IN ('P', 'Q') AND anio = ?{where_org}
        GROUP BY escalafon
        ORDER BY escalafon
        """,
        params_org,
    ).fetchall()

    labels = {
        "P": "Escalafón P - Políticos (electivos o ministeriales)",
        "Q": "Escalafón Q - Particular confianza (designación directa)",
    }
    resumen_esc = {
        row_str(r, "escalafon"): {
            "descripcion": labels.get(row_str(r, "escalafon"), row_str(r, "escalafon")),
            "ocupados": row_int(r, "ocupados"),
            "vacantes": row_int(r, "vacantes"),
            "importe_mensual_uyu": round(row_float(r, "importe_mensual_uyu"), 2),
        }
        for r in tot_rows
    }
    inst_rows = conn.execute(
        f"""
        SELECT institucion,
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
        "total_ocupados_p_y_q": sum(int(cast("int", v["ocupados"])) for v in resumen_esc.values()),
        "total_vacantes_p_y_q": sum(int(cast("int", v["vacantes"])) for v in resumen_esc.values()),
        "importe_mensual_total_uyu": round(
            sum(float(cast("float", v["importe_mensual_uyu"])) for v in resumen_esc.values()), 2
        ),
        "por_institucion": [
            {
                "institucion": row_str(r, "institucion") or "Sin especificar",
                "politicos_p_ocupados": row_int(r, "p_ocup"),
                "confianza_q_ocupados": row_int(r, "q_ocup"),
                "total_ocupados": row_int(r, "total_ocup"),
                "total_vacantes": row_int(r, "total_vac"),
                "importe_mensual_uyu": round(row_float(r, "importe_mensual_uyu"), 2),
            }
            for r in inst_rows
        ],
        "url_fuente": _URLS["presupuesto"],
    }


def _pedidos_sin_respuesta(
    conn: sqlite3.Connection, organismo: str = "", limit: int = 8
) -> dict[str, object]:
    lim = max(1, min(int(limit or 8), 20))
    org_clean = organismo.strip()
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

    total = sum(row_int(r, "cnt") for r in est_rows)
    no_resp_estados = frozenset({"VENCIDO", "SIN CONTESTAR", "NO ENTREGADO"})
    no_resp_cnt = sum(
        row_int(r, "cnt") for r in est_rows if row_str(r, "estado").upper() in no_resp_estados
    )

    org_rows = conn.execute(
        f"""
        SELECT organismo, COUNT(*) AS total,
               SUM(CASE WHEN UPPER(TRIM(estado)) = 'CONTESTADO' THEN 1 ELSE 0 END) AS contestados,
               SUM(CASE WHEN UPPER(TRIM(estado)) IN ('VENCIDO', 'SIN CONTESTAR', 'NO ENTREGADO')
                   THEN 1 ELSE 0 END) AS sin_respuesta,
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
        "desglose_por_estado": [
            {
                "estado": row_str(r, "estado"),
                "cantidad": row_int(r, "cnt"),
                "porcentaje": _safe_pct(row_int(r, "cnt"), total),
            }
            for r in est_rows
        ],
        "top_organismos_sin_respuesta": [
            {
                "organismo": row_str(r, "organismo"),
                "total_pedidos": row_int(r, "total"),
                "contestados": row_int(r, "contestados"),
                "sin_respuesta_o_vencidos": row_int(r, "sin_respuesta"),
                "vencidos": row_int(r, "vencidos"),
                "tasa_no_respuesta_pct": _safe_pct(
                    row_int(r, "sin_respuesta"), row_int(r, "total")
                ),
            }
            for r in org_rows
        ],
        "nota_metodologica": (
            "La tasa de no respuesta agrupa pedidos marcados como VENCIDO, SIN CONTESTAR "
            "o NO ENTREGADO sobre el total de pedidos registrados del organismo "
            "(mínimo 10 pedidos en la vista nacional)."
        ),
        "url_fuente": _URLS["parlamento"],
    }


def _control_y_transparencia(
    conn: sqlite3.Connection, organismo: str = "", limit: int = 8
) -> dict[str, object]:
    lim = max(1, min(int(limit or 8), 15))
    org_clean = organismo.strip()
    om_where = ""
    om_params: list[str] = []
    if org_clean:
        c_sql, c_params = _norm_sql_clause(
            conn,
            "COALESCE(detalle, '') || ' ' || COALESCE(organismo_o_partido, '')",
            org_clean,
        )
        if c_sql:
            om_where = f" AND {c_sql}"
            om_params = c_params

    om_rows = conn.execute(
        f"SELECT tipo_lista, detalle FROM jutep_omisos WHERE 1=1{om_where}",
        om_params,
    ).fetchall()

    counts_tipo: Counter[str] = Counter()
    cargos_counter: Counter[str] = Counter()
    partidos_counter: Counter[str] = Counter()
    for r in om_rows:
        tl = row_str(r, "tipo_lista") or "omiso"
        det = row_str(r, "detalle")
        counts_tipo[tl] += 1
        if tl == "funcionario_omiso":
            cargo = _parse_detalle_field(det, "DENOMINACION DEL CARGO")
            if cargo:
                cargos_counter[cargo.upper()] += 1
        elif tl == "candidato_incumplimiento":
            partido = _parse_detalle_field(det, "PARTIDO")
            if partido:
                partidos_counter[partido.upper()] += 1

    uaip_res: dict[str, object] = {}
    tcr_res: dict[str, object] = {}
    try:
        from uruguay_claro_backend.connectors.fuentes_institucionales import (
            search_tcr_live,
            search_uaip_live,
        )

        uaip_res = search_uaip_live(
            query=org_clean, incluir_reservada=True, tipo="reservada", limit=min(lim, 8)
        )
        tcr_res = search_tcr_live(organismo=org_clean, limit=min(lim, 6))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        pass

    uaip_muestra = uaip_res.get("informacion_reservada")
    tcr_items = tcr_res.get("items")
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
            "muestra": (
                cast("list[object]", uaip_muestra)[: min(lim, 6)]
                if isinstance(uaip_muestra, list)
                else []
            ),
            "url_fuente": _URLS["uaip"],
        },
        "tcr_actuaciones_recientes": {
            "items": (
                cast("list[object]", tcr_items)[: min(lim, 6)]
                if isinstance(tcr_items, list)
                else []
            ),
            "url_fuente": _URLS["tcr"],
        },
    }


def _build_resumen_ejecutivo(
    compras: dict[str, object],
    cargos: dict[str, object],
    pedidos: dict[str, object],
    control: dict[str, object],
) -> list[str]:
    resumen: list[str] = []
    tot_proc = int(cast("int", compras.get("total_procedimientos_clasificados") or 0))
    if tot_proc:
        dir_exc = int(cast("int", compras.get("directa_y_excepcion_cantidad") or 0))
        resumen.append(
            f"Compras estatales ({compras.get('fecha_mas_reciente') or '2026'}): "
            f"{compras['directa_y_excepcion_pct']}% de los procedimientos clasificados "
            f"({dir_exc:,} de {tot_proc:,}) fueron Compra Directa o por Excepción.".replace(
                ",", "."
            )
        )
    ocup = int(cast("int", cargos.get("total_ocupados_p_y_q") or 0))
    if ocup:
        masa = float(cast("float", cargos.get("importe_mensual_total_uyu") or 0.0))
        resumen.append(
            f"Cargos políticos y de particular confianza ({cargos['anio']}): "
            f"{ocup} ocupados y {cargos['total_vacantes_p_y_q']} vacantes "
            f"(masa mensual aprox. $U {masa:,.0f}).".replace(",", ".")
        )
    tot_ped = int(cast("int", pedidos.get("total_pedidos") or 0))
    if tot_ped:
        resumen.append(
            f"Pedidos de informes parlamentarios: {pedidos['tasa_no_respuesta_pct']}% "
            f"({pedidos['sin_respuesta_o_vencidos']} de {tot_ped}) figuran vencidos, "
            "sin contestar o no entregados."
        )
    jutep_blk = cast("dict[str, object]", control.get("jutep_omisos") or {})
    uaip_blk = cast("dict[str, object]", control.get("uaip_informacion_reservada") or {})
    j_tot = int(cast("int", jutep_blk.get("total_registros") or 0))
    u_tot = int(cast("int", uaip_blk.get("total_reservada") or 0))
    if j_tot or u_tot:
        resumen.append(
            f"Control y transparencia: {j_tot:,} registros en nóminas de omisos/incumplimientos "
            f"JUTEP y {u_tot:,} registros de información declarada reservada ante UAIP.".replace(
                ",", "."
            )
        )
    return resumen


def analizar_incentivos_publicos(
    enfoque: str = "panoramica",
    organismo: str = "",
    limit: int = 8,
    conn: sqlite3.Connection | None = None,
) -> dict[str, object]:
    """Run a deterministic cross-source snapshot of public incentives and oversight."""
    enf = norm_text(enfoque or "panoramica").replace(" ", "_")
    valid = (
        "panoramica",
        "compras_discrecionalidad",
        "cargos_confianza",
        "pedidos_sin_respuesta",
        "control_y_transparencia",
    )
    if enf not in valid:
        enf = "panoramica"

    own_conn: sqlite3.Connection | None = None
    db_conn = conn
    if db_conn is None:
        own_conn = get_conn(readonly=True)
        db_conn = own_conn

    try:
        single_handlers = {
            "compras_discrecionalidad": _compras_discrecionalidad,
            "cargos_confianza": _cargos_confianza,
            "pedidos_sin_respuesta": _pedidos_sin_respuesta,
            "control_y_transparencia": _control_y_transparencia,
        }
        handler = single_handlers.get(enf)
        if handler is not None:
            return handler(db_conn, organismo=organismo, limit=limit)

        sub_lim = min(max(3, int(limit or 5)), 5)
        compras = _compras_discrecionalidad(db_conn, organismo=organismo, limit=sub_lim)
        cargos = _cargos_confianza(db_conn, organismo=organismo, limit=sub_lim)
        pedidos = _pedidos_sin_respuesta(db_conn, organismo=organismo, limit=sub_lim)
        control = _control_y_transparencia(db_conn, organismo=organismo, limit=sub_lim)
        return {
            "enfoque": "panoramica",
            "alcance": organismo.strip() or "Panorama general del Estado uruguayo",
            "resumen_ejecutivo": _build_resumen_ejecutivo(compras, cargos, pedidos, control),
            "compras_discrecionalidad": compras,
            "cargos_confianza": cargos,
            "pedidos_sin_respuesta": pedidos,
            "control_y_transparencia": control,
            "fuentes_oficiales": _URLS,
        }
    finally:
        if own_conn is not None:
            own_conn.close()


__all__ = ["analizar_incentivos_publicos"]
