"""UTE tariffs, rent adjustments, retirement age, independent regimes, and SUCIVE."""

from __future__ import annotations

import html
import io
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from typing import cast

from uruguay_claro_backend.domain.calculos.bps_live import (
    SSL_CTX,
    USER_AGENT,
    clean_cell,
    fetch_bps_valores_live,
    parse_uy_number,
    strip_accents,
)
from uruguay_claro_backend.domain.calculos.plazos_moneda import URUGUAY_TZ

_UTE_PRECIOS_URL = "https://portal.ute.com.uy/clientes/mi-factura/precios-actuales"
_SUCIVE_URL = "https://www.sucive.gub.uy/"
_CACHE_LOCK = threading.Lock()
_ute_cache: dict[str, object] = {"ts": 0.0, "data": None}
_sucive_cache: dict[str, object] = {"ts": 0.0, "data": None}

_UTE_FALLBACK_2026: dict[str, object] = {
    "vigencia": "01/01/2026",
    "simple": {
        "tramo1_max_kwh": 100.0,
        "tramo1_precio": 6.744,
        "tramo2_max_kwh": 600.0,
        "tramo2_precio": 8.452,
        "tramo3_precio": 10.539,
        "cargo_potencia_kw": 83.2,
        "cargo_fijo": 324.9,
    },
    "doble_horario": {
        "fuera_punta_precio": 4.771,
        "punta_precio": 12.034,
        "finde_precio": 4.771,
        "cargo_potencia_kw": 83.2,
        "cargo_fijo": 488.0,
    },
    "url_fuente": _UTE_PRECIOS_URL,
}

_SUCIVE_FALLBACK_2026: tuple[dict[str, str], ...] = (
    {"cuota": "Cuota 1", "fecha": "20 de enero de 2026"},
    {"cuota": "Cuota 2", "fecha": "20 de marzo de 2026"},
    {"cuota": "Cuota 3", "fecha": "20 de mayo de 2026"},
    {"cuota": "Cuota 4", "fecha": "20 de julio de 2026"},
    {"cuota": "Cuota 5", "fecha": "21 de setiembre de 2026"},
    {"cuota": "Cuota 6", "fecha": "20 de noviembre de 2026"},
)

_MES_MAP: dict[str, str] = {
    "ENE": "enero",
    "FEB": "febrero",
    "MAR": "marzo",
    "ABR": "abril",
    "MAY": "mayo",
    "JUN": "junio",
    "JUL": "julio",
    "AGO": "agosto",
    "SET": "setiembre",
    "SEP": "setiembre",
    "OCT": "octubre",
    "NOV": "noviembre",
    "DIC": "diciembre",
}


def clear_tarifas_cache() -> None:
    """Clear UTE and SUCIVE in-memory caches (primarily for tests)."""
    with _CACHE_LOCK:
        _ute_cache["ts"] = 0.0
        _ute_cache["data"] = None
        _sucive_cache["ts"] = 0.0
        _sucive_cache["data"] = None


def _parse_ute_pdf_rates(pdf_bytes: bytes) -> dict[str, object] | None:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    joined = "\n".join((p.extract_text() or "") for p in reader.pages[:6])
    if "residencial simple" not in joined.lower():
        return None
    m_vig = re.search(r"Vigente desde el\s+(\d{2}/\d{2}/\d{4})", joined, re.IGNORECASE)
    vigencia = m_vig.group(1) if m_vig else "01/01/2026"
    m_s = re.search(
        r"TARIFA RESIDENCIAL SIMPLE(.*?)TARIFA RESIDENCIAL DOBLE HORARIO",
        joined,
        re.DOTALL | re.IGNORECASE,
    )
    m_d = re.search(
        r"TARIFA RESIDENCIAL DOBLE HORARIO(.*?)(?:Períodos horarios|TARIFA de CONSUMO)",
        joined,
        re.DOTALL | re.IGNORECASE,
    )
    if not m_s or not m_d:
        return None
    s_txt, d_txt = m_s.group(1), m_d.group(1)
    t1 = re.search(r"1\s*kWh\s*a\s*100\s*kWh.*?(\d+,\d+)", s_txt, re.IGNORECASE | re.DOTALL)
    t2 = re.search(r"101\s*kWh\s*a\s*600\s*kWh.*?(\d+,\d+)", s_txt, re.IGNORECASE | re.DOTALL)
    t3 = re.search(r"601\s*kWh\s*en\s*adelante.*?(\d+,\d+)", s_txt, re.IGNORECASE | re.DOTALL)
    sp = re.search(
        r"Cargo por potencia contratada[^\n]*?(\d{1,3}(?:\.\d{3})*,\d+)", s_txt, re.IGNORECASE
    )
    sf = re.search(r"Cargo Fijo mensual[^\n]*?(\d{1,3}(?:\.\d{3})*,\d+)", s_txt, re.IGNORECASE)
    dh = re.search(
        r"Lunes a Viernes\s+(\d+,\d+)\s+(\d+,\d+)\s+(\d+,\d+)\s+(\d{1,3}(?:\.\d{3})*,\d+)",
        d_txt,
        re.IGNORECASE,
    )
    if not (t1 and t2 and t3 and sp and sf and dh):
        return None
    sp_val = parse_uy_number(sp.group(1)) or 83.2
    if sp_val < 20.0:
        sp_val = parse_uy_number(dh.group(3)) or 83.2
    return {
        "vigencia": vigencia,
        "simple": {
            "tramo1_max_kwh": 100.0,
            "tramo1_precio": parse_uy_number(t1.group(1)) or 6.744,
            "tramo2_max_kwh": 600.0,
            "tramo2_precio": parse_uy_number(t2.group(1)) or 8.452,
            "tramo3_precio": parse_uy_number(t3.group(1)) or 10.539,
            "cargo_potencia_kw": sp_val,
            "cargo_fijo": parse_uy_number(sf.group(1)) or 324.9,
        },
        "doble_horario": {
            "fuera_punta_precio": parse_uy_number(dh.group(1)) or 4.771,
            "punta_precio": parse_uy_number(dh.group(2)) or 12.034,
            "finde_precio": parse_uy_number(dh.group(1)) or 4.771,
            "cargo_potencia_kw": parse_uy_number(dh.group(3)) or 83.2,
            "cargo_fijo": parse_uy_number(dh.group(4)) or 488.0,
        },
    }


def _year_score(href: str) -> int:
    match = re.search(r"(20\d{2})", href)
    return int(match.group(1)) if match else 0


def fetch_ute_tarifas_live(*, force_refresh: bool = False) -> dict[str, object]:
    """Fetch current UTE residential tariffs from the latest official Pliego Tarifario PDF."""
    now = time.time()
    if not force_refresh:
        with _CACHE_LOCK:
            cached = _ute_cache["data"]
            cached_ts = cast("float", _ute_cache["ts"])
            if isinstance(cached, dict) and (now - cached_ts) < 24 * 3600:
                return dict(cast("dict[str, object]", cached))
    try:
        req = urllib.request.Request(_UTE_PRECIOS_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12, context=SSL_CTX) as resp:
            page_html = cast("bytes", resp.read(250_000)).decode("utf-8", errors="replace")
        pdf_hrefs = re.findall(
            r'href=["\']([^"\']*Pliego\s+Tarifario[^"\']*\.pdf)["\']', page_html, re.IGNORECASE
        )
        if not pdf_hrefs:
            return {**_UTE_FALLBACK_2026, "desde_vivo": False}
        chosen = sorted(pdf_hrefs, key=_year_score, reverse=True)[0]
        parts = urllib.parse.urlsplit(urllib.parse.urljoin(_UTE_PRECIOS_URL, html.unescape(chosen)))
        pdf_url = urllib.parse.urlunsplit(
            (
                parts.scheme,
                parts.netloc,
                urllib.parse.quote(urllib.parse.unquote(parts.path)),
                parts.query,
                "",
            )
        )
        req_pdf = urllib.request.Request(pdf_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req_pdf, timeout=20, context=SSL_CTX) as resp_pdf:
            pdf_bytes = cast("bytes", resp_pdf.read(6 * 1024 * 1024))
        parsed = _parse_ute_pdf_rates(pdf_bytes)
        if parsed is None:
            return {**_UTE_FALLBACK_2026, "desde_vivo": False}
        parsed["desde_vivo"] = True
        parsed["url_fuente"] = pdf_url
        with _CACHE_LOCK:
            _ute_cache["ts"] = now
            _ute_cache["data"] = dict(parsed)
        return parsed
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return {**_UTE_FALLBACK_2026, "desde_vivo": False}


def fetch_sucive_calendario_live(*, force_refresh: bool = False) -> dict[str, object]:
    """Fetch SUCIVE installment due dates from sucive.gub.uy."""
    now = time.time()
    if not force_refresh:
        with _CACHE_LOCK:
            cached = _sucive_cache["data"]
            cached_ts = cast("float", _sucive_cache["ts"])
            if isinstance(cached, dict) and (now - cached_ts) < 24 * 3600:
                return dict(cast("dict[str, object]", cached))
    try:
        req = urllib.request.Request(_SUCIVE_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12, context=SSL_CTX) as resp:
            page_html = cast("bytes", resp.read(200_000)).decode("utf-8", errors="replace")
        txt = clean_cell(
            re.sub(
                r"<(script|style)[^>]*>.*?</\1>",
                " ",
                page_html,
                flags=re.DOTALL | re.IGNORECASE,
            )
        )
        m_yr = re.search(r"CALENDARIO DE VENCIMIENTOS\s+(20\d{2})", txt, re.IGNORECASE)
        anio = m_yr.group(1) if m_yr else str(datetime.now(URUGUAY_TZ).year)
        cuotas = [
            {
                "cuota": f"Cuota {num}",
                "fecha": f"{int(dia)} de {_MES_MAP.get(mes.upper()[:3], mes.lower())} de {anio}",
            }
            for num, mes, dia in re.findall(
                r"CUOTA\s+(\d+)\s+([A-ZÁÉÍÓÚ]{3})\.?\s+(\d{1,2})", txt, re.IGNORECASE
            )
        ]
        if len(cuotas) >= 4:
            res: dict[str, object] = {
                "anio": anio,
                "cuotas": cuotas[:6],
                "desde_vivo": True,
                "url_fuente": _SUCIVE_URL,
            }
            with _CACHE_LOCK:
                _sucive_cache["ts"] = now
                _sucive_cache["data"] = dict(res)
            return res
    except (urllib.error.URLError, TimeoutError, OSError):
        pass
    return {
        "anio": "2026",
        "cuotas": list(_SUCIVE_FALLBACK_2026),
        "desde_vivo": False,
        "url_fuente": _SUCIVE_URL,
    }


def calc_tarifa_ute(
    consumo_kwh: float,
    potencia_kw: float = 3.7,
    pct_punta: float = 25.0,
) -> dict[str, object]:
    """Compare UTE Residencial Simple vs. Doble Horario monthly bills."""
    kwh = max(0.0, float(consumo_kwh))
    pot = max(1.0, min(40.0, float(potencia_kw or 3.7)))
    punta_share = max(0.0, min(100.0, float(pct_punta))) / 100.0

    tar = fetch_ute_tarifas_live()
    s = cast("dict[str, float]", tar["simple"])
    d = cast("dict[str, float]", tar["doble_horario"])

    e1 = min(kwh, s["tramo1_max_kwh"])
    e2 = min(max(0.0, kwh - s["tramo1_max_kwh"]), s["tramo2_max_kwh"] - s["tramo1_max_kwh"])
    e3 = max(0.0, kwh - s["tramo2_max_kwh"])
    simple_energia = e1 * s["tramo1_precio"] + e2 * s["tramo2_precio"] + e3 * s["tramo3_precio"]
    simple_pot = pot * s["cargo_potencia_kw"]
    simple_fijo = s["cargo_fijo"]
    simple_total = round((simple_energia + simple_pot) * 1.22 + simple_fijo, 2)

    kwh_punta = kwh * punta_share * (5.0 / 7.0)
    kwh_fuera = max(0.0, kwh - kwh_punta)
    dh_energia = kwh_punta * d["punta_precio"] + kwh_fuera * d["fuera_punta_precio"]
    dh_pot = pot * d["cargo_potencia_kw"]
    dh_fijo = d["cargo_fijo"]
    dh_total = round((dh_energia + dh_pot) * 1.22 + dh_fijo, 2)

    diff = round(simple_total - dh_total, 2)
    conviene = "doble_horario" if diff > 0 else "simple"
    ahorro_mes = abs(diff)
    label = "Residencial Doble Horario" if conviene == "doble_horario" else "Residencial Simple"
    rec = (
        f"Conviene **{label}** "
        f"(ahorro estimado de $U {ahorro_mes:,.0f}/mes, ~ $U {ahorro_mes * 12:,.0f}/año)."
    ).replace(",", ".")

    return {
        "consumo_kwh": round(kwh, 1),
        "potencia_kw": round(pot, 2),
        "pct_punta_ingresado": round(punta_share * 100.0, 1),
        "simple_total_uyu": simple_total,
        "simple_desglose": {
            "energia_sin_iva": round(simple_energia, 2),
            "potencia_sin_iva": round(simple_pot, 2),
            "cargo_fijo_exento_iva": round(simple_fijo, 2),
            "iva_22": round((simple_energia + simple_pot) * 0.22, 2),
        },
        "doble_horario_total_uyu": dh_total,
        "doble_horario_desglose": {
            "kwh_punta_efectivos": round(kwh_punta, 1),
            "kwh_fuera_punta_efectivos": round(kwh_fuera, 1),
            "energia_sin_iva": round(dh_energia, 2),
            "potencia_sin_iva": round(dh_pot, 2),
            "cargo_fijo_exento_iva": round(dh_fijo, 2),
            "iva_22": round((dh_energia + dh_pot) * 0.22, 2),
        },
        "tarifa_recomendada": conviene,
        "ahorro_mensual_uyu": round(ahorro_mes, 2),
        "ahorro_anual_uyu": round(ahorro_mes * 12, 2),
        "recomendacion": rec,
        "tarifas_vigentes": {"vigencia": tar.get("vigencia"), "simple": s, "doble_horario": d},
        "desde_vivo": bool(tar.get("desde_vivo")),
        "url_fuente": tar.get("url_fuente") or _UTE_PRECIOS_URL,
        "notas": [
            (
                "Incluye IVA 22% sobre energía y potencia contratada; el cargo fijo residencial "
                "está exonerado de IVA (Decreto 070/014)."
            ),
            (
                "En Doble Horario las horas Punta (4 horas entre 17:00 y 23:00) solo rigen "
                "de lunes a viernes; fines de semana y feriados se facturan como Fuera de Punta."
            ),
            (
                "En consumos residenciales bajos, algunos hogares con Tarifa de Consumo Básico "
                "existente pueden pagar menos si ya la tienen contratada."
            ),
        ],
    }


def _fetch_ipc_annual_pct() -> tuple[float | None, str, str]:
    try:
        from uruguay_claro_backend.connectors.economia import fetch_macro_indicators

        macro = fetch_macro_indicators()
        ine_raw = macro.get("ine")
        ine = cast("dict[str, object]", ine_raw) if isinstance(ine_raw, dict) else {}
        ind_raw = ine.get("indicadores")
        for ind_obj in cast("list[object]", ind_raw) if isinstance(ind_raw, list) else []:
            if not isinstance(ind_obj, dict):
                continue
            txt = str(cast("dict[str, object]", ind_obj).get("texto") or "")
            if "12" in txt or "anual" in txt.lower() or "interanual" in txt.lower():
                match = re.search(r"(-?\d+(?:[.,]\d+)?)\s*%", txt)
                if match:
                    return (
                        parse_uy_number(match.group(1)),
                        f"IPC interanual INE ({txt[:80]})",
                        "https://www.gub.uy/instituto-nacional-estadistica/",
                    )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        pass
    return None, "", ""


def _fetch_bcu_unit_variation(
    iso_unit: str, f_ini: str, f_fin: str
) -> tuple[float | None, str, str]:
    try:
        from uruguay_claro_backend.connectors.economia import BcuRatesRequest, fetch_bcu_rates

        bcu = fetch_bcu_rates(
            BcuRatesRequest(monedas=[iso_unit], fecha_desde=f_ini, fecha_hasta=f_fin)
        )
        vars_raw = bcu.get("variaciones")
        for v_obj in cast("list[object]", vars_raw) if isinstance(vars_raw, list) else []:
            if not isinstance(v_obj, dict):
                continue
            v = cast("dict[str, object]", v_obj)
            raw_pct = v.get("variacion_pct")
            if v.get("iso") == iso_unit and isinstance(raw_pct, (int, float)):
                cierre = str(bcu.get("fecha_cierre") or f_fin)
                url = str(
                    v.get("url_fuente")
                    or "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx"
                )
                return float(raw_pct), f"Variación {iso_unit} BCU ({f_ini} → {cierre})", url
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        pass
    return None, "", ""


def calc_reajuste_alquiler(
    alquiler_actual_uyu: float,
    regimen: str = "ley_14219",
    porcentaje_variacion: float | None = None,
    fecha_desde: str | None = None,
) -> dict[str, object]:
    """Calculate annual rent readjustment under Ley 14.219 (UR/URA) or LUC (IPC/UI/UR)."""
    actual = max(0.0, float(alquiler_actual_uyu))
    reg = strip_accents(str(regimen or "ley_14219")).strip().lower()
    if reg not in ("ley_14219", "luc_ipc", "luc_ui", "luc_ur"):
        reg = "ley_14219"

    var_pct = float(porcentaje_variacion) if porcentaje_variacion is not None else None
    indice_usado = (
        f"Porcentaje indicado manualmente ({var_pct:.2f}%)" if var_pct is not None else ""
    )
    url_fuente = "https://www.impo.com.uy/bases/leyes/14219-1974"

    if var_pct is None:
        today = datetime.now(URUGUAY_TZ).date()
        f_ini = fecha_desde or date(today.year - 1, today.month, min(today.day, 28)).isoformat()
        if reg == "luc_ipc":
            var_pct, idx, src = _fetch_ipc_annual_pct()
            indice_usado = idx or "IPC interanual estimado de referencia (verificá último dato INE)"
            url_fuente = src or url_fuente
            if var_pct is None:
                var_pct = 5.0
        else:
            iso_unit = "UI" if reg == "luc_ui" else "UR"
            var_pct, idx, src = _fetch_bcu_unit_variation(iso_unit, f_ini, today.isoformat())
            indice_usado = idx or (
                f"Variación {iso_unit} de referencia (no se pudo obtener serie histórica en vivo)"
            )
            url_fuente = src or url_fuente
            if var_pct is None:
                var_pct = 6.0 if iso_unit == "UR" else 5.0

    aumento = round(actual * (var_pct / 100.0), 2)
    leyes = (
        ["Ley 14.219 (Arrendamientos Urbanos — reajuste por URA/UR)"]
        if reg == "ley_14219"
        else ["Ley 19.889 / LUC (Arts. 421-459 — régimen de arrendamiento sin garantía)"]
    )
    return {
        "alquiler_actual_uyu": round(actual, 2),
        "regimen": reg,
        "variacion_aplicada_pct": round(var_pct, 2),
        "aumento_uyu": aumento,
        "nuevo_alquiler_uyu": round(actual + aumento, 2),
        "indice_usado": indice_usado,
        "url_fuente": url_fuente,
        "leyes_referencia": leyes,
        "notas": [
            (
                "En Ley 14.219 el reajuste anual oficial utiliza la Unidad Reajustable de "
                "Alquileres (URA, promedio de los últimos 3 meses de la UR), cuyo coeficiente "
                "lo publica mensualmente el INE."
            ),
            (
                "En contratos LUC sin garantía, el reajuste anual es el índice pactado "
                "(habitualmente IPC, UI o UR)."
            ),
        ],
    }


_RETIREMENT_TRANSITION: dict[int, int] = {1973: 61, 1974: 62, 1975: 63, 1976: 64}


def calc_edad_jubilatoria(
    anio_nacimiento: int,
    anios_servicios: float = 30.0,
    hijos_computados: int = 0,
    causal: str = "comun",
) -> dict[str, object]:
    """Calculate minimum retirement age & options under Uruguay's Ley 20.130."""
    anio_nac = int(anio_nacimiento)
    if anio_nac < 1930 or anio_nac > 2015:
        return {"error": f"Año de nacimiento fuera de rango válido: {anio_nac} (1930-2015)."}
    serv = max(0.0, float(anios_servicios or 0.0))
    hijos_c = max(0, min(5, int(hijos_computados or 0)))
    serv_total = round(serv + hijos_c, 1)

    if anio_nac <= 1972:
        edad_comun = 60
        regimen = "Régimen anterior (Ley 16.713 — sin aumento de edad)"
    elif anio_nac in _RETIREMENT_TRANSITION:
        edad_comun = _RETIREMENT_TRANSITION[anio_nac]
        regimen = "Transición gradual Ley 20.130"
    else:
        edad_comun = 65
        regimen = "Régimen general Ley 20.130"

    hoy_anio = datetime.now(URUGUAY_TZ).year
    edad_actual = hoy_anio - anio_nac
    opciones: list[str] = []
    if anio_nac >= 1973:
        if serv_total >= 40:
            opciones.append(
                "Con 40+ años de servicios registrados es posible acceder a causal "
                "anticipada desde los 60 años."
            )
        elif serv_total >= 38:
            opciones.append(
                "Con 38-39 años de servicios es posible acceder a causal anticipada "
                "desde los 61 años."
            )
        elif serv_total >= 35:
            opciones.append(
                "Con 35-37 años de servicios es posible acceder a causal anticipada "
                "desde los 63 años (según convergencia generacional)."
            )
    opciones.append(
        "Causal por edad avanzada: 70 años con al menos 15 años de servicios "
        "(o escala de 66 a 69 años con 23 a 17 años de servicios)."
    )

    return {
        "anio_nacimiento": anio_nac,
        "edad_aprox_actual": edad_actual,
        "edad_minima_comun": edad_comun,
        "anio_estimado_retiro": anio_nac + edad_comun,
        "anios_para_edad_minima": max(0, edad_comun - edad_actual),
        "servicios_aportados": round(serv, 1),
        "hijos_computados_bono": hijos_c,
        "servicios_totales_computados": serv_total,
        "servicios_faltantes_para_30": round(max(0.0, 30.0 - serv_total), 1),
        "cumple_servicios_comun": serv_total >= 30.0,
        "causal_solicitada": (causal or "comun").strip().lower(),
        "regimen_aplicable": regimen,
        "opciones_anticipadas_y_avanzada": opciones,
        "leyes_referencia": [
            "Ley 20.130 (Reforma de la Seguridad Social — Arts. 34, 35 y 36)",
            "Ley 16.713 (Régimen previsional anterior)",
            "Ley 18.395 (Cómputo ficto de servicios por hijos para mujeres)",
        ],
        "url_fuente": "https://www.impo.com.uy/bases/leyes/20130-2023",
        "notas": [
            (
                "El cómputo ficto de 1 año de servicio por hijo (máx. 5) aplica a madres "
                "biológicas o adoptivas según Ley 18.395 y Ley 20.130."
            ),
            (
                "Para confirmar causal y haber exacto siempre se debe consultar la Historia "
                "Laboral en BPS (o caja correspondiente)."
            ),
        ],
    }


def _fetch_live_unit_value(iso: str, fallback: float) -> float:
    try:
        from uruguay_claro_backend.connectors.economia import BcuRatesRequest, fetch_bcu_rates

        bcu = fetch_bcu_rates(BcuRatesRequest(monedas=[iso]))
        cots_raw = bcu.get("cotizaciones")
        for c_obj in cast("list[object]", cots_raw) if isinstance(cots_raw, list) else []:
            if not isinstance(c_obj, dict):
                continue
            c = cast("dict[str, object]", c_obj)
            val = c.get("valor_uyu")
            if c.get("iso") == iso and isinstance(val, (int, float)) and val > 0:
                return float(val)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        pass
    return fallback


def calc_regimen_independiente(
    facturacion_mensual_uyu: float,
    actividad: str = "comercio_oficio",
    *,
    conyuge_a_cargo: bool = False,
    hijos: int = 0,
) -> dict[str, object]:
    """Compare Uruguayan tax/BPS regimes for independent workers & small businesses."""
    mensual = max(0.0, float(facturacion_mensual_uyu))
    anual_uyu = mensual * 12.0
    act = strip_accents(str(actividad or "comercio_oficio")).strip().lower()

    bps_data = fetch_bps_valores_live()
    vals = cast("dict[str, float]", bps_data["valores"])
    bfc = float(vals.get("bfc") or 1847.96)
    bpc = float(vals.get("bpc") or 6864.0)
    cuota_mutual = float(vals.get("cuota_mutual") or 1880.0)
    ui_val = _fetch_live_unit_value("UI", float(vals.get("ui_bps") or 6.7382))

    anual_ui = anual_uyu / ui_val if ui_val > 0 else 0.0
    tope_mono_ui = 183_000.0
    tope_lit_e_ui = 305_000.0
    es_mixto = act in ("comercio_oficio", "comercio", "oficio", "mixto")

    mono_fonasa = round(
        (cuota_mutual * (1.2 if conyuge_a_cargo else 0.0))
        + (cuota_mutual * 0.55 if hijos > 0 else 0.0),
        2,
    )
    mono_total = round(round(bfc * 1.15, 2) + mono_fonasa, 2)
    lit_e_total = round(round(bpc * 0.85, 2) + round(bfc * 2.15 + mono_fonasa, 2), 2)

    ficto_sp = mensual * 0.70
    sp_bps = round(
        max(bpc * 1.1, min(ficto_sp, float(vals.get("tope_16713_c") or 288836.0)) * 0.15), 2
    )
    sp_fonasa = round(
        max(cuota_mutual, ficto_sp * (0.065 if (conyuge_a_cargo or hijos > 0) else 0.045)), 2
    )
    sp_irpf_est = round(max(0.0, (ficto_sp - 7.0 * bpc) * 0.12), 2)
    sp_total = round(sp_bps + sp_fonasa + sp_irpf_est, 2)

    regimenes: list[dict[str, object]] = [
        {
            "regimen": "Monotributo",
            "elegible": es_mixto and anual_ui <= tope_mono_ui,
            "tope_anual_ui": tope_mono_ui,
            "costo_mensual_estimado_uyu": mono_total,
            "detalle": (
                f"Cuota unificada BPS+DGI aprox. $U {mono_total:,.0f}/mes (no factura IVA)."
            ).replace(",", "."),
            "motivo_no_elegible": (
                "No aplica a servicios profesionales/personales puros."
                if not es_mixto
                else ("Supera el tope anual de 183.000 UI." if anual_ui > tope_mono_ui else "")
            ),
        },
        {
            "regimen": "Pequeña Empresa (Literal E)",
            "elegible": es_mixto and anual_ui <= tope_lit_e_ui,
            "tope_anual_ui": tope_lit_e_ui,
            "costo_mensual_estimado_uyu": lit_e_total,
            "detalle": (
                f"Cuota DGI + aportes BPS aprox. $U {lit_e_total:,.0f}/mes (exento de IVA mínimo)."
            ).replace(",", "."),
            "motivo_no_elegible": (
                "Solo aplica a actividades combinadas de capital y trabajo (comercio/oficios)."
                if not es_mixto
                else ("Supera el tope anual de 305.000 UI." if anual_ui > tope_lit_e_ui else "")
            ),
        },
        {
            "regimen": "Unipersonal Servicios Personales",
            "elegible": True,
            "tope_anual_ui": None,
            "costo_mensual_estimado_uyu": sp_total,
            "detalle": (
                f"Estimación mensual orientativa BPS + FONASA + IRPF aprox. $U {sp_total:,.0f} "
                "(más IVA 22% si corresponde al servicio)."
            ).replace(",", "."),
            "motivo_no_elegible": "",
        },
        {
            "regimen": "SAS (Sociedad por Acciones Simplificada)",
            "elegible": True,
            "tope_anual_ui": None,
            "costo_mensual_estimado_uyu": None,
            "detalle": (
                "Conviene evaluar con contador si facturás montos altos, exportás "
                "software/servicios o querés separar tu patrimonio personal "
                "(IRAE o exoneración software)."
            ),
            "motivo_no_elegible": "",
        },
    ]
    elegibles = [
        r
        for r in regimenes
        if r["elegible"] and isinstance(r["costo_mensual_estimado_uyu"], (int, float))
    ]
    recomendado = (
        str(
            min(
                elegibles,
                key=lambda x: float(cast("float", x["costo_mensual_estimado_uyu"])),
            )["regimen"]
        )
        if elegibles
        else "Unipersonal Servicios Personales"
    )
    return {
        "facturacion_mensual_uyu": round(mensual, 2),
        "facturacion_anual_uyu": round(anual_uyu, 2),
        "facturacion_anual_ui": round(anual_ui, 1),
        "actividad": act,
        "ui_usada": round(ui_val, 4),
        "bpc_usada": bpc,
        "bfc_usada": bfc,
        "regimen_sugerido": recomendado,
        "comparativa": regimenes,
        "fecha_valores_bps": bps_data["fecha_actualizacion"],
        "url_fuente": bps_data["url_fuente"],
        "notas": [
            (
                "Comparativa orientativa para elegir régimen inicial; los aportes reales de "
                "FONASA, Caja Profesional o IRAE deben confirmarse con un contador o en BPS/DGI."
            ),
            (
                "Los topes anuales de Monotributo (~183.000 UI unipersonal) y Literal E "
                "(305.000 UI) se actualizan según el valor de la UI de cierre de ejercicio."
            ),
        ],
    }


def calc_multa_sucive(
    unidades_ur: float = 0.0,
    patente_anual_uyu: float | None = None,
) -> dict[str, object]:
    """Convert traffic fines in UR to $U and compute SUCIVE patente discounts + dates."""
    ur_qty = max(0.0, float(unidades_ur or 0.0))
    bps_data = fetch_bps_valores_live()
    ur_fallback = float(cast("dict[str, float]", bps_data["valores"]).get("ur_bps") or 1951.01)
    ur_val = _fetch_live_unit_value("UR", ur_fallback)
    cal = fetch_sucive_calendario_live()
    out: dict[str, object] = {
        "unidades_ur": ur_qty,
        "ur_valor_uyu": round(ur_val, 2),
        "multa_uyu": round(ur_qty * ur_val, 2),
        "calendario_sucive": cal.get("cuotas") or [],
        "calendario_anio": cal.get("anio") or "2026",
        "desde_vivo": bool(cal.get("desde_vivo")),
        "url_fuente": _SUCIVE_URL,
    }
    if patente_anual_uyu is not None and float(patente_anual_uyu) > 0:
        pat = float(patente_anual_uyu)
        cuota = pat / 6.0
        out["patente"] = {
            "anual_nominal_uyu": round(pat, 2),
            "pago_contado_anual_20pct_off_uyu": round(pat * 0.80, 2),
            "ahorro_contado_uyu": round(pat * 0.20, 2),
            "cuota_bimestral_nominal_uyu": round(cuota, 2),
            "cuota_en_fecha_10pct_off_uyu": round(cuota * 0.90, 2),
        }
    out["notas"] = [
        (
            "La bonificación de SUCIVE suele ser 20% por pago contado anual en fecha "
            "y 10% por pago en fecha de cada cuota bimestral."
        ),
        "Consultá el valor exacto y deudas de tu matrícula en sucive.gub.uy.",
    ]
    return out
