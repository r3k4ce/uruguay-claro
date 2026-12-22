"""Official BCU daily FX rates ingestion pipeline."""

from __future__ import annotations

import calendar
import concurrent.futures
import sqlite3
import urllib.error
from datetime import date, datetime, timedelta, timezone

from uruguay_claro_backend.connectors.economia import BCU_CODES, query_bcu_range
from uruguay_claro_backend.hub.resolver.adjudicaciones import apply_bcu_fx_to_adjudicaciones

_UY_TZ = timezone(timedelta(hours=-3))


def _fx_month_chunks(target_years: list[int], uy_today: date) -> list[tuple[date, date]]:
    chunks: list[tuple[date, date]] = []
    for yr in target_years:
        if yr > uy_today.year:
            continue
        max_m = uy_today.month if yr == uy_today.year else 12
        for mo in range(1, max_m + 1):
            last_d = calendar.monthrange(yr, mo)[1]
            fd = date(yr, mo, 1)
            fh = min(date(yr, mo, last_d), uy_today)
            if fd <= fh:
                chunks.append((fd, fh))
    return chunks


def _record_to_fx_tuple(rec: dict[str, object]) -> tuple[str, str, float, float, float, str] | None:
    fecha = str(rec.get("fecha") or "")[:10]
    iso = str(rec.get("iso") or "").upper()
    raw_val = rec.get("valor_uyu")
    val = float(raw_val) if isinstance(raw_val, (int, float)) else 0.0
    if not fecha or not iso or val <= 0:
        return None
    raw_c = rec.get("compra_uyu")
    raw_v = rec.get("venta_uyu")
    compra = float(raw_c) if isinstance(raw_c, (int, float)) else 0.0
    venta = float(raw_v) if isinstance(raw_v, (int, float)) else 0.0
    return (fecha, iso, compra, venta, val, "BCU")


def ingest_fx_oficial_bcu(
    conn: sqlite3.Connection,
    *,
    years: tuple[int, ...] | None = None,
) -> int:
    """Download official daily BCU FX rates and re-price ``compras_adjudicaciones``."""
    uy_today = datetime.now(_UY_TZ).date()
    target_years = sorted(years) if years else [uy_today.year - 2, uy_today.year - 1, uy_today.year]
    codes = [BCU_CODES["USD"], BCU_CODES["EUR"], BCU_CODES["UI"], BCU_CODES["UR"]]
    chunks = _fx_month_chunks(target_years, uy_today)

    rows_to_upsert: list[tuple[str, str, float, float, float, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = [
            pool.submit(query_bcu_range, codes, fd.isoformat(), fh.isoformat()) for fd, fh in chunks
        ]
        for fut in concurrent.futures.as_completed(futs):
            try:
                recs = fut.result()
            except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                continue
            for r in recs:
                tup = _record_to_fx_tuple(r)
                if tup is not None:
                    rows_to_upsert.append(tup)

    if not rows_to_upsert:
        raise RuntimeError("BCU SOAP no devolvió cotizaciones oficiales válidas.")

    conn.executemany(
        """
        INSERT INTO fx_oficial_bcu(fecha, moneda, compra_uyu, venta_uyu, valor_uyu, fuente)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(fecha, moneda) DO UPDATE SET
            compra_uyu=excluded.compra_uyu,
            venta_uyu=excluded.venta_uyu,
            valor_uyu=excluded.valor_uyu,
            fuente=excluded.fuente
        """,
        rows_to_upsert,
    )
    conn.commit()
    apply_bcu_fx_to_adjudicaciones(conn)
    row = conn.execute("SELECT COUNT(*) FROM fx_oficial_bcu").fetchone()
    return int(row[0]) if row else 0
