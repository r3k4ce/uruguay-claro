"""FastAPI router for TTS synthesis, topic watch highlights, and admin sync."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import unicodedata
import urllib.error
import urllib.request
from collections import OrderedDict
from datetime import UTC, datetime
from typing import cast

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from uruguay_claro_backend.api.legacy_live import esta_semana
from uruguay_claro_backend.core.db import get_conn
from uruguay_claro_backend.core.embeddings import invalidate_all_vector_indexes
from uruguay_claro_backend.pipelines.updater import pull_db_from_gcs, run_sync

router = APIRouter()

OPENROUTER_TTS_URL = "https://openrouter.ai/api/v1/audio/speech"
DEFAULT_TTS_MODEL = os.environ.get(
    "OPENROUTER_TTS_MODEL", "google/gemini-3.8-flash-lite-tts"
).strip()
ALLOWED_TTS_VOICES: frozenset[str] = frozenset(
    {"Charon", "Kore", "Orus", "Aoede", "Puck", "Zephyr"}
)
TTS_UY_INSTRUCTIONS = (
    "Hablá en español rioplatense con acento uruguayo natural, profesional y claro, "
    "como un locutor informativo de Uruguay. Tono sereno, confiable y cercano, con "
    "ritmo fluido y buena dicción."
)
_TTS_CACHE_MAX = 24
_MIN_WAV_BYTES = 44
_TTS_ERROR_MSG = "No se pudo generar el audio en este momento. Probá nuevamente en unos segundos."
_TTS_CACHE_LOCK = threading.Lock()
_tts_cache: OrderedDict[str, bytes] = OrderedDict()


class TTSRequest(BaseModel):
    """Payload for ``POST /api/tts``."""

    text: str = Field(..., min_length=1, max_length=6000)
    voice: str = Field(default="Charon")


class TopicsWatchRequest(BaseModel):
    """Payload for ``POST /api/temas/novedades``."""

    topics: list[str] = Field(default_factory=list, max_length=6)


def clear_tts_cache() -> None:
    """Clear the in-memory LRU WAV cache."""
    with _TTS_CACHE_LOCK:
        _tts_cache.clear()


def _clean_text_for_tts(raw: str, max_chars: int = 2400) -> str:
    txt = str(raw or "").replace("\r\n", "\n")
    txt = re.sub(r"```[\s\S]*?```", " ", txt)
    cleaned_lines: list[str] = []
    for line in txt.splitlines():
        st = line.strip()
        if not st or re.match(r"^\|?[\s:-]+\|[\s|:-]+$", st):
            continue
        if "|" in st:
            cells = [c.strip() for c in st.strip("|").split("|") if c.strip()]
            if cells:
                cleaned_lines.append(", ".join(cells) + ".")
            continue
        cleaned_lines.append(st)
    txt = "\n".join(cleaned_lines)
    txt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", txt)
    txt = re.sub(r"https?://\S+", "", txt)
    txt = re.sub(r"\[\d+\]", "", txt)
    txt = re.sub(r"^#{1,6}\s+", "", txt, flags=re.MULTILINE)
    txt = re.sub(r"^\s*[-*•]\s+", "", txt, flags=re.MULTILINE)
    txt = re.sub(r"[*_`~]+", "", txt)
    txt = re.sub(r"\$U\s*", "pesos uruguayos ", txt)
    txt = re.sub(r"\bArts?\.\s*", "Artículo ", txt)
    txt = re.sub(r"\bN[°º]\s*", "número ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    if len(txt) > max_chars:
        cut = txt[:max_chars]
        last_dot = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        txt = (cut[: last_dot + 1] if last_dot > 600 else cut).strip()
    return txt


@router.post("/api/tts")
def tts_endpoint(req: TTSRequest) -> Response:
    """Synthesize Rioplatense Uruguayan WAV audio via OpenRouter Google TTS."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=503, detail="El audio no está disponible en este momento.")
    cleaned = _clean_text_for_tts(req.text)
    if not cleaned:
        raise HTTPException(status_code=400, detail="No hay texto legible para reproducir.")
    voice = req.voice.strip()
    if voice not in ALLOWED_TTS_VOICES:
        voice = "Charon"

    model = os.environ.get("OPENROUTER_TTS_MODEL", DEFAULT_TTS_MODEL).strip() or DEFAULT_TTS_MODEL
    cache_key = hashlib.sha256(f"{model}|{voice}|{cleaned}".encode()).hexdigest()
    with _TTS_CACHE_LOCK:
        cached = _tts_cache.get(cache_key)
        if cached:
            _tts_cache.move_to_end(cache_key)
            return Response(
                content=cached,
                media_type="audio/wav",
                headers={"Cache-Control": "private, max-age=3600", "X-Audio-Cache": "hit"},
            )

    audio_bytes = _request_tts_wav(api_key, model, voice, cleaned)
    with _TTS_CACHE_LOCK:
        _tts_cache[cache_key] = audio_bytes
        _tts_cache.move_to_end(cache_key)
        while len(_tts_cache) > _TTS_CACHE_MAX:
            _tts_cache.popitem(last=False)

    return Response(
        content=audio_bytes,
        media_type="audio/wav",
        headers={"Cache-Control": "private, max-age=3600", "X-Audio-Cache": "miss"},
    )


def _request_tts_wav(api_key: str, model: str, voice: str, cleaned: str) -> bytes:
    payload = {
        "model": model,
        "input": cleaned,
        "voice": voice,
        "instructions": TTS_UY_INSTRUCTIONS,
        "response_format": "wav",
    }
    request = urllib.request.Request(
        OPENROUTER_TTS_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Uruguay Claro",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as resp:
            audio_bytes: bytes = resp.read()
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
        raise HTTPException(status_code=502, detail=_TTS_ERROR_MSG) from exc
    if not audio_bytes or len(audio_bytes) <= _MIN_WAV_BYTES or audio_bytes[:4] != b"RIFF":
        raise HTTPException(status_code=502, detail=_TTS_ERROR_MSG)
    return audio_bytes


def _norm_topic_text(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value.lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _dict_list(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    return [
        cast("dict[str, object]", item)
        for item in cast("list[object]", value)
        if isinstance(item, dict)
    ]


def _build_weekly_pool(semana: dict[str, object]) -> list[dict[str, str]]:
    pool: list[dict[str, str]] = []
    specs: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...], tuple[str, ...]], ...] = (
        ("leyes", "Ley promulgada", ("titulo", "nombre"), ("url", "url_oficial"), ("resumen",)),
        ("llamados", "Parlamento", ("titulo", "tema"), ("url", "url_fuente"), ("organismo",)),
        (
            "pedidos",
            "Pedido de informes",
            ("tema", "titulo"),
            ("url_oficio", "url_fuente"),
            ("organismo", "autores"),
        ),
        (
            "concursos",
            "Concurso público",
            ("titulo", "puesto"),
            ("url",),
            ("organismo", "puesto"),
        ),
        (
            "compras",
            "Compra estatal",
            ("titulo", "organismo"),
            ("url_oficial",),
            ("organismo", "proveedor"),
        ),
    )
    for key, label, title_keys, url_keys, extra_keys in specs:
        for it in _dict_list(semana.get(key)):
            titulo = next((str(it.get(k) or "").strip() for k in title_keys if it.get(k)), "")
            url = next((str(it.get(k) or "").strip() for k in url_keys if it.get(k)), "")
            fecha = str(it.get("fecha") or it.get("fecha_cierre") or "").strip()
            blob_parts = [str(it.get(k) or "") for k in (*title_keys, *extra_keys)]
            pool.append(
                {
                    "tipo": label,
                    "titulo": titulo,
                    "fecha": fecha,
                    "url": url,
                    "blob": _norm_topic_text(" ".join(blob_parts)),
                }
            )
    diario_raw = semana.get("diario_oficial")
    if isinstance(diario_raw, dict):
        diario = cast("dict[str, object]", diario_raw)
        fecha_ed = str(diario.get("fecha_edicion") or "").strip()
        pdf_url = str(diario.get("url_pdf") or "").strip()
        for it in _dict_list(diario.get("items")):
            titulo = str(it.get("titulo") or it.get("texto") or "").strip()
            pool.append(
                {
                    "tipo": "Diario Oficial",
                    "titulo": titulo,
                    "fecha": fecha_ed,
                    "url": str(it.get("url") or pdf_url).strip(),
                    "blob": _norm_topic_text(
                        f"{it.get('titulo', '')} {it.get('texto', '')} {it.get('seccion', '')}"
                    ),
                }
            )
    return pool


def _append_db_topic_matches(
    conn: sqlite3.Connection,
    terms: list[str],
    matches: list[dict[str, str]],
    seen_titles: set[str],
) -> None:
    like_term = f"%{terms[0]}%"
    queries: tuple[tuple[str, str, tuple[str, str]], ...] = (
        (
            "Compra estatal",
            "SELECT fecha, organismo, titulo AS tit, url_oficial AS url1, '' AS url2 "
            "FROM compras_estatales WHERE lower(titulo) LIKE ? OR lower(organismo) LIKE ? "
            "ORDER BY fecha DESC LIMIT 4",
            ("tit", "organismo"),
        ),
        (
            "Pedido de informes",
            "SELECT fecha, organismo, tema AS tit, url_oficio AS url1, url_fuente AS url2 "
            "FROM parlamento_pedidos WHERE lower(tema) LIKE ? OR lower(organismo) LIKE ? "
            "ORDER BY fecha DESC LIMIT 4",
            ("tit", "organismo"),
        ),
    )
    for tipo, sql, _ in queries:
        try:
            rows = conn.execute(sql, (like_term, like_term)).fetchall()
        except sqlite3.Error:
            continue
        for row in rows:
            tit = str(row["tit"] or row["organismo"] or "").strip()
            tk = tit.lower()[:90]
            blob = _norm_topic_text(f"{row['tit'] or ''} {row['organismo'] or ''}")
            if tit and tk not in seen_titles and all(t in blob for t in terms):
                seen_titles.add(tk)
                matches.append(
                    {
                        "tipo": tipo,
                        "titulo": tit[:140],
                        "fecha": str(row["fecha"] or ""),
                        "url": str(row["url1"] or row["url2"] or ""),
                    }
                )


def _clean_topics(raw_topics: list[str]) -> list[str]:
    clean: list[str] = []
    seen: set[str] = set()
    for raw_t in raw_topics[:6]:
        t = raw_t.strip()[:80]
        tn = _norm_topic_text(t)
        if len(t) >= 2 and tn not in seen:
            seen.add(tn)
            clean.append(t)
    return clean


@router.post("/api/temas/novedades")
def temas_novedades_endpoint(req: TopicsWatchRequest) -> dict[str, object]:
    """Match client-selected watch topics against weekly official activity and local DB."""
    clean_topics = _clean_topics(req.topics)
    if not clean_topics:
        return {"actualizado_en": datetime.now(UTC).isoformat(), "temas": []}

    semana = esta_semana(refresh=False)
    pool = _build_weekly_pool(semana)
    out_temas: list[dict[str, object]] = []
    conn = get_conn(readonly=True)
    try:
        for topic in clean_topics:
            terms = [w for w in re.split(r"\s+", _norm_topic_text(topic)) if len(w) >= 3]
            if not terms:
                terms = [_norm_topic_text(topic)]
            matches: list[dict[str, str]] = []
            seen_titles: set[str] = set()
            for row in pool:
                if not row["titulo"] or not all(term in row["blob"] for term in terms):
                    continue
                tk = row["titulo"].lower()[:90]
                if tk not in seen_titles:
                    seen_titles.add(tk)
                    matches.append(
                        {
                            "tipo": row["tipo"],
                            "titulo": row["titulo"][:140],
                            "fecha": row["fecha"],
                            "url": row["url"],
                        }
                    )
            if len(matches) < 3:
                _append_db_topic_matches(conn, terms, matches, seen_titles)
            out_temas.append({"tema": topic, "total": len(matches), "novedades": matches[:4]})
    finally:
        conn.close()

    return {
        "actualizado_en": semana.get("actualizado_en") or datetime.now(UTC).isoformat(),
        "temas": out_temas,
    }


@router.post("/api/admin/sync")
def admin_sync_endpoint(
    tier: str = Query(default="auto"),
    force: bool = Query(default=False),
    x_sync_token: str | None = Header(default=None),
) -> dict[str, object]:
    """Trigger an authenticated background DB pull from GCS or local updater sync."""
    expected = (
        os.environ.get("ADMIN_SYNC_TOKEN") or os.environ.get("SYNC_ADMIN_TOKEN") or ""
    ).strip()
    if not expected or not hmac.compare_digest(x_sync_token or "", expected):
        raise HTTPException(status_code=403, detail="No autorizado.")

    gcs_bucket = os.environ.get("SYNC_GCS_BUCKET", "").strip()
    gcs_prefix = os.environ.get("SYNC_GCS_PREFIX", "uruguay-claro").strip("/")
    sync_db_url = os.environ.get("SYNC_DB_URL", "").strip()

    if gcs_bucket or sync_db_url:

        def _pull_job() -> None:
            res = pull_db_from_gcs(
                bucket=gcs_bucket,
                prefix=gcs_prefix,
                sync_db_url=sync_db_url or None,
            )
            if res.get("updated"):
                invalidate_all_vector_indexes()

        threading.Thread(target=_pull_job, name="admin-sync-pull", daemon=True).start()
        return {"status": "started", "modo": "pull"}

    resolved_tier = None if tier == "auto" else tier

    def _sync_job() -> None:
        res = run_sync(tier=resolved_tier, force=force)
        if res.get("updated"):
            invalidate_all_vector_indexes()

    threading.Thread(target=_sync_job, name="admin-sync-run", daemon=True).start()
    return {"status": "started", "tier": tier, "force": force}
