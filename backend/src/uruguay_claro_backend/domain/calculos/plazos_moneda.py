"""Business-day procedural deadlines and monetary conversion/indexation."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import cast

from uruguay_claro_backend.domain.calculos.bps_live import strip_accents

URUGUAY_TZ = timezone(timedelta(hours=-3))

_DIAS_SEMANA_ES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MESES_ES = (
    "",
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)

_FERIADOS_FIJOS_UY: tuple[tuple[int, int, str], ...] = (
    (1, 1, "Año Nuevo"),
    (1, 6, "Día de los Niños (Reyes)"),
    (4, 19, "Desembarco de los Treinta y Tres Orientales"),
    (5, 1, "Día de los Trabajadores"),
    (5, 18, "Batalla de Las Piedras"),
    (6, 19, "Natalicio de Artigas"),
    (7, 18, "Jura de la Constitución"),
    (8, 25, "Declaratoria de la Independencia"),
    (10, 12, "Día de la Raza"),
    (11, 2, "Día de los Difuntos"),
    (12, 25, "Día de la Familia (Navidad)"),
)

_UNIT_ALIASES: dict[str, str] = {
    "uyu": "UYU",
    "peso": "UYU",
    "pesos": "UYU",
    "pesos uruguayos": "UYU",
    "$u": "UYU",
    "$": "UYU",
    "uy": "UYU",
    "ui": "UI",
    "u.i.": "UI",
    "unidad indexada": "UI",
    "unidades indexadas": "UI",
    "ur": "UR",
    "u.r.": "UR",
    "unidad reajustable": "UR",
    "unidades reajustables": "UR",
    "usd": "USD",
    "dolar": "USD",
    "dolares": "USD",
    "u$s": "USD",
    "us$": "USD",
    "dls": "USD",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "brl": "BRL",
    "real": "BRL",
    "reales": "BRL",
    "ars": "ARS",
    "peso argentino": "ARS",
    "pesos argentinos": "ARS",
    "ipc": "IPC",
}

_SUPPORTED_CURRENCIES = frozenset({"UYU", "UI", "UR", "USD", "EUR", "BRL", "ARS"})
_BCU_URL = "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx"


def _easter_sunday(year: int) -> date:
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month = (h + ell - 7 * m + 114) // 31
    day = ((h + ell - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def _holidays_for_year(year: int) -> dict[date, str]:
    holidays = {date(year, month, day): label for month, day, label in _FERIADOS_FIJOS_UY}
    easter = _easter_sunday(year)
    holidays[easter - timedelta(days=48)] = "Lunes de Carnaval"
    holidays[easter - timedelta(days=47)] = "Martes de Carnaval"
    turismo_names = (
        "Lunes de Semana de Turismo",
        "Martes de Semana de Turismo",
        "Miércoles de Semana de Turismo",
        "Jueves de Semana de Turismo",
        "Viernes de Semana de Turismo",
    )
    for offset, name in zip(range(-6, -1), turismo_names, strict=True):
        holidays[easter + timedelta(days=offset)] = name
    return holidays


def _is_feria_judicial(d: date) -> str | None:
    if (d.month == 12 and d.day >= 25) or (d.month == 1 and d.day <= 31):
        return "Feria Judicial Mayor"
    if d.month == 7 and 1 <= d.day <= 15:
        return "Feria Judicial Menor"
    return None


def _parse_start_date(fecha_inicio: str | None) -> date:
    if not fecha_inicio:
        return datetime.now(URUGUAY_TZ).date()
    s = str(fecha_inicio).strip()
    m_iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m_iso:
        return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
    m_dmy = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m_dmy:
        return date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
    msg = f"Formato de fecha inválido: {fecha_inicio!r} (usar YYYY-MM-DD)."
    raise ValueError(msg)


def calc_plazo_habil(
    fecha_inicio: str | None = None,
    dias_habiles: int = 20,
    tipo_plazo: str = "administrativo",
) -> dict[str, object]:
    """Compute deadline date in Uruguayan business days (administrativo or judicial)."""
    start_date = _parse_start_date(fecha_inicio)
    dias = max(1, min(365, int(dias_habiles)))
    tipo = strip_accents(str(tipo_plazo or "administrativo")).strip().lower()
    if tipo not in ("administrativo", "judicial"):
        tipo = "administrativo"

    holidays_cache: dict[int, dict[date, str]] = {}
    current = start_date
    counted = 0
    feriados_descontados: list[dict[str, str]] = []

    while counted < dias:
        current += timedelta(days=1)
        if current.weekday() >= 5:
            continue
        if current.year not in holidays_cache:
            holidays_cache[current.year] = _holidays_for_year(current.year)
        motivo = holidays_cache[current.year].get(current)
        if motivo is None and tipo == "judicial":
            motivo = _is_feria_judicial(current)
        if motivo is not None:
            feriados_descontados.append({"fecha": current.isoformat(), "motivo": motivo})
            continue
        counted += 1

    fecha_texto = (
        f"{_DIAS_SEMANA_ES[current.weekday()]} {current.day} "
        f"de {_MESES_ES[current.month]} de {current.year}"
    )
    nota = (
        "El cómputo inicia el día siguiente a fecha_inicio, excluyendo sábados, domingos, "
        "feriados nacionales fijos (11), Carnaval y Semana de Turismo."
    )
    if tipo == "judicial":
        nota += " Además se excluyen la Feria Judicial Mayor (25 dic-31 ene) y Menor (1-15 jul)."
    nota += (
        " Verifique posibles corrimientos de feriados o días no laborables específicos "
        "de su trámite."
    )

    return {
        "fecha_inicio": start_date.isoformat(),
        "dias_habiles": dias,
        "tipo_plazo": tipo,
        "fecha_vencimiento": current.isoformat(),
        "fecha_vencimiento_texto": fecha_texto,
        "dias_corridos": (current - start_date).days,
        "feriados_descontados": feriados_descontados,
        "nota": nota,
    }


def _normalize_unit(unit: str) -> str:
    raw = strip_accents(str(unit or "")).strip().lower()
    if raw in _UNIT_ALIASES:
        return _UNIT_ALIASES[raw]
    return raw.upper()


def _ipc_reference_result(amt: float, dest: str) -> dict[str, object]:
    from uruguay_claro_backend.connectors.economia import fetch_macro_indicators

    macro = fetch_macro_indicators()
    ine_raw = macro.get("ine")
    ine = cast("dict[str, object]", ine_raw) if isinstance(ine_raw, dict) else {}
    ind_raw = ine.get("indicadores")
    indicadores = cast("list[object]", ind_raw) if isinstance(ind_raw, list) else []
    ipc_items: list[dict[str, object]] = [
        cast("dict[str, object]", it)
        for it in indicadores
        if isinstance(it, dict)
        and any(
            k in strip_accents(str(cast("dict[str, object]", it).get("texto") or "")).lower()
            for k in ("ipc", "precios del consumo", "inflacion")
        )
    ]
    return {
        "tipo": "ipc_referencia",
        "monto_origen": round(amt, 2),
        "unidad_origen": "IPC",
        "unidad_destino": dest,
        "actualizado_en": macro.get("actualizado_en"),
        "indicadores_ipc": ipc_items,
        "todos_indicadores_ine": indicadores[:6],
        "url_fuente": ine.get("url_fuente")
        or "https://www.gub.uy/instituto-nacional-estadistica/indice-precios-consumo",
        "nota": (
            "Para actualización exacta por IPC entre dos meses concretos, use el último dato "
            "publicado por el INE listado en indicadores_ipc "
            "(o utilice UI para indexación diaria oficial)."
        ),
    }


def _as_iso_map(items_raw: object) -> dict[str, dict[str, object]]:
    if not isinstance(items_raw, list):
        return {}
    out: dict[str, dict[str, object]] = {}
    for entry in cast("list[object]", items_raw):
        if isinstance(entry, dict):
            d = cast("dict[str, object]", entry)
            iso = str(d.get("iso") or "")
            if iso:
                out[iso] = d
    return out


def _as_float(val: object) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        try:
            return float(val)
        except ValueError:
            return 0.0
    return 0.0


def _build_historical_comparison(
    amt: float,
    orig: str,
    dest: str,
    fecha_desde: str,
    rates_data: dict[str, object],
) -> dict[str, object]:
    var_by_iso = _as_iso_map(rates_data.get("variaciones"))
    v_orig = var_by_iso.get(orig)
    v_dest = var_by_iso.get(dest)
    hist: dict[str, object] = {
        "fecha_desde_solicitada": fecha_desde,
        "fecha_hasta_efectiva": rates_data.get("fecha_cierre"),
    }
    if orig != "UYU" and v_orig:
        val_ini_orig = _as_float(v_orig.get("valor_inicial_uyu"))
        val_fin_orig = _as_float(v_orig.get("valor_final_uyu"))
        monto_ini = amt * val_ini_orig
        monto_fin = amt * val_fin_orig
        hist["origen"] = v_orig
        hist["monto_inicial_uyu"] = round(monto_ini, 2)
        hist["monto_final_uyu"] = round(monto_fin, 2)
        hist["diferencia_uyu"] = round(monto_fin - monto_ini, 2)
        hist["variacion_pct"] = v_orig.get("variacion_pct")
    if dest != "UYU" and v_dest:
        hist["destino"] = v_dest
    if orig != "UYU" and dest != "UYU" and v_orig and v_dest:
        r0 = _as_float(v_orig.get("valor_inicial_uyu")) / _as_float(v_dest.get("valor_inicial_uyu"))
        r1 = _as_float(v_orig.get("valor_final_uyu")) / _as_float(v_dest.get("valor_final_uyu"))
        hist["variacion_cruzada_pct"] = round(((r1 - r0) / r0) * 100.0, 2) if r0 else 0.0
    return hist


def _fetch_bcu_for_conversion(
    needed_bcu: list[str],
    fecha_desde: str | None,
    fecha_hasta: str | None,
) -> dict[str, object]:
    from uruguay_claro_backend.connectors.economia import BcuRatesRequest, fetch_bcu_rates

    if fecha_desde and not fecha_hasta:
        latest_snap = fetch_bcu_rates(BcuRatesRequest(monedas=needed_bcu))
        fh_param = (
            str(latest_snap.get("fecha_cierre") or "")
            or datetime.now(URUGUAY_TZ).date().isoformat()
        )
        return fetch_bcu_rates(
            BcuRatesRequest(monedas=needed_bcu, fecha_desde=fecha_desde, fecha_hasta=fh_param)
        )
    if fecha_desde and fecha_hasta:
        return fetch_bcu_rates(
            BcuRatesRequest(monedas=needed_bcu, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)
        )
    return fetch_bcu_rates(BcuRatesRequest(monedas=needed_bcu))


def calc_actualizacion_monetaria(
    monto: float,
    unidad_origen: str = "UI",
    unidad_destino: str = "UYU",
    fecha_desde: str | None = None,
    fecha_hasta: str | None = None,
) -> dict[str, object]:
    """Convert/update monetary amounts across UYU, UI, UR, USD, EUR, BRL, ARS (or IPC info)."""
    amt = float(monto)
    orig = _normalize_unit(unidad_origen)
    dest = _normalize_unit(unidad_destino)

    if orig == "IPC":
        return _ipc_reference_result(amt, dest)
    if orig not in _SUPPORTED_CURRENCIES:
        valid = sorted(_SUPPORTED_CURRENCIES | {"IPC"})
        return {"error": f"Unidad de origen no soportada: {unidad_origen!r}. Válidas: {valid}."}
    if dest not in _SUPPORTED_CURRENCIES:
        valid_d = sorted(_SUPPORTED_CURRENCIES)
        return {"error": f"Unidad de destino no soportada: {unidad_destino!r}. Válidas: {valid_d}."}

    needed_bcu = [u for u in dict.fromkeys([orig, dest]) if u != "UYU"]
    if not needed_bcu:
        return {
            "monto_origen": round(amt, 2),
            "unidad_origen": "UYU",
            "unidad_destino": "UYU",
            "monto_convertido": round(amt, 2),
            "cotizacion_origen_uyu": 1.0,
            "cotizacion_destino_uyu": 1.0,
            "tipo_cambio_cruzado": 1.0,
            "url_fuente": _BCU_URL,
        }

    rates_data = _fetch_bcu_for_conversion(needed_bcu, fecha_desde, fecha_hasta)
    if rates_data.get("error"):
        return {
            "error": rates_data["error"],
            "unidad_origen": orig,
            "unidad_destino": dest,
            "url_fuente": rates_data.get("url_fuente"),
        }

    cot_by_iso = _as_iso_map(rates_data.get("cotizaciones"))
    rate_orig = 1.0 if orig == "UYU" else _as_float(cot_by_iso.get(orig, {}).get("valor_uyu"))
    rate_dest = 1.0 if dest == "UYU" else _as_float(cot_by_iso.get(dest, {}).get("valor_uyu"))
    if rate_orig <= 0 or rate_dest <= 0:
        return {
            "error": f"No se obtuvieron cotizaciones válidas del BCU para {orig} → {dest}.",
            "url_fuente": rates_data.get("url_fuente"),
        }

    monto_uyu = amt * rate_orig
    result: dict[str, object] = {
        "monto_origen": round(amt, 4),
        "unidad_origen": orig,
        "unidad_destino": dest,
        "monto_uyu_equivalente": round(monto_uyu, 2),
        "monto_convertido": round(monto_uyu / rate_dest, 2),
        "cotizacion_origen_uyu": round(rate_orig, 4),
        "cotizacion_destino_uyu": round(rate_dest, 4),
        "tipo_cambio_cruzado": round(rate_orig / rate_dest, 6),
        "fecha_cierre": rates_data.get("fecha_cierre"),
        "fuente": rates_data.get("fuente", "Banco Central del Uruguay (BCU)"),
        "url_fuente": rates_data.get("url_fuente"),
    }
    if fecha_desde:
        result["comparacion_historica"] = _build_historical_comparison(
            amt, orig, dest, fecha_desde, rates_data
        )
    return result
