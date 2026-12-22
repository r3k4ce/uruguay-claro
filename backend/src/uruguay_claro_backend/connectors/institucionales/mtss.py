"""Live MTSS Consejos de Salarios connector (groups, subgrupos, laudos, actas)."""

from __future__ import annotations

import re
import urllib.error
import urllib.parse
from typing import cast

from uruguay_claro_backend.connectors.institucionales.common import (
    CACHE,
    GUB_UY_BASE,
    TTL_6H,
    clean_html_text,
    extract_main_html,
    http_get,
    norm_plain,
    parse_int_safe,
    tokenize,
)

_MTSS_INDEX_URL = (
    "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/consejos-salarios"
)
_TTL_12H = 12 * 3600.0
_MTSS_GRUPOS_BASE_URL = (
    "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/"
    "grupos-industria-comercio-actividades-general"
)
_GROUP_LINK_RE = re.compile(
    r'href=["\'](/ministerio-trabajo-seguridad-social/tematica/(\d+)-[^"\']+)["\'][^>]*>(.*?)</a>',
    flags=re.IGNORECASE | re.DOTALL,
)
_ANCHOR_RE = re.compile(
    r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL
)

_EXTRA_GRUPOS: tuple[dict[str, object], ...] = (
    {
        "grupo": 21,
        "titulo": "21 Servicio doméstico",
        "url": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/trabajo-domestico",
        "canonico": True,
    },
    {
        "grupo": 22,
        "titulo": "22 Ganadería, agricultura y actividades conexas (Rurales)",
        "url": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/rural",
        "canonico": True,
    },
    {
        "grupo": 23,
        "titulo": (
            "23 Viñedos, fruticultura, horticultura, floricultura, criaderos y otras "
            "actividades rurales no incluidas en el grupo 22"
        ),
        "url": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/rural",
        "canonico": True,
    },
    {
        "grupo": 24,
        "titulo": "24 Forestación (incluidos bosques, montes y turberas) / Sector público y entes",
        "url": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/consejos-salarios",
        "canonico": True,
    },
)

_SECTOR_ALIASES: dict[str, tuple[int, ...]] = {
    "alimentos": (1,),
    "panaderia": (1,),
    "bebidas": (1,),
    "frigorifico": (2,),
    "carne": (2,),
    "pesca": (3,),
    "textil": (4,),
    "cuero": (5,),
    "calzado": (5,),
    "madera": (6,),
    "celulosa": (6,),
    "quimica": (7,),
    "farmacia": (7,),
    "medicamento": (7,),
    "metalurgica": (8,),
    "taller": (8,),
    "construccion": (9,),
    "obra": (9,),
    "comercio": (10, 11),
    "tienda": (10,),
    "supermercado": (10, 11),
    "almacen": (11,),
    "gastronomia": (12,),
    "restaurante": (12,),
    "hotel": (12,),
    "transporte": (13,),
    "omnibus": (13,),
    "logistica": (13,),
    "banca": (14,),
    "banco": (14,),
    "salud": (15,),
    "mutualista": (15,),
    "educacion": (16,),
    "colegio": (16,),
    "grafica": (17,),
    "comunicacion": (18,),
    "prensa": (18,),
    "software": (19,),
    "informatica": (19,),
    "limpieza": (19,),
    "seguridad": (19,),
    "gremial": (20,),
    "deportiva": (20,),
    "domestico": (21,),
    "domestica": (21,),
    "servicio domestico": (21,),
    "rural": (22, 23),
    "campo": (22,),
    "tambo": (22,),
    "agro": (22, 23),
    "forestacion": (24,),
    "entes": (24,),
}

_TOP_LEVEL_KWS = (
    "procesamiento y conservacion",
    "industria frigorifica",
    "pesca",
    "industria textil",
    "industrias del cuero",
    "industria de la madera",
    "industria quimica",
    "industria de productos metalicos",
    "industria de la construccion",
    "comercio en general",
    "comercio minorista de la alimentacion",
    "hoteles, restoranes",
    "transporte y almacenamiento",
    "intermediacion financiera",
    "servicios de salud",
    "servicios de ensenanza",
    "industria grafica",
    "servicios culturales",
    "servicios profesionales",
    "entidades gremiales",
)
_DOC_KWS = (
    "laudo",
    "acta",
    "ajuste",
    "convenio",
    "decreto",
    "ronda",
    "salario",
    "resolucion",
    "acuerdo",
)
_DOC_SEGS = ("/documentos/", "/sites/default/files/", "/laudos/", "/actas/")
_SKIP_URLS = (
    "/tematica/consejos-salarios-negociacion-colectiva",
    "/tematica/grupos-industria-comercio-actividades-general",
)


def _fetch_mtss_catalog_live() -> tuple[list[dict[str, object]], str]:
    cache_key = ("mtss_consejos_catalog",)
    cached = CACHE.get(cache_key, _TTL_12H)
    if isinstance(cached, list):
        return cast("list[dict[str, object]]", cached), ""

    grupos_map: dict[int, dict[str, object]] = {}
    errors: list[str] = []
    for page in (0, 1, 2):
        url = f"{_MTSS_GRUPOS_BASE_URL}?page={page}"
        try:
            st, body, _ = http_get(url, timeout=12.0)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            errors.append(f"pág. {page}: {exc}")
            continue
        if st != 200:
            errors.append(f"pág. {page} HTTP {st}")
            continue
        for href, num_str, raw_title in _GROUP_LINK_RE.findall(body):
            num = parse_int_safe(num_str)
            if not (1 <= num <= 30) or num in grupos_map:
                continue
            title = clean_html_text(raw_title).replace("\ufeff", "").strip()
            if len(title) < 3 or not re.match(rf"^\s*{num}\b", title):
                continue
            grupos_map[num] = {
                "grupo": num,
                "titulo": title,
                "url": urllib.parse.urljoin(GUB_UY_BASE, href),
            }

    scraped_ok = bool(grupos_map)
    for extra in _EXTRA_GRUPOS:
        g_num = cast("int", extra["grupo"])
        grupos_map.setdefault(g_num, dict(extra))

    catalog = [grupos_map[k] for k in sorted(grupos_map)]
    if scraped_ok:
        CACHE.set(cache_key, catalog)
    return catalog, ("; ".join(errors) if (not scraped_ok and errors) else "")


def _is_other_top_group_link(full_url: str, titulo: str, t_norm: str, g_num: object) -> bool:
    m_top = re.search(r"/tematica/(\d+)-[^/]+$", full_url)
    if not m_top or not re.match(rf"^\s*{m_top.group(1)}\s+[A-ZÁÉÍÓÚÑ]", titulo):
        return False
    linked_num = int(m_top.group(1))
    if linked_num == g_num:
        return True
    return any(kw in t_norm for kw in _TOP_LEVEL_KWS)


def _classify_mtss_link(
    href: str, raw_txt: str, page_url: str, g_num: object, seen: set[str]
) -> tuple[str, dict[str, str]] | None:
    if href.startswith(("#", "?")):
        return None
    titulo = clean_html_text(raw_txt)
    t_norm = norm_plain(titulo)
    if len(titulo) < 3 or any(
        skip in t_norm
        for skip in ("compartir", "imprimir", "subir", "pagina actual", "siguiente pagina")
    ):
        return None
    full_url = urllib.parse.urljoin(GUB_UY_BASE, href)
    if full_url in seen or full_url == page_url:
        return None
    if any(skip in full_url for skip in _SKIP_URLS):
        return None
    if _is_other_top_group_link(full_url, titulo, t_norm, g_num):
        return None
    seen.add(full_url)
    item = {"titulo": titulo[:200], "url": full_url}
    is_doc = (
        full_url.lower().endswith(".pdf")
        or any(kw in t_norm for kw in _DOC_KWS)
        or any(seg in full_url.lower() for seg in _DOC_SEGS)
    )
    if is_doc:
        return ("doc", item)
    if (
        "/ministerio-trabajo-seguridad-social/tematica/" in full_url
        and "integrantes-grupo" not in full_url
        and "protocolo-coronavirus" not in full_url
    ):
        return ("sub", item)
    return None


def _fetch_mtss_group_detail_live(grupo_info: dict[str, object]) -> dict[str, object]:
    url = str(grupo_info.get("url") or "").strip()
    g_num = grupo_info.get("grupo")
    if not url:
        return {
            "grupo": g_num,
            "titulo": grupo_info.get("titulo"),
            "subgrupos": [],
            "documentos": [],
        }

    cache_key = ("mtss_grupo_detail", url)
    cached = CACHE.get(cache_key, TTL_6H)
    if isinstance(cached, dict):
        return {**cast("dict[str, object]", cached), "desde_cache": True}

    try:
        st, page_html, _ = http_get(url, timeout=12.0)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {
            "grupo": g_num,
            "titulo": grupo_info.get("titulo"),
            "url": url,
            "error": f"Error al leer detalle del grupo: {exc}",
            "subgrupos": [],
            "documentos": [],
        }
    if st != 200:
        return {
            "grupo": g_num,
            "titulo": grupo_info.get("titulo"),
            "url": url,
            "error": f"No se pudo leer la página del grupo (HTTP {st}).",
            "subgrupos": [],
            "documentos": [],
        }

    subgrupos: list[dict[str, str]] = []
    documentos: list[dict[str, str]] = []
    seen: set[str] = set()
    for href, raw_txt in _ANCHOR_RE.findall(extract_main_html(page_html)):
        classified = _classify_mtss_link(href, raw_txt, url, g_num, seen)
        if classified is None:
            continue
        kind, item = classified
        (documentos if kind == "doc" else subgrupos).append(item)

    res: dict[str, object] = {
        "grupo": g_num,
        "titulo": grupo_info.get("titulo"),
        "url": url,
        "subgrupos": subgrupos[:20],
        "documentos": documentos[:20],
    }
    CACHE.set(cache_key, res)
    return res


def _score_mtss_groups(
    catalog: list[dict[str, object]], q_norm: str, target_grupo: int | None
) -> list[tuple[float, dict[str, object]]]:
    if target_grupo is not None and not re.sub(r"\bgrupo\s*\d{1,2}\b", "", q_norm).strip():
        return [(100.0, it) for it in catalog if it["grupo"] == target_grupo]
    if not q_norm:
        return [(1.0, it) for it in catalog]

    q_tokens = tokenize(q_norm, min_len=3)
    alias_boost: dict[int, float] = {}
    for kw, g_nums in _SECTOR_ALIASES.items():
        if kw in q_norm:
            boost = 8.0 if " " in kw else 5.0
            for g_num in g_nums:
                alias_boost[g_num] = alias_boost.get(g_num, 0.0) + boost
    if target_grupo is not None:
        alias_boost[target_grupo] = alias_boost.get(target_grupo, 0.0) + 50.0

    scored: list[tuple[float, dict[str, object]]] = []
    for item in catalog:
        g_num = cast("int", item["grupo"])
        t_norm = norm_plain(str(item["titulo"]))
        score = alias_boost.get(g_num, 0.0) + sum(3.0 for tok in q_tokens if tok in t_norm)
        if score > 0:
            scored.append((score, item))
    scored.sort(key=lambda x: (-x[0], cast("int", x[1]["grupo"])))
    return scored


def search_consejos_salarios_live(
    query: str = "",
    grupo: int | None = None,
    limit: int = 8,
) -> dict[str, object]:
    """Search live MTSS Consejos de Salarios groups, subgrupos, laudos, actas, and ajustes."""
    lim = max(1, min(int(limit or 8), 25))
    q_clean = query.strip()
    q_norm = norm_plain(q_clean)
    catalog, cat_err = _fetch_mtss_catalog_live()

    target_grupo = int(grupo) if grupo is not None else None
    if target_grupo is None and q_norm:
        m_g = re.search(r"\bgrupo\s*(\d{1,2})\b", q_norm)
        if m_g:
            target_grupo = int(m_g.group(1))

    scored = _score_mtss_groups(catalog, q_norm, target_grupo)
    matched = [{**it, "score": round(sc, 2)} for sc, it in scored[:lim]]
    details = [_fetch_mtss_group_detail_live(mg) for mg in matched[:2]]
    out: dict[str, object] = {
        "fuente": "MTSS - Consejos de Salarios",
        "query": q_clean,
        "grupo_solicitado": target_grupo,
        "grupos_encontrados": matched,
        "detalle_grupos": details,
        "total_grupos_catalogo": len(catalog),
        "url_indice": _MTSS_INDEX_URL,
        "url_fuente": str(details[0].get("url") or "") if details else _MTSS_GRUPOS_BASE_URL,
    }
    if cat_err:
        out["aviso"] = cat_err
    return out
