"""Live UAIP (access to public info) and TCR (Tribunal de Cuentas) connectors."""

from __future__ import annotations

import re
import urllib.error
import urllib.parse
from datetime import datetime, timedelta
from typing import cast

from uruguay_claro_backend.connectors.institucionales.common import (
    CACHE,
    GUB_UY_BASE,
    TCR_BASE,
    TTL_30M,
    UAIP_RESERVADA_RESOURCE_ID,
    UY_TZ,
    ckan_search,
    clean_html_text,
    http_get,
    norm_plain,
    parse_int_safe,
    tokenize,
)

_UAIP_NORMATIVA_URL = "https://www.gub.uy/unidad-acceso-informacion-publica/institucional/normativa"
_TCR_RESOLUCIONES_URL = f"{TCR_BASE}/resoluciones.php"
_UAIP_LINK_RE = re.compile(
    r'href=["\'](/unidad-acceso-informacion-publica/institucional/normativa/[^"\']+)["\'][^>]*>(.*?)</a>',
    flags=re.IGNORECASE | re.DOTALL,
)
_ANCHOR_RE = re.compile(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.I | re.S)
_DATE_RE = re.compile(r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\b20\d{2}\b)")
_GENERIC_RESERVADA = frozenset(
    {
        "informacion",
        "reservada",
        "reservadas",
        "reservado",
        "reservados",
        "clasificada",
        "clasificadas",
        "uaip",
        "lista",
        "listado",
        "acceso",
        "publica",
    }
)
_TCR_KEYWORDS = (
    "documentos/",
    "resoluciones_destacadas.php",
    "ver_resolucion",
)
_TCR_TITLE_KEYWORDS = (
    "carpeta",
    "resolucion",
    "dictamen",
    "res.",
    "acta",
    "observacion",
)
_TCR_SKIP_TITLES = frozenset(
    {"resoluciones", "resoluciones destacadas", "normativa", "inicio", "memoria anual"}
)


def _classify_uaip_tipo(title: str, url: str) -> str:
    hay = norm_plain(f"{title} {url}")
    if "dictamen" in hay:
        return "dictamen"
    if "resolucion" in hay:
        return "resolucion"
    return "normativa"


def _search_uaip_reservada_ckan(
    query: str = "",
    limit: int = 8,
) -> tuple[list[dict[str, str]], int, str]:
    q_specific = " ".join(t for t in tokenize(query, min_len=3) if t not in _GENERIC_RESERVADA)
    ck = ("uaip_reservada_ckan", q_specific, limit)
    cached = CACHE.get(ck, TTL_30M)
    if isinstance(cached, tuple):
        return cast("tuple[list[dict[str, str]], int, str]", cached)
    try:
        st, data = ckan_search(UAIP_RESERVADA_RESOURCE_ID, query=q_specific, limit=limit)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return [], 0, f"No se pudo consultar el registro CKAN de información reservada: {exc}"
    if st != 200 or not data.get("success"):
        return [], 0, f"Registro de información reservada no respondió (HTTP {st})."

    res_raw = data.get("result")
    res_obj = cast("dict[str, object]", res_raw) if isinstance(res_raw, dict) else {}
    total = parse_int_safe(res_obj.get("total"))
    recs_raw = res_obj.get("records")
    recs = (
        [
            cast("dict[str, object]", r)
            for r in cast("list[object]", recs_raw)[:limit]
            if isinstance(r, dict)
        ]
        if isinstance(recs_raw, list)
        else []
    )
    rows = [
        {
            "anio_informe": str(rec.get("Año Informe") or "").strip(),
            "mes_informe": str(rec.get("Mes informe") or "").strip(),
            "organismo": str(
                rec.get("Nombre Unidad Ejecutora o dependencia u organismo")
                or rec.get("Nombre Inciso")
                or ""
            ).strip(),
            "nombre_corto": str(rec.get("Nombre corto") or "").strip(),
            "inciso": str(rec.get("Nombre Inciso") or rec.get("Inciso") or "").strip(),
            "grupo_organismos": str(rec.get("Grupo de organismos") or "").strip(),
            "reserva": str(rec.get("Reserva") or "").strip(),
            "contenido_tematico": str(rec.get("Contenido tematico") or "").strip()[:300],
            "resolucion": str(rec.get("Resolucion") or "").strip(),
            "fecha_resolucion": str(rec.get("Fecha Resolucion") or "").strip(),
            "comentarios": str(rec.get("Comentarios") or "").strip()[:200],
        }
        for rec in recs
    ]
    packed = (rows, total, "")
    CACHE.set(ck, packed)
    return packed


def _fetch_uaip_normativa_items(url: str) -> tuple[list[dict[str, str]], str]:
    ck = ("uaip_normativa_list", url)
    cached = CACHE.get(ck, TTL_30M)
    if isinstance(cached, list):
        return cast("list[dict[str, str]]", cached), ""
    try:
        st, page_html, _ = http_get(url, timeout=12.0)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return [], f"No se pudo consultar UAIP normativa: {exc}"
    if st != 200:
        return [], f"UAIP normativa no respondió correctamente (HTTP {st})."

    raw_items: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for href, raw_title in _UAIP_LINK_RE.findall(page_html):
        clean_href = href.split("#", 1)[0].rstrip("/")
        if clean_href.endswith("/institucional/normativa"):
            continue
        full_url = urllib.parse.urljoin(GUB_UY_BASE, clean_href)
        if full_url in seen_urls:
            continue
        titulo = clean_html_text(raw_title)
        if len(titulo) < 5:
            continue
        seen_urls.add(full_url)
        raw_items.append(
            {
                "titulo": titulo[:240],
                "tipo": _classify_uaip_tipo(titulo, full_url),
                "url": full_url,
            }
        )
    if raw_items:
        CACHE.set(ck, raw_items)
    return raw_items, ""


def search_uaip_live(
    query: str = "",
    *,
    tipo: str = "todos",
    incluir_reservada: bool = False,
    limit: int = 8,
) -> dict[str, object]:
    """Search live UAIP normativa and optional CKAN reservada registry."""
    lim = max(1, min(int(limit or 8), 20))
    q_clean = query.strip()
    q_norm = norm_plain(q_clean)
    tipo_norm = norm_plain(tipo or "todos")
    url = (
        f"{_UAIP_NORMATIVA_URL}?search_api_fulltext={urllib.parse.quote_plus(q_clean)}"
        if q_clean
        else _UAIP_NORMATIVA_URL
    )
    raw_items, err_msg = _fetch_uaip_normativa_items(url)
    items = [dict(it) for it in raw_items]
    if tipo_norm in ("resolucion", "dictamen", "normativa"):
        items = [it for it in items if norm_plain(it["tipo"]) == tipo_norm]
    items = items[:lim]

    want_reservada = (
        incluir_reservada
        or tipo_norm == "reservada"
        or "reservad" in q_norm
        or "clasificad" in q_norm
    )
    info_reservada: list[dict[str, str]] = []
    total_reservada = 0
    reservada_err = ""
    if want_reservada:
        info_reservada, total_reservada, reservada_err = _search_uaip_reservada_ckan(
            q_clean,
            limit=lim,
        )

    out: dict[str, object] = {
        "fuente": "UAIP - Unidad de Acceso a la Información Pública",
        "query": q_clean,
        "tipo": tipo_norm,
        "items": items,
        "informacion_reservada": info_reservada,
        "url_fuente": _UAIP_NORMATIVA_URL,
    }
    if want_reservada:
        out["total_reservada"] = total_reservada
        out["url_reservada_ckan"] = (
            "https://catalogodatos.gub.uy/api/3/action/datastore_search?resource_id="
            f"{UAIP_RESERVADA_RESOURCE_ID}"
        )
    if err_msg:
        out["aviso"] = err_msg
    if reservada_err:
        out["aviso_reservada"] = reservada_err
    return out


def _is_relevant_tcr_link(href_lower: str, title_norm: str) -> bool:
    if href_lower.rstrip("/") == "resoluciones.php" or "consultas de resoluciones" in title_norm:
        return False
    if title_norm in _TCR_SKIP_TITLES:
        return False
    return (
        href_lower.endswith(".pdf")
        or any(k in href_lower for k in _TCR_KEYWORDS)
        or any(k in title_norm for k in _TCR_TITLE_KEYWORDS)
    )


def _extract_tcr_links(page_html: str, origen: str) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    seen: set[tuple[str, str]] = set()
    for href, raw_txt in _ANCHOR_RE.findall(page_html):
        href_clean = href.strip()
        if (
            not href_clean
            or href_clean.startswith("#")
            or href_clean.lower().startswith("javascript:")
        ):
            continue
        titulo = " ".join(clean_html_text(raw_txt).split())
        hl = href_clean.lower()
        if not _is_relevant_tcr_link(hl, norm_plain(titulo)):
            continue
        full_url = urllib.parse.urljoin(f"{TCR_BASE}/", href_clean)
        key = (full_url, titulo[:120])
        if key in seen:
            continue
        seen.add(key)
        m_fecha = _DATE_RE.search(f"{titulo} {href_clean}")
        items.append(
            {
                "titulo": titulo[:240] or href_clean.rsplit("/", 1)[-1],
                "url": full_url,
                "fecha": m_fecha.group(1) if m_fecha else "",
                "es_pdf": hl.endswith(".pdf"),
                "origen": origen,
            }
        )
    return items


def _fetch_tcr_source(
    url: str,
    origen: str,
    *,
    payload: dict[str, str] | None = None,
) -> tuple[list[dict[str, object]], str]:
    try:
        data = urllib.parse.urlencode(payload).encode() if payload is not None else None
        headers = (
            {"Content-Type": "application/x-www-form-urlencoded", "Referer": url}
            if payload is not None
            else None
        )
        st, body, _ = http_get(url, data=data, headers=headers, encoding=None, timeout=12.0)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return [], f"{origen}: {exc}"
    if st != 200:
        return [], f"{origen} HTTP {st}"
    return _extract_tcr_links(body, origen), ""


def _fetch_tcr_base_items(*, solo_urgente: bool) -> tuple[list[dict[str, object]], list[str]]:
    now_uy = datetime.now(UY_TZ).date()
    cur_y, cur_m = now_uy.year, now_uy.month
    prev_y, prev_m = (cur_y - 1, 12) if cur_m == 1 else (cur_y, cur_m - 1)
    ck = ("tcr_base_items", cur_y, cur_m, solo_urgente)
    cached = CACHE.get(ck, TTL_30M)
    if isinstance(cached, tuple):
        return cast("tuple[list[dict[str, object]], list[str]]", cached)

    collected: list[dict[str, object]] = []
    errors: list[str] = []
    sources: list[tuple[str, str, dict[str, str] | None]] = [
        (f"{TCR_BASE}/", "portada", None),
        (
            f"{TCR_BASE}/resoluciones_destacadas.php?mes={cur_m}&anio={cur_y}",
            f"destacadas_{cur_y}_{cur_m:02d}",
            None,
        ),
        (
            f"{TCR_BASE}/resoluciones_destacadas.php?mes={prev_m}&anio={prev_y}",
            f"destacadas_{prev_y}_{prev_m:02d}",
            None,
        ),
    ]
    f_desde = (now_uy - timedelta(days=90)).isoformat()
    f_hasta = now_uy.isoformat()
    tipo_param = "urgente" if solo_urgente else "tribunal"
    payload = (
        {"fecha_desde_urg": f_desde, "fecha_hasta_urg": f_hasta}
        if solo_urgente
        else {"fecha_desde": f_desde, "fecha_hasta": f_hasta, "busqueda": ""}
    )
    sources.append(
        (f"{_TCR_RESOLUCIONES_URL}?tipo={tipo_param}", f"resoluciones_{tipo_param}", payload)
    )

    for url, origen, body in sources:
        items, err = _fetch_tcr_source(url, origen, payload=body)
        collected.extend(items)
        if err:
            errors.append(err)

    deduped: list[dict[str, object]] = []
    seen_urls: set[str] = set()
    for it in collected:
        u = str(it["url"])
        if u not in seen_urls:
            seen_urls.add(u)
            deduped.append(it)
    packed = (deduped, errors)
    if deduped:
        CACHE.set(ck, packed)
    return packed


def _filter_tcr_items(
    items: list[dict[str, object]],
    q_clean: str,
    org_clean: str,
) -> list[dict[str, object]]:
    tokens = tokenize(f"{q_clean} {org_clean}", min_len=3)
    if not tokens:
        return list(items)
    scored: list[tuple[int, dict[str, object]]] = []
    for it in items:
        hay = norm_plain(f"{it.get('titulo', '')} {it.get('url', '')} {it.get('fecha', '')}")
        hits = sum(1 for tok in tokens if tok in hay)
        if hits > 0:
            scored.append((hits, it))
    scored.sort(key=lambda x: (-x[0], not bool(x[1].get("es_pdf", False))))
    return [it for _, it in scored]


def search_tcr_live(
    query: str = "",
    *,
    organismo: str = "",
    solo_urgente: bool = False,
    limit: int = 8,
) -> dict[str, object]:
    """Search live resolutions from Uruguay's Tribunal de Cuentas (TCR)."""
    lim = max(1, min(int(limit or 8), 25))
    q_clean = query.strip()
    org_clean = organismo.strip()
    items, errors = _fetch_tcr_base_items(solo_urgente=solo_urgente)

    has_filter = bool(q_clean or org_clean)
    if has_filter:
        now_uy = datetime.now(UY_TZ).date()
        f_desde = (now_uy - timedelta(days=90)).isoformat()
        f_hasta = now_uy.isoformat()
        tipo_param = "urgente" if solo_urgente else "tribunal"
        payload = (
            {"fecha_desde_urg": f_desde, "fecha_hasta_urg": f_hasta, "organismo_urg": org_clean}
            if solo_urgente
            else {
                "fecha_desde": f_desde,
                "fecha_hasta": f_hasta,
                "organismo": org_clean,
                "busqueda": q_clean,
            }
        )
        extra, err = _fetch_tcr_source(
            f"{_TCR_RESOLUCIONES_URL}?tipo={tipo_param}", f"consulta_{tipo_param}", payload=payload
        )
        if err:
            errors.append(err)
        existing = {str(it["url"]) for it in items}
        items = [*items, *(it for it in extra if str(it["url"]) not in existing)]

    matched = _filter_tcr_items(items, q_clean, org_clean) if has_filter else list(items)
    out: dict[str, object] = {
        "fuente": "Tribunal de Cuentas de la República (TCR)",
        "query": q_clean,
        "organismo": org_clean,
        "solo_urgente": solo_urgente,
        "items": matched[:lim],
        "necesita_complemento_web": has_filter and len(matched) < 2,
        "url_fuente": _TCR_RESOLUCIONES_URL,
    }
    if errors and not matched:
        out["aviso"] = "; ".join(errors[:3])
    return out
