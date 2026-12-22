"""Link compras_adjudicaciones, uaip_reservas, presupuesto_ejecucion, and BCU FX."""

from __future__ import annotations

import bisect
import sqlite3

from uruguay_claro_backend.core.db.connection import row_float, row_int, row_str
from uruguay_claro_backend.hub.resolver.helpers import (
    ACCOUNTING_INCISOS,
    ResolverContext,
    pad_inciso,
    pad_ue,
    parse_buyer_inciso_ue,
)


def _resolve_single_buyer(
    ctx: ResolverContext, bid: str, org_raw: str, logged: set[str]
) -> tuple[str | None, str | None]:
    inc_2d, ue_3d = parse_buyer_inciso_ue(bid)
    org_eid: str | None = None
    ue_eid: str | None = None
    if inc_2d and inc_2d not in ACCOUNTING_INCISOS:
        if ue_3d and (inc_2d, ue_3d) in ctx.ue_key_to_entity:
            return (ctx.inciso_to_entity.get(inc_2d), ctx.ue_key_to_entity[(inc_2d, ue_3d)])
        if inc_2d in ctx.inciso_to_entity:
            org_eid = ctx.inciso_to_entity[inc_2d]

    if not org_eid:
        org_eid, ue_eid, cands = ctx.resolve_org_label(org_raw)
        if not org_eid and org_raw and org_raw not in logged:
            logged.add(org_raw)
            reason = (
                "Nombre de organismo/UE ambiguo sin código de Inciso en buyer_id_raw"
                if cands
                else "Organismo/UE de ARCE sin coincidencia exacta en catálogo canónico"
            )
            ctx.add_review("compras_adjudicaciones", bid or org_raw, org_raw, cands, reason)
    return (org_eid, ue_eid)


def link_adjudicaciones(ctx: ResolverContext, prov_map: dict[str, str]) -> None:
    """Populate organism, UE, and provider foreign keys on ``compras_adjudicaciones``."""
    distinct_buyers = ctx.conn.execute(
        """
        SELECT DISTINCT COALESCE(buyer_id_raw, '') AS buyer_id_raw,
                        COALESCE(organismo_raw, '') AS organismo_raw
        FROM compras_adjudicaciones
        """
    ).fetchall()
    logged: set[str] = set()
    buyer_resolved: dict[tuple[str, str], tuple[str | None, str | None]] = {}
    for row in distinct_buyers:
        bid = row_str(row, "buyer_id_raw")
        org_raw = row_str(row, "organismo_raw")
        org_eid, ue_eid = _resolve_single_buyer(ctx, bid, org_raw, logged)
        if org_eid or ue_eid:
            buyer_resolved[(bid, org_raw)] = (org_eid, ue_eid)

    if buyer_resolved:
        all_buyers = ctx.conn.execute(
            "SELECT id, COALESCE(buyer_id_raw, ''), COALESCE(organismo_raw, '') "
            "FROM compras_adjudicaciones"
        ).fetchall()
        pk_updates = [
            (hit[0], hit[1], int(row_id))
            for row_id, bid, org_raw in all_buyers
            if (hit := buyer_resolved.get((str(bid), str(org_raw)))) is not None
        ]
        if pk_updates:
            ctx.conn.executemany(
                "UPDATE compras_adjudicaciones "
                "SET organismo_entity_id = ?, ue_entity_id = ? WHERE id = ?",
                pk_updates,
            )

    if prov_map:
        ctx.conn.executemany(
            """
            UPDATE compras_adjudicaciones
            SET proveedor_entity_id = ?
            WHERE proveedor_id_raw = ? AND proveedor_id_tipo IN ('RUT_UY', 'EXTRANJERO')
            """,
            [(eid, pid_raw) for pid_raw, eid in prov_map.items()],
        )


def link_uaip_reservas(ctx: ResolverContext) -> None:
    """Resolve ``uaip_reservas.organismo_entity_id`` using exact catalog/alias matches."""
    rows = ctx.conn.execute(
        "SELECT id, inciso_raw, organismo_raw, nombre_corto FROM uaip_reservas"
    ).fetchall()
    updates: list[tuple[str, int]] = []
    for row in rows:
        inc_raw = row_str(row, "inciso_raw")
        matched_eid: str | None = None
        for cand in (inc_raw, row_str(row, "nombre_corto"), row_str(row, "organismo_raw")):
            if not cand:
                continue
            oe, ue, _ = ctx.resolve_org_label(cand)
            if oe:
                matched_eid = oe if cand == inc_raw else (ue or oe)
                break
        if matched_eid:
            updates.append((matched_eid, row_int(row, "id")))
    if updates:
        ctx.conn.executemany(
            "UPDATE uaip_reservas SET organismo_entity_id = ? WHERE id = ?", updates
        )


def link_presupuesto_ejecucion(ctx: ResolverContext) -> None:
    """Link RC2025 executed budget rows by ``(inciso_2d, ue_3d)``."""
    rows = ctx.conn.execute(
        "SELECT DISTINCT inciso_cod, ue_cod FROM presupuesto_ejecucion"
    ).fetchall()
    updates: list[tuple[str | None, str | None, str, str]] = []
    for row in rows:
        inc_raw = row_str(row, "inciso_cod")
        ue_raw = row_str(row, "ue_cod")
        inc_2d = pad_inciso(inc_raw)
        ue_3d = pad_ue(ue_raw)
        if not inc_2d or inc_2d in ACCOUNTING_INCISOS:
            continue
        org_eid = (
            "org:poder-legislativo"
            if inc_2d == "01" and "org:poder-legislativo" in ctx.entity_type_map
            else ctx.inciso_to_entity.get(inc_2d)
        )
        ue_eid = ctx.ue_key_to_entity.get((inc_2d, ue_3d))
        if org_eid or ue_eid:
            updates.append((org_eid, ue_eid, inc_raw, ue_raw))
    if updates:
        ctx.conn.executemany(
            "UPDATE presupuesto_ejecucion SET organismo_entity_id = ?, ue_entity_id = ? "
            "WHERE inciso_cod = ? AND ue_cod = ?",
            updates,
        )
    ctx.conn.commit()


def _load_fx_series(
    conn: sqlite3.Connection,
) -> tuple[dict[str, list[str]], dict[str, list[float]]] | None:
    fx_dates: dict[str, list[str]] = {}
    fx_vals: dict[str, list[float]] = {}
    try:
        rows = conn.execute(
            "SELECT moneda, fecha, valor_uyu FROM fx_oficial_bcu ORDER BY moneda, fecha"
        ).fetchall()
    except sqlite3.OperationalError:
        return None
    for row in rows:
        mon = row_str(row, "moneda").upper()
        fec = row_str(row, "fecha")[:10]
        val = row_float(row, "valor_uyu")
        if mon and fec and val > 0:
            fx_dates.setdefault(mon, []).append(fec)
            fx_vals.setdefault(mon, []).append(val)
    return (fx_dates, fx_vals)


def _lookup_fx(
    raw_cur: str,
    fec: str,
    fx_dates: dict[str, list[str]],
    fx_vals: dict[str, list[float]],
) -> tuple[str, float] | None:
    lookup_cur = "UI" if raw_cur == "UYI" else raw_cur
    dates = fx_dates.get(lookup_cur)
    vals = fx_vals.get(lookup_cur)
    if not dates or not vals:
        return None
    idx = max(0, bisect.bisect_right(dates, fec) - 1) if fec else len(dates) - 1
    return (dates[idx], vals[idx])


def apply_bcu_fx_to_adjudicaciones(conn: sqlite3.Connection) -> int:
    """Populate official BCU FX equivalent columns via O(N) primary-key batch updates."""
    loaded = _load_fx_series(conn)
    if loaded is None:
        return 0
    fx_dates, fx_vals = loaded

    conn.execute(
        "UPDATE compras_adjudicaciones SET monto_uyu_bcu = NULL, fx_fecha = '', fx_valor = NULL "
        "WHERE is_amount_anomaly = 1 OR COALESCE(monto, 0) <= 0"
    )
    cur_uyu = conn.execute(
        """
        UPDATE compras_adjudicaciones
        SET monto_uyu_bcu = ROUND(monto, 2), fx_fecha = COALESCE(fecha, ''), fx_valor = 1.0
        WHERE is_amount_anomaly = 0 AND UPPER(COALESCE(moneda, 'UYU')) = 'UYU'
          AND COALESCE(monto, 0) > 0
        """
    )
    updated = max(0, int(cur_uyu.rowcount))
    if not fx_dates:
        conn.commit()
        return updated

    rows = conn.execute(
        """
        SELECT id, UPPER(moneda) AS cur, COALESCE(fecha, '') AS fec, monto
        FROM compras_adjudicaciones
        WHERE is_amount_anomaly = 0 AND COALESCE(monto, 0) > 0
          AND UPPER(COALESCE(moneda, 'UYU')) != 'UYU'
        """
    ).fetchall()
    cache: dict[tuple[str, str], tuple[str, float] | None] = {}
    updates: list[tuple[float, str, float, int]] = []
    for row in rows:
        raw_cur = row_str(row, "cur")
        fec = row_str(row, "fec")[:10]
        key = (raw_cur, fec)
        if key not in cache:
            cache[key] = _lookup_fx(raw_cur, fec, fx_dates, fx_vals)
        hit = cache[key]
        if hit is not None:
            fx_d, fx_v = hit
            updates.append(
                (round(row_float(row, "monto") * fx_v, 2), fx_d, fx_v, row_int(row, "id"))
            )
    if updates:
        conn.executemany(
            "UPDATE compras_adjudicaciones "
            "SET monto_uyu_bcu = ?, fx_fecha = ?, fx_valor = ? WHERE id = ?",
            updates,
        )
        updated += len(updates)
    conn.commit()
    return updated
