"""Legacy IMPO norms, CKAN catalog, and tramites SQLite/hybrid search queries."""

from __future__ import annotations

import json
import re
import sqlite3
from typing import cast

from uruguay_claro_backend.core.db.connection import row_int, row_str
from uruguay_claro_backend.core.db.text_utils import (
    expand_query_for_search,
    extract_tokens,
    normalize_nro_norma,
)
from uruguay_claro_backend.core.embeddings import (
    embed_query,
    search_dataset_vector,
    search_tramite_vector,
    search_vector,
)

_MERGED_LAW_RE = re.compile(r"\b\d{1,2}\.\d{3}\b")
_RRF_K = 60.0
_W_BM25 = 1.0
_W_VEC = 1.15
_MIN_SEMANTIC_QUERY_LEN = 3


def _has_vigencia_cols(conn: sqlite3.Connection) -> bool:
    try:
        a_cols = {
            row_str(r, "name") for r in conn.execute("PRAGMA table_info(articulos)").fetchall()
        }
        n_cols = {row_str(r, "name") for r in conn.execute("PRAGMA table_info(normas)").fetchall()}
    except sqlite3.OperationalError:
        return False
    return "notas_articulo" in a_cols and "referencias_norma" in n_cols


def _article_select_sql(has_vig: bool) -> str:
    vig_sql = (
        ", COALESCE(a.notas_articulo, '') AS notas_articulo,"
        " COALESCE(n.referencias_norma, '') AS referencias_norma"
        if has_vig
        else ", '' AS notas_articulo, '' AS referencias_norma"
    )
    return (
        "SELECT a.id, a.norma_id, a.nro_articulo, a.sec_articulo,"
        " a.titulos_articulo, a.titulo_articulo, a.texto_articulo, a.url_articulo,"
        " n.tipo_norma, n.nro_norma, n.anio_norma, n.nombre_norma,"
        f" n.fecha_promulgacion, n.fecha_publicacion, n.url_oficial{vig_sql}"
    )


def _row_to_article(row: sqlite3.Row) -> dict[str, object]:
    nro_art = row_str(row, "nro_articulo")
    item: dict[str, object] = {
        "id": row_int(row, "id"),
        "norma_id": row_str(row, "norma_id"),
        "tipo_norma": row_str(row, "tipo_norma"),
        "nro_norma": row_str(row, "nro_norma"),
        "anio_norma": row_str(row, "anio_norma"),
        "nombre_norma": row_str(row, "nombre_norma"),
        "fecha_promulgacion": row_str(row, "fecha_promulgacion"),
        "fecha_publicacion": row_str(row, "fecha_publicacion"),
        "url_oficial": row_str(row, "url_oficial"),
        "nro_articulo": nro_art,
        "sec_articulo": row_str(row, "sec_articulo"),
        "titulos_articulo": row_str(row, "titulos_articulo"),
        "titulo_articulo": row_str(row, "titulo_articulo") or f"Artículo {nro_art}",
        "texto_articulo": row_str(row, "texto_articulo"),
        "url_articulo": row_str(row, "url_articulo"),
    }
    notas = row_str(row, "notas_articulo")
    if notas:
        item["notas_vigencia"] = notas
    refs = row_str(row, "referencias_norma")
    if refs:
        item["referencias_norma"] = refs
    return item


def _run_articles_fts(
    conn: sqlite3.Connection,
    fts_expr: str,
    *,
    has_vig: bool,
    norm_nro: str | None,
    limit: int,
) -> list[sqlite3.Row]:
    select_sql = _article_select_sql(has_vig)
    sql = (
        f"{select_sql}, bm25(articulos_fts, 1.0, 2.0, 1.8, 2.0, 1.2, 1.5, 2.5) AS score"
        " FROM articulos_fts"
        " JOIN articulos a ON a.id = articulos_fts.rowid"
        " JOIN normas n ON n.id = a.norma_id"
        " WHERE articulos_fts MATCH ?"
    )
    params: list[object] = [fts_expr]
    if norm_nro:
        sql += " AND n.nro_norma = ?"
        params.append(norm_nro)
    sql += " ORDER BY score LIMIT ?"
    params.append(limit)
    try:
        return conn.execute(sql, params).fetchall()
    except sqlite3.OperationalError:
        return []


def search_articles(
    conn: sqlite3.Connection,
    query: str,
    *,
    nro_norma: str | None = None,
    limit: int = 8,
) -> list[dict[str, object]]:
    """Safe FTS5 search over indexed IMPO articles with AND -> OR fallback."""
    lim = max(1, min(int(limit or 8), 25))
    norm_nro = normalize_nro_norma(nro_norma)
    tokens = extract_tokens(query, drop_stopwords=True)
    for mn in _MERGED_LAW_RE.findall(query or ""):
        merged = mn.replace(".", "")
        if merged not in tokens:
            tokens.append(merged)

    has_vig = _has_vigencia_cols(conn)
    rows: list[sqlite3.Row] = []
    if tokens:
        use_tokens = tokens[:8]
        rows = _run_articles_fts(
            conn,
            " AND ".join(f'"{t}"*' for t in use_tokens),
            has_vig=has_vig,
            norm_nro=norm_nro,
            limit=lim,
        )
        if not rows and len(use_tokens) > 1:
            rows = _run_articles_fts(
                conn,
                " OR ".join(f'"{t}"*' for t in use_tokens),
                has_vig=has_vig,
                norm_nro=norm_nro,
                limit=lim,
            )

    if not rows and norm_nro:
        select_sql = _article_select_sql(has_vig)
        rows = conn.execute(
            f"{select_sql}, 0.0 AS score"
            " FROM articulos a"
            " JOIN normas n ON n.id = a.norma_id"
            " WHERE n.nro_norma = ?"
            " ORDER BY CAST(a.nro_articulo AS INTEGER), a.id"
            " LIMIT ?",
            (norm_nro, lim),
        ).fetchall()

    return [_row_to_article(r) for r in rows]


def _fetch_articles_by_ids(
    conn: sqlite3.Connection, ids: list[int]
) -> dict[int, dict[str, object]]:
    if not ids:
        return {}
    has_vig = _has_vigencia_cols(conn)
    placeholders = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"{_article_select_sql(has_vig)}"
        " FROM articulos a"
        " JOIN normas n ON n.id = a.norma_id"
        f" WHERE a.id IN ({placeholders})",
        ids,
    ).fetchall()
    return {row_int(r, "id"): _row_to_article(r) for r in rows}


def _fetch_allowed_norma_ids(conn: sqlite3.Connection, norm_nro: str | None) -> set[str] | None:
    if not norm_nro:
        return None
    rows = conn.execute("SELECT id FROM normas WHERE nro_norma = ?", (norm_nro,)).fetchall()
    return {row_str(r, "id") for r in rows}


def _fetch_article_vec_hits(
    conn: sqlite3.Connection,
    expanded_query: str,
    *,
    norm_nro: str | None,
    pool_size: int,
) -> list[dict[str, object]]:
    qvec = embed_query(expanded_query)
    if not qvec:
        return []
    allowed = _fetch_allowed_norma_ids(conn, normalize_nro_norma(norm_nro))
    pairs = search_vector(conn, qvec, top_k=pool_size, allowed_norma_ids=allowed)
    by_id = _fetch_articles_by_ids(conn, [aid for aid, _ in pairs])
    out: list[dict[str, object]] = []
    for aid, score in pairs:
        item = by_id.get(aid)
        if item is None:
            continue
        item_copy = dict(item)
        item_copy["semantic_score"] = score
        out.append(item_copy)
    return out


def _fuse_article_hits(
    bm25_hits: list[dict[str, object]],
    vec_hits: list[dict[str, object]],
    limit: int,
) -> list[dict[str, object]]:
    fused: dict[int, dict[str, object]] = {}
    scores: dict[int, float] = {}
    in_bm25: set[int] = set()
    in_vec: set[int] = set()
    sem_scores: dict[int, float] = {}

    for rank, h in enumerate(bm25_hits, start=1):
        aid = cast("int", h["id"])
        fused[aid] = dict(h)
        scores[aid] = scores.get(aid, 0.0) + (_W_BM25 / (_RRF_K + rank))
        in_bm25.add(aid)

    for rank, h in enumerate(vec_hits, start=1):
        aid = cast("int", h["id"])
        fused.setdefault(aid, dict(h))
        scores[aid] = scores.get(aid, 0.0) + (_W_VEC / (_RRF_K + rank))
        in_vec.add(aid)
        raw_sem = h.get("semantic_score")
        if isinstance(raw_sem, (int, float)):
            sem_scores[aid] = float(raw_sem)

    ranked_ids = sorted(
        fused.keys(),
        key=lambda aid: (scores[aid], sem_scores.get(aid, 0.0)),
        reverse=True,
    )
    results: list[dict[str, object]] = []
    for aid in ranked_ids[:limit]:
        item = fused[aid]
        if aid in in_bm25 and aid in in_vec:
            item["match_type"] = "hibrido"
        elif aid in in_vec:
            item["match_type"] = "semantico"
        else:
            item["match_type"] = "lexico"
        item["rrf_score"] = round(scores[aid], 5)
        if aid in sem_scores:
            item["semantic_score"] = round(sem_scores[aid], 4)
        results.append(item)
    return results


def search_articles_hybrid(
    conn: sqlite3.Connection,
    query: str,
    *,
    nro_norma: str | None = None,
    limit: int = 8,
    mode: str = "hybrid",
) -> list[dict[str, object]]:
    """Hybrid BM25 + semantic vector search fused via Reciprocal Rank Fusion (RRF)."""
    lim = max(1, min(int(limit or 8), 60))
    mode_norm = mode.strip().lower()
    if mode_norm not in ("hybrid", "lexical", "semantic"):
        mode_norm = "hybrid"

    cleaned = query.strip()
    if not cleaned:
        return search_articles(conn, query, nro_norma=nro_norma, limit=lim)

    expanded = expand_query_for_search(cleaned)
    pool_size = max(lim * 3, 24)
    bm25_hits: list[dict[str, object]] = []
    if mode_norm != "semantic":
        bm25_hits = search_articles(conn, cleaned, nro_norma=nro_norma, limit=pool_size)
        if len(bm25_hits) < _MIN_SEMANTIC_QUERY_LEN and expanded != cleaned:
            seen_ids = {cast("int", h["id"]) for h in bm25_hits}
            for eh in search_articles(conn, expanded, nro_norma=nro_norma, limit=pool_size):
                eh_id = cast("int", eh["id"])
                if eh_id not in seen_ids:
                    bm25_hits.append(eh)
                    seen_ids.add(eh_id)

    vec_hits: list[dict[str, object]] = []
    if mode_norm != "lexical" and len(cleaned) >= _MIN_SEMANTIC_QUERY_LEN:
        vec_hits = _fetch_article_vec_hits(
            conn,
            expanded,
            norm_nro=nro_norma,
            pool_size=pool_size,
        )

    if mode_norm == "semantic" and vec_hits:
        return [{**h, "match_type": "semantico"} for h in vec_hits[:lim]]
    if not vec_hits:
        return [{**h, "match_type": "lexico"} for h in bm25_hits[:lim]]
    return _fuse_article_hits(bm25_hits, vec_hits, lim)


def get_article_neighbors(
    conn: sqlite3.Connection,
    norma_id: str,
    articulo_id: int,
    max_chars: int = 450,
) -> dict[str, str]:
    """Return brief previous/next article snippets within the same norm."""
    neighbors: dict[str, str] = {}
    prev_row = conn.execute(
        """
        SELECT titulo_articulo, nro_articulo, texto_articulo
        FROM articulos
        WHERE norma_id = ? AND id < ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (norma_id, articulo_id),
    ).fetchone()
    if prev_row and row_str(prev_row, "texto_articulo"):
        lbl = (
            row_str(prev_row, "titulo_articulo") or f"Artículo {row_str(prev_row, 'nro_articulo')}"
        )
        neighbors["anterior"] = f"{lbl}: {row_str(prev_row, 'texto_articulo')[:max_chars]}"

    next_row = conn.execute(
        """
        SELECT titulo_articulo, nro_articulo, texto_articulo
        FROM articulos
        WHERE norma_id = ? AND id > ?
        ORDER BY id ASC
        LIMIT 1
        """,
        (norma_id, articulo_id),
    ).fetchone()
    if next_row and row_str(next_row, "texto_articulo"):
        lbl = (
            row_str(next_row, "titulo_articulo") or f"Artículo {row_str(next_row, 'nro_articulo')}"
        )
        neighbors["siguiente"] = f"{lbl}: {row_str(next_row, 'texto_articulo')[:max_chars]}"
    return neighbors


def _parse_resources_json(raw: str) -> list[object]:
    if not raw:
        return []
    try:
        parsed = cast("object", json.loads(raw))
    except json.JSONDecodeError:
        return []
    return cast("list[object]", parsed[:8]) if isinstance(parsed, list) else []


def _row_to_dataset(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row_str(row, "id"),
        "name": row_str(row, "name"),
        "title": row_str(row, "title"),
        "organization": row_str(row, "organization"),
        "notes": row_str(row, "notes")[:400],
        "metadata_modified": row_str(row, "metadata_modified"),
        "formats": [f for f in row_str(row, "formats").split(",") if f],
        "groups": [g for g in row_str(row, "groups").split(",") if g],
        "url": row_str(row, "url"),
        "resources": _parse_resources_json(row_str(row, "resources_json")),
        "source": "cache_local",
    }


def search_cached_catalog(
    conn: sqlite3.Connection,
    query: str = "",
    *,
    solo_transparencia: bool = False,
    limit: int = 12,
) -> list[dict[str, object]]:
    """Search locally cached CKAN open-data catalog datasets."""
    lim = max(1, min(int(limit or 12), 50))
    tokens = extract_tokens(query, drop_stopwords=True) if query else []
    rows: list[sqlite3.Row] = []

    if tokens:
        expr = " OR ".join(f'"{t}"*' for t in tokens[:6])
        sql = (
            "SELECT d.* FROM datasets_fts"
            " JOIN datasets_catalogo d ON d.rowid = datasets_fts.rowid"
            " WHERE datasets_fts MATCH ?"
        )
        params: list[object] = [expr]
        if solo_transparencia:
            sql += " AND d.groups LIKE ?"
            params.append("%transparencia%")
        sql += " ORDER BY bm25(datasets_fts), d.metadata_modified DESC LIMIT ?"
        params.append(lim)
        try:
            rows = conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError:
            rows = []
    else:
        sql = "SELECT * FROM datasets_catalogo"
        params = []
        if solo_transparencia:
            sql += " WHERE groups LIKE ?"
            params.append("%transparencia%")
        sql += " ORDER BY metadata_modified DESC LIMIT ?"
        params.append(lim)
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_dataset(r) for r in rows]


def _rrf_merge_string_ids(
    bm25_hits: list[dict[str, object]],
    vec_pairs: list[tuple[str, float]],
    limit: int,
) -> tuple[list[str], dict[str, int], dict[str, int], dict[str, float]]:
    bm25_rank = {str(d["id"]): idx + 1 for idx, d in enumerate(bm25_hits)}
    vec_rank = {did: idx + 1 for idx, (did, _sc) in enumerate(vec_pairs)}
    vec_score = {did: round(sc, 4) for did, sc in vec_pairs}
    all_ids = set(bm25_rank) | set(vec_rank)
    scored: list[tuple[str, float]] = []
    for did in all_ids:
        score = 0.0
        if did in bm25_rank:
            score += _W_BM25 / (_RRF_K + bm25_rank[did])
        if did in vec_rank:
            score += _W_VEC / (_RRF_K + vec_rank[did])
        scored.append((did, score))
    scored.sort(key=lambda x: x[1], reverse=True)
    return [did for did, _ in scored[:limit]], bm25_rank, vec_rank, vec_score


def _finalize_rrf_items(
    top_ids: list[str],
    by_id: dict[str, dict[str, object]],
    bm25_rank: dict[str, int],
    vec_rank: dict[str, int],
    vec_score: dict[str, float],
) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for item_id in top_ids:
        item = by_id.get(item_id)
        if item is None:
            continue
        item_copy = dict(item)
        if item_id in vec_score:
            item_copy["semantic_score"] = vec_score[item_id]
        if item_id in bm25_rank and item_id in vec_rank:
            item_copy["match_type"] = "hibrido"
        elif item_id in vec_rank:
            item_copy["match_type"] = "semantico"
        else:
            item_copy["match_type"] = "lexico"
        out.append(item_copy)
    return out


def search_datasets_hybrid(
    conn: sqlite3.Connection,
    query: str = "",
    *,
    solo_transparencia: bool = False,
    limit: int = 12,
) -> list[dict[str, object]]:
    """Hybrid BM25 + semantic cosine (RRF) search over catalog datasets."""
    lim = max(1, min(int(limit or 12), 50))
    cleaned = query.strip()
    if not cleaned:
        return search_cached_catalog(conn, "", solo_transparencia=solo_transparencia, limit=lim)

    expanded = expand_query_for_search(cleaned)
    pool_size = max(lim * 3, 24)
    bm25_hits = search_cached_catalog(
        conn,
        expanded,
        solo_transparencia=solo_transparencia,
        limit=pool_size,
    )
    qvec = embed_query(cleaned)
    vec_pairs = search_dataset_vector(conn, qvec, top_k=pool_size) if qvec else []
    if not vec_pairs:
        return bm25_hits[:lim]

    top_ids, bm25_rank, vec_rank, vec_score = _rrf_merge_string_ids(bm25_hits, vec_pairs, lim)
    by_id: dict[str, dict[str, object]] = {str(d["id"]): d for d in bm25_hits}
    missing = [did for did in top_ids if did not in by_id]
    if missing:
        ph = ",".join("?" for _ in missing)
        rows = conn.execute(
            f"SELECT * FROM datasets_catalogo WHERE id IN ({ph})", missing
        ).fetchall()
        for r in rows:
            ds = _row_to_dataset(r)
            if solo_transparencia and "transparencia" not in row_str(r, "groups"):
                continue
            by_id[str(ds["id"])] = ds
    return _finalize_rrf_items(top_ids, by_id, bm25_rank, vec_rank, vec_score)


def _row_to_tramite(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row_str(row, "id"),
        "nombre": row_str(row, "nombre"),
        "institucion": row_str(row, "institucion"),
        "institucion_padre": row_str(row, "institucion_padre"),
        "que_es": row_str(row, "que_es")[:700],
        "requisitos": row_str(row, "requisitos")[:800],
        "tiene_costo": row_str(row, "tiene_costo"),
        "costo_detalle": row_str(row, "costo_detalle")[:400],
        "canales": row_str(row, "canales"),
        "como_se_hace": row_str(row, "como_se_hace")[:700],
        "direcciones": row_str(row, "direcciones")[:400],
        "url_tramite": row_str(row, "url_tramite"),
        "url_online": row_str(row, "url_online"),
        "email": row_str(row, "email"),
        "actualizado": row_str(row, "actualizado"),
    }


def _run_tramites_fts(conn: sqlite3.Connection, expr: str, limit: int) -> list[sqlite3.Row]:
    sql = (
        "SELECT t.* FROM tramites_fts"
        " JOIN tramites_estado t ON t.rowid = tramites_fts.rowid"
        " WHERE tramites_fts MATCH ?"
        " ORDER BY bm25(tramites_fts, 0.0, 3.0, 1.5, 1.4, 1.0, 0.8)"
        " LIMIT ?"
    )
    try:
        return conn.execute(sql, (expr, limit)).fetchall()
    except sqlite3.OperationalError:
        return []


def search_tramites_fts(
    conn: sqlite3.Connection,
    query: str = "",
    limit: int = 8,
) -> list[dict[str, object]]:
    """Accent-insensitive FTS5 search over official gub.uy trámites."""
    lim = max(1, min(int(limit or 8), 30))
    cleaned = query.strip()
    if not cleaned:
        rows = conn.execute(
            "SELECT * FROM tramites_estado ORDER BY nombre LIMIT ?",
            (lim,),
        ).fetchall()
        return [_row_to_tramite(r) for r in rows]

    tokens = extract_tokens(expand_query_for_search(cleaned), drop_stopwords=True)[:8]
    if not tokens:
        return []
    rows = _run_tramites_fts(conn, " AND ".join(f'"{t}"*' for t in tokens), lim)
    if not rows and len(tokens) > 1:
        rows = _run_tramites_fts(conn, " OR ".join(f'"{t}"*' for t in tokens), lim)
    return [_row_to_tramite(r) for r in rows]


def search_tramites_hybrid(
    conn: sqlite3.Connection,
    query: str = "",
    limit: int = 6,
) -> list[dict[str, object]]:
    """Hybrid BM25 + semantic cosine (RRF) search over indexed gub.uy trámites."""
    lim = max(1, min(int(limit or 6), 25))
    cleaned = query.strip()
    if not cleaned:
        return search_tramites_fts(conn, "", limit=lim)

    pool_size = max(lim * 3, 18)
    bm25_hits = search_tramites_fts(conn, cleaned, limit=pool_size)
    qvec = embed_query(cleaned)
    vec_pairs = search_tramite_vector(conn, qvec, top_k=pool_size) if qvec else []
    if not vec_pairs:
        return bm25_hits[:lim]

    top_ids, bm25_rank, vec_rank, vec_score = _rrf_merge_string_ids(bm25_hits, vec_pairs, lim)
    by_id: dict[str, dict[str, object]] = {str(d["id"]): d for d in bm25_hits}
    missing = [tid for tid in top_ids if tid not in by_id]
    if missing:
        ph = ",".join("?" for _ in missing)
        rows = conn.execute(f"SELECT * FROM tramites_estado WHERE id IN ({ph})", missing).fetchall()
        for r in rows:
            tr = _row_to_tramite(r)
            by_id[str(tr["id"])] = tr
    return _finalize_rrf_items(top_ids, by_id, bm25_rank, vec_rank, vec_score)
