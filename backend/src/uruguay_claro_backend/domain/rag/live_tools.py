"""Live civic open-data tools for RAG (CKAN, IMPO, Parlamento, OpenRouter web search)."""

from __future__ import annotations

import csv
import html
import io
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from typing import cast

from uruguay_claro_backend.core.db import clean_html
from uruguay_claro_backend.core.db.legacy.normas import (
    search_cached_catalog,
    search_datasets_hybrid,
)
from uruguay_claro_backend.core.entity_ids import norm_text
from uruguay_claro_backend.domain.rag.schemas import DEFAULT_MODEL, OPENROUTER_URL, USER_AGENT

OFFICIAL_WEB_DOMAINS: tuple[str, ...] = (
    "gub.uy",
    "impo.com.uy",
    "parlamento.gub.uy",
    "bcu.gub.uy",
    "bps.gub.uy",
    "dgi.gub.uy",
    "mef.gub.uy",
    "msp.gub.uy",
    "mtss.gub.uy",
    "comprasestatales.gub.uy",
    "catalogodatos.gub.uy",
    "uruguayconcursa.gub.uy",
    "sucive.gub.uy",
    "ute.com.uy",
    "ose.com.uy",
    "antel.com.uy",
    "ancap.com.uy",
)
LOCAL_PRESS_DOMAINS: tuple[str, ...] = (
    "elpais.com.uy",
    "elobservador.com.uy",
    "montevideo.com.uy",
    "ladiaria.com.uy",
    "busqueda.com.uy",
    "subrayado.com.uy",
    "teledoce.com",
    "telenoche.com.uy",
)
_UY_HINT_TERMS = ("uruguay", "uy ", "montevideo", "bps", "dgi", "bcu", "impo", "arce", "jutep")
_WEB_SEARCH_TTL = 1800.0
_WEB_SEARCH_MAX_ENTRIES = 64
_web_lock = threading.Lock()
_web_cache: OrderedDict[tuple[str, str, int], tuple[float, dict[str, object]]] = OrderedDict()

_impo_lock = threading.Lock()
_impo_cache: OrderedDict[str, dict[str, object]] = OrderedDict()
_IMPO_CACHE_MAX = 16


def is_allowed_official_url(url: str) -> bool:
    """Validate that a URL is HTTPS and targets an official Uruguayan domain."""
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    return host == "gub.uy" or host.endswith((".gub.uy", ".impo.com.uy"))


def _classify_web_url(url: str) -> tuple[str, str, str]:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if (
        host == "gub.uy"
        or host.endswith(".gub.uy")
        or any(host == d or host.endswith("." + d) for d in OFFICIAL_WEB_DOMAINS if d != "gub.uy")
    ):
        return ("web_oficial", "Sitio oficial", host or "sitio oficial")
    if any(host == d or host.endswith("." + d) for d in LOCAL_PRESS_DOMAINS):
        return ("prensa", "Prensa local", host or "prensa local")
    return ("web", "Web", host or "web")


def _http_get_text(url: str, *, timeout: float = 12.0, encoding: str = "utf-8") -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return cast("bytes", resp.read()).decode(encoding, "replace")


def _map_ckan_package(p: dict[str, object]) -> dict[str, object]:
    name = str(p.get("name") or "")
    org_raw = p.get("organization")
    org = (
        str(cast("dict[str, object]", org_raw).get("title") or "")
        if isinstance(org_raw, dict)
        else ""
    )
    resources_raw = p.get("resources")
    resources = (
        [
            cast("dict[str, object]", r)
            for r in cast("list[object]", resources_raw)
            if isinstance(r, dict)
        ]
        if isinstance(resources_raw, list)
        else []
    )
    groups_raw = p.get("groups")
    groups = sorted(
        {
            str(cast("dict[str, object]", g).get("name") or "")
            for g in (cast("list[object]", groups_raw) if isinstance(groups_raw, list) else [])
            if isinstance(g, dict) and cast("dict[str, object]", g).get("name")
        }
    )
    fmts = sorted({str(r.get("format") or "").upper() for r in resources if r.get("format")})
    notes = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(p.get("notes") or ""))).strip()
    res_list = [
        {
            "id": str(r.get("id") or ""),
            "name": str(r.get("name") or r.get("description") or "Recurso"),
            "format": str(r.get("format") or "").upper(),
            "url": str(r.get("url") or ""),
            "datastore_active": bool(r.get("datastore_active")),
        }
        for r in resources[:8]
        if r.get("url") or r.get("datastore_active")
    ]
    return {
        "id": str(p.get("id") or name),
        "name": name,
        "title": str(p.get("title") or name),
        "organization": org,
        "notes": notes[:420],
        "metadata_modified": str(p.get("metadata_modified") or "")[:10],
        "formats": fmts,
        "groups": groups,
        "url": f"https://catalogodatos.gub.uy/dataset/{name}",
        "resources": res_list,
        "source": "en_vivo",
    }


def _fetch_ckan_live_items(
    q_clean: str, *, solo_transparencia: bool, lim: int
) -> tuple[list[dict[str, object]], int]:
    params: dict[str, str] = {
        "rows": str(lim),
        "sort": "metadata_modified desc" if not q_clean else "score desc, metadata_modified desc",
    }
    if q_clean:
        params["q"] = q_clean
    if solo_transparencia:
        params["fq"] = "groups:transparencia"
    url = "https://catalogodatos.gub.uy/api/3/action/package_search?" + urllib.parse.urlencode(
        params
    )
    try:
        payload_raw = cast("object", json.loads(_http_get_text(url, timeout=10.0)))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return [], 0
    payload = cast("dict[str, object]", payload_raw) if isinstance(payload_raw, dict) else {}
    res_raw = payload.get("result")
    res_obj = cast("dict[str, object]", res_raw) if isinstance(res_raw, dict) else {}
    raw_count = res_obj.get("count")
    live_total = int(raw_count) if isinstance(raw_count, (int, float)) else 0
    pkgs_raw = res_obj.get("results")
    if not isinstance(pkgs_raw, list):
        return [], live_total
    return (
        [
            _map_ckan_package(cast("dict[str, object]", p))
            for p in cast("list[object]", pkgs_raw)
            if isinstance(p, dict)
        ],
        live_total,
    )


def _fetch_ckan_local_items(
    conn: sqlite3.Connection,
    q_clean: str,
    *,
    solo_transparencia: bool,
    lim: int,
    has_live: bool,
) -> list[dict[str, object]]:
    if q_clean:
        try:
            return search_datasets_hybrid(
                conn, query=q_clean, solo_transparencia=solo_transparencia, limit=lim
            )
        except sqlite3.OperationalError:
            return search_cached_catalog(
                conn, query=q_clean, solo_transparencia=solo_transparencia, limit=lim
            )
    if not has_live:
        return search_cached_catalog(
            conn, query="", solo_transparencia=solo_transparencia, limit=lim
        )
    return []


def search_ckan_live(
    conn: sqlite3.Connection,
    query: str = "",
    *,
    solo_transparencia: bool = False,
    limit: int = 8,
) -> tuple[list[dict[str, object]], int, str]:
    """Combine live CKAN API search with local hybrid catalog index."""
    lim = max(1, min(int(limit or 8), 30))
    q_clean = query.strip()
    live_items, live_total = _fetch_ckan_live_items(
        q_clean, solo_transparencia=solo_transparencia, lim=lim
    )
    local_items = _fetch_ckan_local_items(
        conn, q_clean, solo_transparencia=solo_transparencia, lim=lim, has_live=bool(live_items)
    )
    if live_items and not local_items:
        return live_items[:lim], live_total, "en_vivo"
    if local_items and not live_items:
        return local_items[:lim], len(local_items), "indice_local"

    merged: list[dict[str, object]] = []
    seen_names: set[str] = set()
    live_by_name = {str(it["name"]): it for it in live_items}
    for i in range(max(len(live_items), len(local_items))):
        for src_list in (live_items, local_items):
            if i >= len(src_list) or len(merged) >= lim:
                continue
            cand = src_list[i]
            cname = str(cand.get("name") or "")
            if cname not in seen_names:
                seen_names.add(cname)
                merged.append(live_by_name.get(cname, cand))
    return merged[:lim], max(live_total, len(merged)), ("en_vivo" if live_items else "indice_local")


def _query_datastore(
    rid: str, q_stripped: str, clean_filters: dict[str, str], lim: int, nota_filtro: str
) -> dict[str, object]:
    params: dict[str, str] = {"resource_id": rid, "limit": str(lim)}
    if q_stripped:
        params["q"] = q_stripped
    if clean_filters:
        params["filters"] = json.dumps(clean_filters, ensure_ascii=False)
    api_url = (
        "https://catalogodatos.gub.uy/api/3/action/datastore_search?"
        + urllib.parse.urlencode(params)
    )
    raw_ds = _http_get_text(api_url, timeout=12.0)
    if not raw_ds.lstrip().startswith("{"):
        return {"error": "El registro oficial no respondió datos consultables en este momento."}
    payload = cast("dict[str, object]", json.loads(raw_ds))
    if not payload.get("success"):
        return {"error": "El recurso no tiene consulta de filas disponible."}
    res_raw = payload.get("result")
    res = cast("dict[str, object]", res_raw) if isinstance(res_raw, dict) else {}
    fields_raw = res.get("fields")
    fields = [
        str(cast("dict[str, object]", f).get("id"))
        for f in (cast("list[object]", fields_raw) if isinstance(fields_raw, list) else [])
        if isinstance(f, dict)
        and cast("dict[str, object]", f).get("id")
        and cast("dict[str, object]", f).get("id") != "_id"
    ]
    records_raw = res.get("records")
    records = (
        [
            cast("dict[str, object]", r)
            for r in cast("list[object]", records_raw)
            if isinstance(r, dict)
        ]
        if isinstance(records_raw, list)
        else []
    )
    clean_rows = [
        {
            k: str(rec[k])[:180]
            for k in fields[:16]
            if rec.get(k) is not None and str(rec[k]).strip()
        }
        for rec in records
    ]
    raw_total_val = res.get("total")
    raw_total = int(raw_total_val) if isinstance(raw_total_val, (int, float)) else len(records)
    filtrado = bool(q_stripped or clean_filters)
    out: dict[str, object] = {
        "modo": "datastore",
        "es_total_filtrado": filtrado,
        "campos": fields[:24],
        "filas": clean_rows,
        "url_oficial": f"https://catalogodatos.gub.uy/datastore/dump/{urllib.parse.quote(rid)}",
    }
    if filtrado:
        out["total_coincidencias_filtro"] = raw_total
        out["nota_total"] = nota_filtro
    else:
        out["total_registros"] = raw_total
    return out


def _parse_json_file(
    text: str, direct_url: str, q_norm: str, lim: int, nota_filtro: str
) -> dict[str, object]:
    obj = cast("object", json.loads(text))
    rows_raw: list[object]
    if isinstance(obj, list):
        rows_raw = cast("list[object]", obj)
    elif isinstance(obj, dict):
        d = cast("dict[str, object]", obj)
        inner = d.get("data") or d.get("results")
        rows_raw = cast("list[object]", inner) if isinstance(inner, list) else [d]
    else:
        rows_raw = []
    matched: list[dict[str, str]] = []
    for item in rows_raw:
        if not isinstance(item, dict):
            continue
        item_d = cast("dict[str, object]", item)
        if q_norm and q_norm not in norm_text(json.dumps(item_d, ensure_ascii=False)):
            continue
        matched.append({str(k): str(v)[:180] for k, v in list(item_d.items())[:16]})
    out_j: dict[str, object] = {
        "modo": "archivo_json",
        "es_total_filtrado": bool(q_norm),
        "total_registros": len(rows_raw),
        "campos": list(matched[0].keys()) if matched else [],
        "filas": matched[:lim],
        "url_oficial": direct_url,
    }
    if q_norm:
        out_j["total_coincidencias_filtro"] = len(matched)
        out_j["nota_total"] = nota_filtro
    return out_j


def _parse_downloaded_file(
    text: str, direct_url: str, q_stripped: str, lim: int, nota_filtro: str
) -> dict[str, object]:
    q_norm = norm_text(q_stripped)
    if text.lstrip().startswith(("[", "{")):
        return _parse_json_file(text, direct_url, q_norm, lim, nota_filtro)

    first_line = text.splitlines()[0] if text.splitlines() else ""
    delim = (
        ";"
        if first_line.count(";") > first_line.count(",")
        else ("\t" if first_line.count("\t") > first_line.count(",") else ",")
    )
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    fields = [str(f).strip() for f in (reader.fieldnames or []) if f]
    total_count = 0
    matched_count = 0
    matched_rows: list[dict[str, str]] = []
    for row in reader:
        total_count += 1
        if q_norm and q_norm not in norm_text(" ".join(str(v or "") for v in row.values())):
            continue
        matched_count += 1
        if len(matched_rows) < lim:
            matched_rows.append({k: str(row.get(k) or "")[:180] for k in fields[:16] if row.get(k)})
        if total_count >= 50000:
            break
    out_c: dict[str, object] = {
        "modo": "archivo_csv",
        "es_total_filtrado": bool(q_norm),
        "total_registros": total_count,
        "campos": fields[:24],
        "filas": matched_rows,
        "url_oficial": direct_url,
    }
    if q_norm:
        out_c["total_coincidencias_filtro"] = matched_count
        out_c["nota_total"] = nota_filtro
    return out_c


def _download_official_bytes(
    direct_url: str, max_bytes: int = 2 * 1024 * 1024
) -> tuple[bytes | None, str]:
    req = urllib.request.Request(direct_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > max_bytes:
                return None, "El archivo supera el límite de 2 MB para lectura directa."
            raw = cast("bytes", resp.read(max_bytes + 1))
            if len(raw) > max_bytes:
                return None, "El archivo supera el límite de 2 MB para lectura directa."
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, f"No se pudo descargar el archivo oficial: {exc}"
    return raw, ""


def query_ckan_resource_live(
    resource_id: str = "",
    url: str = "",
    q: str = "",
    filters: dict[str, object] | None = None,
    limit: int = 8,
) -> dict[str, object]:
    """Query rows from a CKAN DataStore resource or safely read a small official CSV/JSON."""
    lim = max(1, min(int(limit or 8), 20))
    rid = resource_id.strip()
    q_stripped = q.strip()
    clean_filters = (
        {str(k): str(v) for k, v in filters.items() if k and v is not None} if filters else {}
    )
    nota_filtro = (
        "Este número corresponde solo a las filas que coinciden con el filtro/búsqueda, "
        "NO al total general del padrón."
    )
    if rid:
        try:
            return _query_datastore(rid, q_stripped, clean_filters, lim, nota_filtro)
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            if not url:
                return {"error": f"No se pudo consultar el registro en vivo: {exc}"}

    direct_url = url.strip()
    if not direct_url:
        return {"error": "Se requiere resource_id o una URL oficial."}
    if not is_allowed_official_url(direct_url):
        return {"error": "Solo se permiten URLs oficiales https://*.gub.uy."}

    raw, err = _download_official_bytes(direct_url)
    if raw is None:
        return {"error": err}
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", "replace")
    try:
        return _parse_downloaded_file(text, direct_url, q_stripped, lim, nota_filtro)
    except (json.JSONDecodeError, csv.Error) as exc:
        return {"error": f"No se pudo interpretar el archivo oficial: {exc}"}


def _parse_web_annotations(payload: dict[str, object], lim: int) -> list[dict[str, object]]:
    choices_raw = payload.get("choices")
    first = (
        cast("dict[str, object]", cast("list[object]", choices_raw)[0])
        if isinstance(choices_raw, list) and choices_raw
        else {}
    )
    msg_raw = first.get("message")
    msg = cast("dict[str, object]", msg_raw) if isinstance(msg_raw, dict) else {}
    anns_raw = msg.get("annotations")
    anns = cast("list[object]", anns_raw) if isinstance(anns_raw, list) else []

    items: list[dict[str, object]] = []
    seen_urls: set[str] = set()
    for ann_obj in anns:
        if not isinstance(ann_obj, dict):
            continue
        uc_raw = cast("dict[str, object]", ann_obj).get("url_citation")
        uc = cast("dict[str, object]", uc_raw) if isinstance(uc_raw, dict) else {}
        url = str(uc.get("url") or "").strip()
        if not url.startswith(("https://", "http://")) or url in seen_urls:
            continue
        seen_urls.add(url)
        tipo, etiqueta, dominio = _classify_web_url(url)
        items.append(
            {
                "titulo": re.sub(r"\s+", " ", str(uc.get("title") or dominio)).strip()[:180],
                "url": url,
                "dominio": dominio,
                "tipo": tipo,
                "etiqueta": etiqueta,
                "extracto": re.sub(r"\s+", " ", str(uc.get("content") or "")).strip()[:1400],
            }
        )
        if len(items) >= lim:
            break
    return items


def search_web_perplexity(
    query: str,
    enfoque: str = "mixto",
    max_results: int = 5,
) -> dict[str, object]:
    """Search the web via OpenRouter's Perplexity engine with 30-min LRU cache."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        return {"error": "La búsqueda web no está disponible en este momento."}
    q_clean = query.strip()
    if not q_clean:
        return {"error": "Se requiere una consulta de búsqueda."}
    enf = (
        enfoque.strip().lower()
        if enfoque.strip().lower() in ("mixto", "oficial", "prensa")
        else "mixto"
    )
    lim = max(3, min(int(max_results or 5), 6))
    search_q = (
        q_clean
        if any(t in norm_text(q_clean) + " " for t in _UY_HINT_TERMS)
        else f"{q_clean} Uruguay"
    )
    cache_key = (norm_text(search_q), enf, lim)
    now = time.time()
    with _web_lock:
        cached = _web_cache.get(cache_key)
        if cached and (now - cached[0]) < _WEB_SEARCH_TTL:
            _web_cache.move_to_end(cache_key)
            base = cached[1]
            return {
                "query": base["query"],
                "enfoque": base["enfoque"],
                "resultados": [
                    dict(cast("dict[str, object]", it))
                    for it in cast("list[object]", base["resultados"])
                ],
                "desde_cache": True,
            }

    plugin: dict[str, object] = {"id": "web", "engine": "perplexity", "max_results": lim}
    if enf == "oficial":
        plugin["include_domains"] = list(OFFICIAL_WEB_DOMAINS)
    elif enf == "prensa":
        plugin["include_domains"] = list(LOCAL_PRESS_DOMAINS)
    body = {
        "model": DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": "Respondé solo OK."},
            {"role": "user", "content": search_q},
        ],
        "plugins": [plugin],
        "max_tokens": 16,
        "temperature": 0.0,
    }
    req = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://uruguay-claro.local",
            "X-Title": "Uruguay Claro",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload = cast(
                "dict[str, object]",
                json.loads(cast("bytes", resp.read()).decode("utf-8", "replace")),
            )
    except urllib.error.HTTPError as exc:
        return {"error": f"No se pudo completar la búsqueda web ({exc.code})."}
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {"error": f"No se pudo completar la búsqueda web: {exc}"}

    items = _parse_web_annotations(payload, lim)
    with _web_lock:
        _web_cache[cache_key] = (now, {"query": search_q, "enfoque": enf, "resultados": items})
        _web_cache.move_to_end(cache_key)
        while len(_web_cache) > _WEB_SEARCH_MAX_ENTRIES:
            _web_cache.popitem(last=False)
    return {"query": search_q, "enfoque": enf, "resultados": [dict(it) for it in items]}


def _load_impo_norma(
    cache_key: str, tipo_clean: str, nro_clean: str, anio_clean: str
) -> dict[str, object]:
    with _impo_lock:
        cached = _impo_cache.get(cache_key)
        if cached is not None:
            _impo_cache.move_to_end(cache_key)
            return cached
    url_oficial = f"https://www.impo.com.uy/bases/{cache_key}"
    try:
        raw = _http_get_text(f"{url_oficial}?json=true", timeout=15.0, encoding="latin-1")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {"error": f"No se encontró la norma {cache_key} en IMPO."}
        return {"error": f"Error HTTP {exc.code} al consultar IMPO."}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"error": f"No se pudo consultar IMPO en vivo: {exc}"}
    if not raw.lstrip().startswith("{"):
        return {"error": "El texto completo de esta norma no está disponible en IMPO."}
    data = cast("dict[str, object]", json.loads(raw, strict=False))
    raw_arts = data.get("articulos")
    arts_out: list[dict[str, str]] = []
    for art_obj in cast("list[object]", raw_arts) if isinstance(raw_arts, list) else []:
        if not isinstance(art_obj, dict):
            continue
        art = cast("dict[str, object]", art_obj)
        nro_art = str(art.get("nroArticulo") or "").strip()
        texto_art = clean_html(str(art.get("textoArticulo") or ""))
        if not texto_art:
            continue
        arts_out.append(
            {
                "nro_articulo": nro_art,
                "titulo_articulo": clean_html(
                    str(art.get("tituloArticulo") or f"Artículo {nro_art}")
                ),
                "texto": texto_art,
                "url_oficial": f"{url_oficial}/{nro_art}" if nro_art else url_oficial,
            }
        )
    parsed: dict[str, object] = {
        "tipo": tipo_clean,
        "tipo_norma": str(data.get("tipoNorma") or tipo_clean.title()).strip(),
        "nro_norma": str(data.get("nroNorma") or nro_clean).strip(),
        "anio_norma": int(str(data.get("anioNorma") or anio_clean)),
        "nombre_norma": clean_html(
            str(data.get("nombreNorma") or f"{tipo_clean} {nro_clean}/{anio_clean}")
        ),
        "fecha_promulgacion": str(data.get("fechaPromulgacion") or "").strip(),
        "fecha_publicacion": str(data.get("fechaPublicacion") or "").strip(),
        "url_oficial": url_oficial,
        "total_articulos": len(arts_out),
        "articulos_all": arts_out,
    }
    with _impo_lock:
        _impo_cache[cache_key] = parsed
        _impo_cache.move_to_end(cache_key)
        while len(_impo_cache) > _IMPO_CACHE_MAX:
            _impo_cache.popitem(last=False)
    return parsed


def fetch_impo_norma_live(
    tipo: str = "leyes",
    nro: str = "",
    anio: int | str | None = None,
    *,
    articulo: str = "",
    query: str = "",
) -> dict[str, object]:
    """Fetch any Uruguayan norm live from IMPO ``?json=true`` with 16-entry LRU cache."""
    max_articles = 6
    tipo_clean = tipo.strip().lower().strip("/")
    if tipo_clean not in ("leyes", "decretos", "decretos-ley"):
        tipo_clean = "leyes"
    nro_clean = "".join(ch for ch in str(nro or "") if ch.isdigit())
    anio_clean = "".join(ch for ch in str(anio or "") if ch.isdigit())
    if not nro_clean or len(anio_clean) != 4:
        return {"error": "Indicá número de norma y año de 4 dígitos (ej. nro='19670', anio=2018)."}
    parsed = _load_impo_norma(
        f"{tipo_clean}/{nro_clean}-{anio_clean}", tipo_clean, nro_clean, anio_clean
    )
    if parsed.get("error"):
        return parsed

    all_arts = cast("list[dict[str, str]]", parsed["articulos_all"])
    art_clean = "".join(ch for ch in articulo if ch.isdigit())
    selected: list[dict[str, str]] = []
    if art_clean:
        selected = [
            a
            for a in all_arts
            if a["nro_articulo"] == art_clean or a["nro_articulo"].startswith(f"{art_clean}.")
        ]
    elif query.strip():
        q_tokens = re.findall(r"[a-z0-9]{3,}", norm_text(query))
        scored = [
            (sum(1 for t in q_tokens if t in norm_text(f"{a['titulo_articulo']} {a['texto']}")), a)
            for a in all_arts
        ]
        selected = [a for sc, a in sorted(scored, key=lambda p: p[0], reverse=True) if sc > 0][
            :max_articles
        ]
    if not selected:
        selected = all_arts[:max_articles]
    return {
        **{k: v for k, v in parsed.items() if k != "articulos_all"},
        "articulos": [{**a, "texto": a["texto"][:2600]} for a in selected],
    }


def _parse_parlamento_articles(page_html: str, base_url: str, limit: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for art in re.findall(r"<article[^>]*>(.*?)</article>", page_html, re.DOTALL)[:limit]:
        m_href = re.search(r'href="([^"]+)"', art)
        href = html.unescape(m_href.group(1)) if m_href else ""
        full_url = (
            f"https://parlamento.gub.uy{href}" if href.startswith("/") else (href or base_url)
        )
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", art))).strip()
        if txt:
            out.append((full_url, txt))
    return out


def search_parlamento_proyectos_live(
    query: str = "", asunto: str = "", camara: str = "All", limit: int = 8
) -> list[dict[str, str]]:
    """Query live Parlamento proyectos-ingresados view."""
    lim = max(1, min(int(limit or 8), 20))
    cam_map = {
        "all": "All",
        "1": "1",
        "asamblea": "1",
        "2": "2",
        "senado": "2",
        "senadores": "2",
        "3": "3",
        "diputados": "3",
        "representantes": "3",
    }
    params: dict[str, str] = {"field_camara_target_id": cam_map.get(camara.strip().lower(), "All")}
    if query.strip():
        params["title"] = query.strip()
    if asunto.strip():
        params["field_com_id_sip_value"] = asunto.strip()
    url = (
        "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/proyectos-ingresados?"
        + urllib.parse.urlencode(params)
    )
    try:
        page_html = _http_get_text(url, timeout=12.0)
    except (urllib.error.URLError, TimeoutError, OSError):
        return []
    results: list[dict[str, str]] = []
    for full_url, txt in _parse_parlamento_articles(page_html, url, lim):
        m_tipo = re.match(r"(PROYECTO DE [A-ZÁÉÍÓÚÑ\s]+?)\s+Ingreso", txt, re.IGNORECASE)
        m_fecha = re.search(r"Ingreso(?: a [A-Z]+)?:\s*(\d{2}/\d{2}/\d{4})", txt)
        m_asunto = re.search(r"Asunto N°\s*(\d+)", txt)
        m_carp = re.search(r"Carpetas?:\s*(.+?)(?=\s*Última actuación:|$)", txt)
        m_ult = re.search(r"Última actuación:\s*(.+?)(?=\s*Cuerpo:|$)", txt)
        m_cuerpo = re.search(r"Cuerpo:\s*(.+)$", txt)
        titulo = (
            re.split(
                r"\s*(?:Carpetas?:|Última actuación:|Cuerpo:)", txt[m_asunto.end() :], maxsplit=1
            )[0].strip()
            if m_asunto
            else txt
        )
        results.append(
            {
                "tipo_proyecto": m_tipo.group(1).strip() if m_tipo else "PROYECTO",
                "asunto_nro": m_asunto.group(1) if m_asunto else "",
                "fecha_ingreso": m_fecha.group(1) if m_fecha else "",
                "titulo": titulo[:320],
                "carpetas": m_carp.group(1).strip() if m_carp else "",
                "ultima_actuacion": m_ult.group(1).strip() if m_ult else "",
                "cuerpo": m_cuerpo.group(1).strip() if m_cuerpo else "",
                "url": full_url,
            }
        )
    return results


def _parse_promulgada_row(tr: str, seen: set[str]) -> dict[str, object] | None:
    tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.DOTALL)
    if len(tds) < 4:
        return None
    fecha = html.unescape(re.sub(r"<[^>]+>", "", tds[0])).strip()
    nro_ley = "".join(ch for ch in html.unescape(re.sub(r"<[^>]+>", "", tds[1])) if ch.isdigit())
    if not nro_ley or nro_ley in seen:
        return None
    seen.add(nro_ley)
    m_impo = re.search(r'href="([^"]*impo\.com\.uy[^"]*)"', tr)
    url_impo = html.unescape(m_impo.group(1)) if m_impo else ""
    raw_t3 = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", tds[3]))).strip()
    if raw_t3.upper() == "IMPO" and len(tds) >= 5:
        titulo = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", tds[4]))).strip()
        asunto_nro = (
            "".join(ch for ch in html.unescape(re.sub(r"<[^>]+>", "", tds[5])) if ch.isdigit())
            if len(tds) > 5
            else ""
        )
    else:
        titulo = raw_t3
        asunto_nro = (
            "".join(ch for ch in html.unescape(re.sub(r"<[^>]+>", "", tds[4])) if ch.isdigit())
            if len(tds) > 4
            else ""
        )
    m_yr = re.search(r"(\d{4})", fecha)
    if not url_impo and m_yr:
        url_impo = f"https://www.impo.com.uy/bases/leyes/{nro_ley}-{m_yr.group(1)}"
    return {
        "fecha": fecha,
        "nro_ley": nro_ley,
        "anio": int(m_yr.group(1)) if m_yr else None,
        "titulo": titulo[:360],
        "asunto_nro": asunto_nro,
        "url_impo": url_impo,
        "url": "https://parlamento.gub.uy/actividad-parlamentaria/documentos/leyes-promulgadas",
    }


def search_parlamento_leyes_promulgadas_live(
    query: str = "", asunto: str = "", limit: int = 12, max_pages: int = 3
) -> list[dict[str, object]]:
    """Parse recent promulgated laws from parlamento.gub.uy."""
    lim = max(1, min(int(limit or 12), 30))
    q_tokens = re.findall(r"[a-z0-9]{2,}", norm_text(query))
    asunto_clean = "".join(ch for ch in asunto if ch.isdigit())
    found: list[dict[str, object]] = []
    seen: set[str] = set()
    for page in range(max_pages):
        url = f"https://parlamento.gub.uy/actividad-parlamentaria/documentos/leyes-promulgadas?page={page}"
        try:
            page_html = _http_get_text(url, timeout=12.0)
        except (urllib.error.URLError, TimeoutError, OSError):
            break
        for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page_html, re.DOTALL)[1:]:
            row = _parse_promulgada_row(tr, seen)
            if row is None:
                continue
            if asunto_clean and asunto_clean not in (row["asunto_nro"], row["nro_ley"]):
                continue
            if q_tokens and not any(
                t in norm_text(f"{row['nro_ley']} {row['titulo']}") for t in q_tokens
            ):
                continue
            found.append(row)
            if len(found) >= lim:
                return found
    return found


def search_parlamento_pedidos_live(
    query: str = "", camara: str = "All", limit: int = 10
) -> list[dict[str, str]]:
    """Query live Parlamento pedidos-de-informe."""
    lim = max(1, min(int(limit or 10), 20))
    cam_map = {
        "all": "All",
        "senado": "2",
        "senadores": "2",
        "diputados": "3",
        "representantes": "3",
        "2": "2",
        "3": "3",
    }
    params: dict[str, str] = {"field_camara_target_id": cam_map.get(camara.strip().lower(), "All")}
    if query.strip():
        params["title"] = query.strip()
    url = (
        "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/pedidos-de-informe?"
        + urllib.parse.urlencode(params)
    )
    try:
        page_html = _http_get_text(url, timeout=12.0)
    except (urllib.error.URLError, TimeoutError, OSError):
        return []
    results: list[dict[str, str]] = []
    for full_url, txt in _parse_parlamento_articles(page_html, url, lim):
        m_asunto = re.search(r"Asunto N°\s*(\d+)", txt)
        m_org = re.search(r"Organismo:\s*(.+?)(?=\s*Fecha:|$)", txt)
        m_fecha = re.search(r"Fecha:\s*([\d/-]+)", txt)
        m_ini = re.search(r"Iniciante:\s*(.+?)(?=\s*Organismo y Últ|$)", txt)
        titulo = (
            re.split(r"\s*Organismo:", txt[m_asunto.end() :], maxsplit=1)[0].strip()
            if m_asunto
            else txt
        )
        results.append(
            {
                "asunto_nro": m_asunto.group(1) if m_asunto else "",
                "fecha": m_fecha.group(1).strip() if m_fecha else "",
                "organismo": m_org.group(1).strip() if m_org else "",
                "iniciante": m_ini.group(1).strip() if m_ini else "",
                "titulo": titulo[:340],
                "url": full_url,
            }
        )
    return results


def search_parlamento_llamados_live(
    query: str = "", camara: str = "All", limit: int = 10
) -> list[dict[str, str]]:
    """Query live Parlamento llamados-a-sala (interpelaciones)."""
    lim = max(1, min(int(limit or 10), 20))
    cam_map = {
        "all": "All",
        "senado": "2",
        "senadores": "2",
        "diputados": "3",
        "representantes": "3",
        "asamblea": "1",
        "1": "1",
        "2": "2",
        "3": "3",
    }
    params: dict[str, str] = {"field_camara_target_id": cam_map.get(camara.strip().lower(), "All")}
    if query.strip():
        params["title"] = query.strip()
    url = (
        "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/llamados-a-sala?"
        + urllib.parse.urlencode(params)
    )
    try:
        page_html = _http_get_text(url, timeout=12.0)
    except (urllib.error.URLError, TimeoutError, OSError):
        return []
    results: list[dict[str, str]] = []
    for full_url, txt in _parse_parlamento_articles(page_html, url, lim):
        m_fecha = re.search(r"Ingreso(?: a [A-Z]+)?:\s*([\d/-]+)", txt)
        m_asunto = re.search(r"Asunto N°\s*(\d+)", txt)
        m_cuerpo = re.search(r"Cuerpo:\s*(.+)$", txt)
        titulo = (
            re.split(
                r"\s*(?:Carpetas?:|Última actuación:|Cuerpo:)", txt[m_asunto.end() :], maxsplit=1
            )[0].strip()
            if m_asunto
            else txt
        )
        results.append(
            {
                "asunto_nro": m_asunto.group(1) if m_asunto else "",
                "fecha": m_fecha.group(1).strip() if m_fecha else "",
                "cuerpo": m_cuerpo.group(1).strip() if m_cuerpo else "",
                "titulo": titulo[:360],
                "url": full_url,
            }
        )
    return results
