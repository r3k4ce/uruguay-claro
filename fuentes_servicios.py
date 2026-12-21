"""Live Uruguayan civic services connectors for Uruguay Claro.

Covers:
1. RUPE (ARCE Registro Único de Proveedores del Estado 2026) + ARCE awards cross-reference.
2. Tarifas públicas (UTE 2026, SUCIVE 2026, URSEA/ANCAP fuels, official service channels).
3. Salud cobertura (MSP PIAS CKAN DataStore + FTM 2026 ordenanzas + FNR links).
4. Educación (ANEP DGES, DGEIP, DGETP/UTU, CFE live CKAN DataStore).
5. Seguridad (Ministerio del Interior — homicidios, delitos sexuales, sistema carcelario).
6. Clima / Alertas (INUMET homepage embedded alert status in real time).

Python stdlib only + lazy imports of db / calculos_uy / fuentes_institucionales.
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
import urllib.parse
import urllib.request
from collections import Counter, OrderedDict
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
_CACHE_MAX = 180

_TTL_15M = 900
_TTL_6H = 21600
_TTL_12H = 43200

_CKAN_BASE = "https://catalogodatos.gub.uy/api/3/action"
_RUPE_PKG = "arce-registro-unico-de-proveedores-del-estado-rupe-2026"
_RUPE_FALLBACK_RID = "5c8f7919-bfaf-4ab0-b2e5-93a951139ab2"  # Nov 2026

_PIAS_RID = "48ac2fc8-62c1-458c-98b3-8d90808aed5e"
_MSP_FTM_URL = "https://www.gub.uy/ministerio-salud-publica/tematica/formulario-terapeutico-medicamentos"

_ANEP_RESOURCES: dict[str, dict[str, str]] = {
    "dgeip": {"label": "Primaria e Inicial (DGEIP)", "rid": "8add800b-48d5-474c-a53e-52406cccf698"},
    "dges": {"label": "Secundaria / Liceos (DGES)", "rid": "ef027c06-3554-450a-8db8-da4a103cac01"},
    "dgetp": {"label": "Educación Técnico Profesional / UTU (DGETP)", "rid": "f7db39f1-6961-4812-94bd-224f3c8b000d"},
    "cfe": {"label": "Formación en Educación (CFE)", "rid": "51c8c1e3-2208-457b-9b00-2ac96a63b934"},
}

_MI_RESOURCES: dict[str, dict[str, str]] = {
    "homicidios": {"label": "Homicidios dolosos consumados", "rid": "5ed98add-f127-4377-b529-aa8ad35b77e3"},
    "delitos_sexuales": {"label": "Denuncias de delitos sexuales", "rid": "4de1678e-3faf-4d6e-9e90-eaeae87925a5"},
    "sistema_carcelario": {"label": "Población privada de libertad", "rid": "dc2365c7-fee9-4917-bd4d-8093e5e0a7d8"},
}


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", _strip_accents((text or "").lower())).strip()


def _cache_get(key: tuple[Any, ...], ttl: int) -> Any | None:
    now = time.time()
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if entry and (now - entry[0]) < ttl:
            _CACHE.move_to_end(key)
            return entry[1]
    return None


def _cache_set(key: tuple[Any, ...], val: Any) -> None:
    now = time.time()
    with _CACHE_LOCK:
        _CACHE[key] = (now, val)
        _CACHE.move_to_end(key)
        while len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)


def _http_get_text(url: str, timeout: int = 14, max_bytes: int = 2 * 1024 * 1024) -> tuple[int, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json,text/html,*/*;q=0.8",
            "Accept-Encoding": "gzip",
            "Accept-Language": "es-UY,es;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
        raw = resp.read(max_bytes)
        if (resp.headers.get("Content-Encoding") or "").lower().find("gzip") != -1 or raw[:2] == b"\x1f\x8b":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        return resp.status, raw.decode("utf-8", errors="replace")


def _ckan_get(action: str, params: dict[str, Any], timeout: int = 14) -> dict[str, Any]:
    url = f"{_CKAN_BASE}/{action}?{urllib.parse.urlencode(params)}"
    _, txt = _http_get_text(url, timeout=timeout)
    return json.loads(txt)


def _clean_html_text(raw: str) -> str:
    s = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", raw or "", flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s).replace("\xa0", " ")).strip()


# ==============================================================================
# 1. RUPE — Proveedores del Estado + Cross-ref ARCE 2026
# ==============================================================================

def _resolve_latest_rupe_rid() -> tuple[str, str]:
    ck = ("rupe_latest_rid",)
    cached = _cache_get(ck, _TTL_12H)
    if cached:
        return cached
    try:
        data = _ckan_get("package_show", {"id": _RUPE_PKG}, timeout=12)
        resources = (data.get("result") or {}).get("resources") or []
        candidates = [
            r for r in resources
            if r.get("datastore_active") and "proveedor" in _norm(r.get("name") or "")
        ]
        if candidates:
            chosen = candidates[-1]
            res = (str(chosen["id"]), str(chosen.get("name") or "RUPE 2026"))
            _cache_set(ck, res)
            return res
    except Exception:
        pass
    return (_RUPE_FALLBACK_RID, "Registro de Proveedores - Noviembre 2026")


def search_rupe_live(
    query: str = "",
    rut: str = "",
    departamento: str = "",
    estado: str = "",
    limit: int = 12,
    conn: Any = None,
) -> dict[str, Any]:
    """Search live RUPE 2026 state suppliers and cross-reference ARCE 2026 awards strictly by currency."""
    from entity_ids import classify_provider_id, is_ci_query

    if is_ci_query(query) or is_ci_query(rut):
        return {
            "fuente": "ARCE — Registro Único de Proveedores del Estado (RUPE)",
            "blocked_privacy": True,
            "aviso": "Por protección de datos personales (Ley 18.331) no se permiten búsquedas por Cédula de Identidad.",
            "total_coincidentes": 0,
            "proveedores": [],
            "url_fuente": f"https://catalogodatos.gub.uy/dataset/{_RUPE_PKG}",
        }

    lim = max(1, min(int(limit or 12), 25))
    rid, period_label = _resolve_latest_rupe_rid()

    params: dict[str, Any] = {"resource_id": rid, "limit": lim}
    q_parts = [p for p in ((query or "").strip(), (rut or "").strip()) if p]
    if q_parts:
        params["q"] = " ".join(q_parts)
    filters: dict[str, str] = {}
    if (departamento or "").strip():
        filters["departamento_prov"] = departamento.strip().title()
    if (estado or "").strip():
        filters["estado_prov"] = estado.strip().upper()
    if filters:
        params["filters"] = json.dumps(filters, ensure_ascii=False)

    try:
        data = _ckan_get("datastore_search", params, timeout=14)
        res_obj = data.get("result") or {}
        total = int(res_obj.get("total") or 0)
        records = res_obj.get("records") or []
    except Exception as exc:
        return {
            "error": f"No se pudo consultar RUPE en este momento: {exc}",
            "proveedores": [],
            "url_fuente": f"https://catalogodatos.gub.uy/dataset/{_RUPE_PKG}",
        }

    # Optional cross-reference with local ARCE 2026 awards (prefer normalized compras_adjudicaciones)
    own_conn = None
    db_conn = conn
    if db_conn is None:
        try:
            from db import get_conn
            own_conn = get_conn()
            db_conn = own_conn
        except Exception:
            db_conn = None

    has_cadj = False
    if db_conn is not None:
        try:
            cnt_row = db_conn.execute("SELECT COUNT(*) FROM compras_adjudicaciones").fetchone()
            has_cadj = bool(cnt_row and int(cnt_row[0]) > 0)
        except Exception:
            has_cadj = False

    proveedores: list[dict[str, Any]] = []
    try:
        for idx, rec in enumerate(records[:lim]):
            ident_raw = str(rec.get("identificacion_prov") or "").strip()
            id_info = classify_provider_id(ident_raw)
            display_id = id_info["id_masked"] if id_info["id_tipo"] == "CI_UY" else (id_info["rut_12"] or id_info["id_clean"])
            denom = str(rec.get("denominacion_social_prov") or "").strip()
            item: dict[str, Any] = {
                "rut_o_id": display_id,
                "id_tipo": id_info["id_tipo"],
                "nombre": denom,
                "pais": str(rec.get("pais_prov") or "").strip(),
                "domicilio": str(rec.get("domicilio_fiscal") or "").strip(),
                "localidad": str(rec.get("localidad_prov") or "").strip(),
                "departamento": str(rec.get("departamento_prov") or "").strip(),
                "estado": str(rec.get("estado_prov") or "").strip(),
            }
            if db_conn is not None and idx < 6 and id_info["id_tipo"] == "RUT_UY":
                rut_val = id_info["rut_12"]
                try:
                    if has_cadj:
                        cur_rows = db_conn.execute(
                            """
                            SELECT COALESCE(NULLIF(UPPER(TRIM(moneda)), ''), 'UYU') AS cur,
                                   COUNT(*) AS cnt,
                                   ROUND(SUM(COALESCE(monto, 0)), 2) AS tot
                            FROM compras_adjudicaciones
                            WHERE proveedor_id_raw = ? AND is_amount_anomaly = 0
                            GROUP BY cur
                            """,
                            (rut_val,),
                        ).fetchall()
                        anom_row = db_conn.execute(
                            "SELECT COUNT(*) FROM compras_adjudicaciones WHERE proveedor_id_raw = ? AND is_amount_anomaly = 1",
                            (rut_val,),
                        ).fetchone()
                        tot_by_cur = {str(r["cur"]): round(float(r["tot"] or 0), 2) for r in cur_rows}
                        tot_cnt = sum(int(r["cnt"] or 0) for r in cur_rows)
                        if tot_cnt > 0 or (anom_row and int(anom_row[0]) > 0):
                            item["compras_2026_count"] = tot_cnt
                            item["totales_por_moneda"] = tot_by_cur
                            item["anomalias_excluidas_count"] = int(anom_row[0]) if anom_row else 0
                    else:
                        cur_rows = db_conn.execute(
                            """
                            SELECT COALESCE(NULLIF(UPPER(TRIM(moneda)), ''), 'UYU') AS cur,
                                   COUNT(*) AS cnt,
                                   ROUND(SUM(COALESCE(monto, 0)), 2) AS tot
                            FROM compras_estatales
                            WHERE rut_proveedor = ?
                            GROUP BY cur
                            """,
                            (rut_val,),
                        ).fetchall()
                        if cur_rows:
                            item["compras_2026_count"] = sum(int(r["cnt"] or 0) for r in cur_rows)
                            item["totales_por_moneda"] = {
                                str(r["cur"]): round(float(r["tot"] or 0), 2) for r in cur_rows
                            }
                except Exception:
                    pass
            proveedores.append(item)
    finally:
        if own_conn is not None:
            try:
                own_conn.close()
            except Exception:
                pass

    return {
        "fuente": "ARCE — Registro Único de Proveedores del Estado (RUPE)",
        "corte": period_label,
        "total_coincidentes": total,
        "proveedores": proveedores,
        "url_fuente": f"https://catalogodatos.gub.uy/dataset/{_RUPE_PKG}",
    }


# ==============================================================================
# 2. Tarifas públicas (UTE 2026, SUCIVE 2026, URSEA/ANCAP, canales oficiales)
# ==============================================================================

def fetch_tarifas_publicas_live() -> dict[str, Any]:
    """Return live UTE 2026 tariffs, SUCIVE 2026 calendar, fuels, and official utility channels."""
    from calculos_uy import fetch_sucive_calendario_live, fetch_ute_tarifas_live
    from fuentes_institucionales import fetch_parametros_oficiales_live

    ute = fetch_ute_tarifas_live()
    sucive = fetch_sucive_calendario_live()
    comb = (fetch_parametros_oficiales_live(categoria="combustibles") or {}).get("combustibles") or {}

    return {
        "fuente": "Tarifas y servicios públicos de Uruguay",
        "ute": ute,
        "sucive": sucive,
        "combustibles": {
            "ursea_ppi_consumidor": comb.get("ursea_ppi_consumidor") or [],
            "url_ursea": comb.get("url_ursea") or "",
        },
        "canales_oficiales": [
            {"organismo": "UTE", "detalle": "Energía eléctrica · Tel. 0800 1930 / *1930 · WhatsApp 098 1930 00", "url": "https://portal.ute.com.uy/clientes/mi-factura/precios-actuales"},
            {"organismo": "OSE", "detalle": "Agua potable y saneamiento · Tel. 0800 1871", "url": "https://www.ose.com.uy/"},
            {"organismo": "Antel", "detalle": "Telecomunicaciones e internet · Tel. *611 / 0800 6611", "url": "https://www.antel.com.uy/"},
            {"organismo": "SUCIVE", "detalle": "Patente de rodados y multas de tránsito", "url": "https://www.sucive.gub.uy/"},
            {"organismo": "STM Montevideo", "detalle": "Sistema de Transporte Metropolitano", "url": "https://montevideo.gub.uy/"},
        ],
    }


# ==============================================================================
# 3. Cobertura de Salud — MSP PIAS + FTM 2026 + FNR
# ==============================================================================

def _fetch_ftm_ordenanzas_live() -> list[dict[str, str]]:
    ck = ("msp_ftm_ordenanzas",)
    cached = _cache_get(ck, _TTL_6H)
    if cached is not None:
        return cached
    items: list[dict[str, str]] = []
    try:
        st, body = _http_get_text(_MSP_FTM_URL, timeout=12)
        if st == 200:
            seen: set[str] = set()
            for href, raw_t in re.findall(
                r'href=["\'](/ministerio-salud-publica/(?:institucional/normativa|comunicacion/noticias)/[^"\']*(?:formulario|ftm|farmaco|medicament)[^"\']*)["\'][^>]*>(.*?)</a>',
                body,
                flags=re.I | re.S,
            ):
                full = urllib.parse.urljoin("https://www.gub.uy", href.split("#", 1)[0])
                if full in seen:
                    continue
                seen.add(full)
                title = _clean_html_text(raw_t)
                if len(title) >= 8:
                    items.append({"titulo": title[:220], "url": full})
                if len(items) >= 8:
                    break
            if items:
                _cache_set(ck, items)
    except Exception:
        pass
    return items


def search_cobertura_salud_live(query: str = "", limit: int = 12) -> dict[str, Any]:
    """Search MSP PIAS (3,211 SNIS/FNR benefits) and live FTM 2026 ordenanzas."""
    lim = max(1, min(int(limit or 12), 25))
    params: dict[str, Any] = {"resource_id": _PIAS_RID, "limit": lim}
    if (query or "").strip():
        params["q"] = query.strip()

    prestaciones: list[dict[str, Any]] = []
    total = 0
    err = ""
    try:
        data = _ckan_get("datastore_search", params, timeout=14)
        res_obj = data.get("result") or {}
        total = int(res_obj.get("total") or 0)
        for rec in (res_obj.get("records") or [])[:lim]:
            prest = str(rec.get("Prestacion") or "").strip()
            sin1 = str(rec.get("Sinonimo 1") or "").strip()
            sin2 = str(rec.get("Sinonimo 2") or "").strip()
            nombre = sin1 or (prest if prest and prest != "0" else "") or sin2 or "Prestación SNIS"
            prestaciones.append(
                {
                    "nombre": nombre,
                    "sinonimo": sin2 if sin2 and sin2 != nombre else "",
                    "tipo": str(rec.get("Tipo de prestacion") or "").strip(),
                    "especialidad": str(rec.get("Especialidad - tipo de atencion") or "").strip(),
                    "cobertura_snis": str(rec.get("Cobertura financiera por el SNIS") or "").strip(),
                    "fnr_o_prestador": str(rec.get("Url FNR") or "").strip(),
                    "normativa": str(rec.get("Url Normativa") or rec.get("Normativa") or "").strip(),
                }
            )
    except Exception as exc:
        err = f"No se pudo consultar el PIAS en este momento: {exc}"

    out: dict[str, Any] = {
        "fuente": "MSP — Plan Integral de Atención a la Salud (PIAS) y FTM",
        "query": (query or "").strip(),
        "total_pias": total,
        "prestaciones": prestaciones,
        "ftm_actualizaciones": _fetch_ftm_ordenanzas_live(),
        "url_ftm": _MSP_FTM_URL,
        "url_fnr": "https://www.fnr.gub.uy/prestaciones/",
    }
    if err:
        out["aviso"] = err
    return out


# ==============================================================================
# 4. Educación — Centros ANEP (DGEIP, DGES, DGETP/UTU, CFE)
# ==============================================================================

def search_centros_anep_live(
    query: str = "",
    departamento: str = "",
    subsistema: str = "todos",
    limit: int = 15,
) -> dict[str, Any]:
    """Search live ANEP educational centers (schools, high schools, UTU, CFE)."""
    lim = max(1, min(int(limit or 15), 25))
    sub = _norm(subsistema or "todos")
    if sub not in ("todos", "dgeip", "dges", "dgetp", "cfe"):
        sub = "todos"

    targets = ["dges", "dgetp", "dgeip"] if sub == "todos" else [sub]
    per_sub = max(3, lim // len(targets) + 1) if sub == "todos" else lim

    centros: list[dict[str, Any]] = []
    totales: dict[str, int] = {}
    for key in targets:
        spec = _ANEP_RESOURCES[key]
        params: dict[str, Any] = {"resource_id": spec["rid"], "limit": per_sub}
        if (query or "").strip():
            params["q"] = query.strip()
        if (departamento or "").strip():
            params["filters"] = json.dumps({"depto": _strip_accents(departamento.strip()).upper()})
        try:
            data = _ckan_get("datastore_search", params, timeout=12)
            res_obj = data.get("result") or {}
            totales[key] = int(res_obj.get("total") or 0)
            for rec in (res_obj.get("records") or [])[:per_sub]:
                calle = str(rec.get("calle") or "").strip()
                puerta = str(rec.get("no_puerta") or "").strip()
                dir_str = f"{calle} {puerta}".strip()
                centros.append(
                    {
                        "subsistema": spec["label"],
                        "subsistema_id": key,
                        "nombre": str(rec.get("nom_centro") or rec.get("nom_reparticion") or "").strip(),
                        "direccion": dir_str,
                        "telefono": str(rec.get("telefono") or "").strip(),
                        "departamento": str(rec.get("depto") or "").strip(),
                        "localidad": str(rec.get("localidad") or "").strip(),
                        "barrio": str(rec.get("barrio_paraje") or "").strip(),
                        "correo": str(rec.get("correo") or "").strip(),
                    }
                )
        except Exception:
            totales[key] = 0

    return {
        "fuente": "ANEP — Centros y oferta educativa (DGEIP, DGES, DGETP/UTU, CFE)",
        "query": (query or "").strip(),
        "departamento": (departamento or "").strip(),
        "subsistema": sub,
        "totales_por_subsistema": totales,
        "centros": centros[:lim],
        "url_fuente": "https://catalogodatos.gub.uy/organization/anep",
    }


# ==============================================================================
# 5. Seguridad — Ministerio del Interior (CKAN DataStore)
# ==============================================================================

def search_seguridad_mi_live(
    departamento: str = "",
    anio: int | None = None,
    tipo: str = "homicidios",
    limit: int = 15,
) -> dict[str, Any]:
    """Query live Ministerio del Interior crime statistics with year & department breakdown."""
    t_key = _norm(tipo or "homicidios")
    if t_key not in _MI_RESOURCES:
        t_key = "homicidios"
    spec = _MI_RESOURCES[t_key]
    lim = max(1, min(int(limit or 15), 25))
    dep_clean = _strip_accents((departamento or "").strip()).upper()

    ck = ("mi_seg", t_key, dep_clean, anio, lim)
    cached = _cache_get(ck, _TTL_6H)
    if cached is not None:
        return dict(cached, desde_cache=True)

    resumen_anios: list[dict[str, Any]] = []
    resumen_deptos: list[dict[str, Any]] = []
    total_registros = 0
    muestra: list[dict[str, Any]] = []

    try:
        if t_key == "homicidios":
            where_parts = []
            if dep_clean:
                where_parts.append(f"UPPER(\"DEPARTAMENTO\") = '{dep_clean.replace(chr(39), '')}'")
            if anio:
                where_parts.append(f"\"ANO\" = '{int(anio)}'")
            where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""
            try:
                sql_y = f'SELECT "ANO" AS anio, COUNT(*) AS cantidad FROM "{spec["rid"]}" {where_sql} GROUP BY "ANO" ORDER BY "ANO" DESC LIMIT 12'
                dy = _ckan_get("datastore_search_sql", {"sql": sql_y}, timeout=12)
                for r in (dy.get("result") or {}).get("records") or []:
                    resumen_anios.append({"anio": str(r.get("anio") or ""), "cantidad": int(r.get("cantidad") or 0)})
                sql_d = f'SELECT "DEPARTAMENTO" AS departamento, COUNT(*) AS cantidad FROM "{spec["rid"]}" {where_sql} GROUP BY "DEPARTAMENTO" ORDER BY cantidad DESC LIMIT 10'
                dd = _ckan_get("datastore_search_sql", {"sql": sql_d}, timeout=12)
                for r in (dd.get("result") or {}).get("records") or []:
                    resumen_deptos.append({"departamento": str(r.get("departamento") or ""), "cantidad": int(r.get("cantidad") or 0)})
            except Exception:
                pass

        params: dict[str, Any] = {"resource_id": spec["rid"], "limit": lim}
        filters: dict[str, str] = {}
        if t_key == "homicidios":
            if dep_clean:
                filters["DEPARTAMENTO"] = dep_clean
            if anio:
                filters["ANO"] = str(int(anio))
        if filters:
            params["filters"] = json.dumps(filters)
        if t_key == "homicidios":
            params["sort"] = "_id desc"

        data = _ckan_get("datastore_search", params, timeout=14)
        res_obj = data.get("result") or {}
        total_registros = int(res_obj.get("total") or 0)
        recs = res_obj.get("records") or []
        for r in recs[:lim]:
            if t_key == "homicidios":
                muestra.append({
                    "fecha": str(r.get("FECHA") or "").strip(),
                    "anio": str(r.get("ANO") or "").strip(),
                    "departamento": str(r.get("DEPARTAMENTO") or "").strip(),
                    "jurisdiccion": str(r.get("JURISDICCION") or "").strip(),
                    "lugar": str(r.get("LUGAR") or "").strip(),
                    "motivo": str(r.get("MOTIVO_APARENTE") or "").strip(),
                    "estado": str(r.get("ACLARADO") or "").strip(),
                })
            else:
                clean_r = {k: str(v).strip() for k, v in r.items() if k != "_id" and v not in (None, "")}
                muestra.append(clean_r)

        if not resumen_anios and t_key == "homicidios" and recs:
            c_y = Counter(str(r.get("ANO") or "") for r in recs if r.get("ANO"))
            resumen_anios = [{"anio": y, "cantidad": cnt} for y, cnt in c_y.most_common(10)]
    except Exception as exc:
        return {
            "error": f"No se pudieron consultar estadísticas del Ministerio del Interior: {exc}",
            "url_fuente": "https://catalogodatos.gub.uy/dataset/ministerio-del-interior-delitos_denunciados_en_el_uruguay",
        }

    out = {
        "fuente": f"Ministerio del Interior — {spec['label']}",
        "tipo": t_key,
        "departamento": dep_clean or "Todo el país",
        "anio": anio,
        "total_registros": total_registros,
        "por_anio": resumen_anios,
        "por_departamento": resumen_deptos,
        "muestra": muestra,
        "url_fuente": "https://catalogodatos.gub.uy/dataset/ministerio-del-interior-delitos_denunciados_en_el_uruguay",
    }
    _cache_set(ck, out)
    return out


# ==============================================================================
# 6. Clima / Alertas — INUMET (live embedded state)
# ==============================================================================

def _extract_js_json_object(source: str, var_name: str) -> dict[str, Any] | None:
    m = re.search(rf"var\s+{re.escape(var_name)}\s*=\s*\{{", source)
    if not m:
        return None
    start = m.end() - 1
    depth = 0
    in_str = False
    esc = False
    for i in range(start, min(len(source), start + 60000)):
        ch = source[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(source[start : i + 1])
                except Exception:
                    return None
    return None


def fetch_inumet_alertas_live() -> dict[str, Any]:
    """Fetch live meteorological warning status from INUMET."""
    ck = ("inumet_alertas",)
    cached = _cache_get(ck, _TTL_15M)
    if cached is not None:
        return dict(cached, desde_cache=True)

    try:
        st, body = _http_get_text("https://www.inumet.gub.uy/", timeout=12, max_bytes=400_000)
        if st != 200:
            raise ValueError(f"HTTP {st}")
        obj = _extract_js_json_object(body, "alerta") or _extract_js_json_object(body, "advActual")
        if not obj:
            m_cese = re.search(r"CESE DE ADVERTENCIA[^\"'<]{0,300}", body, re.I)
            out = {
                "fuente": "INUMET — Instituto Uruguayo de Meteorología",
                "activo": False,
                "titulo": "Estado de advertencias meteorológicas",
                "texto": m_cese.group(0).strip() if m_cese else "Sin advertencias activas detectadas en la portada oficial.",
                "fecha_actualizacion": "",
                "url_pdf": "",
                "url_fuente": "https://www.inumet.gub.uy/",
            }
            _cache_set(ck, out)
            return out

        titulo = str(obj.get("titulo") or "Advertencia meteorológica").strip()
        cese_txt = str(obj.get("cese") or "").strip()
        inactivo = bool(obj.get("inactivo"))
        is_cese = ("cese" in _norm(titulo)) or bool(cese_txt) or inactivo
        desc = cese_txt or str(obj.get("descripcion") or obj.get("texto") or obj.get("textoLargoInactivo") or "").strip()
        raw_pdf = str(obj.get("pathPdf") or obj.get("pdf") or "").strip()
        if not raw_pdf:
            m_pdf = re.search(r"/riesgo/pdf/[^\"']+\.pdf", json.dumps(obj))
            raw_pdf = m_pdf.group(0) if m_pdf else ""
        url_pdf = urllib.parse.urljoin("https://www.inumet.gub.uy", raw_pdf) if raw_pdf else ""
        out = {
            "fuente": "INUMET — Instituto Uruguayo de Meteorología",
            "activo": not is_cese,
            "titulo": titulo,
            "texto": desc or "Consultá el mapa oficial y boletines vigentes en INUMET.",
            "fecha_actualizacion": str(obj.get("fechaActualizacion") or obj.get("fechaComienzo") or "").strip(),
            "url_pdf": url_pdf,
            "url_fuente": "https://www.inumet.gub.uy/",
        }
        _cache_set(ck, out)
        return out
    except Exception as exc:
        return {
            "error": f"No se pudo consultar INUMET en este momento: {exc}",
            "url_fuente": "https://www.inumet.gub.uy/",
        }
