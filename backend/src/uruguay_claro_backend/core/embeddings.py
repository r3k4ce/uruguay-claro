"""Semantic vector embeddings and unified NumPy cosine index for Uruguay Claro."""

from __future__ import annotations

import array
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import cast

import numpy as np
from numpy.typing import NDArray

from uruguay_claro_backend.config import load_project_env
from uruguay_claro_backend.core.db.connection import get_db_file_signature, row_str, row_to_dict

load_project_env()

OPENROUTER_EMBED_URL = "https://openrouter.ai/api/v1/embeddings"
DEFAULT_EMBED_MODEL = os.environ.get("OPENROUTER_EMBED_MODEL", "baai/bge-m3")
USER_AGENT = "UruguayClaro/4.0 (+civic-open-data)"
MAX_EMBED_CHARS = 9000
_QUERY_CACHE_MAX = 64
_RETRYABLE_HTTP: frozenset[int] = frozenset({429, 500, 502, 503, 504})

_index_lock = threading.Lock()
_query_cache_lock = threading.Lock()
_query_cache: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
_loaded_db_sig: tuple[int, int] = (0, 0)


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    inv = 1.0 / norm
    return [v * inv for v in vec]


def pack_vector(vec: list[float]) -> bytes:
    """L2-normalize and serialize a float list as compact float32 bytes."""
    return array.array("f", _l2_normalize(vec)).tobytes()


def unpack_vector(blob: bytes) -> list[float]:
    """Deserialize compact float32 bytes into a Python float list."""
    arr = array.array("f")
    arr.frombytes(blob)
    return list(arr)


def build_article_embed_text(row: Mapping[str, object]) -> tuple[str, str]:
    """Build deterministic semantic text and SHA-256 hash for an IMPO article."""
    tipo = str(row.get("tipo_norma") or "").strip()
    nro = str(row.get("nro_norma") or "").strip()
    anio = str(row.get("anio_norma") or "")
    nombre = str(row.get("nombre_norma") or "").strip()
    titulos = str(row.get("titulos_articulo") or "").strip()
    default_title = f"Artículo {row.get('nro_articulo') or ''}"
    titulo = str(row.get("titulo_articulo") or default_title).strip()
    texto = str(row.get("texto_articulo") or "").strip()

    parts = [f"{tipo} {nro}/{anio} ({nombre})".strip()]
    if titulos:
        parts.append(titulos)
    if titulo:
        parts.append(titulo)
    full = f"{' | '.join(p for p in parts if p)}\n{texto}".strip()
    full = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\r\f\v]+", " ", full))[:MAX_EMBED_CHARS]
    return (full, hashlib.sha256(full.encode("utf-8")).hexdigest())


def build_dataset_embed_text(row: Mapping[str, object]) -> tuple[str, str]:
    """Build deterministic semantic text and SHA-256 hash for a CKAN dataset."""
    parts = [str(row.get("title") or "").strip()]
    org = str(row.get("organization") or "").strip()
    groups = str(row.get("groups") or "").strip()
    notes = str(row.get("notes") or "").strip()[:500]
    if org:
        parts.append(f"Organismo: {org}")
    if groups:
        parts.append(f"Temas: {groups}")
    if notes:
        parts.append(notes)
    full = re.sub(r"\s+", " ", " | ".join(p for p in parts if p)).strip()
    return (full, hashlib.sha256(full.encode("utf-8")).hexdigest())


def build_tramite_embed_text(row: Mapping[str, object]) -> tuple[str, str]:
    """Build deterministic semantic text and SHA-256 hash for an official trámite."""
    parts = [str(row.get("nombre") or "").strip()]
    inst = str(row.get("institucion") or "").strip()
    que_es = str(row.get("que_es") or "").strip()[:500]
    req = str(row.get("requisitos") or "").strip()[:300]
    if inst:
        parts.append(f"Organismo: {inst}")
    if que_es:
        parts.append(que_es)
    if req:
        parts.append(f"Requisitos: {req}")
    full = re.sub(r"\s+", " ", " | ".join(p for p in parts if p)).strip()
    return (full, hashlib.sha256(full.encode("utf-8")).hexdigest())


def _parse_embed_response(body: object, expected: int) -> list[list[float]]:
    if not isinstance(body, dict):
        raise RuntimeError("Respuesta inválida de OpenRouter embeddings.")
    raw_items = cast("dict[str, object]", body).get("data")
    if not isinstance(raw_items, list):
        raise RuntimeError("Cantidad de embeddings inesperada en respuesta OpenRouter.")
    items_list = cast("list[object]", raw_items)
    if len(items_list) != expected:
        raise RuntimeError("Cantidad de embeddings inesperada en respuesta OpenRouter.")
    parsed: list[tuple[int, list[float]]] = []
    for item in items_list:
        if not isinstance(item, dict):
            raise RuntimeError("Entrada de embedding inválida.")
        item_dict = cast("dict[str, object]", item)
        idx_raw = item_dict.get("index", 0)
        idx = int(idx_raw) if isinstance(idx_raw, (int, float)) else 0
        emb_raw = item_dict.get("embedding")
        if not isinstance(emb_raw, list):
            raise RuntimeError("Vector de embedding ausente.")
        vec = [float(x) for x in cast("list[object]", emb_raw) if isinstance(x, (int, float))]
        parsed.append((idx, _l2_normalize(vec)))
    parsed.sort(key=lambda pair: pair[0])
    return [vec for _, vec in parsed]


def embed_texts(
    texts: list[str],
    *,
    model: str = DEFAULT_EMBED_MODEL,
    timeout: float = 45.0,
    retries: int = 3,
) -> list[list[float]]:
    """Call OpenRouter embeddings API and return L2-normalized vectors in input order."""
    if not texts:
        return []
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("No se encontró OPENROUTER_API_KEY en el entorno.")

    data_bytes = json.dumps({"model": model, "input": texts}).encode("utf-8")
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
                body: object = json.loads(resp.read().decode("utf-8", "replace"))
            return _parse_embed_response(body, len(texts))
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", "replace")[:300]
            last_err = RuntimeError(f"OpenRouter embeddings HTTP {exc.code}: {err_body}")
            if exc.code in _RETRYABLE_HTTP and attempt < retries - 1:
                time.sleep(2**attempt)
                continue
            raise last_err from exc
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, RuntimeError) as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(2**attempt)
                continue
            raise
    if last_err is not None:
        raise last_err
    raise RuntimeError("Fallo desconocido solicitando embeddings.")


def embed_query(query: str, model: str = DEFAULT_EMBED_MODEL) -> list[float] | None:
    """Embed a single user query with a thread-safe 64-entry LRU cache."""
    cleaned = query.strip()
    if not cleaned or not os.environ.get("OPENROUTER_API_KEY", "").strip():
        return None
    key = (model, cleaned)
    with _query_cache_lock:
        if key in _query_cache:
            _query_cache.move_to_end(key)
            return _query_cache[key]
    try:
        vecs = embed_texts([cleaned], model=model, timeout=15.0, retries=2)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, RuntimeError):
        return None
    if not vecs:
        return None
    vec = vecs[0]
    with _query_cache_lock:
        _query_cache[key] = vec
        _query_cache.move_to_end(key)
        while len(_query_cache) > _QUERY_CACHE_MAX:
            _query_cache.popitem(last=False)
    return vec


@dataclass(frozen=True)
class _IndexSpec:
    table: str
    id_column: str
    from_clause: str = ""
    extra_select: str = ""


class VectorIndex:
    """Thread-safe in-memory NumPy cosine similarity index for one embedding table."""

    def __init__(self, spec: _IndexSpec) -> None:
        self._spec = spec
        self.model = ""
        self.dims = 0
        self.ids: list[str] = []
        self.extra: list[str] = []
        self.matrix: NDArray[np.float32] | None = None
        self.loaded_count = -1

    def invalidate(self) -> None:
        """Clear cached vectors and force reload on next search."""
        self.model = ""
        self.dims = 0
        self.ids = []
        self.extra = []
        self.matrix = None
        self.loaded_count = -1

    def ensure_loaded(self, conn: sqlite3.Connection, model: str) -> None:
        """Load embedding rows from SQLite when table count or model changed."""
        row = conn.execute(
            f"SELECT COUNT(*) FROM {self._spec.table} WHERE model = ?",
            (model,),
        ).fetchone()
        count = int(row[0]) if row is not None and row[0] is not None else 0
        if self.model == model and self.loaded_count == count:
            return
        source = self._spec.from_clause or self._spec.table
        extra_sql = f", {self._spec.extra_select}" if self._spec.extra_select else ""
        rows = conn.execute(
            f"SELECT {self._spec.id_column}, embedding{extra_sql} FROM {source} WHERE model = ?",
            (model,),
        ).fetchall()
        self.invalidate()
        self.model = model
        self.loaded_count = len(rows)
        if not rows:
            return
        vecs: list[list[float]] = []
        for rec in rows:
            blob = rec[1]
            if not isinstance(blob, (bytes, bytearray)):
                continue
            self.ids.append(str(rec[0]))
            self.extra.append(str(rec[2]) if len(rec) > 2 and rec[2] is not None else "")
            vecs.append(unpack_vector(bytes(blob)))
        if vecs:
            self.dims = len(vecs[0])
            self.matrix = np.asarray(vecs, dtype=np.float32)

    def search(
        self,
        query_vec: list[float],
        *,
        top_k: int = 12,
        allowed_extra: set[str] | None = None,
    ) -> list[tuple[str, float]]:
        """Return ``(id, cosine_score)`` pairs sorted by descending similarity."""
        if self.matrix is None or not self.ids or len(query_vec) != self.dims:
            return []
        q_arr = np.asarray(_l2_normalize(query_vec), dtype=np.float32)
        scores = np.dot(self.matrix, q_arr)
        ranked: list[tuple[str, float]] = []
        for idx, item_id in enumerate(self.ids):
            if allowed_extra is not None and self.extra[idx] not in allowed_extra:
                continue
            ranked.append((item_id, float(scores[idx])))
        ranked.sort(key=lambda pair: -pair[1])
        return ranked[:top_k]


_ART_INDEX = VectorIndex(
    _IndexSpec(
        "articulo_embeddings",
        "e.articulo_id",
        "articulo_embeddings e JOIN articulos a ON a.id = e.articulo_id",
        "a.norma_id",
    )
)
_DS_INDEX = VectorIndex(_IndexSpec("dataset_embeddings", "dataset_id"))
_TR_INDEX = VectorIndex(_IndexSpec("tramite_embeddings", "tramite_id"))


def _check_db_swap_unlocked() -> None:
    global _loaded_db_sig
    sig = get_db_file_signature()
    if _loaded_db_sig != (0, 0) and sig != _loaded_db_sig:
        _ART_INDEX.invalidate()
        _DS_INDEX.invalidate()
        _TR_INDEX.invalidate()
        with _query_cache_lock:
            _query_cache.clear()
        _loaded_db_sig = sig
    elif _loaded_db_sig == (0, 0) and sig != (0, 0):
        _loaded_db_sig = sig


def invalidate_all_vector_indexes() -> None:
    """Force reload of all in-memory embedding matrices on the next query."""
    global _loaded_db_sig
    with _index_lock:
        _ART_INDEX.invalidate()
        _DS_INDEX.invalidate()
        _TR_INDEX.invalidate()
        _loaded_db_sig = (0, 0)
    with _query_cache_lock:
        _query_cache.clear()


def search_vector(
    conn: sqlite3.Connection,
    query_vec: list[float],
    *,
    model: str = DEFAULT_EMBED_MODEL,
    top_k: int = 12,
    allowed_norma_ids: set[str] | None = None,
) -> list[tuple[int, float]]:
    """Return ``(articulo_id, score)`` cosine similarity hits."""
    with _index_lock:
        _check_db_swap_unlocked()
        _ART_INDEX.ensure_loaded(conn, model)
        raw = _ART_INDEX.search(query_vec, top_k=top_k, allowed_extra=allowed_norma_ids)
    return [(int(aid), score) for aid, score in raw]


def search_dataset_vector(
    conn: sqlite3.Connection,
    query_vec: list[float],
    *,
    model: str = DEFAULT_EMBED_MODEL,
    top_k: int = 12,
) -> list[tuple[str, float]]:
    """Return ``(dataset_id, score)`` cosine similarity hits."""
    with _index_lock:
        _check_db_swap_unlocked()
        _DS_INDEX.ensure_loaded(conn, model)
        return _DS_INDEX.search(query_vec, top_k=top_k)


def search_tramite_vector(
    conn: sqlite3.Connection,
    query_vec: list[float],
    *,
    model: str = DEFAULT_EMBED_MODEL,
    top_k: int = 12,
) -> list[tuple[str, float]]:
    """Return ``(tramite_id, score)`` cosine similarity hits."""
    with _index_lock:
        _check_db_swap_unlocked()
        _TR_INDEX.ensure_loaded(conn, model)
        return _TR_INDEX.search(query_vec, top_k=top_k)


@dataclass(frozen=True)
class _EmbedJob:
    pending: list[tuple[str | int, str, str]]
    total_checked: int
    skipped: int
    table: str
    id_col: str
    index: VectorIndex


def _run_embed_job(
    conn: sqlite3.Connection,
    job: _EmbedJob,
    *,
    model: str,
    batch_size: int,
    verbose: bool,
) -> dict[str, int]:
    if not job.pending:
        return {
            "total_checked": job.total_checked,
            "embedded": 0,
            "skipped": job.skipped,
            "dims": 0,
        }
    embedded = 0
    dims = 0
    bs = max(1, min(batch_size, 96))
    for i in range(0, len(job.pending), bs):
        chunk = job.pending[i : i + bs]
        vecs = embed_texts([item[1] for item in chunk], model=model, timeout=60.0, retries=3)
        if not vecs:
            continue
        dims = len(vecs[0])
        records = [
            (item[0], model, len(vec), item[2], pack_vector(vec))
            for item, vec in zip(chunk, vecs, strict=True)
        ]
        conn.executemany(
            f"INSERT OR REPLACE INTO {job.table}"
            f"({job.id_col}, model, dims, text_hash, embedding, created_at) "
            "VALUES (?, ?, ?, ?, ?, datetime('now'))",
            records,
        )
        conn.commit()
        embedded += len(records)
        if verbose:
            print(f"  [OK] {job.table} {embedded}/{len(job.pending)} ({dims}d)", flush=True)
    with _index_lock:
        job.index.invalidate()
    return {
        "total_checked": job.total_checked,
        "embedded": embedded,
        "skipped": job.skipped,
        "dims": dims,
    }


def embed_missing_articles(
    conn: sqlite3.Connection,
    *,
    norma_id: str | None = None,
    model: str = DEFAULT_EMBED_MODEL,
    batch_size: int = 48,
    verbose: bool = True,
) -> dict[str, int]:
    """Compute and persist embeddings for articles missing vectors or with changed text."""
    sql = (
        "SELECT a.id, a.norma_id, a.nro_articulo, a.titulos_articulo, a.titulo_articulo, "
        "a.texto_articulo, n.tipo_norma, n.nro_norma, n.anio_norma, n.nombre_norma, "
        "e.model AS emb_model, e.text_hash AS emb_hash "
        "FROM articulos a JOIN normas n ON n.id = a.norma_id "
        "LEFT JOIN articulo_embeddings e ON e.articulo_id = a.id"
    )
    params: list[object] = []
    if norma_id:
        sql += " WHERE a.norma_id = ?"
        params.append(norma_id)
    rows = conn.execute(sql + " ORDER BY a.id", params).fetchall()
    pending: list[tuple[str | int, str, str]] = []
    skipped = 0
    for row in rows:
        data = row_to_dict(row)
        text, digest = build_article_embed_text(data)
        if row_str(row, "emb_model") == model and row_str(row, "emb_hash") == digest:
            skipped += 1
        else:
            pending.append((int(row["id"]), text, digest))
    job = _EmbedJob(pending, len(rows), skipped, "articulo_embeddings", "articulo_id", _ART_INDEX)
    return _run_embed_job(conn, job, model=model, batch_size=batch_size, verbose=verbose)


def embed_missing_datasets(
    conn: sqlite3.Connection,
    *,
    model: str = DEFAULT_EMBED_MODEL,
    batch_size: int = 64,
    verbose: bool = True,
) -> dict[str, int]:
    """Compute and persist embeddings for CKAN datasets missing vectors or changed."""
    rows = conn.execute(
        "SELECT d.id, d.title, d.organization, d.notes, d.groups, "
        "e.model AS emb_model, e.text_hash AS emb_hash "
        "FROM datasets_catalogo d LEFT JOIN dataset_embeddings e ON e.dataset_id = d.id "
        "ORDER BY d.id"
    ).fetchall()
    pending: list[tuple[str | int, str, str]] = []
    skipped = 0
    for row in rows:
        data = row_to_dict(row)
        text, digest = build_dataset_embed_text(data)
        if row_str(row, "emb_model") == model and row_str(row, "emb_hash") == digest:
            skipped += 1
        else:
            pending.append((row_str(row, "id"), text, digest))
    job = _EmbedJob(pending, len(rows), skipped, "dataset_embeddings", "dataset_id", _DS_INDEX)
    return _run_embed_job(conn, job, model=model, batch_size=batch_size, verbose=verbose)


def embed_missing_tramites(
    conn: sqlite3.Connection,
    *,
    model: str = DEFAULT_EMBED_MODEL,
    batch_size: int = 64,
    verbose: bool = True,
) -> dict[str, int]:
    """Compute and persist embeddings for official trámites missing vectors or changed."""
    rows = conn.execute(
        "SELECT t.id, t.nombre, t.institucion, t.que_es, t.requisitos, "
        "e.model AS emb_model, e.text_hash AS emb_hash "
        "FROM tramites_estado t LEFT JOIN tramite_embeddings e ON e.tramite_id = t.id "
        "ORDER BY t.id"
    ).fetchall()
    pending: list[tuple[str | int, str, str]] = []
    skipped = 0
    for row in rows:
        data = row_to_dict(row)
        text, digest = build_tramite_embed_text(data)
        if row_str(row, "emb_model") == model and row_str(row, "emb_hash") == digest:
            skipped += 1
        else:
            pending.append((row_str(row, "id"), text, digest))
    job = _EmbedJob(pending, len(rows), skipped, "tramite_embeddings", "tramite_id", _TR_INDEX)
    return _run_embed_job(conn, job, model=model, batch_size=batch_size, verbose=verbose)
