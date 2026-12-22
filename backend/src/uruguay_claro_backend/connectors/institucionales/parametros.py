"""Official Uruguayan parameters connector (URSEA PPI, ANCAP PE, BCU FX)."""

from __future__ import annotations

import json
import urllib.error
from datetime import datetime
from typing import cast

from uruguay_claro_backend.connectors.economia import BcuRatesRequest, fetch_bcu_rates
from uruguay_claro_backend.connectors.institucionales.common import (
    ANCAP_PE_RESOURCE_ID,
    CACHE,
    TTL_6H,
    URSEA_PPI_RESOURCE_ID,
    UY_TZ,
    ckan_search,
    norm_plain,
    parse_float_any,
    parse_int_safe,
    parse_positive_float,
)

_URSEA_TARGET_PRODUCTS = (
    "Gasolina Súper 95",
    "Gasolina Premium 97",
    "Gasoil 50S",
    "Gasoil 10S",
    "Supergás",
)


def _ckan_records(data: dict[str, object]) -> list[dict[str, object]]:
    res_raw = data.get("result")
    if not isinstance(res_raw, dict):
        return []
    recs = cast("dict[str, object]", res_raw).get("records")
    if not isinstance(recs, list):
        return []
    return [cast("dict[str, object]", r) for r in cast("list[object]", recs) if isinstance(r, dict)]


def _fetch_ursea_ppi() -> tuple[list[dict[str, object]], str]:
    try:
        st, data = ckan_search(URSEA_PPI_RESOURCE_ID, sort="_id desc", limit=25, timeout=14.0)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return [], f"No se pudo consultar URSEA PPI: {exc}"
    if st != 200 or not data.get("success"):
        return [], f"URSEA PPI no respondió correctamente (HTTP {st})."

    target_norm = {norm_plain(p): p for p in _URSEA_TARGET_PRODUCTS}
    latest: dict[str, tuple[tuple[str, str, int], dict[str, object]]] = {}
    for rec in _ckan_records(data):
        p_key = norm_plain(str(rec.get("producto") or ""))
        if p_key not in target_norm:
            continue
        f_vig = str(rec.get("fecha_vigencia") or "").strip()[:10]
        f_cie = str(rec.get("fecha_cierre") or "").strip()[:10]
        rank = (f_cie, f_vig, parse_int_safe(rec.get("_id")))
        prev = latest.get(p_key)
        if prev is None or rank > prev[0]:
            latest[p_key] = (
                rank,
                {
                    "producto": target_norm[p_key],
                    "fecha_vigencia": f_vig,
                    "fecha_cierre": f_cie,
                    "precio_ppi_consumidor_uyu": parse_float_any(
                        rec.get("total_precio_ex_planta_2")
                    ),
                    "tipo_cambio_promedio": parse_float_any(rec.get("tipo_cambio_promedio")),
                    "imesi": parse_float_any(rec.get("imesi")),
                    "iva": parse_float_any(rec.get("iva")),
                    "impuesto_co2": parse_float_any(rec.get("impuesto_co2")),
                    "fideicomiso_gasoil": parse_float_any(rec.get("fideicomiso_gasoil")),
                },
            )
    items = [
        latest[norm_plain(lbl)][1] for lbl in _URSEA_TARGET_PRODUCTS if norm_plain(lbl) in latest
    ]
    return items, ""


def _parse_ancap_row(
    rec: dict[str, object],
) -> tuple[str, tuple[int, int, int], dict[str, object]] | None:
    raw_val = str(rec.get("Valor") or "").strip()
    raw_unit = str(rec.get("Unidad") or "").strip()
    if raw_val.upper() == "S/C":
        return None
    val_num = parse_positive_float(raw_val)
    unidad = raw_unit
    if val_num is None:
        swapped = parse_positive_float(raw_unit)
        if swapped is not None and raw_val:
            val_num = swapped
            unidad = raw_val
    prod = str(rec.get("Producto") or "").strip()
    if val_num is None or not prod:
        return None
    ano = parse_int_safe(rec.get("Ano"))
    mes = parse_int_safe(rec.get("Mes"))
    rank = (ano, mes, parse_int_safe(rec.get("_id")))
    return (
        norm_plain(prod),
        rank,
        {"producto": prod, "anio": ano, "mes": mes, "unidad": unidad, "valor": round(val_num, 4)},
    )


def _fetch_ancap_pe() -> tuple[list[dict[str, object]], str]:
    try:
        st, data = ckan_search(ANCAP_PE_RESOURCE_ID, sort="_id desc", limit=80, timeout=14.0)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return [], f"No se pudo consultar ANCAP Precios PE: {exc}"
    if st != 200 or not data.get("success"):
        return [], f"ANCAP Precios PE no respondió correctamente (HTTP {st})."

    seen: dict[str, tuple[tuple[int, int, int], dict[str, object]]] = {}
    for rec in _ckan_records(data):
        parsed = _parse_ancap_row(rec)
        if parsed is None:
            continue
        pkey, rank, item = parsed
        prev = seen.get(pkey)
        if prev is None or rank > prev[0]:
            seen[pkey] = (rank, item)
    ordered = sorted(
        seen.values(),
        key=lambda x: (x[0][0], x[0][1], str(x[1]["producto"])),
        reverse=True,
    )
    return [entry[1] for entry in ordered], ""


def _fetch_combustibles_live() -> dict[str, object]:
    ck = ("parametros_combustibles_live",)
    cached = CACHE.get(ck, TTL_6H)
    if isinstance(cached, dict):
        return {**cast("dict[str, object]", cached), "desde_cache": True}
    ursea_items, ursea_err = _fetch_ursea_ppi()
    ancap_items, ancap_err = _fetch_ancap_pe()
    out: dict[str, object] = {
        "ursea_ppi_consumidor": ursea_items,
        "ancap_precios_pe": ancap_items,
        "url_ursea": "https://catalogodatos.gub.uy/dataset/ursea-precios-paridad-importacion",
        "url_ancap": "https://catalogodatos.gub.uy/dataset/ancap-precios-de-combustibles",
        "resource_ursea": URSEA_PPI_RESOURCE_ID,
        "resource_ancap": ANCAP_PE_RESOURCE_ID,
    }
    if ursea_err:
        out["ursea_error"] = ursea_err
    if ancap_err:
        out["ancap_error"] = ancap_err
    if ursea_items or ancap_items:
        CACHE.set(ck, out)
    return out


def fetch_parametros_oficiales_live(categoria: str = "todos") -> dict[str, object]:
    """Fetch live official Uruguayan parameters: fuels (URSEA/ANCAP) and BCU rates."""
    cat = norm_plain(categoria or "todos")
    valid = ("todos", "bps", "combustibles", "cotizaciones")
    if cat not in valid:
        return {
            "error": f"Categoría inválida: '{categoria}'. Valores permitidos: {', '.join(valid)}.",
            "categorias_validas": list(valid),
        }

    out: dict[str, object] = {
        "fuente": "Parámetros oficiales vigentes de Uruguay",
        "categoria": cat,
        "fecha_consulta": datetime.now(UY_TZ).isoformat(timespec="seconds"),
    }
    urls_fuente: dict[str, str] = {}
    if cat in ("todos", "bps"):
        from uruguay_claro_backend.domain.calculos.bps_live import fetch_bps_valores_live

        out["bps"] = fetch_bps_valores_live()
        urls_fuente["bps"] = "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478"
    if cat in ("todos", "combustibles"):
        out["combustibles"] = _fetch_combustibles_live()
        urls_fuente["ursea_ppi"] = (
            "https://catalogodatos.gub.uy/api/3/action/datastore_search?resource_id="
            f"{URSEA_PPI_RESOURCE_ID}"
        )
        urls_fuente["ancap_pe"] = (
            "https://catalogodatos.gub.uy/api/3/action/datastore_search?resource_id="
            f"{ANCAP_PE_RESOURCE_ID}"
        )
    if cat in ("todos", "cotizaciones"):
        cot = fetch_bcu_rates(BcuRatesRequest(monedas=["USD", "EUR", "UI", "UR", "BRL", "ARS"]))
        out["cotizaciones"] = cot
        urls_fuente["bcu"] = str(
            cot.get("url_fuente")
            or "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx"
        )
    out["urls_fuente"] = urls_fuente
    return out
