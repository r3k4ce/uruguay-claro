"""Live-first official Uruguayan institutional connectors for Uruguay Claro.

Covers:
1. Parámetros oficiales vigentes — BPS (lazy via calculos_uy), URSEA PPI al
   consumidor final & ANCAP Precios PE (CKAN DataStore), BCU cotizaciones (lazy
   via economia).
2. MTSS — Consejos de Salarios (grupos 1–20 scraped live + canónicos 21–24,
   mapeo de palabras clave por sector, subgrupos/laudos/actas en vivo).
3. UAIP — Unidad de Acceso a la Información Pública (normativa/resoluciones/
   dictámenes en vivo + registro CKAN de información reservada).
4. TCR — Tribunal de Cuentas de la República (resoluciones destacadas y
   búsqueda por formulario oficial en vivo, con señal para complemento web).
5. Defensa del Consumidor — SIPC 2026 (Productos y Establecimientos en CKAN),
   comunicaciones MEF en vivo y canales oficiales (precios.uy, Ley 17.250, 0800 7005).
6. IMPO — Localizador y lector JSON en vivo de normas (leyes, decretos, códigos,
   Constitución), con notas de vigencia por artículo.

Uses ONLY Python stdlib plus lazy imports of calculos_uy, economia, and
mapa_estado. All connectors enforce bounded timeouts, thread-safe LRU TTL
caches, and clean error handling (never bypassing CAPTCHAs or access controls).
"""

from __future__ import annotations

import gzip
import html
import json
import re
import ssl
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

_CACHE_LOCK = threading.Lock()
_CACHE: OrderedDict[tuple[Any, ...], tuple[float, Any]] = OrderedDict()
_CACHE_MAX_ENTRIES = 200

_TTL_30M = 1800
_TTL_6H = 21600
_TTL_12H = 43200

_UY_TZ = timezone(timedelta(hours=-3))

_CKAN_DATASTORE_URL = "https://catalogodatos.gub.uy/api/3/action/datastore_search"
_URSEA_PPI_RESOURCE_ID = "7fb4c8d9-8db4-41bf-aac0-254368269d24"
_ANCAP_PE_RESOURCE_ID = "c486544e-0fca-4f6f-8403-3ee379a868f4"
_UAIP_RESERVADA_RESOURCE_ID = "d2f97ce8-6023-4f2a-92a0-7744a7075e15"
_SIPC_PRODUCTOS_RESOURCE_ID = "03e4e104-5a4a-4597-988f-7ba6df749ff8"
_SIPC_ESTABLECIMIENTOS_RESOURCE_ID = "26a1743a-2a63-4712-a220-a5a19879e748"

_GUB_UY_BASE = "https://www.gub.uy"
_IMPO_BASE = "https://www.impo.com.uy"
_TCR_BASE = "https://www.tcr.gub.uy"


# ==============================================================================
# Shared cache, HTTP & text helpers
# ==============================================================================


def _cache_get(key: tuple[Any, ...], ttl_seconds: int) -> Any | None:
    now = time.time()
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if entry and (now - entry[0]) < ttl_seconds:
            _CACHE.move_to_end(key)
            return entry[1]
    return None


def _cache_set(key: tuple[Any, ...], value: Any) -> None:
    now = time.time()
    with _CACHE_LOCK:
        _CACHE[key] = (now, value)
        _CACHE.move_to_end(key)
        while len(_CACHE) > _CACHE_MAX_ENTRIES:
            _CACHE.popitem(last=False)


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def _norm_text(text: str) -> str:
    s = (text or "").replace("\ufeff", " ").replace("\xa0", " ")
    s = _strip_accents(s.lower())
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _tokenize(text: str, min_len: int = 3) -> list[str]:
    norm = _norm_text(text)
    toks = re.findall(r"[a-z0-9]+", norm)
    stop = {
        "los", "las", "del", "por", "para", "con", "sin", "una", "uno", "unos",
        "unas", "que", "como", "sobre", "entre", "desde", "hasta", "pero", "mas",
        "sus", "cual", "este", "esta", "estos", "estas", "ese", "esa", "todo",
        "toda", "todos", "todas", "muy", "hay", "ser", "fue", "son", "tiene",
    }
    return [t for t in toks if len(t) >= min_len and t not in stop]


def _clean_html_text(raw: str) -> str:
    if not raw:
        return ""
    s = raw.replace("\ufeff", "")
    s = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<(br|p|div|li|tr|h[1-6])\b[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"</(p|div|li|tr|h[1-6])>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ").replace("\ufeff", "")
    s = re.sub(r"[ \t\r]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _extract_main_html(page_html: str) -> str:
    m = re.search(r"<main\b[^>]*>(.*)</main>", page_html or "", flags=re.I | re.S)
    if m:
        return m.group(1)
    m_body = re.search(r"<body\b[^>]*>(.*)</body>", page_html or "", flags=re.I | re.S)
    return m_body.group(1) if m_body else (page_html or "")


def _detect_html_encoding(raw_bytes: bytes, content_type: str = "", default: str = "utf-8") -> str:
    m_hdr = re.search(r"charset=([a-zA-Z0-9._-]+)", content_type or "", flags=re.I)
    if m_hdr:
        return m_hdr.group(1).strip()
    head = raw_bytes[:2048].decode("ascii", errors="ignore")
    m_meta = re.search(r'<meta[^>]+charset=["\']?([a-zA-Z0-9._-]+)', head, flags=re.I)
    if m_meta:
        return m_meta.group(1).strip()
    return default


def _http_get(
    url: str,
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    encoding: str | None = "utf-8",
    timeout: int = 12,
    max_bytes: int = 4 * 1024 * 1024,
) -> tuple[int, str, str]:
    hdrs = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-UY,es;q=0.9,en;q=0.7",
        "Accept-Encoding": "gzip",
    }
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
            raw = resp.read(max_bytes)
            ce = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in ce or raw[:2] == b"\x1f\x8b":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            enc = encoding or _detect_html_encoding(raw, resp.headers.get("Content-Type") or "")
            try:
                text = raw.decode(enc, errors="replace")
            except LookupError:
                text = raw.decode("utf-8", errors="replace")
            return resp.status, text, resp.geturl()
    except urllib.error.HTTPError as exc:
        raw = b""
        try:
            raw = exc.read(min(max_bytes, 256 * 1024))
            if raw[:2] == b"\x1f\x8b":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
        except Exception:
            pass
        enc = encoding or "utf-8"
        return exc.code, raw.decode(enc, errors="replace"), url


def _http_json(
    url: str,
    headers: dict[str, str] | None = None,
    encoding: str = "utf-8",
    timeout: int = 12,
    strict: bool = True,
) -> tuple[int, Any]:
    hdrs = {"Accept": "application/json,text/plain;q=0.9,*/*;q=0.8"}
    if headers:
        hdrs.update(headers)
    status, text, _ = _http_get(url, headers=hdrs, encoding=encoding, timeout=timeout)
    try:
        return status, json.loads(text, strict=strict)
    except Exception:
        return status, {"raw": text[:400]}


def _ckan_search(
    resource_id: str,
    query: str = "",
    sort: str = "",
    limit: int = 25,
    timeout: int = 12,
) -> tuple[int, dict[str, Any]]:
    params: dict[str, Any] = {
        "resource_id": resource_id,
        "limit": max(1, min(int(limit), 200)),
    }
    if sort:
        params["sort"] = sort
    if query and query.strip():
        params["q"] = query.strip()
    url = f"{_CKAN_DATASTORE_URL}?{urllib.parse.urlencode(params)}"
    status, data = _http_json(url, timeout=timeout)
    if not isinstance(data, dict):
        return status, {}
    return status, data


def _parse_positive_float(raw: Any) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.upper() in ("S/C", "S/D", "N/A", "N/C", "-", "--"):
        return None
    s = s.replace("$", "").replace(" ", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", s):
        return None
    try:
        val = float(s)
        return val if val > 0 else None
    except ValueError:
        return None


def _parse_float_any(raw: Any) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.upper() in ("S/C", "S/D", "N/A", "N/C"):
        return None
    s = s.replace("$", "").replace(" ", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _parse_int_safe(raw: Any, default: int = 0) -> int:
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return default


# ==============================================================================
# 1. Parámetros oficiales vigentes (BPS, URSEA PPI, ANCAP PE, BCU)
# ==============================================================================

_URSEA_TARGET_PRODUCTS = (
    "Gasolina Súper 95",
    "Gasolina Premium 97",
    "Gas Oil 50S",
    "Gas Oil 10S",
    "GLP",
)


def _fetch_combustibles_live() -> dict[str, Any]:
    cache_key = ("parametros_combustibles_live",)
    cached = _cache_get(cache_key, _TTL_6H)
    if cached is not None:
        return dict(cached, desde_cache=True)

    ursea_items: list[dict[str, Any]] = []
    ursea_error = ""
    try:
        st, data = _ckan_search(
            _URSEA_PPI_RESOURCE_ID,
            sort="_id desc",
            limit=25,
            timeout=14,
        )
        if st == 200 and data.get("success"):
            records = (data.get("result") or {}).get("records") or []
            target_norm = {_norm_text(p): p for p in _URSEA_TARGET_PRODUCTS}
            latest_by_prod: dict[str, tuple[tuple[str, str, int], dict[str, Any]]] = {}
            for rec in records:
                prod_raw = str(rec.get("producto") or "").strip()
                p_key = _norm_text(prod_raw)
                if p_key not in target_norm:
                    continue
                f_vig = str(rec.get("fecha_vigencia") or "").strip()[:10]
                f_cie = str(rec.get("fecha_cierre") or "").strip()[:10]
                rank = (f_cie, f_vig, _parse_int_safe(rec.get("_id")))
                prev = latest_by_prod.get(p_key)
                if prev is None or rank > prev[0]:
                    latest_by_prod[p_key] = (
                        rank,
                        {
                            "producto": target_norm[p_key],
                            "fecha_vigencia": f_vig,
                            "fecha_cierre": f_cie,
                            "precio_ppi_consumidor_uyu": _parse_float_any(rec.get("total_precio_ex_planta_2")),
                            "tipo_cambio_promedio": _parse_float_any(rec.get("tipo_cambio_promedio")),
                            "imesi": _parse_float_any(rec.get("imesi")),
                            "iva": _parse_float_any(rec.get("iva")),
                            "impuesto_co2": _parse_float_any(rec.get("impuesto_co2")),
                            "fideicomiso_gasoil": _parse_float_any(rec.get("fideicomiso_gasoil")),
                        },
                    )
            for prod_label in _URSEA_TARGET_PRODUCTS:
                pk = _norm_text(prod_label)
                if pk in latest_by_prod:
                    ursea_items.append(latest_by_prod[pk][1])
        else:
            ursea_error = f"URSEA PPI no respondió correctamente (HTTP {st})."
    except Exception as exc:
        ursea_error = f"No se pudo consultar URSEA PPI: {exc}"

    ancap_items: list[dict[str, Any]] = []
    ancap_error = ""
    try:
        st, data = _ckan_search(
            _ANCAP_PE_RESOURCE_ID,
            sort="_id desc",
            limit=80,
            timeout=14,
        )
        if st == 200 and data.get("success"):
            records = (data.get("result") or {}).get("records") or []
            seen_prods: dict[str, tuple[tuple[int, int, int], dict[str, Any]]] = {}
            for rec in records:
                raw_val = str(rec.get("Valor") or "").strip()
                raw_unit = str(rec.get("Unidad") or "").strip()
                if raw_val.upper() == "S/C":
                    continue
                val_num = _parse_positive_float(raw_val)
                unidad = raw_unit
                if val_num is None:
                    # Some 2026 ANCAP CKAN rows have Unidad/Valor columns swapped (e.g. Unidad='47,7', Valor='$/lt')
                    swapped_num = _parse_positive_float(raw_unit)
                    if swapped_num is not None and raw_val and raw_val.upper() != "S/C":
                        val_num = swapped_num
                        unidad = raw_val
                if val_num is None:
                    continue
                prod = str(rec.get("Producto") or "").strip()
                if not prod:
                    continue
                ano = _parse_int_safe(rec.get("Ano"))
                mes = _parse_int_safe(rec.get("Mes"))
                rec_id = _parse_int_safe(rec.get("_id"))
                rank = (ano, mes, rec_id)
                pkey = _norm_text(prod)
                prev = seen_prods.get(pkey)
                if prev is None or rank > prev[0]:
                    seen_prods[pkey] = (
                        rank,
                        {
                            "producto": prod,
                            "anio": ano,
                            "mes": mes,
                            "unidad": unidad,
                            "valor": round(val_num, 4),
                        },
                    )
            ancap_items = [
                entry[1]
                for entry in sorted(
                    seen_prods.values(),
                    key=lambda x: (x[0][0], x[0][1], x[1]["producto"]),
                    reverse=True,
                )
            ]
        else:
            ancap_error = f"ANCAP Precios PE no respondió correctamente (HTTP {st})."
    except Exception as exc:
        ancap_error = f"No se pudo consultar ANCAP Precios PE: {exc}"

    out: dict[str, Any] = {
        "ursea_ppi_consumidor": ursea_items,
        "ancap_precios_pe": ancap_items,
        "url_ursea": f"https://catalogodatos.gub.uy/dataset/ursea-precios-paridad-importacion",
        "url_ancap": f"https://catalogodatos.gub.uy/dataset/ancap-precios-de-combustibles",
        "resource_ursea": _URSEA_PPI_RESOURCE_ID,
        "resource_ancap": _ANCAP_PE_RESOURCE_ID,
    }
    if ursea_error:
        out["ursea_error"] = ursea_error
    if ancap_error:
        out["ancap_error"] = ancap_error

    if ursea_items or ancap_items:
        _cache_set(cache_key, out)
    return out


def fetch_parametros_oficiales_live(categoria: str = "todos") -> dict[str, Any]:
    """Fetch live official Uruguayan parameters: BPS, fuels (URSEA/ANCAP), and BCU rates."""
    cat = _norm_text(categoria or "todos")
    valid = ("todos", "bps", "combustibles", "cotizaciones")
    if cat not in valid:
        return {
            "error": f"Categoría inválida: '{categoria}'. Valores permitidos: {', '.join(valid)}.",
            "categorias_validas": list(valid),
        }

    out: dict[str, Any] = {
        "fuente": "Parámetros oficiales vigentes de Uruguay",
        "categoria": cat,
        "fecha_consulta": datetime.now(_UY_TZ).isoformat(timespec="seconds"),
    }
    urls_fuente: dict[str, str] = {}

    if cat in ("todos", "bps"):
        try:
            import calculos_uy  # lazy import

            if hasattr(calculos_uy, "fetch_bps_valores_live"):
                bps_data = calculos_uy.fetch_bps_valores_live()
                out["bps"] = bps_data
                if isinstance(bps_data, dict) and bps_data.get("url_fuente"):
                    urls_fuente["bps"] = str(bps_data["url_fuente"])
                else:
                    urls_fuente["bps"] = "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478"
            else:
                out["bps"] = {"error": "calculos_uy.fetch_bps_valores_live no está disponible todavía."}
                urls_fuente["bps"] = "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478"
        except Exception as exc:
            out["bps"] = {"error": f"No se pudo cargar valores BPS en vivo: {exc}"}
            urls_fuente["bps"] = "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478"

    if cat in ("todos", "combustibles"):
        comb = _fetch_combustibles_live()
        out["combustibles"] = comb
        urls_fuente["ursea_ppi"] = "https://catalogodatos.gub.uy/api/3/action/datastore_search?resource_id=" + _URSEA_PPI_RESOURCE_ID
        urls_fuente["ancap_pe"] = "https://catalogodatos.gub.uy/api/3/action/datastore_search?resource_id=" + _ANCAP_PE_RESOURCE_ID

    if cat in ("todos", "cotizaciones"):
        try:
            from economia import fetch_bcu_rates  # lazy import

            cot = fetch_bcu_rates(monedas=["USD", "EUR", "UI", "UR", "BRL", "ARS"])
            out["cotizaciones"] = cot
            urls_fuente["bcu"] = str(
                (cot or {}).get("url_fuente") or "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx"
            )
        except Exception as exc:
            out["cotizaciones"] = {"error": f"No se pudo consultar cotizaciones BCU: {exc}"}
            urls_fuente["bcu"] = "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx"

    out["urls_fuente"] = urls_fuente
    return out


# ==============================================================================
# 2. MTSS — Consejos de Salarios
# ==============================================================================

_MTSS_INDEX_URL = "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/consejos-salarios"
_MTSS_GRUPOS_BASE_URL = (
    "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/"
    "grupos-industria-comercio-actividades-general"
)

_MTSS_CANONICAL_EXTRA_GRUPOS: list[dict[str, Any]] = [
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
        "titulo": "23 Viñedos, fruticultura, horticultura, floricultura, criaderos de aves, suinos, apicultura y otras actividades no incluidas en el grupo 22 (Rurales)",
        "url": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/rural",
        "canonico": True,
    },
    {
        "grupo": 24,
        "titulo": "24 Forestación (incluidos bosques, montes y turberas) / Sector público y entes",
        "url": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/consejos-salarios",
        "canonico": True,
    },
]

_SECTOR_KEYWORD_ALIASES: dict[str, list[int]] = {
    "alimentos": [1],
    "panaderia": [1],
    "bebidas": [1],
    "tabaco": [1],
    "molino": [1],
    "frigorifico": [2],
    "carne": [2],
    "carnico": [2],
    "pesca": [3],
    "pesquero": [3],
    "textil": [4],
    "cuero": [5],
    "calzado": [5],
    "vestimenta": [5],
    "madera": [6],
    "celulosa": [6],
    "papel": [6],
    "quimica": [7],
    "farmacia": [7],
    "medicamento": [7],
    "laboratorio": [7],
    "combustible": [7],
    "metalurgica": [8],
    "taller": [8],
    "mecanico": [8],
    "metalico": [8],
    "maquinaria": [8],
    "construccion": [9],
    "obra": [9],
    "albanil": [9],
    "sanitaria": [9],
    "comercio": [10, 11],
    "tienda": [10],
    "supermercado": [10, 11],
    "venta": [10],
    "vendedor": [10],
    "ferreteria": [10],
    "libreria": [10],
    "free shop": [10],
    "almacen": [11],
    "minimercado": [11],
    "gastronomia": [12],
    "restaurante": [12],
    "restoran": [12],
    "hotel": [12],
    "bar": [12],
    "turismo": [12],
    "cocina": [12],
    "mozo": [12],
    "transporte": [13],
    "camion": [13],
    "omnibus": [13],
    "taxi": [13],
    "logistica": [13],
    "chofer": [13],
    "flete": [13],
    "cadete": [13],
    "banca": [14],
    "banco": [14],
    "financiero": [14],
    "seguros": [14],
    "salud": [15],
    "mutualista": [15],
    "enfermer": [15],
    "medico": [15],
    "sanatorio": [15],
    "clinica": [15],
    "educacion": [16],
    "colegio": [16],
    "liceo privado": [16],
    "ensenanza": [16],
    "grafica": [17],
    "imprenta": [17],
    "comunicacion": [18],
    "cultura": [18],
    "prensa": [18],
    "radio": [18],
    "software": [19],
    "informatica": [19],
    "programador": [19],
    "call center": [19],
    "servicios": [19],
    "limpieza": [19],
    "seguridad": [19],
    "vigilancia": [19],
    "consultora": [19],
    "tecnico": [19],
    "gremial": [20],
    "deportiva": [20],
    "club": [20],
    "domestico": [21],
    "domestica": [21],
    "servicio domestico": [21],
    "rural": [22, 23],
    "campo": [22],
    "tambo": [22],
    "agro": [22, 23],
    "peon": [22],
    "forestacion": [24],
    "entes": [24],
}


def _fetch_mtss_catalog_live() -> tuple[list[dict[str, Any]], str]:
    cache_key = ("mtss_consejos_catalog",)
    cached = _cache_get(cache_key, _TTL_12H)
    if cached is not None:
        return cached, ""

    grupos_map: dict[int, dict[str, Any]] = {}
    errors: list[str] = []
    link_re = re.compile(
        r'href=["\'](/ministerio-trabajo-seguridad-social/tematica/(\d+)-[^"\']+)["\'][^>]*>(.*?)</a>',
        flags=re.I | re.S,
    )
    for page in (0, 1, 2):
        url = f"{_MTSS_GRUPOS_BASE_URL}?page={page}"
        try:
            st, body, _ = _http_get(url, timeout=12)
            if st != 200:
                errors.append(f"pág. {page} HTTP {st}")
                continue
            for href, num_str, raw_title in link_re.findall(body):
                num = _parse_int_safe(num_str)
                if num < 1 or num > 30:
                    continue
                if num in grupos_map:
                    continue
                title = _clean_html_text(raw_title).replace("\ufeff", "").strip()
                if not title or len(title) < 3:
                    continue
                # Skip subgrupo links that may happen to share a number slug if they don't start with "{num} "
                if not re.match(rf"^\s*{num}\b", title):
                    continue
                grupos_map[num] = {
                    "grupo": num,
                    "titulo": title,
                    "url": urllib.parse.urljoin(_GUB_UY_BASE, href),
                }
        except Exception as exc:
            errors.append(f"pág. {page}: {exc}")

    scraped_ok = bool(grupos_map)
    for extra in _MTSS_CANONICAL_EXTRA_GRUPOS:
        if extra["grupo"] not in grupos_map:
            grupos_map[extra["grupo"]] = dict(extra)

    catalog = [grupos_map[k] for k in sorted(grupos_map.keys())]
    if scraped_ok:
        _cache_set(cache_key, catalog)
    err = "; ".join(errors) if (not scraped_ok and errors) else ""
    return catalog, err


def _fetch_mtss_group_detail_live(grupo_info: dict[str, Any]) -> dict[str, Any]:
    url = str(grupo_info.get("url") or "").strip()
    if not url:
        return {"grupo": grupo_info.get("grupo"), "titulo": grupo_info.get("titulo"), "subgrupos": [], "documentos": []}

    cache_key = ("mtss_grupo_detail", url)
    cached = _cache_get(cache_key, _TTL_6H)
    if cached is not None:
        return dict(cached, desde_cache=True)

    try:
        st, page_html, _ = _http_get(url, timeout=12)
        if st != 200:
            return {
                "grupo": grupo_info.get("grupo"),
                "titulo": grupo_info.get("titulo"),
                "url": url,
                "error": f"No se pudo leer la página del grupo (HTTP {st}).",
                "subgrupos": [],
                "documentos": [],
            }
        main_html = _extract_main_html(page_html)
        subgrupos: list[dict[str, str]] = []
        documentos: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        g_num = grupo_info.get("grupo")

        for href, raw_txt in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', main_html, flags=re.I | re.S):
            if href.startswith("#") or href.startswith("?"):
                continue
            titulo = _clean_html_text(raw_txt)
            if not titulo or len(titulo) < 3:
                continue
            t_norm = _norm_text(titulo)
            if any(skip in t_norm for skip in ("compartir", "imprimir", "subir", "pagina actual", "siguiente pagina")):
                continue
            full_url = urllib.parse.urljoin(_GUB_UY_BASE, href)
            if full_url in seen_urls or full_url == url:
                continue

            # Exclude the sidebar list of top-level groups 1..20
            m_top = re.search(r"/tematica/(\d+)-[^/]+$", full_url)
            if m_top and re.match(rf"^\s*{m_top.group(1)}\s+[A-ZÁÉÍÓÚÑ]", titulo):
                # Distinguish subgrupo links like "1 Tiendas" from top-level group links like "10 Comercio en general"
                is_other_top = (
                    int(m_top.group(1)) != g_num
                    and any(
                        kw in t_norm
                        for kw in (
                            "procesamiento y conservacion", "industria frigorifica", "pesca",
                            "industria textil", "industrias del cuero", "industria de la madera",
                            "industria quimica", "industria de productos metalicos",
                            "industria de la construccion", "comercio en general",
                            "comercio minorista de la alimentacion", "hoteles, restoranes",
                            "transporte y almacenamiento", "intermediacion financiera",
                            "servicios de salud", "servicios de ensenanza", "industria grafica",
                            "servicios culturales", "servicios profesionales",
                            "entidades gremiales",
                        )
                    )
                )
                if is_other_top or int(m_top.group(1)) == g_num:
                    continue

            if any(skip in full_url for skip in (
                "/tematica/consejos-salarios-negociacion-colectiva",
                "/tematica/grupos-industria-comercio-actividades-general",
            )):
                continue

            seen_urls.add(full_url)
            is_doc = (
                full_url.lower().endswith(".pdf")
                or any(kw in t_norm for kw in ("laudo", "acta", "ajuste", "convenio", "decreto", "ronda", "salario", "resolucion", "acuerdo"))
                or any(seg in full_url.lower() for seg in ("/documentos/", "/sites/default/files/", "/laudos/", "/actas/"))
            )
            if is_doc:
                documentos.append({"titulo": titulo[:200], "url": full_url})
            elif "/ministerio-trabajo-seguridad-social/tematica/" in full_url:
                if "integrantes-grupo" not in full_url and "protocolo-coronavirus" not in full_url:
                    subgrupos.append({"titulo": titulo[:200], "url": full_url})

        res = {
            "grupo": g_num,
            "titulo": grupo_info.get("titulo"),
            "url": url,
            "subgrupos": subgrupos[:20],
            "documentos": documentos[:20],
        }
        _cache_set(cache_key, res)
        return res
    except Exception as exc:
        return {
            "grupo": grupo_info.get("grupo"),
            "titulo": grupo_info.get("titulo"),
            "url": url,
            "error": f"Error al leer detalle del grupo: {exc}",
            "subgrupos": [],
            "documentos": [],
        }


def search_consejos_salarios_live(
    query: str = "",
    grupo: int | None = None,
    limit: int = 8,
) -> dict[str, Any]:
    """Search live MTSS Consejos de Salarios groups, subgrupos, laudos, actas, and ajustes."""
    lim = max(1, min(int(limit or 8), 25))
    q_clean = (query or "").strip()
    q_norm = _norm_text(q_clean)
    catalog, cat_err = _fetch_mtss_catalog_live()

    target_grupo: int | None = None
    if grupo is not None:
        try:
            target_grupo = int(grupo)
        except (TypeError, ValueError):
            target_grupo = None
    elif q_norm:
        m_g = re.search(r"\bgrupo\s*(\d{1,2})\b", q_norm)
        if m_g:
            target_grupo = int(m_g.group(1))

    scored: list[tuple[float, dict[str, Any]]] = []
    if target_grupo is not None and not (q_norm and re.sub(r"\bgrupo\s*\d{1,2}\b", "", q_norm).strip()):
        for item in catalog:
            if item["grupo"] == target_grupo:
                scored.append((100.0, item))
    elif q_norm:
        q_tokens = _tokenize(q_norm, min_len=3)
        alias_boost: dict[int, float] = {}
        for kw, g_list in _SECTOR_KEYWORD_ALIASES.items():
            kw_norm = _norm_text(kw)
            if kw_norm in q_norm:
                for g_num in g_list:
                    alias_boost[g_num] = alias_boost.get(g_num, 0.0) + (8.0 if " " in kw_norm else 5.0)
        if target_grupo is not None:
            alias_boost[target_grupo] = alias_boost.get(target_grupo, 0.0) + 50.0

        for item in catalog:
            g_num = item["grupo"]
            t_norm = _norm_text(item["titulo"])
            score = alias_boost.get(g_num, 0.0)
            for tok in q_tokens:
                if tok in t_norm:
                    score += 3.0
            if score > 0:
                scored.append((score, item))
        scored.sort(key=lambda x: (-x[0], x[1]["grupo"]))
    else:
        scored = [(1.0, item) for item in catalog]

    matched_groups = [dict(it, score=round(sc, 2)) for sc, it in scored[:lim]]
    details: list[dict[str, Any]] = []
    for mg in matched_groups[:2]:
        details.append(_fetch_mtss_group_detail_live(mg))

    out: dict[str, Any] = {
        "fuente": "MTSS — Consejos de Salarios",
        "query": q_clean,
        "grupo_solicitado": target_grupo,
        "grupos_encontrados": matched_groups,
        "detalle_grupos": details,
        "total_grupos_catalogo": len(catalog),
        "url_indice": _MTSS_INDEX_URL,
        "url_fuente": details[0]["url"] if details and details[0].get("url") else _MTSS_GRUPOS_BASE_URL,
    }
    if cat_err:
        out["aviso"] = cat_err
    return out


# ==============================================================================
# 3. UAIP — Unidad de Acceso a la Información Pública
# ==============================================================================

_UAIP_NORMATIVA_URL = "https://www.gub.uy/unidad-acceso-informacion-publica/institucional/normativa"


def _classify_uaip_tipo(title: str, url: str) -> str:
    combined = _norm_text(f"{title} {url}")
    if "dictamen" in combined:
        return "Dictamen"
    if "resolucion" in combined:
        return "Resolución"
    return "Normativa"


def _fetch_uaip_page_excerpt(url: str, max_chars: int = 450) -> str:
    cache_key = ("uaip_excerpt", url)
    cached = _cache_get(cache_key, _TTL_6H)
    if cached is not None:
        return cached
    try:
        st, page_html, _ = _http_get(url, timeout=10)
        if st != 200:
            return ""
        main_html = _extract_main_html(page_html)
        # Drop breadcrumb / nav lists before extracting main prose
        main_html = re.sub(r"<(nav|header|footer|aside)\b[^>]*>.*?</\1>", " ", main_html, flags=re.I | re.S)
        txt = _clean_html_text(main_html)
        # Strip typical gub.uy header lines if present
        txt = re.sub(r"^Inicio\s+.*?\n", "", txt, flags=re.I)
        excerpt = txt[:max_chars].strip()
        if len(txt) > max_chars:
            excerpt = excerpt.rstrip(".,; ") + "…"
        if excerpt:
            _cache_set(cache_key, excerpt)
        return excerpt
    except Exception:
        return ""


def _search_uaip_reservada_ckan(query: str = "", limit: int = 8) -> tuple[list[dict[str, Any]], int, str]:
    generic_words = {
        "informacion", "reservada", "reservadas", "reservado", "reservados",
        "clasificada", "clasificadas", "uaip", "lista", "listado", "acceso", "publica",
    }
    q_specific = " ".join(t for t in _tokenize(query, min_len=3) if t not in generic_words).strip()
    cache_key = ("uaip_reservada_ckan", q_specific, limit)
    cached = _cache_get(cache_key, _TTL_30M)
    if cached is not None:
        return cached

    try:
        st, data = _ckan_search(
            _UAIP_RESERVADA_RESOURCE_ID,
            query=q_specific,
            limit=limit,
            timeout=12,
        )
        if st != 200 or not data.get("success"):
            return [], 0, f"Registro de información reservada no respondió (HTTP {st})."
        res_obj = data.get("result") or {}
        total = _parse_int_safe(res_obj.get("total"))
        rows: list[dict[str, Any]] = []
        for rec in (res_obj.get("records") or [])[:limit]:
            rows.append(
                {
                    "anio_informe": str(rec.get("Año Informe") or "").strip(),
                    "mes_informe": str(rec.get("Mes informe") or "").strip(),
                    "organismo": str(rec.get("Nombre Unidad Ejecutora o dependencia u organismo") or rec.get("Nombre Inciso") or "").strip(),
                    "nombre_corto": str(rec.get("Nombre corto") or "").strip(),
                    "inciso": str(rec.get("Nombre Inciso") or rec.get("Inciso") or "").strip(),
                    "grupo_organismos": str(rec.get("Grupo de organismos") or "").strip(),
                    "reserva": str(rec.get("Reserva") or "").strip(),
                    "contenido_tematico": str(rec.get("Contenido tematico") or "").strip()[:300],
                    "resolucion": str(rec.get("Resolucion") or "").strip(),
                    "fecha_resolucion": str(rec.get("Fecha Resolucion") or "").strip(),
                    "comentarios": str(rec.get("Comentarios") or "").strip()[:200],
                }
            )
        packed = (rows, total, "")
        _cache_set(cache_key, packed)
        return packed
    except Exception as exc:
        return [], 0, f"No se pudo consultar el registro CKAN de información reservada: {exc}"


def search_uaip_live(
    query: str = "",
    tipo: str = "todos",
    incluir_reservada: bool = False,
    limit: int = 8,
) -> dict[str, Any]:
    """Search live UAIP normativa (resoluciones, dictámenes) and optional CKAN reservada registry."""
    lim = max(1, min(int(limit or 8), 20))
    q_clean = (query or "").strip()
    q_norm = _norm_text(q_clean)
    tipo_norm = _norm_text(tipo or "todos")

    url = _UAIP_NORMATIVA_URL
    if q_clean:
        url = f"{_UAIP_NORMATIVA_URL}?search_api_fulltext={urllib.parse.quote_plus(q_clean)}"

    cache_key = ("uaip_normativa_list", url)
    raw_items = _cache_get(cache_key, _TTL_30M)
    err_msg = ""
    if raw_items is None:
        raw_items = []
        try:
            st, page_html, _ = _http_get(url, timeout=12)
            if st == 200:
                seen_urls: set[str] = set()
                for href, raw_title in re.findall(
                    r'href=["\'](/unidad-acceso-informacion-publica/institucional/normativa/[^"\']+)["\'][^>]*>(.*?)</a>',
                    page_html,
                    flags=re.I | re.S,
                ):
                    clean_href = href.split("#", 1)[0].rstrip("/")
                    if clean_href.endswith("/institucional/normativa"):
                        continue
                    full_url = urllib.parse.urljoin(_GUB_UY_BASE, clean_href)
                    if full_url in seen_urls:
                        continue
                    titulo = _clean_html_text(raw_title)
                    if not titulo or len(titulo) < 5:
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
                    _cache_set(cache_key, raw_items)
            else:
                err_msg = f"UAIP normativa no respondió correctamente (HTTP {st})."
        except Exception as exc:
            err_msg = f"No se pudo consultar UAIP normativa: {exc}"

    items = [dict(it) for it in raw_items]
    if tipo_norm in ("resolucion", "dictamen", "normativa"):
        items = [it for it in items if _norm_text(it["tipo"]) == tipo_norm]

    items = items[:lim]
    if q_clean and items:
        for it in items[:2]:
            extracto = _fetch_uaip_page_excerpt(it["url"], max_chars=450)
            if extracto:
                it["extracto"] = extracto

    want_reservada = (
        bool(incluir_reservada)
        or tipo_norm == "reservada"
        or "reservad" in q_norm
        or "clasificad" in q_norm
    )
    info_reservada: list[dict[str, Any]] = []
    total_reservada = 0
    reservada_err = ""
    if want_reservada:
        info_reservada, total_reservada, reservada_err = _search_uaip_reservada_ckan(q_clean, limit=lim)

    out: dict[str, Any] = {
        "fuente": "UAIP — Unidad de Acceso a la Información Pública",
        "query": q_clean,
        "tipo": tipo_norm,
        "items": items,
        "informacion_reservada": info_reservada,
        "url_fuente": _UAIP_NORMATIVA_URL,
    }
    if want_reservada:
        out["total_reservada"] = total_reservada
        out["url_reservada_ckan"] = f"https://catalogodatos.gub.uy/api/3/action/datastore_search?resource_id={_UAIP_RESERVADA_RESOURCE_ID}"
    if err_msg:
        out["aviso"] = err_msg
    if reservada_err:
        out["aviso_reservada"] = reservada_err
    return out


# ==============================================================================
# 4. TCR — Tribunal de Cuentas de la República
# ==============================================================================

_TCR_RESOLUCIONES_URL = f"{_TCR_BASE}/resoluciones.php"


def _extract_tcr_links(page_html: str, origen: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    link_re = re.compile(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', flags=re.I | re.S)
    for href, raw_txt in link_re.findall(page_html or ""):
        href_clean = href.strip()
        if not href_clean or href_clean.startswith("#") or href_clean.lower().startswith("javascript:"):
            continue
        titulo = re.sub(r"\s+", " ", _clean_html_text(raw_txt)).strip()
        hl = href_clean.lower()
        tl = _norm_text(titulo)
        if hl.rstrip("/") == "resoluciones.php" or "consultas de resoluciones" in tl:
            continue
        is_relevant = (
            hl.endswith(".pdf")
            or "documentos/" in hl
            or "resoluciones_destacadas.php" in hl
            or "ver_resolucion" in hl
            or "carpeta" in tl
            or "resolucion" in tl
            or "dictamen" in tl
            or "res." in tl
            or "acta" in tl
            or "observacion" in tl
        )
        if not is_relevant:
            continue
        if tl in ("resoluciones", "resoluciones destacadas", "normativa", "inicio", "memoria anual"):
            continue
        full_url = urllib.parse.urljoin(f"{_TCR_BASE}/", href_clean)
        key = (full_url, titulo[:120])
        if key in seen:
            continue
        seen.add(key)
        m_fecha = re.search(r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\b20\d{2}\b)", f"{titulo} {href_clean}")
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


def _fetch_tcr_base_items(solo_urgente: bool = False) -> tuple[list[dict[str, Any]], list[str]]:
    now_uy = datetime.now(_UY_TZ).date()
    cur_y, cur_m = now_uy.year, now_uy.month
    if cur_m == 1:
        prev_y, prev_m = cur_y - 1, 12
    else:
        prev_y, prev_m = cur_y, cur_m - 1

    cache_key = ("tcr_base_items", cur_y, cur_m, bool(solo_urgente))
    cached = _cache_get(cache_key, _TTL_30M)
    if cached is not None:
        return cached

    collected: list[dict[str, Any]] = []
    errors: list[str] = []

    # 1. Home page
    try:
        st, body, _ = _http_get(f"{_TCR_BASE}/", encoding=None, timeout=12)
        if st == 200:
            collected.extend(_extract_tcr_links(body, "portada"))
        else:
            errors.append(f"portada HTTP {st}")
    except Exception as exc:
        errors.append(f"portada: {exc}")

    # 2. Resoluciones destacadas (current month & previous month in UY UTC-3)
    for y, m in ((cur_y, cur_m), (prev_y, prev_m)):
        dest_url = f"{_TCR_BASE}/resoluciones_destacadas.php?mes={m}&anio={y}"
        try:
            st, body, _ = _http_get(dest_url, encoding=None, timeout=12)
            if st == 200:
                collected.extend(_extract_tcr_links(body, f"destacadas_{y}_{m:02d}"))
            else:
                errors.append(f"destacadas {y}-{m:02d} HTTP {st}")
        except Exception as exc:
            errors.append(f"destacadas {y}-{m:02d}: {exc}")

    # 3. Search form POST (last 90 days)
    f_desde = (now_uy - timedelta(days=90)).isoformat()
    f_hasta = now_uy.isoformat()
    tipo_param = "urgente" if solo_urgente else "tribunal"
    post_url = f"{_TCR_RESOLUCIONES_URL}?tipo={tipo_param}"
    if solo_urgente:
        payload = {"fecha_desde_urg": f_desde, "fecha_hasta_urg": f_hasta}
    else:
        payload = {"fecha_desde": f_desde, "fecha_hasta": f_hasta, "busqueda": ""}
    try:
        st, body, _ = _http_get(
            post_url,
            data=urllib.parse.urlencode(payload).encode("utf-8"),
            headers={"Content-Type": "application/x-www-form-urlencoded", "Referer": post_url},
            encoding=None,
            timeout=12,
        )
        if st == 200:
            collected.extend(_extract_tcr_links(body, f"resoluciones_{tipo_param}"))
        else:
            errors.append(f"resoluciones POST HTTP {st}")
    except Exception as exc:
        errors.append(f"resoluciones POST: {exc}")

    # Deduplicate by URL
    deduped: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for it in collected:
        u = it["url"]
        if u in seen_urls:
            continue
        seen_urls.add(u)
        deduped.append(it)

    packed = (deduped, errors)
    if deduped:
        _cache_set(cache_key, packed)
    return packed


def search_tcr_live(
    query: str = "",
    organismo: str = "",
    solo_urgente: bool = False,
    limit: int = 8,
) -> dict[str, Any]:
    """Search live resolutions from Uruguay's Tribunal de Cuentas (TCR)."""
    lim = max(1, min(int(limit or 8), 25))
    q_clean = (query or "").strip()
    org_clean = (organismo or "").strip()
    items, errors = _fetch_tcr_base_items(solo_urgente=solo_urgente)

    # Also attempt a targeted POST when query or organismo is given
    if q_clean or org_clean:
        now_uy = datetime.now(_UY_TZ).date()
        f_desde = (now_uy - timedelta(days=90)).isoformat()
        f_hasta = now_uy.isoformat()
        tipo_param = "urgente" if solo_urgente else "tribunal"
        post_url = f"{_TCR_RESOLUCIONES_URL}?tipo={tipo_param}"
        cache_key = ("tcr_post", tipo_param, _norm_text(q_clean), _norm_text(org_clean), f_hasta)
        extra_items = _cache_get(cache_key, _TTL_30M)
        if extra_items is None:
            extra_items = []
            if solo_urgente:
                payload = {
                    "fecha_desde_urg": f_desde,
                    "fecha_hasta_urg": f_hasta,
                    "organismo_urg": org_clean,
                }
            else:
                payload = {
                    "fecha_desde": f_desde,
                    "fecha_hasta": f_hasta,
                    "organismo": org_clean,
                    "busqueda": q_clean,
                }
            try:
                st, body, _ = _http_get(
                    post_url,
                    data=urllib.parse.urlencode(payload).encode("utf-8"),
                    headers={"Content-Type": "application/x-www-form-urlencoded", "Referer": post_url},
                    encoding=None,
                    timeout=12,
                )
                if st == 200:
                    extra_items = _extract_tcr_links(body, f"consulta_{tipo_param}")
                    _cache_set(cache_key, extra_items)
            except Exception as exc:
                errors.append(f"consulta dirigida: {exc}")
        if extra_items:
            existing_urls = {it["url"] for it in items}
            items = list(items)
            for it in extra_items:
                if it["url"] not in existing_urls:
                    items.append(it)
                    existing_urls.add(it["url"])

    # Filter collected items against query / organismo tokens
    has_filter = bool(q_clean or org_clean)
    if has_filter:
        tokens = _tokenize(f"{q_clean} {org_clean}", min_len=3)
        if tokens:
            scored: list[tuple[int, dict[str, Any]]] = []
            for it in items:
                hay = _norm_text(f"{it.get('titulo', '')} {it.get('url', '')} {it.get('fecha', '')}")
                hits = sum(1 for tok in tokens if tok in hay)
                if hits > 0:
                    scored.append((hits, it))
            scored.sort(key=lambda x: (-x[0], not x[1].get("es_pdf", False)))
            matched = [it for _, it in scored]
        else:
            matched = list(items)
    else:
        matched = list(items)

    necesita_complemento = has_filter and len(matched) < 2
    out: dict[str, Any] = {
        "fuente": "Tribunal de Cuentas de la República (TCR)",
        "query": q_clean,
        "organismo": org_clean,
        "solo_urgente": bool(solo_urgente),
        "items": matched[:lim],
        "necesita_complemento_web": necesita_complemento,
        "url_fuente": _TCR_RESOLUCIONES_URL,
    }
    if errors and not matched:
        out["aviso"] = "; ".join(errors[:3])
    return out


# ==============================================================================
# 5. Defensa del Consumidor (SIPC 2026 + MEF noticias + canales oficiales)
# ==============================================================================

_MEF_NOTICIAS_URL = "https://www.gub.uy/ministerio-economia-finanzas/comunicacion/noticias"


def search_defensa_consumidor_live(
    query: str = "",
    modo: str = "todos",
    limit: int = 8,
) -> dict[str, Any]:
    """Search live SIPC 2026 products/establishments, MEF consumer alerts, and official channels."""
    lim = max(1, min(int(limit or 8), 25))
    q_clean = (query or "").strip()
    m_norm = _norm_text(modo or "todos")
    if m_norm not in ("todos", "precios", "derechos"):
        m_norm = "todos"

    out: dict[str, Any] = {
        "fuente": "Defensa del Consumidor (MEF / SIPC 2026)",
        "query": q_clean,
        "modo": m_norm,
        "canales_oficiales": {
            "portal_precios": "https://www.precios.uy/",
            "ley_relaciones_consumo": "https://www.impo.com.uy/bases/leyes/17250-2000",
            "linea_atencion_gratuita": "0800 7005",
            "portal_defensa_consumidor": "https://www.gub.uy/ministerio-economia-finanzas/defensa-consumidor",
            "dataset_sipc_2026": "https://catalogodatos.gub.uy/dataset/defensa-del-consumidor-sistema-de-informacion-de-precios-al-consumidor-2026",
        },
        "url_fuente": "https://www.precios.uy/",
    }

    if m_norm in ("todos", "precios"):
        cache_key = ("sipc_2026", _norm_text(q_clean), lim)
        sipc_data = _cache_get(cache_key, _TTL_6H)
        if sipc_data is None:
            productos: list[dict[str, Any]] = []
            total_productos = 0
            total_establecimientos = 0
            sipc_err = ""
            try:
                st, data = _ckan_search(
                    _SIPC_PRODUCTOS_RESOURCE_ID,
                    query=q_clean,
                    limit=lim,
                    timeout=12,
                )
                if st == 200 and data.get("success"):
                    res_obj = data.get("result") or {}
                    total_productos = _parse_int_safe(res_obj.get("total"))
                    for rec in (res_obj.get("records") or [])[:lim]:
                        productos.append(
                            {
                                "id_producto": str(rec.get("id.producto") or rec.get("_id") or "").strip(),
                                "producto": str(rec.get("producto") or "").strip(),
                                "marca": str(rec.get("marca") or "").strip(),
                                "especificacion": str(rec.get("especificacion") or "").strip(),
                                "nombre": str(rec.get("nombre") or "").strip(),
                            }
                        )
                else:
                    sipc_err = f"SIPC Productos no respondió (HTTP {st})."
            except Exception as exc:
                sipc_err = f"No se pudo consultar SIPC Productos: {exc}"

            est_cache_key = ("sipc_2026_estab_total",)
            cached_est = _cache_get(est_cache_key, _TTL_6H)
            if cached_est is not None:
                total_establecimientos = cached_est
            else:
                try:
                    st_e, data_e = _ckan_search(_SIPC_ESTABLECIMIENTOS_RESOURCE_ID, limit=1, timeout=10)
                    if st_e == 200 and data_e.get("success"):
                        total_establecimientos = _parse_int_safe((data_e.get("result") or {}).get("total"))
                        if total_establecimientos > 0:
                            _cache_set(est_cache_key, total_establecimientos)
                except Exception:
                    pass

            sipc_data = {
                "productos": productos,
                "total_productos_encontrados": total_productos,
                "total_establecimientos_sipc": total_establecimientos,
                "resource_productos": _SIPC_PRODUCTOS_RESOURCE_ID,
                "resource_establecimientos": _SIPC_ESTABLECIMIENTOS_RESOURCE_ID,
            }
            if sipc_err:
                sipc_data["error"] = sipc_err
            else:
                _cache_set(cache_key, sipc_data)
        out["sipc"] = sipc_data

    if m_norm in ("todos", "derechos"):
        news_q = q_clean if q_clean else "consumidor"
        news_url = f"{_MEF_NOTICIAS_URL}?search_api_fulltext={urllib.parse.quote_plus(news_q)}"
        cache_key_n = ("mef_noticias_consumidor", _norm_text(news_q), lim)
        noticias = _cache_get(cache_key_n, _TTL_30M)
        news_err = ""
        if noticias is None:
            noticias = []
            try:
                st, body, _ = _http_get(news_url, timeout=12)
                if st == 200:
                    main_html = _extract_main_html(body)
                    seen_urls: set[str] = set()
                    for href, raw_t in re.findall(
                        r'href=["\'](/ministerio-economia-finanzas/comunicacion/noticias/[^"\']+)["\'][^>]*>(.*?)</a>',
                        main_html,
                        flags=re.I | re.S,
                    ):
                        clean_href = href.split("#", 1)[0].rstrip("/")
                        if clean_href.endswith("/comunicacion/noticias"):
                            continue
                        full_url = urllib.parse.urljoin(_GUB_UY_BASE, clean_href)
                        if full_url in seen_urls:
                            continue
                        titulo = _clean_html_text(raw_t)
                        if not titulo or len(titulo) < 8:
                            continue
                        seen_urls.add(full_url)
                        noticias.append({"titulo": titulo[:220], "url": full_url})
                    noticias = noticias[:lim]
                    if noticias:
                        _cache_set(cache_key_n, noticias)
                else:
                    news_err = f"MEF noticias no respondió correctamente (HTTP {st})."
            except Exception as exc:
                news_err = f"No se pudo consultar noticias del MEF: {exc}"
        out["noticias_mef"] = noticias
        if news_err:
            out["aviso_noticias"] = news_err

    return out


# ==============================================================================
# 6. IMPO — Localizador y lector JSON en vivo con notas de vigencia
# ==============================================================================

_IMPO_TIPO_MAP = {
    "ley": "leyes",
    "leyes": "leyes",
    "decreto": "decretos",
    "decretos": "decretos",
    "codigo": "codigos",
    "codigos": "codigos",
    "constitucion": "constitucion",
}


def _normalize_impo_tipo(tipo: str) -> str:
    t = _norm_text(tipo or "leyes")
    return _IMPO_TIPO_MAP.get(t, "leyes")


def _extract_impo_ref_from_search(results: Any) -> tuple[str, str, str] | None:
    pattern = re.compile(r"/bases/(leyes|decretos|codigos|constitucion)/(\d+)-(\d+)", flags=re.I)
    candidates: list[str] = []
    if isinstance(results, str):
        candidates.append(results)
    elif isinstance(results, dict):
        for key in ("results", "items", "data", "resultados"):
            if isinstance(results.get(key), list):
                results = results[key]
                break
        else:
            for key in ("url", "link", "href", "snippet"):
                if results.get(key):
                    candidates.append(str(results[key]))
    if isinstance(results, list):
        for item in results:
            if isinstance(item, str):
                candidates.append(item)
            elif isinstance(item, dict):
                for key in ("url", "link", "href", "body", "snippet"):
                    if item.get(key):
                        candidates.append(str(item[key]))
    for text in candidates:
        m = pattern.search(text)
        if m:
            return m.group(1).lower(), m.group(2), m.group(3)
    return None


def _resolve_impo_target(
    query: str,
    tipo: str,
    nro: str,
    anio: str,
    web_search_fn: Any = None,
) -> tuple[str, str, str] | None:
    # 1. Direct (tipo, nro, anio)
    nro_digits = "".join(ch for ch in str(nro or "") if ch.isdigit())
    anio_digits = "".join(ch for ch in str(anio or "") if ch.isdigit())
    if nro_digits and anio_digits:
        return _normalize_impo_tipo(tipo or "leyes"), nro_digits, anio_digits

    q_clean = (query or "").strip()
    if not q_clean:
        return None

    # 2. Lazy call to mapa_estado.resolve_impo_alias(query)
    try:
        import mapa_estado  # lazy import

        if hasattr(mapa_estado, "resolve_impo_alias"):
            alias_res = mapa_estado.resolve_impo_alias(q_clean)
            if isinstance(alias_res, (tuple, list)) and len(alias_res) >= 3:
                t_a, n_a, y_a = alias_res[0], alias_res[1], alias_res[2]
                n_digits = "".join(ch for ch in str(n_a or "") if ch.isdigit())
                y_digits = "".join(ch for ch in str(y_a or "") if ch.isdigit())
                if n_digits and y_digits:
                    return _normalize_impo_tipo(str(t_a)), n_digits, y_digits
            elif isinstance(alias_res, dict):
                t_a = alias_res.get("tipo") or "leyes"
                n_a = "".join(ch for ch in str(alias_res.get("nro") or alias_res.get("numero") or "") if ch.isdigit())
                y_a = "".join(ch for ch in str(alias_res.get("anio") or alias_res.get("año") or "") if ch.isdigit())
                if n_a and y_a:
                    return _normalize_impo_tipo(str(t_a)), n_a, y_a
                if alias_res.get("url"):
                    m_u = re.search(r"/bases/(leyes|decretos|codigos|constitucion)/(\d+)-(\d+)", str(alias_res["url"]), re.I)
                    if m_u:
                        return m_u.group(1).lower(), m_u.group(2), m_u.group(3)
    except Exception:
        pass

    # 3. Fallback via injected web_search_fn
    if callable(web_search_fn):
        try:
            search_res = web_search_fn(f"{q_clean} site:impo.com.uy/bases/")
            parsed = _extract_impo_ref_from_search(search_res)
            if parsed:
                return parsed
        except Exception:
            pass

    return None


def _norm_articulo_id(val: Any) -> str:
    s = _norm_text(str(val or ""))
    s = re.sub(r"^(art(?:iculo|\.)?\s*)", "", s)
    s = re.sub(r"[°º.\s]+", "", s)
    return s


def _map_impo_articulo(art: dict[str, Any]) -> dict[str, Any]:
    rel_url = str(art.get("urlArticulo") or "").strip()
    rel_ref = str(art.get("urlReferenciasArticulo") or "").strip()
    return {
        "nro_articulo": str(art.get("nroArticulo") or "").strip(),
        "titulo_articulo": _clean_html_text(str(art.get("tituloArticulo") or "")),
        "capitulo": _clean_html_text(str(art.get("titulosArticulo") or "")),
        "texto": _clean_html_text(str(art.get("textoArticulo") or "")),
        "notas_vigencia": _clean_html_text(str(art.get("notasArticulo") or "")),
        "url_articulo": urllib.parse.urljoin(_IMPO_BASE, rel_url) if rel_url else "",
        "url_referencias": urllib.parse.urljoin(_IMPO_BASE, rel_ref) if rel_ref else "",
    }


def find_and_read_impo_norm_live(
    query: str = "",
    tipo: str = "",
    nro: str = "",
    anio: str = "",
    articulo: str = "",
    web_search_fn: Any = None,
) -> dict[str, Any]:
    """Resolve and read a live IMPO norm JSON with per-article vigencia notes."""
    target = _resolve_impo_target(query=query, tipo=tipo, nro=nro, anio=anio, web_search_fn=web_search_fn)
    if target is None:
        return {
            "error": (
                "No se pudo identificar la norma en IMPO. Indicá tipo, número y año "
                "(o una consulta reconocida por mapa_estado / web_search_fn)."
            ),
            "query": (query or "").strip(),
            "url_portal": f"{_IMPO_BASE}/bases",
        }

    t_norm, n_norm, y_norm = target
    url_oficial = f"{_IMPO_BASE}/bases/{t_norm}/{n_norm}-{y_norm}"
    url_json = f"{url_oficial}?json=true"
    cache_key = ("impo_norm_json", t_norm, n_norm, y_norm)

    data = _cache_get(cache_key, _TTL_6H)
    desde_cache = data is not None
    if data is None:
        try:
            st, parsed = _http_json(url_json, encoding="latin-1", timeout=15, strict=False)
            if st != 200 or not isinstance(parsed, dict) or "articulos" not in parsed:
                return {
                    "error": f"IMPO no devolvió la norma {t_norm}/{n_norm}-{y_norm} (HTTP {st}).",
                    "url_oficial": url_oficial,
                }
            data = parsed
            _cache_set(cache_key, data)
        except Exception as exc:
            return {
                "error": f"No se pudo leer la norma en IMPO ({url_oficial}): {exc}",
                "url_oficial": url_oficial,
            }

    raw_arts = data.get("articulos") or []
    art_id_req = _norm_articulo_id(articulo)
    selected_arts: list[dict[str, Any]] = []

    if art_id_req:
        exact_idxs = [
            i for i, a in enumerate(raw_arts)
            if _norm_articulo_id(a.get("nroArticulo")) == art_id_req
        ]
        if not exact_idxs:
            # Soft fallback for bis/ter/roman formats
            exact_idxs = [
                i for i, a in enumerate(raw_arts)
                if art_id_req in _norm_articulo_id(a.get("nroArticulo"))
            ]
        if exact_idxs:
            chosen_idxs: list[int] = list(exact_idxs)
            if len(chosen_idxs) == 1:
                idx = chosen_idxs[0]
                for neighbor in (idx - 1, idx + 1):
                    if 0 <= neighbor < len(raw_arts) and neighbor not in chosen_idxs:
                        chosen_idxs.append(neighbor)
                chosen_idxs.sort()
            selected_arts = [_map_impo_articulo(raw_arts[i]) for i in chosen_idxs[:8]]
    elif (query or "").strip():
        q_tokens = _tokenize(query, min_len=3)
        if q_tokens:
            scored_arts: list[tuple[int, int, dict[str, Any]]] = []
            for idx, a in enumerate(raw_arts):
                hay = _norm_text(
                    " ".join(
                        [
                            str(a.get("tituloArticulo") or ""),
                            str(a.get("titulosArticulo") or ""),
                            str(a.get("textoArticulo") or ""),
                            str(a.get("notasArticulo") or ""),
                        ]
                    )
                )
                score = sum(1 for tok in q_tokens if tok in hay)
                if score > 0:
                    scored_arts.append((score, -idx, a))
            scored_arts.sort(key=lambda x: (x[0], x[1]), reverse=True)
            if scored_arts:
                selected_arts = [_map_impo_articulo(a) for _, _, a in scored_arts[:8]]
        if not selected_arts:
            selected_arts = [_map_impo_articulo(a) for a in raw_arts[:8]]
    else:
        selected_arts = [_map_impo_articulo(a) for a in raw_arts[:8]]

    out: dict[str, Any] = {
        "fuente": "IMPO — Banco de Datos Normativo",
        "id": str(data.get("id") or f"{t_norm}/{n_norm}-{y_norm}"),
        "tipo_norma": str(data.get("tipoNorma") or t_norm).strip(),
        "nro_norma": str(data.get("nroNorma") or n_norm).strip(),
        "anio_norma": str(data.get("anioNorma") or y_norm).strip(),
        "nombre_norma": _clean_html_text(str(data.get("nombreNorma") or "")),
        "leyenda": _clean_html_text(str(data.get("leyenda") or "")),
        "fecha_promulgacion": str(data.get("fechaPromulgacion") or "").strip(),
        "fecha_publicacion": str(data.get("fechaPublicacion") or "").strip(),
        "referencias_norma": _clean_html_text(str(data.get("referenciasNorma") or "")),
        "total_articulos": len(raw_arts),
        "articulos": selected_arts,
        "url_oficial": url_oficial,
        "desde_cache": desde_cache,
    }
    if articulo and not selected_arts:
        out["aviso"] = f"No se encontró el artículo '{articulo}' en {out['tipo_norma']} {out['nro_norma']}/{out['anio_norma']}."
    return out
