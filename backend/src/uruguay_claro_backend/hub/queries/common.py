"""Shared URLs, filter dataclasses, currency/FX helpers, and privacy payloads for Hub queries."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import cast

from uruguay_claro_backend.core.db import get_sync_metadata, row_float, row_int, row_str
from uruguay_claro_backend.core.entity_ids import norm_text

URLS: dict[str, str] = {
    "arce": "https://www.comprasestatales.gub.uy/",
    "arce_ocds": "https://data.open-contracting.org/es/publication/43",
    "rupe": (
        "https://catalogodatos.gub.uy/dataset/"
        "arce-registro-unico-de-proveedores-del-estado-rupe-2026"
    ),
    "presupuesto": "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029",
    "rc2025": (
        "https://www.gub.uy/ministerio-economia-finanzas/datos-y-estadisticas/datos/"
        "rendicion-cuentas-balance-ejecucion-presupuestal-ejercicio-2025-datos"
    ),
    "bcu_fx": "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx",
    "parlamento_pedidos": (
        "https://catalogodatos.gub.uy/dataset/"
        "parlamento-del-uruguay-pedidos-de-informes-de-la-camara-de-representantes"
    ),
    "parlamento_diputados": (
        "https://catalogodatos.gub.uy/dataset/"
        "parlamento-del-uruguay-nomina-de-representantes-nacionales"
    ),
    "parlamento_senadores": "https://parlamento.gub.uy/camarasycomisiones/senadores/plenario/integracion",
    "parlamento_asistencias": (
        "https://parlamento.gub.uy/camarasycomisiones/representantes/"
        "transparencia/datos-abiertos/asistencia-a-sesiones"
    ),
    "parlamento_asistencias_senado": (
        "https://parlamento.gub.uy/camarasycomisiones/senadores/"
        "transparencia/datos-abiertos/asistencia-a-sesiones"
    ),
    "parlamento_proyectos": (
        "https://parlamento.gub.uy/camarasycomisiones/senadores/"
        "transparencia/datos-abiertos/asuntos-entrados"
    ),
    "parlamento_remun": (
        "https://catalogodatos.gub.uy/dataset/"
        "parlamento-del-uruguay-remuneraciones-de-la-camara-de-representantes"
    ),
    "parlamento_remun_senado": (
        "https://catalogodatos.gub.uy/dataset/"
        "parlamento-del-uruguay-remuneraciones-de-la-camara-de-senadores"
    ),
    "jutep_ddjj": (
        "https://www.gub.uy/junta-transparencia-etica-publica/politicas-y-gestion/"
        "publicacion-declaraciones-juradas-bienes-ingresos"
    ),
    "jutep_omisos": "https://catalogodatos.gub.uy/dataset/jutep-funcionarios_declarados_omisos",
    "jutep_candidatos": (
        "https://catalogodatos.gub.uy/dataset/"
        "jutep-candidatos_a_elecciones_departamentales_2025_en_incumplimiento"
    ),
    "uaip": (
        "https://catalogodatos.gub.uy/api/3/action/datastore_search"
        "?resource_id=d2f97ce8-6023-4f2a-92a0-7744a7075e15"
    ),
    "tramites": "https://www.gub.uy/tramites/",
    "catalogo": "https://catalogodatos.gub.uy/",
    "tcr": "https://www.gub.uy/tribunal-cuentas/",
}

DIRECT_OR_EXC: frozenset[str] = frozenset({"Compra Directa", "Compra por Excepción"})
LICITACIONES: frozenset[str] = frozenset({"Licitación Pública", "Licitación Abreviada"})
NO_RESP_ESTADOS: frozenset[str] = frozenset({"VENCIDO", "SIN CONTESTAR", "NO ENTREGADO"})
VALID_CURRENCIES: frozenset[str] = frozenset({"UYU", "USD", "UI", "EUR"})
PRIVACY_BLOCK_MSG = (
    "Por protección de datos personales (Ley 18.331) no se permiten "
    "búsquedas por Cédula de Identidad."
)
_MIN_FILTER_YEAR = 2015
_MAX_FILTER_YEAR = 2030


@dataclass(frozen=True)
class OrganismoListFilters:
    """Query filters for ``list_organismos``."""

    clasificacion: str = ""
    q: str = ""
    include_ues: bool = False
    sort: str = "compras"
    limit: int = 50
    offset: int = 0


@dataclass(frozen=True)
class ProveedorListFilters:
    """Query filters for ``list_proveedores``."""

    q: str = ""
    departamento: str = ""
    estado: str = ""
    moneda: str = "UYU"
    anio: int | None = None
    sort: str = "monto"
    limit: int = 50
    offset: int = 0


@dataclass(frozen=True)
class PersonaListFilters:
    """Query filters for ``list_personas``."""

    partido: str = ""
    departamento: str = ""
    camara: str = ""
    q: str = ""
    limit: int = 50
    offset: int = 0


@dataclass(frozen=True)
class JutepSearchFilters:
    """Query filters for ``search_jutep_hub``."""

    tab: str = "declaraciones"
    q: str = ""
    anio: str = ""
    tipo: str = ""
    limit: int = 40
    offset: int = 0


def safe_pct(part: float, total: float) -> float:
    """Compute a rounded percentage safely returning ``0.0`` on empty denominators."""
    if total <= 0:
        return 0.0
    return round((part / total) * 100.0, 1)


def normalize_year_filter(anio: int | None) -> int | None:
    """Validate an optional year filter within ``2015..2030``."""
    if anio is None:
        return None
    return anio if _MIN_FILTER_YEAR <= anio <= _MAX_FILTER_YEAR else None


def fts_expr(query: str) -> str:
    """Build a safe prefix-AND FTS5 query string from free text."""
    tokens = [t for t in norm_text(query).split() if len(t) >= 2][:8]
    return " AND ".join(f'"{t}"*' for t in tokens)


def sync_map(conn: sqlite3.Connection) -> dict[str, dict[str, object]]:
    """Map ``sync_metadata`` entries by source key."""
    return {str(r["source"]): r for r in get_sync_metadata(conn)}


def sync_ts(smap: dict[str, dict[str, object]], key: str) -> str:
    """Return ``last_success_at`` for ``key`` or an empty string."""
    row = smap.get(key)
    return str(row.get("last_success_at") or "") if row else ""


def parse_meta(raw: object) -> dict[str, object]:
    """Safely parse a JSON metadata blob into a dictionary."""
    if not raw:
        return {}
    if isinstance(raw, dict):
        return cast("dict[str, object]", raw)
    if not isinstance(raw, str):
        return {}
    try:
        loaded: object = json.loads(raw)
    except ValueError:
        return {}
    return cast("dict[str, object]", loaded) if isinstance(loaded, dict) else {}


def meta_str(meta: dict[str, object], key: str, default: str = "") -> str:
    """Extract a string field from parsed metadata."""
    val = meta.get(key)
    return default if val is None else str(val)


def privacy_block_payload(q: str) -> dict[str, object]:
    """Standard Ley 18.331 privacy block payload for global Hub search."""
    return {
        "query": q,
        "blocked_privacy": True,
        "aviso": PRIVACY_BLOCK_MSG,
        "organismos": [],
        "proveedores": [],
        "personas": [],
        "proyectos": [],
        "normas": [],
        "tramites": [],
    }


def scalar_int(conn: sqlite3.Connection, sql: str, params: tuple[object, ...] = ()) -> int:
    """Execute a scalar COUNT/SUM query returning ``0`` on missing rows."""
    row = conn.execute(sql, params).fetchone()
    if row is None or row[0] is None:
        return 0
    return int(row[0])


def totals_by_currency(
    conn: sqlite3.Connection,
    where_sql: str,
    params: list[object],
) -> tuple[dict[str, dict[str, int | float]], int]:
    """Return ``(totales_por_moneda_excl_anomalias, anomalias_excluidas_count)``."""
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
    totals: dict[str, dict[str, int | float]] = {
        row_str(r, "cur"): {
            "cantidad": row_int(r, "cnt"),
            "cantidad_con_monto": row_int(r, "cnt_pos"),
            "cantidad_sin_monto": row_int(r, "cnt_zero"),
            "total": round(row_float(r, "tot"), 2),
        }
        for r in cur_rows
    }
    anom_cnt = scalar_int(
        conn,
        f"SELECT COUNT(*) FROM compras_adjudicaciones WHERE {where_sql} AND is_amount_anomaly = 1",
        tuple(params),
    )
    return (totals, anom_cnt)


def fx_latest_map(conn: sqlite3.Connection) -> dict[str, dict[str, object]]:
    """Return the latest official BCU exchange rate per currency."""
    try:
        rows = conn.execute(
            """
            SELECT f.moneda, f.fecha, f.compra_uyu, f.venta_uyu, f.valor_uyu
            FROM fx_oficial_bcu f
            JOIN (SELECT moneda, MAX(fecha) AS mf FROM fx_oficial_bcu GROUP BY moneda) m
              ON m.moneda = f.moneda AND m.mf = f.fecha
            """
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    return {
        row_str(r, "moneda"): {
            "fecha": row_str(r, "fecha"),
            "compra_uyu": round(row_float(r, "compra_uyu"), 4),
            "venta_uyu": round(row_float(r, "venta_uyu"), 4),
            "valor_uyu": round(row_float(r, "valor_uyu"), 4),
        }
        for r in rows
    }


def evolucion_anual_compras(
    conn: sqlite3.Connection,
    where_sql: str,
    params: list[object],
) -> list[dict[str, object]]:
    """Aggregate clean ARCE adjudications by year and currency."""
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
    by_yr: dict[int, dict[str, object]] = {}
    for row in rows:
        yr = row_int(row, "anio")
        bucket = by_yr.setdefault(
            yr,
            {"anio": yr, "cantidad": 0, "totales_por_moneda": {}, "total_uyu_bcu": 0.0},
        )
        cur = row_str(row, "moneda", "UYU").upper()
        cnt = row_int(row, "cantidad")
        bucket["cantidad"] = cast("int", bucket["cantidad"]) + cnt
        by_cur = cast("dict[str, dict[str, int | float]]", bucket["totales_por_moneda"])
        by_cur[cur] = {"cantidad": cnt, "total": round(row_float(row, "total_monto"), 2)}
        prev_bcu = cast("float", bucket["total_uyu_bcu"])
        bucket["total_uyu_bcu"] = round(prev_bcu + row_float(row, "total_uyu_bcu"), 2)
    return [by_yr[k] for k in sorted(by_yr.keys(), reverse=True)]


def equivalente_uyu_bcu(
    conn: sqlite3.Connection,
    where_sql: str,
    params: list[object],
) -> dict[str, object]:
    """Summarize optional BCU FX-converted UYU equivalent excluding anomalies."""
    row = conn.execute(
        f"""
        SELECT ROUND(SUM(CASE WHEN monto_uyu_bcu IS NOT NULL THEN monto_uyu_bcu ELSE 0 END), 2)
                   AS tot,
               SUM(CASE WHEN monto_uyu_bcu IS NOT NULL THEN 1 ELSE 0 END) AS conv,
               COUNT(*) AS total
        FROM compras_adjudicaciones
        WHERE {where_sql} AND is_amount_anomaly = 0 AND COALESCE(monto, 0) > 0
        """,
        params,
    ).fetchone()
    tot = row_float(row, "tot") if row else 0.0
    conv = row_int(row, "conv") if row else 0
    total = row_int(row, "total") if row else 0
    return {
        "disponible": conv > 0,
        "total_uyu_bcu": round(tot, 2),
        "convertidos": conv,
        "total_con_monto": total,
        "cobertura_pct": safe_pct(conv, total),
        "nota": (
            "Conversión opcional a pesos uruguayos usando cotización oficial BCU de la fecha "
            "de adjudicación (o último día hábil previo). Excluye montos en cuarentena."
        ),
        "url_fuente": URLS["bcu_fx"],
    }


def available_compras_years(
    conn: sqlite3.Connection, where_sql: str = "1=1", params: tuple[object, ...] = ()
) -> list[int]:
    """Return distinct available ARCE adjudication years in descending order."""
    rows = conn.execute(
        f"SELECT DISTINCT anio FROM compras_adjudicaciones "
        f"WHERE {where_sql} AND anio BETWEEN 2024 AND 2030 ORDER BY anio DESC",
        params,
    ).fetchall()
    return [int(r[0]) for r in rows]
