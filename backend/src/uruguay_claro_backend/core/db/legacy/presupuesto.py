"""Legacy national budget and public-sector headcount SQLite queries."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from uruguay_claro_backend.core.db.connection import row_float, row_int, row_str
from uruguay_claro_backend.core.db.text_utils import expand_uy_filter_variants
from uruguay_claro_backend.core.entity_ids import norm_text

PRESUPUESTO_GASTOS_SOURCE_URL = (
    "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029"
)

_GASTOS_GROUPS: dict[str, str] = {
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
_RECURSOS_GROUPS: dict[str, str] = {
    "capitulo": "capitulo",
    "clase": "clase",
    "agrupador": "agrupador",
    "destino": "destino",
    "institucion": "desc_inciso_recaud",
    "area": "capitulo",
}
_HEADCOUNT_GROUPS: dict[str, str] = {
    "institucion": "institucion",
    "ue": "desc_ue",
    "unidad_ejecutora": "desc_ue",
    "programa": "desc_programa",
    "escalafon": "escalafon",
    "regimen": "desc_reg",
    "denominacion": "denominacion",
}
_GASTOS_CONCAT = (
    "NORM(COALESCE(area_programatica,'') || ' ' || COALESCE(inst_desc,'') || ' ' || "
    "COALESCE(ue_desc,'') || ' ' || COALESCE(programa_desc,'') || ' ' || "
    "COALESCE(proyecto_desc,'') || ' ' || COALESCE(objgas_denominacion,'') || ' ' || "
    "COALESCE(tipo_gasto,'') || ' ' || COALESCE(agrupador_desc,''))"
)
_RECURSOS_CONCAT = (
    "NORM(COALESCE(capitulo,'') || ' ' || COALESCE(clase,'') || ' ' || "
    "COALESCE(desc_recurso,'') || ' ' || COALESCE(agrupador,'') || ' ' || "
    "COALESCE(destino,'') || ' ' || COALESCE(desc_inciso_recaud,'') || ' ' || "
    "COALESCE(desc_inst_tit,''))"
)
_HEADCOUNT_CONCAT = (
    "NORM(COALESCE(institucion,'') || ' ' || COALESCE(desc_ue,'') || ' ' || "
    "COALESCE(desc_programa,'') || ' ' || COALESCE(denominacion,'') || ' ' || "
    "COALESCE(escalafon,'') || ' ' || COALESCE(desc_reg,''))"
)


@dataclass(frozen=True)
class BudgetQuery:
    """Parameters for ``query_budget``."""

    filtro: str | None = None
    agrupar_por: str = "area"
    anio: int = 2026
    tabla: str = "gastos"
    limit: int = 12
    area: str | None = None


@dataclass(frozen=True)
class HeadcountQuery:
    """Parameters for ``query_headcount``."""

    filtro: str | None = None
    agrupar_por: str = "institucion"
    limit: int = 15
    escalafon: str | None = None


def _year_col(anio: int | None) -> tuple[int, str]:
    yr = int(anio or 2026)
    if yr not in (2025, 2026, 2027, 2028, 2029):
        yr = 2026
    return yr, f"monto_{yr}"


def _build_gastos_filter(
    conn: sqlite3.Connection,
    area: str | None,
    filtro: str | None,
) -> tuple[str, list[object], str]:
    area_rows = conn.execute(
        "SELECT DISTINCT area_programatica FROM presupuesto_gastos "
        "WHERE area_programatica IS NOT NULL AND area_programatica != ''"
    ).fetchall()
    area_keys = {norm_text(row_str(r, "area_programatica")) for r in area_rows}
    clauses: list[str] = []
    params: list[object] = []
    tipo_filtro = "sin_filtro"
    area_clean = (area or "").strip()
    filtro_clean = (filtro or "").strip()

    if area_clean:
        norm_a = norm_text(area_clean)
        if norm_a in area_keys:
            clauses.append("NORM(COALESCE(area_programatica,'')) = ?")
            params.append(norm_a)
            tipo_filtro = "area_programatica_exacta"
        else:
            clauses.append("NORM(COALESCE(area_programatica,'')) LIKE ?")
            params.append(f"%{norm_a}%")
            tipo_filtro = "area_programatica_parcial"
        if filtro_clean:
            variants = expand_uy_filter_variants(filtro_clean, max_variants=4)
            clauses.append("(" + " OR ".join(f"{_GASTOS_CONCAT} LIKE ?" for _ in variants) + ")")
            params.extend(f"%{v}%" for v in variants)
    elif filtro_clean:
        norm_f = norm_text(filtro_clean)
        if norm_f in area_keys:
            clauses.append("NORM(COALESCE(area_programatica,'')) = ?")
            params.append(norm_f)
            tipo_filtro = "area_programatica_exacta"
        else:
            variants = expand_uy_filter_variants(filtro_clean, max_variants=4)
            clauses.append("(" + " OR ".join(f"{_GASTOS_CONCAT} LIKE ?" for _ in variants) + ")")
            params.extend(f"%{v}%" for v in variants)
            tipo_filtro = "texto_amplio"

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params, tipo_filtro


def _build_recursos_filter(filtro: str | None) -> tuple[str, list[object], str]:
    filtro_clean = (filtro or "").strip()
    if not filtro_clean:
        return "", [], "sin_filtro"
    variants = expand_uy_filter_variants(filtro_clean, max_variants=4)
    where_sql = "WHERE (" + " OR ".join(f"{_RECURSOS_CONCAT} LIKE ?" for _ in variants) + ")"
    return where_sql, [f"%{v}%" for v in variants], "texto_amplio"


def _budget_items(
    rows: list[sqlite3.Row],
    grand_total: float,
    filtered_total: float,
) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    for r in rows:
        amt = row_float(r, "monto_anio")
        items.append(
            {
                "grupo": row_str(r, "grupo"),
                "monto_uyu": round(amt, 2),
                "porcentaje_total": round((amt / grand_total * 100.0), 2) if grand_total else 0.0,
                "porcentaje_filtro": (
                    round((amt / filtered_total * 100.0), 2) if filtered_total else 0.0
                ),
                "serie": {
                    "2026": round(row_float(r, "monto_2026"), 2),
                    "2027": round(row_float(r, "monto_2027"), 2),
                    "2028": round(row_float(r, "monto_2028"), 2),
                    "2029": round(row_float(r, "monto_2029"), 2),
                },
                "filas": row_int(r, "filas"),
            }
        )
    return items


def query_budget(conn: sqlite3.Connection, params: BudgetQuery | None = None) -> dict[str, object]:
    """Exact SQL aggregation over ``presupuesto_gastos`` or ``presupuesto_recursos``."""
    cfg = params or BudgetQuery()
    yr, col = _year_col(cfg.anio)
    lim = max(1, min(int(cfg.limit or 12), 40))
    tabla_norm = "recursos" if cfg.tabla.lower().startswith("rec") else "gastos"

    if tabla_norm == "gastos":
        table = "presupuesto_gastos"
        group_col = _GASTOS_GROUPS.get(cfg.agrupar_por.lower(), "area_programatica")
        where_sql, sql_params, tipo_filtro = _build_gastos_filter(conn, cfg.area, cfg.filtro)
    else:
        table = "presupuesto_recursos"
        group_col = _RECURSOS_GROUPS.get(cfg.agrupar_por.lower(), "clase")
        where_sql, sql_params, tipo_filtro = _build_recursos_filter(cfg.filtro)

    total_row = conn.execute(f"SELECT COALESCE(SUM({col}), 0) AS total FROM {table}").fetchone()
    grand_total = row_float(total_row, "total") if total_row else 0.0

    agg_row = conn.execute(
        f"SELECT COALESCE(SUM({col}), 0) AS total, COUNT(*) AS filas,"
        " COALESCE(SUM(monto_2026), 0) AS y2026, COALESCE(SUM(monto_2027), 0) AS y2027,"
        " COALESCE(SUM(monto_2028), 0) AS y2028, COALESCE(SUM(monto_2029), 0) AS y2029"
        f" FROM {table} {where_sql}",
        sql_params,
    ).fetchone()
    filtered_total = row_float(agg_row, "total") if agg_row else 0.0
    filtered_count = row_int(agg_row, "filas") if agg_row else 0

    rows = conn.execute(
        f"SELECT COALESCE(NULLIF({group_col}, ''), 'Sin especificar') AS grupo,"
        f" SUM({col}) AS monto_anio, SUM(monto_2026) AS monto_2026,"
        " SUM(monto_2027) AS monto_2027, SUM(monto_2028) AS monto_2028,"
        " SUM(monto_2029) AS monto_2029, COUNT(*) AS filas"
        f" FROM {table} {where_sql}"
        " GROUP BY grupo ORDER BY monto_anio DESC LIMIT ?",
        [*sql_params, lim],
    ).fetchall()

    return {
        "tabla": tabla_norm,
        "anio": yr,
        "agrupar_por": group_col,
        "filtro": cfg.filtro or "",
        "tipo_filtro": tipo_filtro,
        "moneda": "UYU (pesos uruguayos nominales según CSV oficial)",
        "total_general_uyu": round(grand_total, 2),
        "total_filtrado_uyu": round(filtered_total, 2),
        "filas_coincidentes": filtered_count,
        "tendencia_filtrada": {
            "2026": round(row_float(agg_row, "y2026"), 2) if agg_row else 0.0,
            "2027": round(row_float(agg_row, "y2027"), 2) if agg_row else 0.0,
            "2028": round(row_float(agg_row, "y2028"), 2) if agg_row else 0.0,
            "2029": round(row_float(agg_row, "y2029"), 2) if agg_row else 0.0,
        },
        "items": _budget_items(rows, grand_total, filtered_total),
        "url_fuente": PRESUPUESTO_GASTOS_SOURCE_URL,
    }


def query_headcount(
    conn: sqlite3.Connection,
    params: HeadcountQuery | None = None,
) -> dict[str, object]:
    """Exact SQL aggregation over ``puestos_trabajo`` (2025 public-sector headcount)."""
    cfg = params or HeadcountQuery()
    lim = max(1, min(int(cfg.limit or 15), 40))
    group_col = _HEADCOUNT_GROUPS.get(cfg.agrupar_por.lower(), "institucion")

    clauses: list[str] = []
    sql_params: list[object] = []
    esc_clean = (cfg.escalafon or "").strip().upper()
    if esc_clean:
        clauses.append("UPPER(TRIM(escalafon)) = UPPER(?)")
        sql_params.append(esc_clean)
    if cfg.filtro and cfg.filtro.strip():
        variants = expand_uy_filter_variants(cfg.filtro.strip(), max_variants=4)
        clauses.append("(" + " OR ".join(f"{_HEADCOUNT_CONCAT} LIKE ?" for _ in variants) + ")")
        sql_params.extend(f"%{v}%" for v in variants)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_sql = (
        "ORDER BY importe_tot DESC, ocupados DESC"
        if group_col == "denominacion"
        else "ORDER BY ocupados DESC, importe_tot DESC"
    )

    tot = conn.execute(
        "SELECT COALESCE(SUM(ocupado), 0) AS ocupados, COALESCE(SUM(vacante), 0) AS vacantes,"
        " COALESCE(SUM(importe_tot), 0) AS importe_tot, COUNT(*) AS filas"
        f" FROM puestos_trabajo {where_sql}",
        sql_params,
    ).fetchone()
    rows = conn.execute(
        f"SELECT COALESCE(NULLIF({group_col}, ''), 'Sin especificar') AS grupo,"
        " SUM(ocupado) AS ocupados, SUM(vacante) AS vacantes, SUM(importe_tot) AS importe_tot"
        f" FROM puestos_trabajo {where_sql} GROUP BY grupo {order_sql} LIMIT ?",
        [*sql_params, lim],
    ).fetchall()

    items: list[dict[str, object]] = []
    for r in rows:
        occ = row_int(r, "ocupados")
        vac = row_int(r, "vacantes")
        imp = row_float(r, "importe_tot")
        total_p = occ + vac
        items.append(
            {
                "grupo": row_str(r, "grupo"),
                "ocupados": occ,
                "vacantes": vac,
                "total_puestos": total_p,
                "importe_mensual_uyu": round(imp, 2),
                "promedio_por_puesto_uyu": round(imp / total_p, 2) if total_p else 0.0,
            }
        )

    occ_tot = row_int(tot, "ocupados") if tot else 0
    vac_tot = row_int(tot, "vacantes") if tot else 0
    imp_tot = row_float(tot, "importe_tot") if tot else 0.0
    return {
        "anio": 2025,
        "agrupar_por": group_col,
        "filtro": cfg.filtro or "",
        "escalafon": esc_clean,
        "nota": (
            "Remuneración mensual bruta (IMPORTE_TOT) en pesos uruguayos ($U) "
            "según CSV Puestos_de_trabajo_2025."
        ),
        "resumen": {
            "ocupados": occ_tot,
            "vacantes": vac_tot,
            "total_puestos": occ_tot + vac_tot,
            "importe_mensual_total_uyu": round(imp_tot, 2),
            "filas_coincidentes": row_int(tot, "filas") if tot else 0,
        },
        "items": items,
        "url_fuente": PRESUPUESTO_GASTOS_SOURCE_URL,
    }
