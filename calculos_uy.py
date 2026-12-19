"""Deterministic, live-backed Uruguayan civic/financial calculation engine.

Zero external pip dependencies (stdlib only + lazy import of ``economia``).

Covers:
1. Live BPS reference values (`fetch_bps_valores_live`).
2. Net salary with BPS, FRL, FONASA, and progressive IRPF Cat. II (`calc_sueldo_liquido`).
3. IASS pension tax (`calc_iass`).
4. Labor severance / aguinaldo / vacation / IPD (`calc_liquidacion_laboral`).
5. Business-day procedural deadline calculator (`calc_plazo_habil`).
6. Monetary conversion & historical update via live BCU/INE data (`calc_actualizacion_monetaria`).
7. Unified dispatcher (`ejecutar_calculo_uruguay`).
"""

from __future__ import annotations

import gzip
import html
import math
import re
import ssl
import threading
import time
import unicodedata
import urllib.request
from datetime import date, datetime, timedelta, timezone
from typing import Any

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

BPS_VALORES_URL = "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478"
BPS_CACHE_TTL_SECONDS = 12 * 3600  # 12 hours

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

_BPS_CACHE_LOCK = threading.Lock()
_BPS_CACHE: dict[str, Any] = {
    "ts": 0.0,
    "valores": None,
    "fecha_actualizacion": "",
}

_BPS_FALLBACK_VALORES: dict[str, float] = {
    "bpc": 6864.0,
    "smn": 25383.0,
    "bfc": 1847.96,
    "cuota_mutual": 1880.0,
    "cpe": 6858.0,
    "tope_16713_a": 96279.0,
    "tope_16713_b": 144418.0,
    "tope_16713_c": 288836.0,
    "nivel_20130_a": 144418.0,
    "nivel_20130_b": 288836.0,
    "ur_bps": 1951.01,
    "ui_bps": 6.7382,
    "timbre_profesional": 270.0,
    "recargo_mora_pct": 0.80,
}

# Row-label matching rules (checked against accent-stripped lowercase label text).
# Ordered specifically so more specific rows (e.g. "cuota mutual - construccion")
# cannot shadow exact targets.
_BPS_ROW_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("bpc", re.compile(r"base de prestaciones y contribuciones|\(bpc\)")),
    ("smn", re.compile(r"salario minimo nacional")),
    ("bfc", re.compile(r"base ficta de contribucion|\(bfc\)")),
    ("cuota_mutual", re.compile(r"^cuota mutual\b(?!.*construccion)")),
    ("cpe", re.compile(r"costo promedio equivalente|\(cpe\)")),
    ("tope_16713_a", re.compile(r"topes?\s+art\.\s*7.*16\.?713.*-\s*a\b")),
    ("tope_16713_b", re.compile(r"topes?\s+art\.\s*7.*16\.?713.*-\s*b\b")),
    ("tope_16713_c", re.compile(r"topes?\s+art\.\s*7.*16\.?713.*-\s*c\b")),
    ("nivel_20130_a", re.compile(r"niveles?\s+art\.\s*22.*20\.?130.*-\s*a\b")),
    ("nivel_20130_b", re.compile(r"niveles?\s+art\.\s*22.*20\.?130.*-\s*b\b")),
    ("ur_bps", re.compile(r"unidad reajustable|\(ur\)")),
    ("ui_bps", re.compile(r"^unidad indexada\b")),
    ("timbre_profesional", re.compile(r"timbre profesional\s+atyr\b")),
    ("recargo_mora_pct", re.compile(r"recargo por mora\b")),
]

_URUGUAY_TZ = timezone(timedelta(hours=-3))

_DIAS_SEMANA_ES = [
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
]

_MESES_ES = [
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
]

_FERIADOS_FIJOS_UY: list[tuple[int, int, str]] = [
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
]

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

_SUPPORTED_CURRENCIES = {"UYU", "UI", "UR", "USD", "EUR", "BRL", "ARS"}


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def _clean_cell(raw_html: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw_html or "")
    txt = html.unescape(txt).replace("\xa0", " ")
    return re.sub(r"\s+", " ", txt).strip()


def _parse_uy_number(text: str) -> float | None:
    """Parse Uruguayan-formatted numbers like '$ 6.864,00', '$ 6,7382', '0,80 %'."""
    if not text:
        return None
    m = re.search(r"-?\d{1,3}(?:\.\d{3})*(?:,\d+)?|-?\d+(?:,\d+)?", text)
    if not m:
        return None
    num_str = m.group(0).replace(".", "").replace(",", ".")
    try:
        return float(num_str)
    except ValueError:
        return None


def _parse_bps_html(html_text: str) -> tuple[dict[str, float], str]:
    parsed: dict[str, float] = {}
    fecha_act = ""

    m_fecha = re.search(r"Última modificación:\s*([^<\n]+)", html_text, re.I)
    if m_fecha:
        fecha_act = re.sub(r"\s+", " ", html.unescape(m_fecha.group(1))).strip()

    for tr_body in re.findall(r"<tr[^>]*>(.*?)</tr>", html_text, re.S | re.I):
        raw_cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr_body, re.S | re.I)
        cells = [_clean_cell(c) for c in raw_cells]
        if len(cells) < 2 or not cells[0]:
            continue

        label_norm = _strip_accents(cells[0]).lower()
        target_key: str | None = None
        for key, pattern in _BPS_ROW_PATTERNS:
            if pattern.search(label_norm):
                target_key = key
                break
        if not target_key or target_key in parsed:
            continue

        # Take the latest (rightmost) non-empty numeric column.
        for val_cell in reversed(cells[1:]):
            val = _parse_uy_number(val_cell)
            if val is not None:
                parsed[target_key] = val
                break

    return parsed, fecha_act


def fetch_bps_valores_live(force_refresh: bool = False) -> dict[str, Any]:
    """Fetch official BPS reference values with a thread-safe 12h TTL cache."""
    now = time.time()
    if not force_refresh:
        with _BPS_CACHE_LOCK:
            cached_vals = _BPS_CACHE.get("valores")
            if cached_vals is not None and (now - float(_BPS_CACHE["ts"])) < BPS_CACHE_TTL_SECONDS:
                return {
                    "valores": dict(cached_vals),
                    "fecha_actualizacion": str(_BPS_CACHE.get("fecha_actualizacion") or ""),
                    "desde_vivo": True,
                    "url_fuente": BPS_VALORES_URL,
                }

    try:
        req = urllib.request.Request(
            BPS_VALORES_URL,
            headers={
                "User-Agent": USER_AGENT,
                "Accept-Encoding": "gzip",
                "Accept": "text/html,application/xhtml+xml",
            },
        )
        with urllib.request.urlopen(req, timeout=12, context=_SSL_CTX) as resp:
            raw = resp.read()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        try:
            html_text = raw.decode("utf-8")
        except UnicodeDecodeError:
            html_text = raw.decode("latin-1", errors="replace")

        parsed, fecha_act = _parse_bps_html(html_text)
        if parsed:
            valores = dict(_BPS_FALLBACK_VALORES)
            valores.update(parsed)
            with _BPS_CACHE_LOCK:
                _BPS_CACHE["ts"] = now
                _BPS_CACHE["valores"] = dict(valores)
                _BPS_CACHE["fecha_actualizacion"] = fecha_act
            return {
                "valores": valores,
                "fecha_actualizacion": fecha_act,
                "desde_vivo": True,
                "url_fuente": BPS_VALORES_URL,
            }
    except Exception:
        pass

    # Fallback: reuse stale cached values if available, otherwise static defaults.
    with _BPS_CACHE_LOCK:
        stale_vals = _BPS_CACHE.get("valores")
        stale_fecha = str(_BPS_CACHE.get("fecha_actualizacion") or "")
    valores = dict(stale_vals) if stale_vals is not None else dict(_BPS_FALLBACK_VALORES)
    return {
        "valores": valores,
        "fecha_actualizacion": stale_fecha,
        "desde_vivo": False,
        "url_fuente": BPS_VALORES_URL,
    }


def _calc_progressive_brackets(
    base_uyu: float,
    bpc: float,
    brackets_bpc: list[tuple[float, float]],
) -> tuple[float, list[dict[str, Any]]]:
    """Compute progressive tax across (upper_limit_bpc, rate) brackets."""
    total = 0.0
    desglose: list[dict[str, Any]] = []
    lower_bpc = 0.0

    for upper_bpc, rate in brackets_bpc:
        lower_uyu = lower_bpc * bpc
        upper_uyu = math.inf if math.isinf(upper_bpc) else upper_bpc * bpc
        if base_uyu <= lower_uyu:
            break
        taxable_slice = min(base_uyu, upper_uyu) - lower_uyu
        tax_slice = taxable_slice * rate
        total += tax_slice

        label = (
            f"Más de {lower_bpc:g} BPC"
            if math.isinf(upper_bpc)
            else f"{lower_bpc:g}–{upper_bpc:g} BPC"
        )
        desglose.append(
            {
                "franja": label,
                "tasa_pct": round(rate * 100.0, 2),
                "monto_gravado_uyu": round(taxable_slice, 2),
                "impuesto_uyu": round(tax_slice, 2),
            }
        )
        lower_bpc = upper_bpc

    return total, desglose


def calc_sueldo_liquido(
    nominal_uyu: float,
    hijos: int = 0,
    hijos_discapacidad: int = 0,
    conyuge_a_cargo: bool = False,
    cuota_hipoteca_mensual_uyu: float = 0.0,
    otros_aportes_uyu: float = 0.0,
) -> dict[str, Any]:
    """Calculate net monthly salary in Uruguay (BPS, FRL, FONASA, IRPF Cat. II)."""
    nominal = max(0.0, float(nominal_uyu))
    n_hijos = max(0, int(hijos))
    n_hijos_disc = max(0, int(hijos_discapacidad))
    conyuge = bool(conyuge_a_cargo)
    hipoteca = max(0.0, float(cuota_hipoteca_mensual_uyu))
    otros_ap = max(0.0, float(otros_aportes_uyu))

    bps_data = fetch_bps_valores_live()
    vals = bps_data["valores"]
    bpc = float(vals["bpc"])
    tope_16713_c = float(vals["tope_16713_c"])

    # Social security contributions
    base_jubilatoria = min(nominal, tope_16713_c)
    bps_jubilatorio = round(base_jubilatoria * 0.15, 2)
    frl = round(nominal * 0.001, 2)

    tiene_hijos = (n_hijos + n_hijos_disc) > 0
    if nominal <= 2.5 * bpc:
        tasa_fonasa = 0.03
    elif conyuge and tiene_hijos:
        tasa_fonasa = 0.08
    elif conyuge and not tiene_hijos:
        tasa_fonasa = 0.065
    elif not conyuge and tiene_hijos:
        tasa_fonasa = 0.06
    else:
        tasa_fonasa = 0.045
    fonasa = round(nominal * tasa_fonasa, 2)

    # IRPF Cat. II (Ley 18.083 + Ley 20.124)
    ficto_6_aplicado = nominal > 10.0 * bpc
    base_imponible = nominal * 1.06 if ficto_6_aplicado else nominal
    irpf_brackets: list[tuple[float, float]] = [
        (7.0, 0.0),
        (10.0, 0.10),
        (15.0, 0.15),
        (30.0, 0.24),
        (50.0, 0.25),
        (75.0, 0.27),
        (115.0, 0.31),
        (math.inf, 0.36),
    ]
    irpf_primario, desglose_franjas = _calc_progressive_brackets(base_imponible, bpc, irpf_brackets)

    ded_hijos = n_hijos * (20.0 / 12.0) * bpc
    ded_hijos_disc = n_hijos_disc * (40.0 / 12.0) * bpc
    ded_hipoteca = min(hipoteca, (36.0 / 12.0) * bpc)
    deducciones = bps_jubilatorio + fonasa + frl + otros_ap + ded_hijos + ded_hijos_disc + ded_hipoteca
    tasa_ded = 0.14 if nominal <= 15.0 * bpc else 0.08
    credito_deducciones = deducciones * tasa_ded
    irpf = round(max(0.0, irpf_primario - credito_deducciones), 2)

    total_descuentos = round(bps_jubilatorio + fonasa + frl + irpf + otros_ap, 2)
    sueldo_liquido = round(nominal - total_descuentos, 2)
    tasa_efectiva_total_pct = round((total_descuentos / nominal) * 100.0, 2) if nominal > 0 else 0.0

    tope_fmt = f"{tope_16713_c:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    notas = [
        "Estimación mensual para trabajador dependiente privado (régimen general).",
        f"Aporte jubilatorio BPS (15%) topado en tope Ley 16.713 tramo C ($U {tope_fmt}).",
        "Crédito por deducciones IRPF según Ley 20.124 (14% hasta 15 BPC nominales; 8% por encima).",
    ]
    if ficto_6_aplicado:
        notas.append("Se aplicó el incremento ficto del 6% a la base imponible de IRPF por superar 10 BPC.")
    if n_hijos_disc > 0 and n_hijos == 0:
        notas.append("Se consideró hijo/a a cargo para la tasa de FONASA (hijos_discapacidad > 0).")

    return {
        "nominal_uyu": round(nominal, 2),
        "bps_jubilatorio": bps_jubilatorio,
        "fonasa": fonasa,
        "tasa_fonasa_pct": round(tasa_fonasa * 100.0, 2),
        "frl": frl,
        "otros_aportes": round(otros_ap, 2),
        "irpf": irpf,
        "irpf_base_imponible": round(base_imponible, 2),
        "irpf_ficto_6_aplicado": ficto_6_aplicado,
        "irpf_primario": round(irpf_primario, 2),
        "irpf_deducciones_base": round(deducciones, 2),
        "irpf_tasa_deduccion_pct": round(tasa_ded * 100.0, 2),
        "irpf_credito_deducciones": round(credito_deducciones, 2),
        "desglose_deducciones_irpf": {
            "aportes_sociales": round(bps_jubilatorio + fonasa + frl + otros_ap, 2),
            "hijos": round(ded_hijos, 2),
            "hijos_discapacidad": round(ded_hijos_disc, 2),
            "cuota_hipoteca": round(ded_hipoteca, 2),
        },
        "desglose_franjas_irpf": desglose_franjas,
        "total_descuentos": total_descuentos,
        "sueldo_liquido": sueldo_liquido,
        "tasa_efectiva_total_pct": tasa_efectiva_total_pct,
        "bpc_usada": bpc,
        "fecha_valores_bps": bps_data["fecha_actualizacion"],
        "desde_vivo": bps_data["desde_vivo"],
        "url_fuente": bps_data["url_fuente"],
        "leyes_referencia": [
            "Ley 16.713 (Topes jubilatorios BPS)",
            "Ley 18.211 (FONASA)",
            "Ley 18.083 (IRPF Categoría II)",
            "Ley 20.124 (Deducciones y crédito IRPF)",
        ],
        "notas": notas,
    }


def calc_iass(jubilacion_nominal_uyu: float) -> dict[str, Any]:
    """Calculate monthly IASS tax on pensions (Ley 20.124 progressive brackets)."""
    nominal = max(0.0, float(jubilacion_nominal_uyu))
    bps_data = fetch_bps_valores_live()
    bpc = float(bps_data["valores"]["bpc"])

    iass_brackets: list[tuple[float, float]] = [
        (9.0, 0.0),
        (15.0, 0.10),
        (50.0, 0.24),
        (math.inf, 0.30),
    ]
    iass_raw, desglose = _calc_progressive_brackets(nominal, bpc, iass_brackets)
    iass = round(iass_raw, 2)
    liquido_est = round(nominal - iass, 2)
    tasa_efectiva = round((iass / nominal) * 100.0, 2) if nominal > 0 else 0.0

    return {
        "jubilacion_nominal_uyu": round(nominal, 2),
        "jubilacion_en_bpc": round(nominal / bpc, 2) if bpc > 0 else 0.0,
        "desglose_franjas_iass": desglose,
        "iass": iass,
        "tasa_efectiva_pct": tasa_efectiva,
        "liquido_estimado": liquido_est,
        "bpc_usada": bpc,
        "fecha_valores_bps": bps_data["fecha_actualizacion"],
        "desde_vivo": bps_data["desde_vivo"],
        "url_fuente": bps_data["url_fuente"],
        "leyes_referencia": [
            "Ley 18.314 (Impuesto de Asistencia a la Seguridad Social - IASS)",
            "Ley 20.124 (Mínimo no imponible 9 BPC y franjas vigentes)",
        ],
        "notas": [
            "El liquido_estimado es antes de FONASA pasivo u otros descuentos personales si corresponden.",
            "Cálculo mensual sobre jubilación/pensión nominal en pesos uruguayos.",
        ],
    }


def calc_liquidacion_laboral(
    sueldo_nominal_uyu: float,
    anios_antiguedad: float,
    meses_semestre: int = 6,
    despido_especial: str | None = None,
) -> dict[str, Any]:
    """Calculate aguinaldo, licencia, salario vacacional, and IPD (with special dismissals)."""
    nominal = max(0.0, float(sueldo_nominal_uyu))
    anios = max(0.0, float(anios_antiguedad))
    meses_sem = max(0, min(6, int(meses_semestre)))

    # Aguinaldo (Ley 12.840)
    aguinaldo_nominal = round(nominal * meses_sem / 12.0, 2)
    sueldo_ref = calc_sueldo_liquido(nominal)
    if nominal > 0:
        tasa_seg_social = (
            float(sueldo_ref["bps_jubilatorio"])
            + float(sueldo_ref["fonasa"])
            + float(sueldo_ref["frl"])
        ) / nominal
    else:
        tasa_seg_social = 0.0
    aguinaldo_liquido_est = round(aguinaldo_nominal * (1.0 - tasa_seg_social), 2)

    # Licencia anual (Ley 12.590 Art. 2) & Salario vacacional (Ley 16.101)
    whole_years = int(math.floor(anios))
    dias_licencia = (20 + (whole_years // 4)) if whole_years >= 5 else 20
    salario_vacacional = round((nominal / 30.0) * 0.80 * dias_licencia, 2)

    # Indemnización por despido común (Leyes 10.489 y 10.570)
    mensualidades_ipd = min(6, max(1, math.ceil(anios))) if anios > 0 else 0
    ipd_base = round(mensualidades_ipd * nominal, 2)
    ipd_con_incidencias_est = round(ipd_base * 1.233, 2)

    # Despido especial
    esp_norm = _strip_accents(str(despido_especial or "")).strip().lower()
    despido_especial_info: dict[str, Any] | None = None
    if esp_norm in ("embarazo", "enfermedad", "accidente_trabajo"):
        if esp_norm == "embarazo":
            adicional = round(6.0 * nominal, 2)
            total_ipd = round(ipd_base + adicional, 2)
            ley = "Ley 11.577 (Art. 17)"
            descripcion = "Adicional de 6 meses de sueldo por despido de trabajadora grávida o puérpera."
            total_con_inc = round(ipd_con_incidencias_est + adicional, 2)
        elif esp_norm == "enfermedad":
            adicional = ipd_base
            total_ipd = round(ipd_base * 2.0, 2)
            ley = "Ley 14.407 (Art. 23)"
            descripcion = "Doble IPD por despido durante enfermedad o dentro de los 30 días posteriores al alta."
            total_con_inc = round(ipd_con_incidencias_est * 2.0, 2)
        else:  # accidente_trabajo
            adicional = round(ipd_base * 2.0, 2)
            total_ipd = round(ipd_base * 3.0, 2)
            ley = "Ley 16.074 (Art. 69)"
            descripcion = "Triple IPD por despido por accidente de trabajo o enfermedad profesional."
            total_con_inc = round(ipd_con_incidencias_est * 3.0, 2)
        despido_especial_info = {
            "tipo": esp_norm,
            "ley": ley,
            "descripcion": descripcion,
            "adicional_uyu": adicional,
            "ipd_total_base_uyu": total_ipd,
            "ipd_total_con_incidencias_est_uyu": total_con_inc,
        }

    ipd_final_base = despido_especial_info["ipd_total_base_uyu"] if despido_especial_info else ipd_base
    ipd_final_inc = (
        despido_especial_info["ipd_total_con_incidencias_est_uyu"]
        if despido_especial_info
        else ipd_con_incidencias_est
    )
    total_referencia_base = round(aguinaldo_nominal + salario_vacacional + ipd_final_base, 2)
    total_referencia_con_incidencias = round(aguinaldo_nominal + salario_vacacional + ipd_final_inc, 2)

    return {
        "sueldo_nominal_uyu": round(nominal, 2),
        "anios_antiguedad": anios,
        "meses_semestre": meses_sem,
        "aguinaldo_nominal": aguinaldo_nominal,
        "aguinaldo_liquido_est": aguinaldo_liquido_est,
        "tasa_seg_social_aplicada_pct": round(tasa_seg_social * 100.0, 2),
        "dias_licencia": dias_licencia,
        "salario_vacacional": salario_vacacional,
        "mensualidades_ipd": mensualidades_ipd,
        "ipd_base": ipd_base,
        "ipd_con_incidencias_est": ipd_con_incidencias_est,
        "despido_especial": despido_especial_info,
        "total_estimado_sin_incidencias": total_referencia_base,
        "total_estimado_con_incidencias": total_referencia_con_incidencias,
        "leyes_referencia": [
            "Ley 12.840 (Aguinaldo / sueldo anual complementario)",
            "Ley 12.590 Art. 2 (Licencia anual y antigüedad)",
            "Ley 16.101 (Salario vacacional)",
            "Leyes 10.489 y 10.570 (Indemnización por despido común - mensual)",
            "Ley 11.577 (Despido embarazo)",
            "Ley 14.407 (Despido enfermedad)",
            "Ley 16.074 (Despido accidente de trabajo)",
        ],
        "urls_referencia": [
            "https://www.gub.uy/ministerio-trabajo-seguridad-social/",
            "https://www.impo.com.uy/bases/leyes/12590-1958",
            "https://www.impo.com.uy/bases/leyes/10489-1944",
            BPS_VALORES_URL,
        ],
        "notas": [
            "ipd_con_incidencias_est aplica un factor estimado de 1,233 (alícuota de aguinaldo, licencia y salario vacacional).",
            "El aguinaldo líquido estimado utiliza la tasa efectiva de seguridad social (BPS + FONASA + FRL) sin IRPF marginal.",
            "Para licencia gozada se considera salario vacacional estimado al 80% del jornal nominal diario × días de licencia.",
        ],
    }


def _easter_sunday(year: int) -> date:
    """Gregorian Computus (Meeus/Jones/Butcher) for Easter Sunday."""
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
    holidays: dict[date, str] = {}
    for month, day, label in _FERIADOS_FIJOS_UY:
        holidays[date(year, month, day)] = label

    easter = _easter_sunday(year)
    holidays[easter - timedelta(days=48)] = "Lunes de Carnaval"
    holidays[easter - timedelta(days=47)] = "Martes de Carnaval"
    turismo_names = [
        "Lunes de Semana de Turismo",
        "Martes de Semana de Turismo",
        "Miércoles de Semana de Turismo",
        "Jueves de Semana de Turismo",
        "Viernes de Semana de Turismo",
    ]
    for offset, name in zip(range(-6, -1), turismo_names):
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
        return datetime.now(_URUGUAY_TZ).date()
    s = str(fecha_inicio).strip()
    m_iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m_iso:
        return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
    m_dmy = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m_dmy:
        return date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
    raise ValueError(f"Formato de fecha inválido: {fecha_inicio!r} (usar YYYY-MM-DD).")


def calc_plazo_habil(
    fecha_inicio: str | None = None,
    dias_habiles: int = 20,
    tipo_plazo: str = "administrativo",
) -> dict[str, Any]:
    """Compute deadline date in Uruguayan business days (administrativo or judicial)."""
    start_date = _parse_start_date(fecha_inicio)
    dias = max(1, min(365, int(dias_habiles)))
    tipo = _strip_accents(str(tipo_plazo or "administrativo")).strip().lower()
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

        year = current.year
        if year not in holidays_cache:
            holidays_cache[year] = _holidays_for_year(year)

        motivo = holidays_cache[year].get(current)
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
    dias_corridos = (current - start_date).days

    nota = (
        "El cómputo inicia el día siguiente a fecha_inicio, excluyendo sábados, domingos, "
        "feriados nacionales fijos (11), Carnaval y Semana de Turismo."
    )
    if tipo == "judicial":
        nota += " Además se excluyen la Feria Judicial Mayor (25 dic–31 ene) y Menor (1–15 jul)."
    nota += " Verifique posibles corrimientos de feriados o días no laborables específicos de su trámite."

    return {
        "fecha_inicio": start_date.isoformat(),
        "dias_habiles": dias,
        "tipo_plazo": tipo,
        "fecha_vencimiento": current.isoformat(),
        "fecha_vencimiento_texto": fecha_texto,
        "dias_corridos": dias_corridos,
        "feriados_descontados": feriados_descontados,
        "nota": nota,
    }


def _normalize_unit(unit: str) -> str:
    raw = _strip_accents(str(unit or "")).strip().lower()
    if raw in _UNIT_ALIASES:
        return _UNIT_ALIASES[raw]
    up = raw.upper()
    if up in _SUPPORTED_CURRENCIES or up == "IPC":
        return up
    return up


def calc_actualizacion_monetaria(
    monto: float,
    unidad_origen: str = "UI",
    unidad_destino: str = "UYU",
    fecha_desde: str | None = None,
    fecha_hasta: str | None = None,
) -> dict[str, Any]:
    """Convert/update monetary amounts across UYU, UI, UR, USD, EUR, BRL, ARS (or IPC info)."""
    from economia import fetch_bcu_rates, fetch_macro_indicators

    amt = float(monto)
    orig = _normalize_unit(unidad_origen)
    dest = _normalize_unit(unidad_destino)

    if orig == "IPC":
        macro = fetch_macro_indicators()
        ine = macro.get("ine") or {}
        indicadores = ine.get("indicadores") or []
        ipc_items = [
            it for it in indicadores
            if isinstance(it, dict)
            and any(k in _strip_accents(str(it.get("texto") or "")).lower() for k in ("ipc", "precios del consumo", "inflacion"))
        ]
        return {
            "tipo": "ipc_referencia",
            "monto_origen": round(amt, 2),
            "unidad_origen": "IPC",
            "unidad_destino": dest,
            "actualizado_en": macro.get("actualizado_en"),
            "indicadores_ipc": ipc_items,
            "todos_indicadores_ine": indicadores[:6],
            "url_fuente": ine.get("url_fuente") or "https://www.gub.uy/instituto-nacional-estadistica/indice-precios-consumo",
            "nota": (
                "Para actualización exacta por IPC entre dos meses concretos, use el último dato "
                "publicado por el INE listado en indicadores_ipc (o utilice UI para indexación diaria oficial)."
            ),
        }

    if orig not in _SUPPORTED_CURRENCIES:
        return {"error": f"Unidad de origen no soportada: {unidad_origen!r}. Válidas: {sorted(_SUPPORTED_CURRENCIES | {'IPC'})}."}
    if dest not in _SUPPORTED_CURRENCIES:
        return {"error": f"Unidad de destino no soportada: {unidad_destino!r}. Válidas: {sorted(_SUPPORTED_CURRENCIES)}."}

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
            "url_fuente": "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx",
        }

    if fecha_desde and not fecha_hasta:
        latest_snap = fetch_bcu_rates(monedas=needed_bcu)
        fh_param = latest_snap.get("fecha_cierre") or datetime.now(_URUGUAY_TZ).date().isoformat()
        rates_data = fetch_bcu_rates(monedas=needed_bcu, fecha_desde=fecha_desde, fecha_hasta=fh_param)
    elif fecha_desde and fecha_hasta:
        rates_data = fetch_bcu_rates(monedas=needed_bcu, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)
    else:
        rates_data = fetch_bcu_rates(monedas=needed_bcu)

    if rates_data.get("error"):
        return {
            "error": rates_data["error"],
            "unidad_origen": orig,
            "unidad_destino": dest,
            "url_fuente": rates_data.get("url_fuente"),
        }

    cot_by_iso = {c["iso"]: c for c in (rates_data.get("cotizaciones") or []) if c.get("iso")}
    var_by_iso = {v["iso"]: v for v in (rates_data.get("variaciones") or []) if v.get("iso")}

    rate_orig = 1.0 if orig == "UYU" else float(cot_by_iso.get(orig, {}).get("valor_uyu") or 0.0)
    rate_dest = 1.0 if dest == "UYU" else float(cot_by_iso.get(dest, {}).get("valor_uyu") or 0.0)

    if rate_orig <= 0 or rate_dest <= 0:
        return {
            "error": f"No se obtuvieron cotizaciones válidas del BCU para {orig} → {dest}.",
            "url_fuente": rates_data.get("url_fuente"),
        }

    monto_uyu = amt * rate_orig
    monto_convertido = monto_uyu / rate_dest
    cross_rate = rate_orig / rate_dest

    result: dict[str, Any] = {
        "monto_origen": round(amt, 4),
        "unidad_origen": orig,
        "unidad_destino": dest,
        "monto_uyu_equivalente": round(monto_uyu, 2),
        "monto_convertido": round(monto_convertido, 2),
        "cotizacion_origen_uyu": round(rate_orig, 4),
        "cotizacion_destino_uyu": round(rate_dest, 4),
        "tipo_cambio_cruzado": round(cross_rate, 6),
        "fecha_cierre": rates_data.get("fecha_cierre"),
        "fuente": rates_data.get("fuente", "Banco Central del Uruguay (BCU)"),
        "url_fuente": rates_data.get("url_fuente"),
    }

    if fecha_desde:
        v_orig = var_by_iso.get(orig)
        v_dest = var_by_iso.get(dest)
        hist: dict[str, Any] = {
            "fecha_desde_solicitada": fecha_desde,
            "fecha_hasta_efectiva": rates_data.get("fecha_cierre"),
        }
        if orig != "UYU" and v_orig:
            val_ini_orig = float(v_orig["valor_inicial_uyu"])
            val_fin_orig = float(v_orig["valor_final_uyu"])
            monto_ini_uyu = amt * val_ini_orig
            monto_fin_uyu = amt * val_fin_orig
            hist["origen"] = v_orig
            hist["monto_inicial_uyu"] = round(monto_ini_uyu, 2)
            hist["monto_final_uyu"] = round(monto_fin_uyu, 2)
            hist["diferencia_uyu"] = round(monto_fin_uyu - monto_ini_uyu, 2)
            hist["variacion_pct"] = v_orig["variacion_pct"]
        if dest != "UYU" and v_dest:
            hist["destino"] = v_dest
        if orig != "UYU" and dest != "UYU" and v_orig and v_dest:
            r0 = float(v_orig["valor_inicial_uyu"]) / float(v_dest["valor_inicial_uyu"])
            r1 = float(v_orig["valor_final_uyu"]) / float(v_dest["valor_final_uyu"])
            hist["variacion_cruzada_pct"] = round(((r1 - r0) / r0) * 100.0, 2) if r0 else 0.0
        result["comparacion_historica"] = hist

    return result


# ==============================================================================
# UTE 2026 Tariffs, Alquileres, Jubilación (Ley 20.130), Independientes & SUCIVE
# ==============================================================================

_UTE_PRECIOS_URL = "https://portal.ute.com.uy/clientes/mi-factura/precios-actuales"
_SUCIVE_URL = "https://www.sucive.gub.uy/"
_UTE_CACHE_LOCK = threading.Lock()
_UTE_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_SUCIVE_CACHE_LOCK = threading.Lock()
_SUCIVE_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}

_UTE_FALLBACK_2026: dict[str, Any] = {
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

_SUCIVE_FALLBACK_2026: list[dict[str, str]] = [
    {"cuota": "Cuota 1", "fecha": "20 de enero de 2026"},
    {"cuota": "Cuota 2", "fecha": "20 de marzo de 2026"},
    {"cuota": "Cuota 3", "fecha": "20 de mayo de 2026"},
    {"cuota": "Cuota 4", "fecha": "20 de julio de 2026"},
    {"cuota": "Cuota 5", "fecha": "21 de setiembre de 2026"},
    {"cuota": "Cuota 6", "fecha": "20 de noviembre de 2026"},
]


def _parse_ute_pdf_rates(pdf_bytes: bytes) -> dict[str, Any] | None:
    import io
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    joined = "\n".join((p.extract_text() or "") for p in reader.pages[:6])
    if "residencial simple" not in joined.lower():
        return None

    m_vig = re.search(r"Vigente desde el\s+(\d{2}/\d{2}/\d{4})", joined, re.I)
    vigencia = m_vig.group(1) if m_vig else "01/01/2026"

    # Extract Residencial Simple block
    m_s_blk = re.search(r"TARIFA RESIDENCIAL SIMPLE(.*?)TARIFA RESIDENCIAL DOBLE HORARIO", joined, re.S | re.I)
    m_d_blk = re.search(r"TARIFA RESIDENCIAL DOBLE HORARIO(.*?)(?:Períodos horarios|TARIFA de CONSUMO)", joined, re.S | re.I)
    if not m_s_blk or not m_d_blk:
        return None

    s_txt = m_s_blk.group(1)
    d_txt = m_d_blk.group(1)

    t1 = re.search(r"1\s*kWh\s*a\s*100\s*kWh.*?(\d+,\d+)", s_txt, re.I | re.S)
    t2 = re.search(r"101\s*kWh\s*a\s*600\s*kWh.*?(\d+,\d+)", s_txt, re.I | re.S)
    t3 = re.search(r"601\s*kWh\s*en\s*adelante.*?(\d+,\d+)", s_txt, re.I | re.S)
    sp = re.search(r"Cargo por potencia contratada[^\n]*?(\d{1,3}(?:\.\d{3})*,\d+)", s_txt, re.I)
    sf = re.search(r"Cargo Fijo mensual[^\n]*?(\d{1,3}(?:\.\d{3})*,\d+)", s_txt, re.I)

    dh_row = re.search(
        r"Lunes a Viernes\s+(\d+,\d+)\s+(\d+,\d+)\s+(\d+,\d+)\s+(\d{1,3}(?:\.\d{3})*,\d+)",
        d_txt,
        re.I,
    )
    if not (t1 and t2 and t3 and sp and sf and dh_row):
        return None
    sp_val = _parse_uy_number(sp.group(1)) or 83.2
    if sp_val < 20.0:
        sp_val = _parse_uy_number(dh_row.group(3)) or 83.2

    return {
        "vigencia": vigencia,
        "simple": {
            "tramo1_max_kwh": 100.0,
            "tramo1_precio": _parse_uy_number(t1.group(1)) or 6.744,
            "tramo2_max_kwh": 600.0,
            "tramo2_precio": _parse_uy_number(t2.group(1)) or 8.452,
            "tramo3_precio": _parse_uy_number(t3.group(1)) or 10.539,
            "cargo_potencia_kw": sp_val,
            "cargo_fijo": _parse_uy_number(sf.group(1)) or 324.9,
        },
        "doble_horario": {
            "fuera_punta_precio": _parse_uy_number(dh_row.group(1)) or 4.771,
            "punta_precio": _parse_uy_number(dh_row.group(2)) or 12.034,
            "finde_precio": _parse_uy_number(dh_row.group(1)) or 4.771,
            "cargo_potencia_kw": _parse_uy_number(dh_row.group(3)) or 83.2,
            "cargo_fijo": _parse_uy_number(dh_row.group(4)) or 488.0,
        },
    }


def fetch_ute_tarifas_live(force_refresh: bool = False) -> dict[str, Any]:
    """Fetch current UTE residential tariffs from the latest official Pliego Tarifario PDF."""
    import urllib.parse

    now = time.time()
    if not force_refresh:
        with _UTE_CACHE_LOCK:
            if _UTE_CACHE["data"] and (now - float(_UTE_CACHE["ts"])) < 24 * 3600:
                return dict(_UTE_CACHE["data"])

    try:
        req = urllib.request.Request(_UTE_PRECIOS_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12, context=_SSL_CTX) as resp:
            page_html = resp.read(250_000).decode("utf-8", errors="replace")
        pdf_hrefs = re.findall(r'href=["\']([^"\']*Pliego\s+Tarifario[^"\']*\.pdf)["\']', page_html, re.I)
        if not pdf_hrefs:
            raise ValueError("No se encontró enlace a Pliego Tarifario PDF.")
        # Prefer the highest year in filename
        def _year_score(h: str) -> int:
            m = re.search(r"(20\d{2})", h)
            return int(m.group(1)) if m else 0
        chosen_href = sorted(pdf_hrefs, key=_year_score, reverse=True)[0]
        parts = urllib.parse.urlsplit(urllib.parse.urljoin(_UTE_PRECIOS_URL, html.unescape(chosen_href)))
        pdf_url = urllib.parse.urlunsplit((parts.scheme, parts.netloc, urllib.parse.quote(urllib.parse.unquote(parts.path)), parts.query, ""))

        req_pdf = urllib.request.Request(pdf_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req_pdf, timeout=20, context=_SSL_CTX) as resp_pdf:
            pdf_bytes = resp_pdf.read(6 * 1024 * 1024)
        parsed = _parse_ute_pdf_rates(pdf_bytes)
        if not parsed:
            raise ValueError("No se pudieron extraer los valores del Pliego Tarifario.")
        parsed["desde_vivo"] = True
        parsed["url_fuente"] = pdf_url
        with _UTE_CACHE_LOCK:
            _UTE_CACHE["ts"] = now
            _UTE_CACHE["data"] = dict(parsed)
        return parsed
    except Exception:
        out = dict(_UTE_FALLBACK_2026)
        out["desde_vivo"] = False
        return out


def fetch_sucive_calendario_live(force_refresh: bool = False) -> dict[str, Any]:
    """Fetch SUCIVE 2026 installment due dates from sucive.gub.uy."""
    now = time.time()
    if not force_refresh:
        with _SUCIVE_CACHE_LOCK:
            if _SUCIVE_CACHE["data"] and (now - float(_SUCIVE_CACHE["ts"])) < 24 * 3600:
                return dict(_SUCIVE_CACHE["data"])

    mes_map = {
        "ENE": "enero", "FEB": "febrero", "MAR": "marzo", "ABR": "abril",
        "MAY": "mayo", "JUN": "junio", "JUL": "julio", "AGO": "agosto",
        "SET": "setiembre", "SEP": "setiembre", "OCT": "octubre",
        "NOV": "noviembre", "DIC": "diciembre",
    }
    try:
        req = urllib.request.Request(_SUCIVE_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12, context=_SSL_CTX) as resp:
            page_html = resp.read(200_000).decode("utf-8", errors="replace")
        txt = _clean_cell(re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page_html, flags=re.S | re.I))
        m_yr = re.search(r"CALENDARIO DE VENCIMIENTOS\s+(20\d{2})", txt, re.I)
        anio = m_yr.group(1) if m_yr else str(datetime.now(_URUGUAY_TZ).year)
        cuotas: list[dict[str, str]] = []
        for num, mes_abbr, dia in re.findall(r"CUOTA\s+(\d+)\s+([A-ZÁÉÍÓÚ]{3})\.?\s+(\d{1,2})", txt, re.I):
            mes_full = mes_map.get(mes_abbr.upper()[:3], mes_abbr.lower())
            cuotas.append({"cuota": f"Cuota {num}", "fecha": f"{int(dia)} de {mes_full} de {anio}"})
        if len(cuotas) >= 4:
            res = {"anio": anio, "cuotas": cuotas[:6], "desde_vivo": True, "url_fuente": _SUCIVE_URL}
            with _SUCIVE_CACHE_LOCK:
                _SUCIVE_CACHE["ts"] = now
                _SUCIVE_CACHE["data"] = dict(res)
            return res
    except Exception:
        pass
    return {"anio": "2026", "cuotas": list(_SUCIVE_FALLBACK_2026), "desde_vivo": False, "url_fuente": _SUCIVE_URL}


def calc_tarifa_ute(
    consumo_kwh: float,
    potencia_kw: float = 3.7,
    pct_punta: float = 25.0,
) -> dict[str, Any]:
    """Compare UTE Residencial Simple vs. Doble Horario monthly bills (with IVA 22%, fixed charge exempt)."""
    kwh = max(0.0, float(consumo_kwh))
    pot = max(1.0, min(40.0, float(potencia_kw or 3.7)))
    punta_share = max(0.0, min(100.0, float(pct_punta if pct_punta is not None else 25.0))) / 100.0

    tar = fetch_ute_tarifas_live()
    s = tar["simple"]
    d = tar["doble_horario"]

    # Simple tiered energy
    e1 = min(kwh, s["tramo1_max_kwh"])
    e2 = min(max(0.0, kwh - s["tramo1_max_kwh"]), s["tramo2_max_kwh"] - s["tramo1_max_kwh"])
    e3 = max(0.0, kwh - s["tramo2_max_kwh"])
    simple_energia = e1 * s["tramo1_precio"] + e2 * s["tramo2_precio"] + e3 * s["tramo3_precio"]
    simple_pot = pot * s["cargo_potencia_kw"]
    simple_fijo = s["cargo_fijo"]  # Exonerado de IVA (Decreto 070/014)
    simple_total = round((simple_energia + simple_pot) * 1.22 + simple_fijo, 2)

    # Doble Horario: Punta only applies Mon-Fri (~5/7 of month), weekends/holidays are off-peak
    kwh_punta = kwh * punta_share * (5.0 / 7.0)
    kwh_fuera = max(0.0, kwh - kwh_punta)
    dh_energia = kwh_punta * d["punta_precio"] + kwh_fuera * d["fuera_punta_precio"]
    dh_pot = pot * d["cargo_potencia_kw"]
    dh_fijo = d["cargo_fijo"]  # Exonerado de IVA (Decreto 070/014)
    dh_total = round((dh_energia + dh_pot) * 1.22 + dh_fijo, 2)

    diff = round(simple_total - dh_total, 2)
    conviene = "doble_horario" if diff > 0 else "simple"
    ahorro_mes = abs(diff)
    rec = (
        f"Conviene **Residencial Doble Horario** (ahorro estimado de $U {ahorro_mes:,.0f}/mes, ~ $U {ahorro_mes * 12:,.0f}/año).".replace(",", ".")
        if conviene == "doble_horario"
        else f"Conviene **Residencial Simple** (ahorro estimado de $U {ahorro_mes:,.0f}/mes, ~ $U {ahorro_mes * 12:,.0f}/año).".replace(",", ".")
    )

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
            "Incluye IVA 22% sobre energía y potencia contratada; el cargo fijo residencial está exonerado de IVA (Decreto 070/014).",
            "En Doble Horario las horas Punta (4 horas entre 17:00 y 23:00) solo rigen de lunes a viernes; fines de semana y feriados se facturan como Fuera de Punta.",
            "En consumos residenciales bajos, algunos hogares con Tarifa de Consumo Básico existente pueden pagar menos si ya la tienen contratada.",
        ],
    }


def calc_reajuste_alquiler(
    alquiler_actual_uyu: float,
    regimen: str = "ley_14219",
    porcentaje_variacion: float | None = None,
    fecha_desde: str | None = None,
) -> dict[str, Any]:
    """Calculate annual rent readjustment under Ley 14.219 (UR/URA) or LUC (IPC/UI/UR)."""
    actual = max(0.0, float(alquiler_actual_uyu))
    reg = _strip_accents(str(regimen or "ley_14219")).strip().lower()
    if reg not in ("ley_14219", "luc_ipc", "luc_ui", "luc_ur"):
        reg = "ley_14219"

    var_pct: float | None = float(porcentaje_variacion) if porcentaje_variacion is not None else None
    indice_usado = ""
    url_fuente = "https://www.impo.com.uy/bases/leyes/14219-1974"

    if var_pct is None:
        today = datetime.now(_URUGUAY_TZ).date()
        f_ini = fecha_desde or date(today.year - 1, today.month, min(today.day, 28)).isoformat()
        if reg == "luc_ipc":
            try:
                from economia import fetch_macro_indicators
                macro = fetch_macro_indicators()
                for ind in (macro.get("ine") or {}).get("indicadores") or []:
                    txt = str(ind.get("texto") or "")
                    if "12" in txt or "anual" in txt.lower() or "interanual" in txt.lower():
                        m = re.search(r"(-?\d+(?:[.,]\d+)?)\s*%", txt)
                        if m:
                            var_pct = _parse_uy_number(m.group(1))
                            indice_usado = f"IPC interanual INE ({txt[:80]})"
                            url_fuente = "https://www.gub.uy/instituto-nacional-estadistica/"
                            break
            except Exception:
                pass
            if var_pct is None:
                var_pct = 5.0
                indice_usado = "IPC interanual estimado de referencia (verificá último dato INE)"
        else:
            iso_unit = "UI" if reg == "luc_ui" else "UR"
            try:
                from economia import fetch_bcu_rates
                bcu = fetch_bcu_rates(monedas=[iso_unit], fecha_desde=f_ini, fecha_hasta=today.isoformat())
                for v in bcu.get("variaciones") or []:
                    if v.get("iso") == iso_unit and v.get("variacion_pct") is not None:
                        var_pct = float(v["variacion_pct"])
                        indice_usado = f"Variación {iso_unit} BCU ({f_ini} → {bcu.get('fecha_cierre') or today.isoformat()})"
                        url_fuente = v.get("url_fuente") or "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx"
                        break
            except Exception:
                pass
            if var_pct is None:
                var_pct = 6.0 if iso_unit == "UR" else 5.0
                indice_usado = f"Variación {iso_unit} de referencia (no se pudo obtener serie histórica en vivo)"
    else:
        indice_usado = f"Porcentaje indicado manualmente ({var_pct:.2f}%)"

    aumento = round(actual * (var_pct / 100.0), 2)
    nuevo = round(actual + aumento, 2)

    leyes = (
        ["Ley 14.219 (Arrendamientos Urbanos — reajuste por URA/UR)"]
        if reg == "ley_14219"
        else ["Ley 19.889 / LUC (Arts. 421–459 — régimen de arrendamiento sin garantía)"]
    )
    return {
        "alquiler_actual_uyu": round(actual, 2),
        "regimen": reg,
        "variacion_aplicada_pct": round(var_pct, 2),
        "aumento_uyu": aumento,
        "nuevo_alquiler_uyu": nuevo,
        "indice_usado": indice_usado,
        "url_fuente": url_fuente,
        "leyes_referencia": leyes,
        "notas": [
            "En Ley 14.219 el reajuste anual oficial utiliza la Unidad Reajustable de Alquileres (URA, promedio de los últimos 3 meses de la UR), cuyo coeficiente lo publica mensualmente el INE.",
            "En contratos LUC sin garantía, el reajuste anual es el índice pactado (habitualmente IPC, UI o UR).",
        ],
    }


def calc_edad_jubilatoria(
    anio_nacimiento: int,
    anios_servicios: float = 30.0,
    hijos_computados: int = 0,
    causal: str = "comun",
) -> dict[str, Any]:
    """Calculate minimum retirement age & options under Uruguay's Ley 20.130."""
    anio_nac = int(anio_nacimiento)
    if anio_nac < 1930 or anio_nac > 2015:
        return {"error": f"Año de nacimiento fuera de rango válido: {anio_nac} (1930–2015)."}
    serv = max(0.0, float(anios_servicios or 0.0))
    hijos_c = max(0, min(5, int(hijos_computados or 0)))
    serv_total = round(serv + hijos_c, 1)

    if anio_nac <= 1972:
        edad_comun = 60
        regimen = "Régimen anterior (Ley 16.713 — sin aumento de edad)"
    elif anio_nac == 1973:
        edad_comun = 61
        regimen = "Transición gradual Ley 20.130"
    elif anio_nac == 1974:
        edad_comun = 62
        regimen = "Transición gradual Ley 20.130"
    elif anio_nac == 1975:
        edad_comun = 63
        regimen = "Transición gradual Ley 20.130"
    elif anio_nac == 1976:
        edad_comun = 64
        regimen = "Transición gradual Ley 20.130"
    else:
        edad_comun = 65
        regimen = "Régimen general Ley 20.130"

    anio_retiro = anio_nac + edad_comun
    hoy_anio = datetime.now(_URUGUAY_TZ).year
    edad_actual_aprox = hoy_anio - anio_nac
    serv_faltantes = round(max(0.0, 30.0 - serv_total), 1)

    # Early retirement options for extensive career (Ley 20.130 Art. 35)
    opciones: list[str] = []
    if anio_nac >= 1973:
        if serv_total >= 40:
            opciones.append("Con 40+ años de servicios registrados es posible acceder a causal anticipada desde los 60 años.")
        elif serv_total >= 38:
            opciones.append("Con 38–39 años de servicios es posible acceder a causal anticipada desde los 61 años.")
        elif serv_total >= 35:
            opciones.append("Con 35–37 años de servicios es posible acceder a causal anticipada desde los 63 años (según convergencia generacional).")
    opciones.append("Causal por edad avanzada: 70 años con al menos 15 años de servicios (o escala de 66 a 69 años con 23 a 17 años de servicios).")

    return {
        "anio_nacimiento": anio_nac,
        "edad_aprox_actual": edad_actual_aprox,
        "edad_minima_comun": edad_comun,
        "anio_estimado_retiro": anio_retiro,
        "anios_para_edad_minima": max(0, edad_comun - edad_actual_aprox),
        "servicios_aportados": round(serv, 1),
        "hijos_computados_bono": hijos_c,
        "servicios_totales_computados": serv_total,
        "servicios_faltantes_para_30": serv_faltantes,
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
            "El cómputo ficto de 1 año de servicio por hijo (máx. 5) aplica a madres biológicas o adoptivas según Ley 18.395 y Ley 20.130.",
            "Para confirmar causal y haber exacto siempre se debe consultar la Historia Laboral en BPS (o caja correspondiente).",
        ],
    }


def calc_regimen_independiente(
    facturacion_mensual_uyu: float,
    actividad: str = "comercio_oficio",
    conyuge_a_cargo: bool = False,
    hijos: int = 0,
) -> dict[str, Any]:
    """Compare Uruguayan tax/BPS regimes for independent workers & small businesses."""
    mensual = max(0.0, float(facturacion_mensual_uyu))
    anual_uyu = mensual * 12.0
    act = _strip_accents(str(actividad or "comercio_oficio")).strip().lower()

    bps_data = fetch_bps_valores_live()
    vals = bps_data["valores"]
    bfc = float(vals.get("bfc") or 1847.96)
    bpc = float(vals.get("bpc") or 6864.0)
    cuota_mutual = float(vals.get("cuota_mutual") or 1880.0)
    ui_val = float(vals.get("ui_bps") or 6.7382)
    try:
        from economia import fetch_bcu_rates
        bcu = fetch_bcu_rates(monedas=["UI"])
        for c in bcu.get("cotizaciones") or []:
            if c.get("iso") == "UI" and float(c.get("valor_uyu") or 0) > 0:
                ui_val = float(c["valor_uyu"])
                break
    except Exception:
        pass

    anual_ui = anual_uyu / ui_val if ui_val > 0 else 0.0
    tope_monotributo_ui = 183_000.0
    tope_literal_e_ui = 305_000.0

    # Orientative monthly fixed costs using live BPS BFC/BPC/Cuota Mutual
    mono_bps_base = round(bfc * 1.15, 2)
    mono_fonasa = round((cuota_mutual * (1.2 if conyuge_a_cargo else 0.0)) + (cuota_mutual * 0.55 if hijos > 0 else 0.0), 2)
    mono_total = round(mono_bps_base + mono_fonasa, 2)

    lit_e_dgi_fijo = round(bpc * 0.85, 2)  # cuota mínima orientativa Literal E
    lit_e_bps_fijo = round(bfc * 2.15 + mono_fonasa, 2)
    lit_e_total = round(lit_e_dgi_fijo + lit_e_bps_fijo, 2)

    # Unipersonal Servicios Personales (ficto sobre 70% de ingresos sin IVA + FONASA/BPS)
    ficto_sp = mensual * 0.70
    sp_bps = round(max(bpc * 1.1, min(ficto_sp, float(vals.get("tope_16713_c") or 288836.0)) * 0.15), 2)
    sp_fonasa = round(max(cuota_mutual, ficto_sp * (0.065 if (conyuge_a_cargo or hijos > 0) else 0.045)), 2)
    sp_irpf_est = round(max(0.0, (ficto_sp - 7.0 * bpc) * 0.12), 2)
    sp_total = round(sp_bps + sp_fonasa + sp_irpf_est, 2)

    regimenes = [
        {
            "regimen": "Monotributo",
            "elegible": act in ("comercio_oficio", "comercio", "oficio", "mixto") and anual_ui <= tope_monotributo_ui,
            "tope_anual_ui": tope_monotributo_ui,
            "costo_mensual_estimado_uyu": mono_total,
            "detalle": f"Cuota unificada BPS+DGI aprox. $U {mono_total:,.0f}/mes (no factura IVA).".replace(",", "."),
            "motivo_no_elegible": (
                "No aplica a servicios profesionales/personales puros."
                if act not in ("comercio_oficio", "comercio", "oficio", "mixto")
                else ("Supera el tope anual de 183.000 UI." if anual_ui > tope_monotributo_ui else "")
            ),
        },
        {
            "regimen": "Pequeña Empresa (Literal E)",
            "elegible": act in ("comercio_oficio", "comercio", "oficio", "mixto") and anual_ui <= tope_literal_e_ui,
            "tope_anual_ui": tope_literal_e_ui,
            "costo_mensual_estimado_uyu": lit_e_total,
            "detalle": f"Cuota DGI + aportes BPS aprox. $U {lit_e_total:,.0f}/mes (exento de IVA mínimo).".replace(",", "."),
            "motivo_no_elegible": (
                "Solo aplica a actividades combinadas de capital y trabajo (comercio/oficios)."
                if act not in ("comercio_oficio", "comercio", "oficio", "mixto")
                else ("Supera el tope anual de 305.000 UI." if anual_ui > tope_literal_e_ui else "")
            ),
        },
        {
            "regimen": "Unipersonal Servicios Personales",
            "elegible": True,
            "tope_anual_ui": None,
            "costo_mensual_estimado_uyu": sp_total,
            "detalle": f"Estimación mensual orientativa BPS + FONASA + IRPF aprox. $U {sp_total:,.0f} (más IVA 22% si corresponde al servicio).".replace(",", "."),
            "motivo_no_elegible": "",
        },
        {
            "regimen": "SAS (Sociedad por Acciones Simplificada)",
            "elegible": True,
            "tope_anual_ui": None,
            "costo_mensual_estimado_uyu": None,
            "detalle": "Conviene evaluar con contador si facturás montos altos, exportás software/servicios o querés separar tu patrimonio personal (IRAE o exoneración software).",
            "motivo_no_elegible": "",
        },
    ]

    elegibles_con_costo = [r for r in regimenes if r["elegible"] and r["costo_mensual_estimado_uyu"] is not None]
    recomendado = min(elegibles_con_costo, key=lambda x: x["costo_mensual_estimado_uyu"])["regimen"] if elegibles_con_costo else "Unipersonal Servicios Personales"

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
            "Comparativa orientativa para elegir régimen inicial; los aportes reales de FONASA, Caja Profesional o IRAE deben confirmarse con un contador o en BPS/DGI.",
            "Los topes anuales de Monotributo (~183.000 UI unipersonal) y Literal E (305.000 UI) se actualizan según el valor de la UI de cierre de ejercicio.",
        ],
    }


def calc_multa_sucive(
    unidades_ur: float = 0.0,
    patente_anual_uyu: float | None = None,
) -> dict[str, Any]:
    """Convert traffic fines in UR to $U and compute SUCIVE 2026 patente discounts + dates."""
    ur_qty = max(0.0, float(unidades_ur or 0.0))
    bps_data = fetch_bps_valores_live()
    ur_val = float(bps_data["valores"].get("ur_bps") or 1951.01)
    try:
        from economia import fetch_bcu_rates
        bcu = fetch_bcu_rates(monedas=["UR"])
        for c in bcu.get("cotizaciones") or []:
            if c.get("iso") == "UR" and float(c.get("valor_uyu") or 0) > 0:
                ur_val = float(c["valor_uyu"])
                break
    except Exception:
        pass

    cal = fetch_sucive_calendario_live()
    multa_uyu = round(ur_qty * ur_val, 2)
    out: dict[str, Any] = {
        "unidades_ur": ur_qty,
        "ur_valor_uyu": round(ur_val, 2),
        "multa_uyu": multa_uyu,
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
        "La bonificación de SUCIVE suele ser 20% por pago contado anual en fecha y 10% por pago en fecha de cada cuota bimestral.",
        "Consultá el valor exacto y deudas de tu matrícula en sucive.gub.uy.",
    ]
    return out


def ejecutar_calculo_uruguay(tipo: str, **kwargs: Any) -> dict[str, Any]:
    """Unified dispatcher for Uruguayan calculations."""
    tipo_norm = _strip_accents(str(tipo or "")).strip().lower()
    aliases = {
        "alquiler": "reajuste_alquiler",
        "jubilacion": "edad_jubilatoria",
        "ute": "tarifa_ute",
        "monotributo": "regimen_independiente",
        "sucive": "multa_sucive",
    }
    tipo_norm = aliases.get(tipo_norm, tipo_norm)

    dispatch = {
        "sueldo_liquido": calc_sueldo_liquido,
        "iass": calc_iass,
        "liquidacion_laboral": calc_liquidacion_laboral,
        "plazo_habil": calc_plazo_habil,
        "conversion_actualizacion": calc_actualizacion_monetaria,
        "tarifa_ute": calc_tarifa_ute,
        "reajuste_alquiler": calc_reajuste_alquiler,
        "edad_jubilatoria": calc_edad_jubilatoria,
        "regimen_independiente": calc_regimen_independiente,
        "multa_sucive": calc_multa_sucive,
    }
    fn = dispatch.get(tipo_norm)
    if fn is None:
        return {
            "error": (
                f"Tipo de cálculo no reconocido: {tipo!r}. "
                f"Valores válidos: {tuple(dispatch.keys())}."
            )
        }
    call_kwargs = dict(kwargs)
    if tipo_norm == "iass" and "jubilacion_nominal_uyu" not in call_kwargs and "nominal_uyu" in call_kwargs:
        call_kwargs["jubilacion_nominal_uyu"] = call_kwargs.pop("nominal_uyu")
    elif tipo_norm == "liquidacion_laboral" and "sueldo_nominal_uyu" not in call_kwargs and "nominal_uyu" in call_kwargs:
        call_kwargs["sueldo_nominal_uyu"] = call_kwargs.pop("nominal_uyu")

    try:
        resultado = fn(**call_kwargs)
        if isinstance(resultado, dict):
            resultado.setdefault("tipo_calculo", tipo_norm)
        return resultado
    except TypeError as exc:
        return {"error": f"Parámetros inválidos para '{tipo_norm}': {exc}"}
    except Exception as exc:
        return {"error": f"Error al ejecutar cálculo '{tipo_norm}': {exc}"}
