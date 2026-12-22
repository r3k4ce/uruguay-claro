"""Orchestrator and CLI entrypoint for Uruguay Claro's deterministic entity resolver."""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from pathlib import Path

from uruguay_claro_backend.config import get_db_path
from uruguay_claro_backend.core.db import (
    get_conn,
    init_db,
    rebuild_entity_search_fts,
    row_str,
    scrub_legacy_ci,
)
from uruguay_claro_backend.core.entity_ids import classify_provider_id
from uruguay_claro_backend.hub.resolver.adjudicaciones import (
    apply_bcu_fx_to_adjudicaciones,
    link_adjudicaciones,
    link_presupuesto_ejecucion,
    link_uaip_reservas,
)
from uruguay_claro_backend.hub.resolver.catalog_sync import sync_catalog_and_ues
from uruguay_claro_backend.hub.resolver.helpers import ResolverContext, sync_date_map, utc_iso
from uruguay_claro_backend.hub.resolver.jutep_links import resolve_jutep_declaraciones
from uruguay_claro_backend.hub.resolver.persons import resolve_persons_and_parlamento
from uruguay_claro_backend.hub.resolver.providers import resolve_providers


def _reclassify_legacy_ruts(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        """
        SELECT DISTINCT proveedor_id_raw
        FROM compras_adjudicaciones
        WHERE proveedor_id_tipo = 'OTRO'
          AND proveedor_id_raw IS NOT NULL
          AND TRIM(proveedor_id_raw) != ''
        """
    ).fetchall()
    updates: list[tuple[str, str, str, str]] = []
    for row in rows:
        raw_pid = row_str(row, "proveedor_id_raw")
        info = classify_provider_id(raw_pid)
        if info["id_tipo"] == "RUT_UY":
            updates.append((info["rut_12"], "RUT_UY", info["rut_12"], raw_pid))
    if updates:
        conn.executemany(
            """
            UPDATE compras_adjudicaciones
            SET proveedor_id_raw = ?, proveedor_id_tipo = ?, proveedor_id_masked = ?
            WHERE proveedor_id_raw = ? AND proveedor_id_tipo = 'OTRO'
            """,
            updates,
        )
        conn.commit()


def _reset_derived_state(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM entity_match_review;")
    conn.execute("DELETE FROM entity_source_links;")
    conn.execute("DELETE FROM entity_aliases;")
    conn.execute("DELETE FROM entities;")
    conn.execute("DELETE FROM pedido_autores;")
    conn.execute(
        "UPDATE compras_adjudicaciones "
        "SET organismo_entity_id=NULL, ue_entity_id=NULL, proveedor_entity_id=NULL;"
    )
    conn.execute("UPDATE uaip_reservas SET organismo_entity_id=NULL;")
    conn.execute("UPDATE parlamento_asistencias SET persona_entity_id=NULL, match_confidence='';")
    conn.execute(
        "UPDATE jutep_declaraciones "
        "SET organismo_entity_id=NULL, persona_entity_id=NULL, match_confidence='';"
    )
    conn.execute("UPDATE presupuesto_ejecucion SET organismo_entity_id=NULL, ue_entity_id=NULL;")
    conn.commit()


def _flush_batches(ctx: ResolverContext, pa_batch: list[tuple[int, str, str | None, str]]) -> None:
    ctx.conn.executemany(
        """
        INSERT INTO entities(
            entity_id, entity_type, slug, canonical_name, short_name,
            canonical_key, parent_entity_id, subtitle, metadata_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        ctx.entities_batch,
    )
    ctx.conn.executemany(
        """
        INSERT OR IGNORE INTO entity_aliases(entity_id, alias_raw, alias_norm, source, match_rule)
        VALUES (?, ?, ?, ?, ?)
        """,
        ctx.aliases_batch,
    )
    ctx.conn.executemany(
        """
        INSERT INTO entity_source_links(
            entity_id, source_table, source_row_id, role, confidence,
            match_reason, source_url, source_updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        ctx.links_batch,
    )
    ctx.conn.executemany(
        """
        INSERT INTO entity_match_review(
            source_table, source_row_id, raw_label, candidate_entity_ids, reason, created_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        ctx.reviews_batch,
    )
    ctx.conn.executemany(
        """
        INSERT OR IGNORE INTO pedido_autores(pedido_id, autor_raw, persona_entity_id, confidence)
        VALUES (?, ?, ?, ?)
        """,
        pa_batch,
    )
    ctx.conn.commit()
    rebuild_entity_search_fts(ctx.conn)


def _scalar_int(conn: sqlite3.Connection, sql: str) -> int:
    row = conn.execute(sql).fetchone()
    return int(row[0]) if row is not None and row[0] is not None else 0


def _record_stats(
    ctx: ResolverContext,
    counts: tuple[int, int, int, int, int, int],
) -> dict[str, object]:
    pa_total, pa_matched, asist_total, asist_matched, jutep_org, jutep_pers = counts
    by_type = dict(Counter(ctx.entity_type_map.values()))
    tot_cadj = _scalar_int(ctx.conn, "SELECT COUNT(*) FROM compras_adjudicaciones")
    org_cadj = _scalar_int(
        ctx.conn,
        "SELECT COUNT(*) FROM compras_adjudicaciones WHERE organismo_entity_id IS NOT NULL",
    )
    prov_cadj = _scalar_int(
        ctx.conn,
        "SELECT COUNT(*) FROM compras_adjudicaciones WHERE proveedor_entity_id IS NOT NULL",
    )
    ejec_matched = _scalar_int(
        ctx.conn, "SELECT COUNT(*) FROM presupuesto_ejecucion WHERE organismo_entity_id IS NOT NULL"
    )
    fx_elig = _scalar_int(
        ctx.conn,
        "SELECT COUNT(*) FROM compras_adjudicaciones "
        "WHERE is_amount_anomaly = 0 AND COALESCE(monto, 0) > 0",
    )
    fx_done = _scalar_int(
        ctx.conn,
        "SELECT COUNT(*) FROM compras_adjudicaciones "
        "WHERE is_amount_anomaly = 0 AND COALESCE(monto, 0) > 0 AND monto_uyu_bcu IS NOT NULL",
    )
    pct_org = round((org_cadj / tot_cadj) * 100.0, 1) if tot_cadj else 0.0
    pct_prov = round((prov_cadj / tot_cadj) * 100.0, 1) if tot_cadj else 0.0
    pct_aut = round((pa_matched / pa_total) * 100.0, 1) if pa_total else 0.0
    pct_asist = round((asist_matched / asist_total) * 100.0, 1) if asist_total else 0.0
    pct_fx = round((fx_done / fx_elig) * 100.0, 1) if fx_elig else 0.0

    total_entities = len(ctx.entities_batch)
    detail = (
        f"org={by_type.get('organismo', 0)}, ue={by_type.get('ue', 0)}, "
        f"prov={by_type.get('proveedor', 0)}, pers={by_type.get('persona', 0)} | "
        f"ARCE org={pct_org}% prov={pct_prov}% fx={pct_fx}% | ejec={ejec_matched} | "
        f"pedidos_autores={pct_aut}% | asist={pct_asist}% | "
        f"jutep_org={jutep_org} jutep_pers={jutep_pers} | review={len(ctx.reviews_batch)}"
    )
    ctx.conn.execute(
        """
        INSERT INTO sync_metadata(
            source, tier, interval_hours, last_attempt_at, last_success_at,
            status, rows_before, rows_after, duration_ms, detail
        ) VALUES ('entity_resolver', 'derived', 24.0, ?, ?, 'ok', 0, ?, 0, ?)
        ON CONFLICT(source) DO UPDATE SET
            last_attempt_at=excluded.last_attempt_at,
            last_success_at=excluded.last_success_at,
            status='ok',
            rows_after=excluded.rows_after,
            detail=excluded.detail
        """,
        (ctx.now_iso, ctx.now_iso, total_entities, detail),
    )
    ctx.conn.commit()
    return {
        "entities_total": total_entities,
        "entities_by_type": by_type,
        "compras_total": tot_cadj,
        "compras_org_matched": org_cadj,
        "compras_org_matched_pct": pct_org,
        "compras_prov_matched": prov_cadj,
        "compras_prov_matched_pct": pct_prov,
        "pedidos_autores_total": pa_total,
        "pedidos_autores_matched": pa_matched,
        "pedidos_autores_matched_pct": pct_aut,
        "asistencias_total": asist_total,
        "asistencias_matched": asist_matched,
        "asistencias_matched_pct": pct_asist,
        "jutep_org_matched": jutep_org,
        "jutep_pers_matched": jutep_pers,
        "ejec_matched": ejec_matched,
        "fx_covered_pct": pct_fx,
        "review_queue_count": len(ctx.reviews_batch),
        "detail": detail,
    }


def resolve_entities(conn: sqlite3.Connection) -> dict[str, object]:
    """Idempotently rebuild canonical entities, aliases, links, and normalized fact FKs."""
    init_db(conn)
    scrub_legacy_ci(conn)
    _reclassify_legacy_ruts(conn)
    _reset_derived_state(conn)

    ctx = ResolverContext(conn=conn, now_iso=utc_iso(), sync_dates=sync_date_map(conn))
    sync_catalog_and_ues(ctx)
    prov_map = resolve_providers(ctx)
    link_adjudicaciones(ctx, prov_map)
    link_uaip_reservas(ctx)
    pa_batch, pa_total, pa_matched, asist_total, asist_matched = resolve_persons_and_parlamento(ctx)
    jutep_org, jutep_pers = resolve_jutep_declaraciones(ctx)
    link_presupuesto_ejecucion(ctx)
    apply_bcu_fx_to_adjudicaciones(conn)
    _flush_batches(ctx, pa_batch)
    return _record_stats(
        ctx, (pa_total, pa_matched, asist_total, asist_matched, jutep_org, jutep_pers)
    )


def main() -> None:
    """CLI entrypoint for ``uruguay-claro-resolve``."""
    parser = argparse.ArgumentParser(
        description="Motor de resolución de entidades de Uruguay Claro"
    )
    parser.add_argument("--db", default=str(get_db_path()), help="Ruta a la base SQLite")
    args = parser.parse_args()
    conn = get_conn(readonly=False, db_path=Path(args.db))
    try:
        stats = resolve_entities(conn)
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
