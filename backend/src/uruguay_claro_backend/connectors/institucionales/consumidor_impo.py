"""Live Defensa del Consumidor (SIPC 2026 + MEF) and IMPO norm JSON connectors."""

from __future__ import annotations

import re
import urllib.error
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from uruguay_claro_backend.connectors.institucionales.common import (
    CACHE,
    GUB_UY_BASE,
    IMPO_BASE,
    SIPC_ESTABLECIMIENTOS_RESOURCE_ID,
    SIPC_PRODUCTOS_RESOURCE_ID,
    TTL_6H,
    TTL_30M,
    ckan_search,
    clean_html_text,
    extract_main_html,
    http_get,
    http_json,
    norm_plain,
    parse_int_safe,
    tokenize,
)

_MEF_NOTICIAS_URL = "https://www.gub.uy/ministerio-economia-finanzas/comunicacion/noticias"
_MEF_LINK_RE = re.compile(
    r'href=["\'](/ministerio-economia-finanzas/comunicacion/noticias/[^"\']+)["\'][^>]*>(.*?)</a>',
    flags=re.IGNORECASE | re.DOTALL,
)
_IMPO_REF_RE = re.compile(r"/bases/(leyes|decretos|codigos|constitucion)/(\d+)-(\d+)", flags=re.I)
_ART_PREFIX_RE = re.compile(r"^(art(?:iculo|\.)?\s*)")
_ART_CLEAN_RE = re.compile(r"[°º.\s]+")
_IMPO_TIPO_MAP = {
    "ley": "leyes",
    "leyes": "leyes",
    "decreto": "decretos",
    "decretos": "decretos",
    "codigo": "codigos",
    "codigos": "codigos",
    "constitucion": "constitucion",
}


def _fetch_sipc_productos(q_clean: str, lim: int) -> tuple[list[dict[str, str]], int, str]:
    try:
        st, data = ckan_search(SIPC_PRODUCTOS_RESOURCE_ID, query=q_clean, limit=lim)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return [], 0, f"No se pudo consultar SIPC Productos: {exc}"
    if st != 200 or not data.get("success"):
        return [], 0, f"SIPC Productos no respondió (HTTP {st})."

    res_raw = data.get("result")
    res_obj = cast("dict[str, object]", res_raw) if isinstance(res_raw, dict) else {}
    total_productos = parse_int_safe(res_obj.get("total"))
    recs_raw = res_obj.get("records")
    if not isinstance(recs_raw, list):
        return [], total_productos, ""
    productos = [
        {
            "id_producto": str(rec.get("id.producto") or rec.get("_id") or "").strip(),
            "producto": str(rec.get("producto") or "").strip(),
            "marca": str(rec.get("marca") or "").strip(),
            "especificacion": str(rec.get("especificacion") or "").strip(),
            "nombre": str(rec.get("nombre") or "").strip(),
        }
        for rec_obj in cast("list[object]", recs_raw)[:lim]
        if isinstance(rec_obj, dict)
        for rec in (cast("dict[str, object]", rec_obj),)
    ]
    return productos, total_productos, ""


def _fetch_sipc_establecimientos_total() -> int:
    est_ck = ("sipc_2026_estab_total",)
    cached_est = CACHE.get(est_ck, TTL_6H)
    if isinstance(cached_est, int) and cached_est > 0:
        return cached_est
    try:
        st_e, data_e = ckan_search(SIPC_ESTABLECIMIENTOS_RESOURCE_ID, limit=1, timeout=10.0)
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0
    if st_e != 200 or not data_e.get("success"):
        return 0
    res_e = data_e.get("result")
    total_est = (
        parse_int_safe(cast("dict[str, object]", res_e).get("total"))
        if isinstance(res_e, dict)
        else 0
    )
    if total_est > 0:
        CACHE.set(est_ck, total_est)
    return total_est


def _fetch_sipc_data(q_clean: str, lim: int) -> dict[str, object]:
    ck = ("sipc_2026", norm_plain(q_clean), lim)
    cached = CACHE.get(ck, TTL_6H)
    if isinstance(cached, dict):
        return cast("dict[str, object]", cached)

    productos, total_productos, sipc_err = _fetch_sipc_productos(q_clean, lim)
    sipc_data: dict[str, object] = {
        "productos": productos,
        "total_productos_encontrados": total_productos,
        "total_establecimientos_sipc": _fetch_sipc_establecimientos_total(),
        "resource_productos": SIPC_PRODUCTOS_RESOURCE_ID,
        "resource_establecimientos": SIPC_ESTABLECIMIENTOS_RESOURCE_ID,
    }
    if sipc_err:
        sipc_data["error"] = sipc_err
    else:
        CACHE.set(ck, sipc_data)
    return sipc_data


def _fetch_mef_noticias(q_clean: str, lim: int) -> tuple[list[dict[str, str]], str]:
    news_q = q_clean or "consumidor"
    ck = ("mef_noticias_consumidor", norm_plain(news_q), lim)
    cached = CACHE.get(ck, TTL_30M)
    if isinstance(cached, list):
        return cast("list[dict[str, str]]", cached), ""
    url = f"{_MEF_NOTICIAS_URL}?search_api_fulltext={urllib.parse.quote_plus(news_q)}"
    try:
        st, body, _ = http_get(url, timeout=12.0)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return [], f"No se pudo consultar noticias del MEF: {exc}"
    if st != 200:
        return [], f"MEF noticias no respondió correctamente (HTTP {st})."

    noticias: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for href, raw_t in _MEF_LINK_RE.findall(extract_main_html(body)):
        clean_href = href.split("#", 1)[0].rstrip("/")
        if clean_href.endswith("/comunicacion/noticias"):
            continue
        full_url = urllib.parse.urljoin(GUB_UY_BASE, clean_href)
        if full_url in seen_urls:
            continue
        titulo = clean_html_text(raw_t)
        if len(titulo) < 8:
            continue
        seen_urls.add(full_url)
        noticias.append({"titulo": titulo[:220], "url": full_url})
        if len(noticias) >= lim:
            break
    if noticias:
        CACHE.set(ck, noticias)
    return noticias, ""


def search_defensa_consumidor_live(
    query: str = "",
    *,
    modo: str = "todos",
    limit: int = 8,
) -> dict[str, object]:
    """Search live SIPC 2026 products, establishments, and MEF consumer alerts."""
    lim = max(1, min(int(limit or 8), 25))
    q_clean = query.strip()
    m_norm = norm_plain(modo or "todos")
    if m_norm not in ("todos", "precios", "derechos"):
        m_norm = "todos"
    out: dict[str, object] = {
        "fuente": "Defensa del Consumidor (MEF / SIPC 2026)",
        "query": q_clean,
        "modo": m_norm,
        "canales_oficiales": {
            "portal_precios": "https://www.precios.uy/",
            "ley_relaciones_consumo": "https://www.impo.com.uy/bases/leyes/17250-2000",
            "linea_atencion_gratuita": "0800 7005",
            "portal_defensa_consumidor": (
                "https://www.gub.uy/ministerio-economia-finanzas/defensa-consumidor"
            ),
            "dataset_sipc_2026": (
                "https://catalogodatos.gub.uy/dataset/"
                "defensa-del-consumidor-sistema-de-informacion-de-precios-al-consumidor-2026"
            ),
        },
        "url_fuente": "https://www.precios.uy/",
    }
    if m_norm in ("todos", "precios"):
        out["sipc"] = _fetch_sipc_data(q_clean, lim)
    if m_norm in ("todos", "derechos"):
        noticias, err = _fetch_mef_noticias(q_clean, lim)
        out["noticias_mef"] = noticias
        if err:
            out["aviso_noticias"] = err
    return out


def _extract_impo_ref(results: object) -> tuple[str, str, str] | None:
    candidates: list[str] = []
    if isinstance(results, str):
        candidates.append(results)
    elif isinstance(results, list):
        for item in cast("list[object]", results):
            if isinstance(item, str):
                candidates.append(item)
            elif isinstance(item, dict):
                d = cast("dict[str, object]", item)
                candidates.extend(
                    str(d[key]) for key in ("url", "link", "href", "body", "snippet") if d.get(key)
                )
    for text in candidates:
        m = _IMPO_REF_RE.search(text)
        if m:
            return m.group(1).lower(), m.group(2), m.group(3)
    return None


def _norm_articulo_id(val: object) -> str:
    s = _ART_PREFIX_RE.sub("", norm_plain(str(val or "")))
    return _ART_CLEAN_RE.sub("", s)


def _map_impo_articulo(art: dict[str, object]) -> dict[str, str]:
    rel_url = str(art.get("urlArticulo") or "").strip()
    rel_ref = str(art.get("urlReferenciasArticulo") or "").strip()
    return {
        "nro_articulo": str(art.get("nroArticulo") or "").strip(),
        "titulo_articulo": clean_html_text(str(art.get("tituloArticulo") or "")),
        "capitulo": clean_html_text(str(art.get("titulosArticulo") or "")),
        "texto": clean_html_text(str(art.get("textoArticulo") or "")),
        "notas_vigencia": clean_html_text(str(art.get("notasArticulo") or "")),
        "url_articulo": urllib.parse.urljoin(IMPO_BASE, rel_url) if rel_url else "",
        "url_referencias": urllib.parse.urljoin(IMPO_BASE, rel_ref) if rel_ref else "",
    }


def _select_impo_articulos(
    raw_arts: list[dict[str, object]],
    articulo: str,
    query: str,
) -> list[dict[str, str]]:
    art_id_req = _norm_articulo_id(articulo)
    if art_id_req:
        exact = [
            i
            for i, a in enumerate(raw_arts)
            if _norm_articulo_id(a.get("nroArticulo")) == art_id_req
        ]
        if not exact:
            exact = [
                i
                for i, a in enumerate(raw_arts)
                if art_id_req in _norm_articulo_id(a.get("nroArticulo"))
            ]
        if not exact:
            return []
        chosen = list(exact)
        if len(chosen) == 1:
            idx = chosen[0]
            chosen = sorted({i for i in (idx - 1, idx, idx + 1) if 0 <= i < len(raw_arts)})
        return [_map_impo_articulo(raw_arts[i]) for i in chosen[:8]]

    q_tokens = tokenize(query, min_len=3)
    if q_tokens:
        scored: list[tuple[int, int, dict[str, object]]] = []
        for idx, a in enumerate(raw_arts):
            hay = norm_plain(
                f"{a.get('tituloArticulo', '')} {a.get('titulosArticulo', '')} "
                f"{a.get('textoArticulo', '')} {a.get('notasArticulo', '')}"
            )
            score = sum(1 for tok in q_tokens if tok in hay)
            if score > 0:
                scored.append((score, -idx, a))
        if scored:
            scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
            return [_map_impo_articulo(a) for _, _, a in scored[:8]]
    return [_map_impo_articulo(a) for a in raw_arts[:8]]


@dataclass(frozen=True)
class ImpoNormRequest:
    """Parameters for ``find_and_read_impo_norm_live``."""

    query: str = ""
    tipo: str = ""
    nro: str = ""
    anio: str = ""
    articulo: str = ""


def find_and_read_impo_norm_live(
    request: ImpoNormRequest | None = None,
    *,
    web_search_fn: Callable[[str], object] | None = None,
) -> dict[str, object]:
    """Resolve and read a live IMPO norm JSON with per-article vigencia notes."""
    req = request or ImpoNormRequest()
    query = req.query
    nro_digits = "".join(ch for ch in req.nro if ch.isdigit())
    anio_digits = "".join(ch for ch in req.anio if ch.isdigit())
    target: tuple[str, str, str] | None = None
    if nro_digits and anio_digits:
        target = (
            _IMPO_TIPO_MAP.get(norm_plain(req.tipo or "leyes"), "leyes"),
            nro_digits,
            anio_digits,
        )
    elif query.strip():
        from uruguay_claro_backend.domain.mapa_estado import resolve_impo_alias

        alias = resolve_impo_alias(query)
        if alias is not None:
            a_tipo, a_nro, a_anio, _ = alias
            target = (_IMPO_TIPO_MAP.get(norm_plain(a_tipo), "leyes"), a_nro, a_anio)
        elif web_search_fn is not None:
            target = _extract_impo_ref(web_search_fn(f"{query.strip()} site:impo.com.uy/bases/"))
    if target is None:
        return {
            "error": ("No se pudo identificar la norma en IMPO. Indicá tipo, número y año."),
            "query": query.strip(),
            "url_portal": f"{IMPO_BASE}/bases",
        }

    t_norm, n_norm, y_norm = target
    url_oficial = f"{IMPO_BASE}/bases/{t_norm}/{n_norm}-{y_norm}"
    ck = ("impo_norm_json", t_norm, n_norm, y_norm)
    cached = CACHE.get(ck, TTL_6H)
    desde_cache = isinstance(cached, dict)
    data: dict[str, object]
    if desde_cache:
        data = cast("dict[str, object]", cached)
    else:
        try:
            st, parsed = http_json(
                f"{url_oficial}?json=true", encoding="latin-1", timeout=15.0, strict=False
            )
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return {
                "error": f"No se pudo leer la norma en IMPO ({url_oficial}): {exc}",
                "url_oficial": url_oficial,
            }
        if st != 200 or not isinstance(parsed, dict) or "articulos" not in parsed:
            return {
                "error": f"IMPO no devolvió la norma {t_norm}/{n_norm}-{y_norm} (HTTP {st}).",
                "url_oficial": url_oficial,
            }
        data = cast("dict[str, object]", parsed)
        CACHE.set(ck, data)

    raw_arts_obj = data.get("articulos")
    raw_arts = (
        [
            cast("dict[str, object]", a)
            for a in cast("list[object]", raw_arts_obj)
            if isinstance(a, dict)
        ]
        if isinstance(raw_arts_obj, list)
        else []
    )
    selected = _select_impo_articulos(raw_arts, req.articulo, query)
    out: dict[str, object] = {
        "fuente": "IMPO - Banco de Datos Normativo",
        "id": str(data.get("id") or f"{t_norm}/{n_norm}-{y_norm}"),
        "tipo_norma": str(data.get("tipoNorma") or t_norm).strip(),
        "nro_norma": str(data.get("nroNorma") or n_norm).strip(),
        "anio_norma": str(data.get("anioNorma") or y_norm).strip(),
        "nombre_norma": clean_html_text(str(data.get("nombreNorma") or "")),
        "leyenda": clean_html_text(str(data.get("leyenda") or "")),
        "fecha_promulgacion": str(data.get("fechaPromulgacion") or "").strip(),
        "fecha_publicacion": str(data.get("fechaPublicacion") or "").strip(),
        "referencias_norma": clean_html_text(str(data.get("referenciasNorma") or "")),
        "total_articulos": len(raw_arts),
        "articulos": selected,
        "url_oficial": url_oficial,
        "desde_cache": desde_cache,
    }
    if req.articulo and not selected:
        out["aviso"] = (
            f"No se encontró el artículo '{req.articulo}' en "
            f"{out['tipo_norma']} {out['nro_norma']}/{out['anio_norma']}."
        )
    return out
