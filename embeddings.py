"""Semantic vector embeddings and in-memory cosine index for Uruguay Claro.

Uses OpenRouter's /api/v1/embeddings endpoint (default: baai/bge-m3, dim=1024)
and persists L2-normalized float32 BLOBs inside SQLite's `articulo_embeddings`
table. Uses NumPy for ~1 ms vectorized dot products when available, with a
pure-Python array('f') fallback so retrieval never breaks if NumPy is absent.
"""

from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from operator import mul
from typing import Any

try:
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover
    np = None  # type: ignore

from env_loader import load_dotenv

load_dotenv()

from db import get_conn, get_db_file_signature, init_db

OPENROUTER_EMBED_URL = "https://openrouter.ai/api/v1/embeddings"
DEFAULT_EMBED_MODEL = os.environ.get("OPENROUTER_EMBED_MODEL", "baai/bge-m3")
USER_AGENT = "UruguayClaro/3.0 (+civic-open-data)"
MAX_EMBED_CHARS = 9000
_QUERY_CACHE_MAX = 64

_index_lock = threading.Lock()
_query_cache_lock = threading.Lock()
_query_cache: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
_LOADED_DB_SIG: tuple[int, int] = (0, 0)


def _check_db_swap_unlocked() -> None:
    """Detect atomic DB replacement and invalidate all vector caches. Caller holds _index_lock."""
    global _LOADED_DB_SIG
    sig = get_db_file_signature()
    if _LOADED_DB_SIG != (0, 0) and sig != _LOADED_DB_SIG:
        _INDEX.invalidate()
        _DS_INDEX.invalidate()
        _TR_INDEX.invalidate()
        with _query_cache_lock:
            _query_cache.clear()
        _LOADED_DB_SIG = sig
    elif _LOADED_DB_SIG == (0, 0) and sig != (0, 0):
        _LOADED_DB_SIG = sig


def invalidate_all_vector_indexes() -> None:
    """Force reload of all in-memory embedding matrices on next query."""
    global _LOADED_DB_SIG
    with _index_lock:
        _INDEX.invalidate()
        _DS_INDEX.invalidate()
        _TR_INDEX.invalidate()
        _LOADED_DB_SIG = (0, 0)
    with _query_cache_lock:
        _query_cache.clear()


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    inv = 1.0 / norm
    return [v * inv for v in vec]


def pack_vector(vec: list[float]) -> bytes:
    """L2-normalize and serialize float list as compact float32 bytes."""
    normed = _l2_normalize(vec)
    arr = array.array("f", normed)
    return arr.tobytes()


def unpack_vector(blob: bytes) -> array.array:
    arr = array.array("f")
    arr.frombytes(blob)
    return arr


def build_article_embed_text(row: dict[str, Any]) -> tuple[str, str]:
    """Build deterministic rich text representation and sha256 digest for an article."""
    tipo = (row.get("tipo_norma") or "").strip()
    nro = (row.get("nro_norma") or "").strip()
    anio = row.get("anio_norma") or ""
    nombre = (row.get("nombre_norma") or "").strip()
    titulos = (row.get("titulos_articulo") or "").strip()
    titulo = (row.get("titulo_articulo") or f"Artículo {row.get('nro_articulo', '')}").strip()
    texto = (row.get("texto_articulo") or "").strip()

    header_parts = [f"{tipo} {nro}/{anio} ({nombre})".strip()]
    if titulos:
        header_parts.append(titulos)
    if titulo:
        header_parts.append(titulo)
    header = " | ".join(p for p in header_parts if p)

    full = f"{header}\n{texto}".strip()
    full = re.sub(r"[ \t\r\f\v]+", " ", full)
    full = re.sub(r"\n{3,}", "\n\n", full)
    if len(full) > MAX_EMBED_CHARS:
        full = full[:MAX_EMBED_CHARS]

    digest = hashlib.sha256(full.encode("utf-8")).hexdigest()
    return full, digest


def embed_texts(
    texts: list[str],
    model: str = DEFAULT_EMBED_MODEL,
    timeout: int = 45,
    retries: int = 3,
) -> list[list[float]]:
    """Call OpenRouter embeddings API and return L2-normalized vectors in input order."""
    if not texts:
        return []
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("No se encontró OPENROUTER_API_KEY en el entorno.")

    payload = {"model": model, "input": texts}
    data_bytes = json.dumps(payload).encode("utf-8")

    last_err: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(
            OPENROUTER_EMBED_URL,
            data=data_bytes,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost:8000",
                "X-Title": "Uruguay Claro",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8", "replace"))
            items = body.get("data") or []
            if len(items) != len(texts):
                raise RuntimeError(
                    f"Cantidad de embeddings inesperada: {len(items)} != {len(texts)}"
                )
            # Sort strictly by index in case provider returns out-of-order entries
            items_sorted = sorted(items, key=lambda it: int(it.get("index", 0)))
            return [_l2_normalize(list(it["embedding"])) for it in items_sorted]
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", "replace")[:300]
            last_err = RuntimeError(f"OpenRouter embeddings HTTP {exc.code}: {err_body}")
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise last_err from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, RuntimeError) as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise

    assert last_err is not None
    raise last_err


def embed_query(query: str, model: str = DEFAULT_EMBED_MODEL) -> list[float] | None:
    """Embed a single user query with a thread-safe 64-entry LRU cache."""
    cleaned = (query or "").strip()
    if not cleaned:
        return None
    if not os.environ.get("OPENROUTER_API_KEY", "").strip():
        return None

    key = (model, cleaned)
    with _query_cache_lock:
        if key in _query_cache:
            _query_cache.move_to_end(key)
            return _query_cache[key]

    try:
        vecs = embed_texts([cleaned], model=model, timeout=15, retries=2)
        if not vecs:
            return None
        vec = vecs[0]
    except Exception:
        return None

    with _query_cache_lock:
        _query_cache[key] = vec
        _query_cache.move_to_end(key)
        while len(_query_cache) > _QUERY_CACHE_MAX:
            _query_cache.popitem(last=False)
    return vec


class _VectorIndex:
    """Thread-safe in-memory index of normalized article embeddings."""

    def __init__(self) -> None:
        self.model: str = ""
        self.dims: int = 0
        self.art_ids: list[int] = []
        self.nro_normas: list[str] = []
        self.matrix: Any = None
        self.loaded_count: int = -1

    def invalidate(self) -> None:
        self.model = ""
        self.dims = 0
        self.art_ids = []
        self.nro_normas = []
        self.matrix = None
        self.loaded_count = -1

    def ensure_loaded(self, conn, model: str = DEFAULT_EMBED_MODEL) -> int:
        with _index_lock:
            _check_db_swap_unlocked()
            row = conn.execute(
                "SELECT COUNT(*) FROM articulo_embeddings WHERE model = ?",
                (model,),
            ).fetchone()
            db_count = int(row[0]) if row else 0

            if self.model == model and self.loaded_count == db_count:
                return len(self.art_ids)

            if db_count == 0:
                self.invalidate()
                self.model = model
                self.loaded_count = 0
                return 0

            rows = conn.execute(
                """
                SELECT e.articulo_id, e.dims, e.embedding, n.nro_norma
                FROM articulo_embeddings e
                JOIN articulos a ON a.id = e.articulo_id
                JOIN normas n ON n.id = a.norma_id
                WHERE e.model = ?
                ORDER BY e.articulo_id
                """,
                (model,),
            ).fetchall()

            if not rows:
                self.invalidate()
                self.model = model
                self.loaded_count = 0
                return 0

            dims = int(rows[0]["dims"])
            art_ids: list[int] = []
            nro_normas: list[str] = []
            raw_blobs: list[bytes] = []

            for r in rows:
                if int(r["dims"]) != dims:
                    continue
                art_ids.append(int(r["articulo_id"]))
                nro_normas.append(str(r["nro_norma"] or ""))
                raw_blobs.append(bytes(r["embedding"]))

            if np is not None and raw_blobs:
                joined = b"".join(raw_blobs)
                mat = np.frombuffer(joined, dtype=np.float32).reshape(len(raw_blobs), dims).copy()
                self.matrix = mat
            else:
                self.matrix = [unpack_vector(b) for b in raw_blobs]

            self.model = model
            self.dims = dims
            self.art_ids = art_ids
            self.nro_normas = nro_normas
            self.loaded_count = db_count
            return len(art_ids)


_INDEX = _VectorIndex()


def invalidate_vector_index() -> None:
    """Clear the cached in-memory vector matrix so the next search reloads from SQLite."""
    with _index_lock:
        _INDEX.invalidate()


def search_vector(
    conn,
    query: str,
    nro_norma: str | None = None,
    limit: int = 24,
    min_score: float = 0.28,
    model: str = DEFAULT_EMBED_MODEL,
) -> list[dict[str, Any]]:
    """Semantic nearest-neighbor search over indexed article embeddings."""
    cleaned = (query or "").strip()
    if len(cleaned) < 2:
        return []

    total = _INDEX.ensure_loaded(conn, model=model)
    if total == 0:
        return []

    q_vec = embed_query(cleaned, model=model)
    if q_vec is None:
        return []

    norm_nro = re.sub(r"[^0-9]", "", str(nro_norma)) if nro_norma else ""

    with _index_lock:
        if _INDEX.model != model or not _INDEX.art_ids or _INDEX.matrix is None:
            return []
        if len(q_vec) != _INDEX.dims:
            return []

        art_ids = _INDEX.art_ids
        nro_normas = _INDEX.nro_normas
        matrix = _INDEX.matrix

        top_pairs: list[tuple[int, float]] = []
        if np is not None and isinstance(matrix, np.ndarray):
            qv = np.asarray(q_vec, dtype=np.float32)
            scores = matrix @ qv
            if norm_nro:
                mask = np.array([n == norm_nro for n in nro_normas], dtype=bool)
                if not mask.any():
                    return []
                scores = np.where(mask, scores, -2.0)

            k = min(max(1, int(limit or 24)), len(scores))
            if k < len(scores):
                cand_idx = np.argpartition(scores, -k)[-k:]
                cand_idx = cand_idx[np.argsort(scores[cand_idx])[::-1]]
            else:
                cand_idx = np.argsort(scores)[::-1]

            for idx in cand_idx:
                sc = float(scores[idx])
                if sc >= min_score:
                    top_pairs.append((art_ids[int(idx)], sc))
        else:
            scored: list[tuple[int, float]] = []
            for aid, nn, vec in zip(art_ids, nro_normas, matrix):
                if norm_nro and nn != norm_nro:
                    continue
                sc = float(sum(map(mul, q_vec, vec)))
                if sc >= min_score:
                    scored.append((aid, sc))
            scored.sort(key=lambda x: x[1], reverse=True)
            top_pairs = scored[: max(1, int(limit or 24))]

    if not top_pairs:
        return []

    score_by_id = {aid: sc for aid, sc in top_pairs}
    ordered_ids = [aid for aid, _ in top_pairs]
    placeholders = ",".join("?" for _ in ordered_ids)
    try:
        a_cols = {r[1] for r in conn.execute("PRAGMA table_info(articulos)").fetchall()}
        n_cols = {r[1] for r in conn.execute("PRAGMA table_info(normas)").fetchall()}
        has_vig = ("notas_articulo" in a_cols) and ("referencias_norma" in n_cols)
    except Exception:
        has_vig = False
    vig_sql = (
        ", COALESCE(a.notas_articulo, '') AS notas_articulo, COALESCE(n.referencias_norma, '') AS referencias_norma"
        if has_vig
        else ", '' AS notas_articulo, '' AS referencias_norma"
    )
    rows = conn.execute(
        f"""
        SELECT
            a.id, a.norma_id, a.nro_articulo, a.sec_articulo,
            a.titulos_articulo, a.titulo_articulo, a.texto_articulo, a.url_articulo,
            n.tipo_norma, n.nro_norma, n.anio_norma, n.nombre_norma,
            n.fecha_promulgacion, n.fecha_publicacion, n.url_oficial{vig_sql}
        FROM articulos a
        JOIN normas n ON n.id = a.norma_id
        WHERE a.id IN ({placeholders})
        """,
        ordered_ids,
    ).fetchall()

    row_by_id = {int(r["id"]): r for r in rows}
    results: list[dict[str, Any]] = []
    for aid in ordered_ids:
        r = row_by_id.get(aid)
        if not r:
            continue
        item = {
            "id": r["id"],
            "norma_id": r["norma_id"],
            "tipo_norma": r["tipo_norma"],
            "nro_norma": r["nro_norma"],
            "anio_norma": r["anio_norma"],
            "nombre_norma": r["nombre_norma"],
            "fecha_promulgacion": r["fecha_promulgacion"],
            "fecha_publicacion": r["fecha_publicacion"],
            "url_oficial": r["url_oficial"],
            "nro_articulo": r["nro_articulo"],
            "sec_articulo": r["sec_articulo"] or "",
            "titulos_articulo": r["titulos_articulo"] or "",
            "titulo_articulo": r["titulo_articulo"] or f"Artículo {r['nro_articulo']}",
            "texto_articulo": r["texto_articulo"],
            "url_articulo": r["url_articulo"],
            "semantic_score": round(score_by_id[aid], 4),
            "match_type": "semantico",
        }
        if r["notas_articulo"]:
            item["notas_vigencia"] = r["notas_articulo"]
        if r["referencias_norma"]:
            item["referencias_norma"] = r["referencias_norma"]
        results.append(item)
    return results


def embed_missing_articles(
    conn,
    norma_id: str | None = None,
    model: str = DEFAULT_EMBED_MODEL,
    batch_size: int = 48,
    verbose: bool = True,
) -> dict[str, int]:
    """Compute and persist embeddings for articles missing vectors or with changed text."""
    sql = """
        SELECT
            a.id, a.norma_id, a.nro_articulo, a.titulos_articulo,
            a.titulo_articulo, a.texto_articulo,
            n.tipo_norma, n.nro_norma, n.anio_norma, n.nombre_norma,
            e.model AS emb_model, e.text_hash AS emb_hash
        FROM articulos a
        JOIN normas n ON n.id = a.norma_id
        LEFT JOIN articulo_embeddings e ON e.articulo_id = a.id
    """
    params: list[Any] = []
    if norma_id:
        sql += " WHERE a.norma_id = ?"
        params.append(norma_id)
    sql += " ORDER BY a.id"

    rows = conn.execute(sql, params).fetchall()
    total_checked = len(rows)
    pending: list[tuple[int, str, str]] = []
    skipped = 0

    for r in rows:
        text, digest = build_article_embed_text(dict(r))
        if r["emb_model"] == model and r["emb_hash"] == digest:
            skipped += 1
            continue
        pending.append((int(r["id"]), text, digest))

    if verbose:
        scope = f" for {norma_id}" if norma_id else ""
        print(
            f"==> Embedding articles{scope} with {model}: "
            f"{len(pending)} pending, {skipped} up-to-date (total {total_checked})",
            flush=True,
        )

    embedded = 0
    dims = 0
    if not pending:
        return {"total_checked": total_checked, "embedded": 0, "skipped": skipped, "dims": 0}

    t0 = time.time()
    bs = max(1, min(int(batch_size or 48), 96))
    for i in range(0, len(pending), bs):
        chunk = pending[i : i + bs]
        texts = [item[1] for item in chunk]
        vecs = embed_texts(texts, model=model, timeout=60, retries=3)
        if not vecs:
            continue
        dims = len(vecs[0])
        records = [
            (item[0], model, len(vec), item[2], pack_vector(vec))
            for item, vec in zip(chunk, vecs)
        ]
        conn.executemany(
            """
            INSERT OR REPLACE INTO articulo_embeddings(
                articulo_id, model, dims, text_hash, embedding, created_at
            ) VALUES (?, ?, ?, ?, ?, datetime('now'));
            """,
            records,
        )
        conn.commit()
        embedded += len(records)
        if verbose:
            elapsed = time.time() - t0
            print(
                f"  [OK] {embedded}/{len(pending)} embedded ({dims}d, {elapsed:.1f}s)",
                flush=True,
            )

    invalidate_vector_index()
    return {
        "total_checked": total_checked,
        "embedded": embedded,
        "skipped": skipped,
        "dims": dims,
    }


def build_dataset_embed_text(row: dict[str, Any]) -> tuple[str, str]:
    """Build deterministic semantic representation for a CKAN dataset catalog entry."""
    title = (row.get("title") or "").strip()
    org = (row.get("organization") or "").strip()
    groups = (row.get("groups") or "").strip()
    notes = (row.get("notes") or "").strip()[:500]
    parts = [title]
    if org:
        parts.append(f"Organismo: {org}")
    if groups:
        parts.append(f"Temas: {groups}")
    if notes:
        parts.append(notes)
    full = re.sub(r"\s+", " ", " | ".join(p for p in parts if p)).strip()
    digest = hashlib.sha256(full.encode("utf-8")).hexdigest()
    return full, digest


_ds_index_lock = threading.Lock()


class _DatasetVectorIndex:
    """Thread-safe in-memory cosine index for catalog dataset embeddings."""

    def __init__(self) -> None:
        self.model: str = ""
        self.dims: int = 0
        self.ds_ids: list[str] = []
        self.groups_list: list[str] = []
        self.matrix: Any = None
        self.loaded_count: int = -1

    def invalidate(self) -> None:
        self.model = ""
        self.dims = 0
        self.ds_ids = []
        self.groups_list = []
        self.matrix = None
        self.loaded_count = -1

    def ensure_loaded(self, conn, model: str = DEFAULT_EMBED_MODEL) -> int:
        with _index_lock:
            _check_db_swap_unlocked()
        with _ds_index_lock:
            row = conn.execute(
                "SELECT COUNT(*) FROM dataset_embeddings WHERE model = ?",
                (model,),
            ).fetchone()
            db_count = int(row[0]) if row else 0
            if self.model == model and self.loaded_count == db_count:
                return len(self.ds_ids)
            if db_count == 0:
                self.invalidate()
                self.model = model
                self.loaded_count = 0
                return 0
            rows = conn.execute(
                """
                SELECT e.dataset_id, e.dims, e.embedding, d.groups
                FROM dataset_embeddings e
                JOIN datasets_catalogo d ON d.id = e.dataset_id
                WHERE e.model = ?
                ORDER BY e.dataset_id
                """,
                (model,),
            ).fetchall()
            if not rows:
                self.invalidate()
                self.model = model
                self.loaded_count = 0
                return 0
            dims = int(rows[0]["dims"])
            ds_ids: list[str] = []
            groups_list: list[str] = []
            raw_blobs: list[bytes] = []
            for r in rows:
                if int(r["dims"]) != dims:
                    continue
                ds_ids.append(str(r["dataset_id"]))
                groups_list.append(str(r["groups"] or "").lower())
                raw_blobs.append(bytes(r["embedding"]))
            if np is not None and raw_blobs:
                joined = b"".join(raw_blobs)
                self.matrix = np.frombuffer(joined, dtype=np.float32).reshape(len(raw_blobs), dims).copy()
            else:
                self.matrix = [unpack_vector(b) for b in raw_blobs]
            self.model = model
            self.dims = dims
            self.ds_ids = ds_ids
            self.groups_list = groups_list
            self.loaded_count = db_count
            return len(ds_ids)


_DS_INDEX = _DatasetVectorIndex()


def invalidate_dataset_vector_index() -> None:
    with _ds_index_lock:
        _DS_INDEX.invalidate()


def search_dataset_vector(
    conn,
    query: str,
    solo_transparencia: bool = False,
    limit: int = 20,
    min_score: float = 0.28,
    model: str = DEFAULT_EMBED_MODEL,
) -> list[tuple[str, float]]:
    """Return ordered list of (dataset_id, cosine_score) for semantic catalog lookup."""
    cleaned = (query or "").strip()
    if len(cleaned) < 2:
        return []
    if _DS_INDEX.ensure_loaded(conn, model=model) == 0:
        return []
    q_vec = embed_query(cleaned, model=model)
    if q_vec is None:
        return []

    with _ds_index_lock:
        if _DS_INDEX.model != model or not _DS_INDEX.ds_ids or _DS_INDEX.matrix is None:
            return []
        if len(q_vec) != _DS_INDEX.dims:
            return []
        ds_ids = _DS_INDEX.ds_ids
        groups_list = _DS_INDEX.groups_list
        matrix = _DS_INDEX.matrix

        top_pairs: list[tuple[str, float]] = []
        if np is not None and isinstance(matrix, np.ndarray):
            qv = np.asarray(q_vec, dtype=np.float32)
            scores = matrix @ qv
            if solo_transparencia:
                mask = np.array(["transparencia" in g for g in groups_list], dtype=bool)
                if not mask.any():
                    return []
                scores = np.where(mask, scores, -2.0)
            k = min(max(1, int(limit or 20)), len(scores))
            if k < len(scores):
                cand_idx = np.argpartition(scores, -k)[-k:]
                cand_idx = cand_idx[np.argsort(scores[cand_idx])[::-1]]
            else:
                cand_idx = np.argsort(scores)[::-1]
            for idx in cand_idx:
                sc = float(scores[idx])
                if sc >= min_score:
                    top_pairs.append((ds_ids[int(idx)], sc))
        else:
            scored: list[tuple[str, float]] = []
            for did, grp, vec in zip(ds_ids, groups_list, matrix):
                if solo_transparencia and "transparencia" not in grp:
                    continue
                sc = float(sum(map(mul, q_vec, vec)))
                if sc >= min_score:
                    scored.append((did, sc))
            scored.sort(key=lambda x: x[1], reverse=True)
            top_pairs = scored[: max(1, int(limit or 20))]
    return top_pairs


def embed_missing_datasets(
    conn,
    model: str = DEFAULT_EMBED_MODEL,
    batch_size: int = 64,
    verbose: bool = True,
) -> dict[str, int]:
    """Compute and persist embeddings for catalog datasets missing vectors or changed."""
    rows = conn.execute(
        """
        SELECT d.id, d.title, d.organization, d.notes, d.groups,
               e.model AS emb_model, e.text_hash AS emb_hash
        FROM datasets_catalogo d
        LEFT JOIN dataset_embeddings e ON e.dataset_id = d.id
        ORDER BY d.id
        """
    ).fetchall()
    total_checked = len(rows)
    pending: list[tuple[str, str, str]] = []
    skipped = 0
    for r in rows:
        text, digest = build_dataset_embed_text(dict(r))
        if r["emb_model"] == model and r["emb_hash"] == digest:
            skipped += 1
            continue
        pending.append((str(r["id"]), text, digest))
    if verbose:
        print(
            f"==> Embedding datasets with {model}: "
            f"{len(pending)} pending, {skipped} up-to-date (total {total_checked})",
            flush=True,
        )
    if not pending:
        return {"total_checked": total_checked, "embedded": 0, "skipped": skipped, "dims": 0}
    embedded = 0
    dims = 0
    t0 = time.time()
    bs = max(1, min(int(batch_size or 64), 96))
    for i in range(0, len(pending), bs):
        chunk = pending[i : i + bs]
        texts = [item[1] for item in chunk]
        vecs = embed_texts(texts, model=model, timeout=60, retries=3)
        if not vecs:
            continue
        dims = len(vecs[0])
        records = [
            (item[0], model, len(vec), item[2], pack_vector(vec))
            for item, vec in zip(chunk, vecs)
        ]
        conn.executemany(
            """
            INSERT OR REPLACE INTO dataset_embeddings(
                dataset_id, model, dims, text_hash, embedding, created_at
            ) VALUES (?, ?, ?, ?, ?, datetime('now'));
            """,
            records,
        )
        conn.commit()
        embedded += len(records)
        if verbose and (embedded % 256 == 0 or embedded == len(pending)):
            print(
                f"  [OK] datasets {embedded}/{len(pending)} embedded ({dims}d, {time.time() - t0:.1f}s)",
                flush=True,
            )
    invalidate_dataset_vector_index()
    return {"total_checked": total_checked, "embedded": embedded, "skipped": skipped, "dims": dims}


def build_tramite_embed_text(row: dict[str, Any]) -> tuple[str, str]:
    """Build deterministic semantic representation for an official gub.uy trámite."""
    nombre = (row.get("nombre") or "").strip()
    inst = (row.get("institucion") or "").strip()
    que_es = (row.get("que_es") or "").strip()[:500]
    req = (row.get("requisitos") or "").strip()[:300]
    parts = [nombre]
    if inst:
        parts.append(f"Organismo: {inst}")
    if que_es:
        parts.append(que_es)
    if req:
        parts.append(f"Requisitos: {req}")
    full = re.sub(r"\s+", " ", " | ".join(p for p in parts if p)).strip()
    digest = hashlib.sha256(full.encode("utf-8")).hexdigest()
    return full, digest


_tr_index_lock = threading.Lock()


class _TramiteVectorIndex:
    """Thread-safe in-memory cosine index for official trámite embeddings."""

    def __init__(self) -> None:
        self.model: str = ""
        self.dims: int = 0
        self.tr_ids: list[str] = []
        self.matrix: Any = None
        self.loaded_count: int = -1

    def invalidate(self) -> None:
        self.model = ""
        self.dims = 0
        self.tr_ids = []
        self.matrix = None
        self.loaded_count = -1

    def ensure_loaded(self, conn, model: str = DEFAULT_EMBED_MODEL) -> int:
        with _index_lock:
            _check_db_swap_unlocked()
        with _tr_index_lock:
            row = conn.execute(
                "SELECT COUNT(*) FROM tramite_embeddings WHERE model = ?",
                (model,),
            ).fetchone()
            db_count = int(row[0]) if row else 0
            if self.model == model and self.loaded_count == db_count:
                return len(self.tr_ids)
            if db_count == 0:
                self.invalidate()
                self.model = model
                self.loaded_count = 0
                return 0
            rows = conn.execute(
                """
                SELECT tramite_id, dims, embedding
                FROM tramite_embeddings
                WHERE model = ?
                ORDER BY tramite_id
                """,
                (model,),
            ).fetchall()
            if not rows:
                self.invalidate()
                self.model = model
                self.loaded_count = 0
                return 0
            dims = int(rows[0]["dims"])
            tr_ids: list[str] = []
            raw_blobs: list[bytes] = []
            for r in rows:
                if int(r["dims"]) != dims:
                    continue
                tr_ids.append(str(r["tramite_id"]))
                raw_blobs.append(bytes(r["embedding"]))
            if np is not None and raw_blobs:
                joined = b"".join(raw_blobs)
                self.matrix = np.frombuffer(joined, dtype=np.float32).reshape(len(raw_blobs), dims).copy()
            else:
                self.matrix = [unpack_vector(b) for b in raw_blobs]
            self.model = model
            self.dims = dims
            self.tr_ids = tr_ids
            self.loaded_count = db_count
            return len(tr_ids)


_TR_INDEX = _TramiteVectorIndex()


def invalidate_tramite_vector_index() -> None:
    with _tr_index_lock:
        _TR_INDEX.invalidate()


def search_tramite_vector(
    conn,
    query: str,
    limit: int = 16,
    min_score: float = 0.28,
    model: str = DEFAULT_EMBED_MODEL,
) -> list[tuple[str, float]]:
    """Return ordered list of (tramite_id, cosine_score) for semantic trámite lookup."""
    cleaned = (query or "").strip()
    if len(cleaned) < 2:
        return []
    if _TR_INDEX.ensure_loaded(conn, model=model) == 0:
        return []
    q_vec = embed_query(cleaned, model=model)
    if q_vec is None:
        return []

    with _tr_index_lock:
        if _TR_INDEX.model != model or not _TR_INDEX.tr_ids or _TR_INDEX.matrix is None:
            return []
        if len(q_vec) != _TR_INDEX.dims:
            return []
        tr_ids = _TR_INDEX.tr_ids
        matrix = _TR_INDEX.matrix
        top_pairs: list[tuple[str, float]] = []
        if np is not None and isinstance(matrix, np.ndarray):
            qv = np.asarray(q_vec, dtype=np.float32)
            scores = matrix @ qv
            k = min(max(1, int(limit or 16)), len(scores))
            if k < len(scores):
                cand_idx = np.argpartition(scores, -k)[-k:]
                cand_idx = cand_idx[np.argsort(scores[cand_idx])[::-1]]
            else:
                cand_idx = np.argsort(scores)[::-1]
            for idx in cand_idx:
                sc = float(scores[idx])
                if sc >= min_score:
                    top_pairs.append((tr_ids[int(idx)], sc))
        else:
            scored: list[tuple[str, float]] = []
            for tid, vec in zip(tr_ids, matrix):
                sc = float(sum(map(mul, q_vec, vec)))
                if sc >= min_score:
                    scored.append((tid, sc))
            scored.sort(key=lambda x: x[1], reverse=True)
            top_pairs = scored[: max(1, int(limit or 16))]
    return top_pairs


def embed_missing_tramites(
    conn,
    model: str = DEFAULT_EMBED_MODEL,
    batch_size: int = 64,
    verbose: bool = True,
) -> dict[str, int]:
    """Compute and persist embeddings for official trámites missing vectors or changed."""
    rows = conn.execute(
        """
        SELECT t.id, t.nombre, t.institucion, t.que_es, t.requisitos,
               e.model AS emb_model, e.text_hash AS emb_hash
        FROM tramites_estado t
        LEFT JOIN tramite_embeddings e ON e.tramite_id = t.id
        ORDER BY t.id
        """
    ).fetchall()
    total_checked = len(rows)
    pending: list[tuple[str, str, str]] = []
    skipped = 0
    for r in rows:
        text, digest = build_tramite_embed_text(dict(r))
        if r["emb_model"] == model and r["emb_hash"] == digest:
            skipped += 1
            continue
        pending.append((str(r["id"]), text, digest))
    if verbose:
        print(
            f"==> Embedding tramites with {model}: "
            f"{len(pending)} pending, {skipped} up-to-date (total {total_checked})",
            flush=True,
        )
    if not pending:
        return {"total_checked": total_checked, "embedded": 0, "skipped": skipped, "dims": 0}
    embedded = 0
    dims = 0
    t0 = time.time()
    bs = max(1, min(int(batch_size or 64), 96))
    for i in range(0, len(pending), bs):
        chunk = pending[i : i + bs]
        texts = [item[1] for item in chunk]
        vecs = embed_texts(texts, model=model, timeout=60, retries=3)
        if not vecs:
            continue
        dims = len(vecs[0])
        records = [
            (item[0], model, len(vec), item[2], pack_vector(vec))
            for item, vec in zip(chunk, vecs)
        ]
        conn.executemany(
            """
            INSERT OR REPLACE INTO tramite_embeddings(
                tramite_id, model, dims, text_hash, embedding, created_at
            ) VALUES (?, ?, ?, ?, ?, datetime('now'));
            """,
            records,
        )
        conn.commit()
        embedded += len(records)
        if verbose and (embedded % 256 == 0 or embedded == len(pending)):
            print(
                f"  [OK] tramites {embedded}/{len(pending)} embedded ({dims}d, {time.time() - t0:.1f}s)",
                flush=True,
            )
    invalidate_tramite_vector_index()
    return {"total_checked": total_checked, "embedded": embedded, "skipped": skipped, "dims": dims}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build semantic embeddings for IMPO articles and CKAN datasets.")
    parser.add_argument("--norma", default=None, help="Optional norma_id (e.g. leyes/18381-2008)")
    parser.add_argument("--datasets", action="store_true", help="Also embed datasets_catalogo metadata")
    parser.add_argument("--datasets-only", action="store_true", help="Only embed datasets_catalogo metadata")
    parser.add_argument("--batch-size", type=int, default=48, help="Batch size per OpenRouter request")
    parser.add_argument("--model", default=DEFAULT_EMBED_MODEL, help="OpenRouter embedding model ID")
    args = parser.parse_args()

    conn = get_conn()
    try:
        init_db(conn)
        t0 = time.time()
        if not args.datasets_only:
            stats = embed_missing_articles(
                conn,
                norma_id=args.norma,
                model=args.model,
                batch_size=args.batch_size,
                verbose=True,
            )
            print(
                f"==> Articles done in {time.time() - t0:.1f}s: "
                f"embedded={stats['embedded']}, skipped={stats['skipped']}, "
                f"total_checked={stats['total_checked']}, dims={stats['dims']}",
                flush=True,
            )
        if args.datasets or args.datasets_only:
            t1 = time.time()
            dstats = embed_missing_datasets(
                conn,
                model=args.model,
                batch_size=max(args.batch_size, 64),
                verbose=True,
            )
            print(
                f"==> Datasets done in {time.time() - t1:.1f}s: "
                f"embedded={dstats['embedded']}, skipped={dstats['skipped']}, "
                f"total_checked={dstats['total_checked']}, dims={dstats['dims']}",
                flush=True,
            )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
