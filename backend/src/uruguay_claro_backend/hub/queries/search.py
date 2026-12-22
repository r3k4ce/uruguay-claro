"""Unified FTS5 + exact-key Hub search across entities, RUPE, proyectos, normas, and tramites."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import cast

from uruguay_claro_backend.core.db import row_str
from uruguay_claro_backend.core.entity_ids import is_ci_query, norm_text
from uruguay_claro_backend.hub.queries.common import (
    fts_expr,
    meta_str,
    parse_meta,
    privacy_block_payload,
)

_MAX_LIMIT = 25
_RUT_LEN = 12


def _empty_bucket() -> dict[str, dict[str, object]]:
    return {}


@dataclass
class _SearchBuckets:
    entity_type: str
    orgs: dict[str, dict[str, object]] = field(default_factory=_empty_bucket)
    provs: dict[str, dict[str, object]] = field(default_factory=_empty_bucket)
    pers: dict[str, dict[str, object]] = field(default_factory=_empty_bucket)

    def _upsert(
        self, bucket: dict[str, dict[str, object]], eid: str, item: dict[str, object]
    ) -> None:
        prev = bucket.get(eid)
        if prev is None or cast("int", item["_score"]) > cast("int", prev["_score"]):
            bucket[eid] = item

    def add_entity(self, row: sqlite3.Row, score: int) -> None:
        eid = row_str(row, "entity_id")
        etype = row_str(row, "entity_type")
        meta = parse_meta(row["metadata_json"])
        item: dict[str, object] = {
            "entity_id": eid,
            "entity_type": etype,
            "slug": row_str(row, "slug"),
            "canonical_name": row_str(row, "canonical_name"),
            "short_name": row_str(row, "short_name"),
            "subtitle": row_str(row, "subtitle"),
            "rut": meta_str(meta, "rut_12"),
            "en_rupe": bool(meta.get("en_rupe", False)),
            "_score": score,
        }
        if etype in ("organismo", "ue") and self.entity_type in ("all", "organismo", "ue"):
            self._upsert(self.orgs, eid, item)
        elif etype == "proveedor" and self.entity_type in ("all", "proveedor"):
            self._upsert(self.provs, eid, item)
        elif etype == "persona" and self.entity_type in ("all", "persona"):
            self._upsert(self.pers, eid, item)


def _search_entities(
    conn: sqlite3.Connection,
    buckets: _SearchBuckets,
    q_norm: str,
    q_digits: str,
    ctx: tuple[str, int],
) -> None:
    fts, lim = ctx
    if len(q_digits) == _RUT_LEN and buckets.entity_type in ("all", "proveedor"):
        for row in conn.execute(
            "SELECT * FROM entities WHERE canonical_key = ? OR entity_id = ?",
            (f"rut:{q_digits}", f"prov:rut-{q_digits}"),
        ).fetchall():
            buckets.add_entity(row, 100)

    if q_norm:
        for row in conn.execute(
            """
            SELECT DISTINCT e.*
            FROM entity_aliases a
            JOIN entities e ON e.entity_id = a.entity_id
            WHERE a.alias_norm = ?
            LIMIT 10
            """,
            (q_norm,),
        ).fetchall():
            buckets.add_entity(row, 95 if row_str(row, "entity_type") == "organismo" else 90)

    if not fts:
        return
    try:
        rows = conn.execute(
            """
            SELECT e.*, bm25(entity_search_fts) AS rank
            FROM entity_search_fts
            JOIN entities e ON e.rowid = entity_search_fts.rowid
            WHERE entity_search_fts MATCH ?
            ORDER BY
                CASE e.entity_type WHEN 'organismo' THEN 0 WHEN 'ue' THEN 1
                     WHEN 'persona' THEN 2 ELSE 3 END,
                rank
            LIMIT ?
            """,
            (fts, lim * 3),
        ).fetchall()
    except sqlite3.OperationalError:
        return
    for row in rows:
        etype = row_str(row, "entity_type")
        base = 70 if etype == "organismo" else (60 if etype == "ue" else 55)
        if norm_text(row_str(row, "short_name")) == q_norm:
            base = 98
        elif q_norm and norm_text(row_str(row, "canonical_name")).startswith(q_norm):
            base += 10
        buckets.add_entity(row, base)


def _search_rupe_fallback(
    conn: sqlite3.Connection,
    buckets: _SearchBuckets,
    q_norm: str,
    q_digits: str,
    ctx: tuple[str, int],
) -> None:
    fts, lim = ctx
    if buckets.entity_type not in ("all", "proveedor") or len(buckets.provs) >= lim:
        return
    seen_ruts = {str(v.get("rut") or "") for v in buckets.provs.values() if v.get("rut")}
    if len(q_digits) == _RUT_LEN and q_digits not in seen_ruts:
        rr = conn.execute(
            "SELECT rut_12, denominacion, departamento, estado FROM rupe_proveedores "
            "WHERE rut_12 = ? AND id_tipo = 'RUT_UY' LIMIT 1",
            (q_digits,),
        ).fetchone()
        if rr:
            rut = row_str(rr, "rut_12")
            sub = (
                f"RUT {rut} · {row_str(rr, 'departamento')} · {row_str(rr, 'estado')} · "
                "RUPE (sin adjudicaciones 2026)"
            ).replace(" ·  · ", " · ")
            buckets.provs[f"rupe:{rut}"] = {
                "entity_id": f"rupe:{rut}",
                "entity_type": "proveedor",
                "slug": rut,
                "canonical_name": row_str(rr, "denominacion"),
                "short_name": "",
                "subtitle": sub,
                "rut": rut,
                "en_rupe": True,
                "_score": 85,
            }
            seen_ruts.add(rut)

    skip = buckets.entity_type == "all" and q_norm in (
        "tramite",
        "tramites",
        "ley",
        "leyes",
        "decreto",
    )
    if not fts or skip:
        return
    try:
        rows = conn.execute(
            """
            SELECT r.rut_12, r.denominacion, r.departamento, r.estado
            FROM rupe_fts
            JOIN rupe_proveedores r ON r.rowid = rupe_fts.rowid
            WHERE rupe_fts MATCH ? AND r.id_tipo = 'RUT_UY' AND r.rut_12 != ''
              AND UPPER(COALESCE(r.estado, '')) = 'ACTIVO'
            LIMIT ?
            """,
            (fts, lim),
        ).fetchall()
    except sqlite3.OperationalError:
        return
    for rr in rows:
        rut = row_str(rr, "rut_12")
        if rut in seen_ruts:
            continue
        seen_ruts.add(rut)
        depto = row_str(rr, "departamento", "Uruguay")
        buckets.provs[f"rupe:{rut}"] = {
            "entity_id": f"rupe:{rut}",
            "entity_type": "proveedor",
            "slug": rut,
            "canonical_name": row_str(rr, "denominacion"),
            "short_name": "",
            "subtitle": f"RUT {rut} · {depto} · ACTIVO en RUPE · Sin adjudicaciones 2026",
            "rut": rut,
            "en_rupe": True,
            "_score": 30,
        }


def _search_docs(
    conn: sqlite3.Connection, fts: str
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    proyectos: list[dict[str, str]] = []
    normas: list[dict[str, str]] = []
    tramites: list[dict[str, str]] = []
    if not fts:
        return (proyectos, normas, tramites)

    try:
        p_rows = conn.execute(
            """
            SELECT p.fecha, p.asunto, p.carpetas, p.titulo, p.url_ficha
            FROM parlamento_proyectos_fts
            JOIN parlamento_proyectos p ON p.id = parlamento_proyectos_fts.rowid
            WHERE parlamento_proyectos_fts MATCH ?
            ORDER BY p.fecha DESC LIMIT 5
            """,
            (fts,),
        ).fetchall()
        proyectos = [
            {k: row_str(r, k) for k in ("fecha", "asunto", "carpetas", "titulo", "url_ficha")}
            for r in p_rows
        ]
    except sqlite3.OperationalError:
        proyectos = []

    try:
        n_rows = conn.execute(
            """
            SELECT a.norma_id, n.nombre_norma, n.url_oficial, a.nro_articulo, a.titulo_articulo,
                   SUBSTR(COALESCE(a.texto_articulo, ''), 1, 140) AS extracto
            FROM articulos_fts
            JOIN articulos a ON a.id = articulos_fts.rowid
            JOIN normas n ON n.id = a.norma_id
            WHERE articulos_fts MATCH ? LIMIT 4
            """,
            (fts,),
        ).fetchall()
        normas = [
            {
                "norma_id": row_str(r, "norma_id"),
                "nombre_norma": row_str(r, "nombre_norma"),
                "nro_articulo": row_str(r, "nro_articulo"),
                "titulo_articulo": row_str(r, "titulo_articulo"),
                "extracto": re.sub(r"\s+", " ", row_str(r, "extracto")).strip(),
                "url_oficial": row_str(r, "url_oficial"),
            }
            for r in n_rows
        ]
    except sqlite3.OperationalError:
        normas = []

    try:
        t_rows = conn.execute(
            """
            SELECT t.id, t.nombre, t.institucion, t.url_tramite, t.url_online,
                   SUBSTR(COALESCE(t.que_es, ''), 1, 140) AS extracto
            FROM tramites_fts
            JOIN tramites_estado t ON t.rowid = tramites_fts.rowid
            WHERE tramites_fts MATCH ? LIMIT 4
            """,
            (fts,),
        ).fetchall()
        tramites = [
            {
                "id": row_str(r, "id"),
                "nombre": row_str(r, "nombre"),
                "institucion": row_str(r, "institucion"),
                "extracto": re.sub(r"\s+", " ", row_str(r, "extracto")).strip(),
                "url_tramite": row_str(r, "url_tramite") or row_str(r, "url_online"),
            }
            for r in t_rows
        ]
    except sqlite3.OperationalError:
        tramites = []
    return (proyectos, normas, tramites)


def _finalize(bucket: dict[str, dict[str, object]], lim: int) -> list[dict[str, object]]:
    ranked = sorted(
        bucket.values(),
        key=lambda x: (-cast("int", x["_score"]), str(x["canonical_name"])),
    )[:lim]
    return [{k: v for k, v in item.items() if k != "_score"} for item in ranked]


def search_hub(
    conn: sqlite3.Connection,
    q: str = "",
    entity_type: str = "all",
    limit: int = 12,
) -> dict[str, object]:
    """Run unified deterministic Hub search enforcing Ley 18.331 privacy guards."""
    q_clean = q.strip()
    if is_ci_query(q_clean):
        return privacy_block_payload(q_clean)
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

    lim = max(1, min(limit, _MAX_LIMIT))
    et = entity_type.strip().lower() or "all"
    q_norm = norm_text(q_clean)
    q_digits = re.sub(r"\D+", "", q_clean)
    fts = fts_expr(q_clean)
    buckets = _SearchBuckets(entity_type=et)

    _search_entities(conn, buckets, q_norm, q_digits, (fts, lim))
    _search_rupe_fallback(conn, buckets, q_norm, q_digits, (fts, lim))
    proyectos, normas, tramites = _search_docs(conn, fts) if et == "all" else ([], [], [])
    return {
        "query": q_clean,
        "blocked_privacy": False,
        "organismos": _finalize(buckets.orgs, lim),
        "proveedores": _finalize(buckets.provs, lim),
        "personas": _finalize(buckets.pers, lim),
        "proyectos": proyectos,
        "normas": normas,
        "tramites": tramites,
    }
