"""Live Uruguayan civic services connectors (RUPE, tarifas, salud, ANEP, seguridad, INUMET)."""

from __future__ import annotations

import contextlib
import json
import re
import sqlite3
import urllib.error
import urllib.parse
from collections import Counter
from dataclasses import dataclass
from typing import cast

from uruguay_claro_backend.connectors.http_client import (
    TtlCache,
    clean_inline_html,
    fetch_text,
    norm_plain,
    strip_accents,
)
from uruguay_claro_backend.core.db import get_conn, row_float, row_int, row_str
from uruguay_claro_backend.core.entity_ids import classify_provider_id, is_ci_query

_CKAN_BASE = "https://catalogodatos.gub.uy/api/3/action"
_RUPE_PKG = "arce-registro-unico-de-proveedores-del-estado-rupe-2026"
_RUPE_FALLBACK_RID = "5c8f7919-bfaf-4ab0-b2e5-93a951139ab2"
_PIAS_RID = "48ac2fc8-62c1-458c-98b3-8d90808aed5e"
_MSP_FTM_URL = (
    "https://www.gub.uy/ministerio-salud-publica/tematica/formulario-terapeutico-medicamentos"
)
_MI_SOURCE_URL = (
    "https://catalogodatos.gub.uy/dataset/ministerio-del-interior-delitos_denunciados_en_el_uruguay"
)

_ANEP_RESOURCES: dict[str, dict[str, str]] = {
    "dgeip": {
        "label": "Primaria e Inicial (DGEIP)",
        "rid": "8add800b-48d5-474c-a53e-52406cccf698",
    },
    "dges": {
        "label": "Secundaria / Liceos (DGES)",
        "rid": "ef027c06-3554-450a-8db8-da4a103cac01",
    },
    "dgetp": {
        "label": "Educación Técnico Profesional / UTU (DGETP)",
        "rid": "f7db39f1-6961-4812-94bd-224f3c8b000d",
    },
    "cfe": {
        "label": "Formación en Educación (CFE)",
        "rid": "51c8c1e3-2208-457b-9b00-2ac96a63b934",
    },
}

_MI_RESOURCES: dict[str, dict[str, str]] = {
    "homicidios": {
        "label": "Homicidios dolosos consumados",
        "rid": "5ed98add-f127-4377-b529-aa8ad35b77e3",
    },
    "delitos_sexuales": {
        "label": "Denuncias de delitos sexuales",
        "rid": "4de1678e-3faf-4d6e-9e90-eaeae87925a5",
    },
    "sistema_carcelario": {
        "label": "Población privada de libertad",
        "rid": "dc2365c7-fee9-4917-bd4d-8093e5e0a7d8",
    },
}

_TTL_15M = 900.0
_TTL_6H = 21600.0
_TTL_12H = 43200.0
_CACHE: TtlCache[object] = TtlCache(max_entries=180)

_FTM_LINK_RE = re.compile(
    r'href=["\'](/ministerio-salud-publica/(?:institucional/normativa|comunicacion/noticias)/'
    r'[^"\']*(?:formulario|ftm|farmaco|medicament)[^"\']*)["\'][^>]*>(.*?)</a>',
    flags=re.IGNORECASE | re.DOTALL,
)
_CESE_RE = re.compile(r"CESE DE ADVERTENCIA[^\"'<]{0,300}", flags=re.IGNORECASE)
_PDF_PATH_RE = re.compile(r"/riesgo/pdf/[^\"']+\.pdf")


@dataclass(frozen=True)
class RupeSearchParams:
    """Parameters for ``search_rupe_live``."""

    query: str = ""
    rut: str = ""
    departamento: str = ""
    estado: str = ""
    limit: int = 12
    conn: sqlite3.Connection | None = None


def _ckan_get(action: str, params: dict[str, object], timeout: float = 14.0) -> dict[str, object]:
    url = f"{_CKAN_BASE}/{action}?{urllib.parse.urlencode(params)}"
    txt = fetch_text(url, timeout=timeout, headers={"Accept": "application/json"})
    parsed = cast("object", json.loads(txt))
    return cast("dict[str, object]", parsed) if isinstance(parsed, dict) else {}


def _ckan_result(data: dict[str, object]) -> dict[str, object]:
    raw = data.get("result")
    return cast("dict[str, object]", raw) if isinstance(raw, dict) else {}


def _ckan_records(res_obj: dict[str, object]) -> list[dict[str, object]]:
    raw = res_obj.get("records")
    if not isinstance(raw, list):
        return []
    return [cast("dict[str, object]", r) for r in cast("list[object]", raw) if isinstance(r, dict)]


def _resolve_latest_rupe_rid() -> tuple[str, str]:
    cached = _CACHE.get(("rupe_rid",), _TTL_12H)
    if isinstance(cached, tuple):
        pair = cast("tuple[object, ...]", cached)
        if len(pair) == 2:
            return str(pair[0]), str(pair[1])
    try:
        data = _ckan_get("package_show", {"id": _RUPE_PKG}, timeout=10.0)
        res_list = _ckan_result(data).get("resources")
        if isinstance(res_list, list):
            for r_obj in reversed(cast("list[object]", res_list)):
                if not isinstance(r_obj, dict):
                    continue
                r = cast("dict[str, object]", r_obj)
                if r.get("datastore_active") and str(r.get("format") or "").upper() == "CSV":
                    rid = str(r.get("id") or _RUPE_FALLBACK_RID)
                    label = str(r.get("name") or "RUPE 2026")
                    _CACHE.set(("rupe_rid",), (rid, label))
                    return rid, label
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        pass
    return _RUPE_FALLBACK_RID, "RUPE 2026"


def _cross_ref_arce(
    db_conn: sqlite3.Connection,
    rut_val: str,
    *,
    has_cadj: bool,
) -> dict[str, object]:
    if has_cadj:
        cur_rows = db_conn.execute(
            "SELECT COALESCE(NULLIF(UPPER(TRIM(moneda)), ''), 'UYU') AS cur,"
            " COUNT(*) AS cnt, ROUND(SUM(COALESCE(monto, 0)), 2) AS tot"
            " FROM compras_adjudicaciones"
            " WHERE proveedor_id_raw = ? AND is_amount_anomaly = 0"
            " GROUP BY cur",
            (rut_val,),
        ).fetchall()
        anom_row = db_conn.execute(
            "SELECT COUNT(*) AS cnt FROM compras_adjudicaciones"
            " WHERE proveedor_id_raw = ? AND is_amount_anomaly = 1",
            (rut_val,),
        ).fetchone()
        anom_cnt = row_int(anom_row, "cnt") if anom_row else 0
        tot_cnt = sum(row_int(r, "cnt") for r in cur_rows)
        if tot_cnt > 0 or anom_cnt > 0:
            return {
                "compras_2026_count": tot_cnt,
                "totales_por_moneda": {
                    row_str(r, "cur"): round(row_float(r, "tot"), 2) for r in cur_rows
                },
                "anomalias_excluidas_count": anom_cnt,
            }
        return {}
    cur_rows = db_conn.execute(
        "SELECT COALESCE(NULLIF(UPPER(TRIM(moneda)), ''), 'UYU') AS cur,"
        " COUNT(*) AS cnt, ROUND(SUM(COALESCE(monto, 0)), 2) AS tot"
        " FROM compras_estatales WHERE rut_proveedor = ? GROUP BY cur",
        (rut_val,),
    ).fetchall()
    if not cur_rows:
        return {}
    return {
        "compras_2026_count": sum(row_int(r, "cnt") for r in cur_rows),
        "totales_por_moneda": {row_str(r, "cur"): round(row_float(r, "tot"), 2) for r in cur_rows},
    }


def _open_optional_conn(conn: sqlite3.Connection | None) -> tuple[sqlite3.Connection | None, bool]:
    if conn is not None:
        return conn, False
    try:
        return get_conn(readonly=True), True
    except sqlite3.Error:
        return None, False


def _has_adjudicaciones(db_conn: sqlite3.Connection | None) -> bool:
    if db_conn is None:
        return False
    try:
        row = db_conn.execute("SELECT COUNT(*) AS cnt FROM compras_adjudicaciones").fetchone()
    except sqlite3.OperationalError:
        return False
    return bool(row and row_int(row, "cnt") > 0)


def _map_rupe_record(
    rec: dict[str, object],
    idx: int,
    db_conn: sqlite3.Connection | None,
    *,
    has_cadj: bool,
) -> dict[str, object]:
    ident_raw = str(rec.get("identificacion_prov") or "").strip()
    id_info = classify_provider_id(ident_raw)
    display_id = (
        id_info["id_masked"]
        if id_info["id_tipo"] == "CI_UY"
        else (id_info["rut_12"] or id_info["id_clean"])
    )
    item: dict[str, object] = {
        "rut_o_id": display_id,
        "id_tipo": id_info["id_tipo"],
        "nombre": str(rec.get("denominacion_social_prov") or "").strip(),
        "pais": str(rec.get("pais_prov") or "").strip(),
        "domicilio": str(rec.get("domicilio_fiscal") or "").strip(),
        "localidad": str(rec.get("localidad_prov") or "").strip(),
        "departamento": str(rec.get("departamento_prov") or "").strip(),
        "estado": str(rec.get("estado_prov") or "").strip(),
    }
    if db_conn is not None and idx < 6 and id_info["id_tipo"] == "RUT_UY":
        with contextlib.suppress(sqlite3.OperationalError):
            item.update(_cross_ref_arce(db_conn, id_info["rut_12"], has_cadj=has_cadj))
    return item


def search_rupe_live(params: RupeSearchParams | None = None) -> dict[str, object]:
    """Search live RUPE 2026 state suppliers and cross-reference ARCE awards by currency."""
    cfg = params or RupeSearchParams()
    source_url = f"https://catalogodatos.gub.uy/dataset/{_RUPE_PKG}"
    if is_ci_query(cfg.query) or is_ci_query(cfg.rut):
        return {
            "fuente": "ARCE - Registro Único de Proveedores del Estado (RUPE)",
            "blocked_privacy": True,
            "aviso": (
                "Por protección de datos personales (Ley 18.331) no se permiten "
                "búsquedas por Cédula de Identidad."
            ),
            "total_coincidentes": 0,
            "proveedores": [],
            "url_fuente": source_url,
        }

    lim = max(1, min(int(cfg.limit or 12), 25))
    rid, period_label = _resolve_latest_rupe_rid()
    ckan_params: dict[str, object] = {"resource_id": rid, "limit": lim}
    q_parts = [p for p in (cfg.query.strip(), cfg.rut.strip()) if p]
    if q_parts:
        ckan_params["q"] = " ".join(q_parts)
    filters: dict[str, str] = {}
    if cfg.departamento.strip():
        filters["departamento_prov"] = cfg.departamento.strip().title()
    if cfg.estado.strip():
        filters["estado_prov"] = cfg.estado.strip().upper()
    if filters:
        ckan_params["filters"] = json.dumps(filters, ensure_ascii=False)

    try:
        res_obj = _ckan_result(_ckan_get("datastore_search", ckan_params))
        raw_total = res_obj.get("total")
        total = int(raw_total) if isinstance(raw_total, (int, float)) else 0
        records = _ckan_records(res_obj)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {
            "error": f"No se pudo consultar RUPE en este momento: {exc}",
            "proveedores": [],
            "url_fuente": source_url,
        }

    db_conn, should_close = _open_optional_conn(cfg.conn)
    try:
        has_cadj = _has_adjudicaciones(db_conn)
        proveedores = [
            _map_rupe_record(rec, idx, db_conn, has_cadj=has_cadj)
            for idx, rec in enumerate(records[:lim])
        ]
    finally:
        if should_close and db_conn is not None:
            db_conn.close()

    return {
        "fuente": "ARCE - Registro Único de Proveedores del Estado (RUPE)",
        "corte": period_label,
        "total_coincidentes": total,
        "proveedores": proveedores,
        "url_fuente": source_url,
    }


def fetch_tarifas_publicas_live() -> dict[str, object]:
    """Return live UTE tariffs, SUCIVE calendar, fuels, and official utility channels."""
    from uruguay_claro_backend.connectors.institucionales.parametros import (
        fetch_parametros_oficiales_live,
    )
    from uruguay_claro_backend.domain.calculos.tarifas_vivienda import (
        fetch_sucive_calendario_live,
        fetch_ute_tarifas_live,
    )

    ute = fetch_ute_tarifas_live()
    sucive = fetch_sucive_calendario_live()
    comb_resp = fetch_parametros_oficiales_live(categoria="combustibles")
    comb_raw = comb_resp.get("combustibles")
    comb = cast("dict[str, object]", comb_raw) if isinstance(comb_raw, dict) else {}

    return {
        "fuente": "Tarifas y servicios públicos de Uruguay",
        "ute": ute,
        "sucive": sucive,
        "combustibles": {
            "ursea_ppi_consumidor": comb.get("ursea_ppi_consumidor") or [],
            "url_ursea": comb.get("url_ursea") or "",
        },
        "canales_oficiales": [
            {
                "organismo": "UTE",
                "detalle": "Energía eléctrica - Tel. 0800 1930 / *1930 - WhatsApp 098 1930 00",
                "url": "https://portal.ute.com.uy/clientes/mi-factura/precios-actuales",
            },
            {
                "organismo": "OSE",
                "detalle": "Agua potable y saneamiento - Tel. 0800 1871",
                "url": "https://www.ose.com.uy/",
            },
            {
                "organismo": "Antel",
                "detalle": "Telecomunicaciones e internet - Tel. *611 / 0800 6611",
                "url": "https://www.antel.com.uy/",
            },
            {
                "organismo": "SUCIVE",
                "detalle": "Patente de rodados y multas de tránsito",
                "url": "https://www.sucive.gub.uy/",
            },
            {
                "organismo": "STM Montevideo",
                "detalle": "Sistema de Transporte Metropolitano",
                "url": "https://montevideo.gub.uy/",
            },
        ],
    }


def _fetch_ftm_ordenanzas_live() -> list[dict[str, str]]:
    ck = ("msp_ftm_ordenanzas",)
    cached = _CACHE.get(ck, _TTL_6H)
    if isinstance(cached, list):
        return cast("list[dict[str, str]]", cached)
    items: list[dict[str, str]] = []
    try:
        body = fetch_text(_MSP_FTM_URL, timeout=12.0)
    except (urllib.error.URLError, TimeoutError, OSError):
        return items

    seen: set[str] = set()
    for href, raw_t in _FTM_LINK_RE.findall(body):
        full = urllib.parse.urljoin("https://www.gub.uy", href.split("#", 1)[0])
        if full in seen:
            continue
        seen.add(full)
        title = clean_inline_html(raw_t)
        if len(title) >= 8:
            items.append({"titulo": title[:220], "url": full})
        if len(items) >= 8:
            break
    if items:
        _CACHE.set(ck, items)
    return items


def search_cobertura_salud_live(query: str = "", limit: int = 12) -> dict[str, object]:
    """Search MSP PIAS benefits and live FTM ordenanzas."""
    lim = max(1, min(int(limit or 12), 25))
    params: dict[str, object] = {"resource_id": _PIAS_RID, "limit": lim}
    if query.strip():
        params["q"] = query.strip()

    prestaciones: list[dict[str, str]] = []
    total = 0
    err = ""
    try:
        res_obj = _ckan_result(_ckan_get("datastore_search", params))
        raw_total = res_obj.get("total")
        total = int(raw_total) if isinstance(raw_total, (int, float)) else 0
        for rec in _ckan_records(res_obj)[:lim]:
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
                    "cobertura_snis": str(
                        rec.get("Cobertura financiera por el SNIS") or ""
                    ).strip(),
                    "fnr_o_prestador": str(rec.get("Url FNR") or "").strip(),
                    "normativa": str(
                        rec.get("Url Normativa") or rec.get("Normativa") or ""
                    ).strip(),
                }
            )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        err = f"No se pudo consultar el PIAS en este momento: {exc}"

    out: dict[str, object] = {
        "fuente": "MSP - Plan Integral de Atención a la Salud (PIAS) y FTM",
        "query": query.strip(),
        "total_pias": total,
        "prestaciones": prestaciones,
        "ftm_actualizaciones": _fetch_ftm_ordenanzas_live(),
        "url_ftm": _MSP_FTM_URL,
        "url_fnr": "https://www.fnr.gub.uy/prestaciones/",
    }
    if err:
        out["aviso"] = err
    return out


def search_centros_anep_live(
    query: str = "",
    *,
    departamento: str = "",
    subsistema: str = "todos",
    limit: int = 15,
) -> dict[str, object]:
    """Search live ANEP educational centers (DGEIP, DGES, DGETP/UTU, CFE)."""
    lim = max(1, min(int(limit or 15), 25))
    sub = norm_plain(subsistema or "todos")
    if sub not in ("todos", "dgeip", "dges", "dgetp", "cfe"):
        sub = "todos"
    targets = ["dges", "dgetp", "dgeip"] if sub == "todos" else [sub]
    per_sub = max(3, lim // len(targets) + 1) if sub == "todos" else lim

    centros: list[dict[str, str]] = []
    totales: dict[str, int] = {}
    for key in targets:
        spec = _ANEP_RESOURCES[key]
        params: dict[str, object] = {"resource_id": spec["rid"], "limit": per_sub}
        if query.strip():
            params["q"] = query.strip()
        if departamento.strip():
            params["filters"] = json.dumps({"depto": strip_accents(departamento.strip()).upper()})
        try:
            res_obj = _ckan_result(_ckan_get("datastore_search", params, timeout=12.0))
            raw_total = res_obj.get("total")
            totales[key] = int(raw_total) if isinstance(raw_total, (int, float)) else 0
            for rec in _ckan_records(res_obj)[:per_sub]:
                calle = str(rec.get("calle") or "").strip()
                puerta = str(rec.get("no_puerta") or "").strip()
                dir_str = f"{calle} {puerta}".strip()
                centros.append(
                    {
                        "subsistema": spec["label"],
                        "subsistema_id": key,
                        "nombre": str(rec.get("nombre") or rec.get("nom_centro") or "").strip(),
                        "departamento": str(rec.get("depto") or "").strip(),
                        "localidad": str(rec.get("localidad") or "").strip(),
                        "direccion": dir_str,
                        "telefono": str(rec.get("tel") or rec.get("telefono") or "").strip(),
                    }
                )
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            totales[key] = 0

    return {
        "fuente": "ANEP - Centros Educativos",
        "totales_por_subsistema": totales,
        "centros": centros[:lim],
        "url_fuente": "https://catalogodatos.gub.uy/organization/anep",
    }


def _fetch_mi_sql_summary(
    rid: str,
    dep_clean: str,
    anio: int | None,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    where_parts: list[str] = []
    if dep_clean:
        safe_dep = dep_clean.replace("'", "")
        where_parts.append(f"UPPER(\"DEPARTAMENTO\") = '{safe_dep}'")
    if anio:
        where_parts.append(f"\"ANO\" = '{int(anio)}'")
    where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""
    resumen_anios: list[dict[str, object]] = []
    resumen_deptos: list[dict[str, object]] = []
    try:
        sql_y = (
            f'SELECT "ANO" AS anio, COUNT(*) AS cantidad FROM "{rid}" {where_sql}'
            ' GROUP BY "ANO" ORDER BY "ANO" DESC LIMIT 12'
        )
        for r in _ckan_records(_ckan_result(_ckan_get("datastore_search_sql", {"sql": sql_y}))):
            raw_cnt = r.get("cantidad")
            cnt = int(raw_cnt) if isinstance(raw_cnt, (int, float)) else 0
            resumen_anios.append({"anio": str(r.get("anio") or ""), "cantidad": cnt})
        sql_d = (
            f'SELECT "DEPARTAMENTO" AS departamento, COUNT(*) AS cantidad FROM "{rid}"'
            f' {where_sql} GROUP BY "DEPARTAMENTO" ORDER BY cantidad DESC LIMIT 10'
        )
        for r in _ckan_records(_ckan_result(_ckan_get("datastore_search_sql", {"sql": sql_d}))):
            raw_cnt = r.get("cantidad")
            cnt = int(raw_cnt) if isinstance(raw_cnt, (int, float)) else 0
            resumen_deptos.append(
                {"departamento": str(r.get("departamento") or ""), "cantidad": cnt}
            )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return [], []
    return resumen_anios, resumen_deptos


def _map_mi_records(recs: list[dict[str, object]], t_key: str) -> list[dict[str, str]]:
    if t_key == "homicidios":
        return [
            {
                "fecha": str(r.get("FECHA") or "").strip(),
                "anio": str(r.get("ANO") or "").strip(),
                "departamento": str(r.get("DEPARTAMENTO") or "").strip(),
                "jurisdiccion": str(r.get("JURISDICCION") or "").strip(),
                "lugar": str(r.get("LUGAR") or "").strip(),
                "motivo": str(r.get("MOTIVO_APARENTE") or "").strip(),
                "estado": str(r.get("ACLARADO") or "").strip(),
            }
            for r in recs
        ]
    return [
        {k: str(v).strip() for k, v in r.items() if k != "_id" and v not in (None, "")}
        for r in recs
    ]


def _mi_search_params(
    rid: str,
    t_key: str,
    dep_clean: str,
    anio: int | None,
    limit: int,
) -> dict[str, object]:
    params: dict[str, object] = {"resource_id": rid, "limit": limit}
    if t_key != "homicidios":
        return params
    filters: dict[str, str] = {}
    if dep_clean:
        filters["DEPARTAMENTO"] = dep_clean
    if anio:
        filters["ANO"] = str(int(anio))
    if filters:
        params["filters"] = json.dumps(filters)
    params["sort"] = "_id desc"
    return params


def search_seguridad_mi_live(
    *,
    departamento: str = "",
    anio: int | None = None,
    tipo: str = "homicidios",
    limit: int = 15,
) -> dict[str, object]:
    """Query live Ministerio del Interior crime statistics."""
    t_key = norm_plain(tipo or "homicidios")
    if t_key not in _MI_RESOURCES:
        t_key = "homicidios"
    spec = _MI_RESOURCES[t_key]
    lim = max(1, min(int(limit or 15), 25))
    dep_clean = strip_accents(departamento.strip()).upper()

    ck = ("mi_seg", t_key, dep_clean, anio, lim)
    cached = _CACHE.get(ck, _TTL_6H)
    if isinstance(cached, dict):
        return {**cast("dict[str, object]", cached), "desde_cache": True}

    resumen_anios: list[dict[str, object]] = []
    resumen_deptos: list[dict[str, object]] = []
    if t_key == "homicidios":
        resumen_anios, resumen_deptos = _fetch_mi_sql_summary(spec["rid"], dep_clean, anio)

    params = _mi_search_params(spec["rid"], t_key, dep_clean, anio, lim)
    try:
        res_obj = _ckan_result(_ckan_get("datastore_search", params))
        raw_total = res_obj.get("total")
        total_registros = int(raw_total) if isinstance(raw_total, (int, float)) else 0
        recs = _ckan_records(res_obj)[:lim]
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {
            "error": f"No se pudieron consultar estadísticas del Ministerio del Interior: {exc}",
            "url_fuente": _MI_SOURCE_URL,
        }

    muestra = _map_mi_records(recs, t_key)
    if not resumen_anios and t_key == "homicidios" and recs:
        counts = Counter(str(r.get("ANO") or "") for r in recs if r.get("ANO"))
        resumen_anios = [{"anio": y, "cantidad": c} for y, c in counts.most_common(10)]

    out: dict[str, object] = {
        "fuente": f"Ministerio del Interior - {spec['label']}",
        "tipo": t_key,
        "departamento": dep_clean or "Todo el país",
        "anio": anio,
        "total_registros": total_registros,
        "por_anio": resumen_anios,
        "por_departamento": resumen_deptos,
        "muestra": muestra,
        "url_fuente": _MI_SOURCE_URL,
    }
    _CACHE.set(ck, out)
    return out


def _find_matching_brace(source: str, start: int) -> int | None:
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
                return i
    return None


def _extract_js_json_object(source: str, var_name: str) -> dict[str, object] | None:
    m = re.search(rf"var\s+{re.escape(var_name)}\s*=\s*\{{", source)
    if not m:
        return None
    start = m.end() - 1
    end = _find_matching_brace(source, start)
    if end is None:
        return None
    try:
        parsed = cast("object", json.loads(source[start : end + 1]))
    except json.JSONDecodeError:
        return None
    return cast("dict[str, object]", parsed) if isinstance(parsed, dict) else None


def fetch_inumet_alertas_live() -> dict[str, object]:
    """Fetch live meteorological warning status from INUMET."""
    ck = ("inumet_alertas",)
    cached = _CACHE.get(ck, _TTL_15M)
    if isinstance(cached, dict):
        return {**cast("dict[str, object]", cached), "desde_cache": True}

    try:
        body = fetch_text("https://www.inumet.gub.uy/", timeout=12.0, max_bytes=400_000)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {
            "error": f"No se pudo consultar INUMET en este momento: {exc}",
            "url_fuente": "https://www.inumet.gub.uy/",
        }

    obj = _extract_js_json_object(body, "alerta") or _extract_js_json_object(body, "advActual")
    if obj is None:
        m_cese = _CESE_RE.search(body)
        out_none: dict[str, object] = {
            "fuente": "INUMET - Instituto Uruguayo de Meteorología",
            "activo": False,
            "titulo": "Estado de advertencias meteorológicas",
            "texto": (
                m_cese.group(0).strip()
                if m_cese
                else "Sin advertencias activas detectadas en la portada oficial."
            ),
            "fecha_actualizacion": "",
            "url_pdf": "",
            "url_fuente": "https://www.inumet.gub.uy/",
        }
        _CACHE.set(ck, out_none)
        return out_none

    titulo = str(obj.get("titulo") or "Advertencia meteorológica").strip()
    cese_txt = str(obj.get("cese") or "").strip()
    is_cese = ("cese" in norm_plain(titulo)) or bool(cese_txt) or bool(obj.get("inactivo"))
    desc = (
        cese_txt
        or str(
            obj.get("descripcion") or obj.get("texto") or obj.get("textoLargoInactivo") or ""
        ).strip()
    )
    raw_pdf = str(obj.get("pathPdf") or obj.get("pdf") or "").strip()
    if not raw_pdf:
        m_pdf = _PDF_PATH_RE.search(json.dumps(obj))
        raw_pdf = m_pdf.group(0) if m_pdf else ""
    url_pdf = urllib.parse.urljoin("https://www.inumet.gub.uy", raw_pdf) if raw_pdf else ""
    out: dict[str, object] = {
        "fuente": "INUMET - Instituto Uruguayo de Meteorología",
        "activo": not is_cese,
        "titulo": titulo,
        "texto": desc or "Consultá el mapa oficial y boletines vigentes en INUMET.",
        "fecha_actualizacion": str(
            obj.get("fechaActualizacion") or obj.get("fechaComienzo") or ""
        ).strip(),
        "url_pdf": url_pdf,
        "url_fuente": "https://www.inumet.gub.uy/",
    }
    _CACHE.set(ck, out)
    return out
