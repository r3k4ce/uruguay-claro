"""Labor, salary (BPS/FONASA/IRPF Cat. II), IASS, and severance calculations."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import cast

from uruguay_claro_backend.domain.calculos.bps_live import (
    BPS_VALORES_URL,
    fetch_bps_valores_live,
    strip_accents,
)

_IRPF_BRACKETS: tuple[tuple[float, float], ...] = (
    (7.0, 0.0),
    (10.0, 0.10),
    (15.0, 0.15),
    (30.0, 0.24),
    (50.0, 0.25),
    (75.0, 0.27),
    (115.0, 0.31),
    (math.inf, 0.36),
)

_IASS_BRACKETS: tuple[tuple[float, float], ...] = (
    (9.0, 0.0),
    (15.0, 0.10),
    (50.0, 0.24),
    (math.inf, 0.30),
)


@dataclass(frozen=True)
class SueldoInput:
    """Inputs for net salary calculation."""

    nominal_uyu: float
    hijos: int = 0
    hijos_discapacidad: int = 0
    conyuge_a_cargo: bool = False
    cuota_hipoteca_mensual_uyu: float = 0.0
    otros_aportes_uyu: float = 0.0


def _calc_progressive_brackets(
    base_uyu: float,
    bpc: float,
    brackets_bpc: tuple[tuple[float, float], ...],
) -> tuple[float, list[dict[str, object]]]:
    total = 0.0
    desglose: list[dict[str, object]] = []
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
            else f"{lower_bpc:g}-{upper_bpc:g} BPC"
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


def _fonasa_rate(nominal: float, bpc: float, *, conyuge: bool, tiene_hijos: bool) -> float:
    if nominal <= 2.5 * bpc:
        return 0.03
    if conyuge and tiene_hijos:
        return 0.08
    if conyuge:
        return 0.065
    if tiene_hijos:
        return 0.06
    return 0.045


def _bps_vals(bps_data: dict[str, object]) -> dict[str, float]:
    return cast("dict[str, float]", bps_data["valores"])


def calc_sueldo_liquido(  # noqa: PLR0913
    nominal_uyu: float,
    hijos: int = 0,
    hijos_discapacidad: int = 0,
    *,
    conyuge_a_cargo: bool = False,
    cuota_hipoteca_mensual_uyu: float = 0.0,
    otros_aportes_uyu: float = 0.0,
) -> dict[str, object]:
    """Calculate net monthly salary in Uruguay (BPS, FRL, FONASA, IRPF Cat. II)."""
    nominal = max(0.0, float(nominal_uyu))
    n_hijos = max(0, int(hijos))
    n_hijos_disc = max(0, int(hijos_discapacidad))
    conyuge = bool(conyuge_a_cargo)
    hipoteca = max(0.0, float(cuota_hipoteca_mensual_uyu))
    otros_ap = max(0.0, float(otros_aportes_uyu))

    bps_data = fetch_bps_valores_live()
    vals = _bps_vals(bps_data)
    bpc = float(vals["bpc"])
    tope_16713_c = float(vals["tope_16713_c"])

    bps_jubilatorio = round(min(nominal, tope_16713_c) * 0.15, 2)
    frl = round(nominal * 0.001, 2)
    tasa_fonasa = _fonasa_rate(
        nominal, bpc, conyuge=conyuge, tiene_hijos=(n_hijos + n_hijos_disc) > 0
    )
    fonasa = round(nominal * tasa_fonasa, 2)

    ficto_6_aplicado = nominal > 10.0 * bpc
    base_imponible = nominal * 1.06 if ficto_6_aplicado else nominal
    irpf_primario, desglose_franjas = _calc_progressive_brackets(
        base_imponible, bpc, _IRPF_BRACKETS
    )

    ded_hijos = n_hijos * (20.0 / 12.0) * bpc
    ded_hijos_disc = n_hijos_disc * (40.0 / 12.0) * bpc
    ded_hipoteca = min(hipoteca, (36.0 / 12.0) * bpc)
    aportes_sociales = bps_jubilatorio + fonasa + frl + otros_ap
    deducciones = aportes_sociales + ded_hijos + ded_hijos_disc + ded_hipoteca
    tasa_ded = 0.14 if nominal <= 15.0 * bpc else 0.08
    credito_deducciones = deducciones * tasa_ded
    irpf = round(max(0.0, irpf_primario - credito_deducciones), 2)

    total_descuentos = round(aportes_sociales + irpf, 2)
    sueldo_liquido = round(nominal - total_descuentos, 2)
    tasa_efectiva = round((total_descuentos / nominal) * 100.0, 2) if nominal > 0 else 0.0

    tope_fmt = f"{tope_16713_c:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    notas = [
        "Estimación mensual para trabajador dependiente privado (régimen general).",
        f"Aporte jubilatorio BPS (15%) topado en tope Ley 16.713 tramo C ($U {tope_fmt}).",
        (
            "Crédito por deducciones IRPF según Ley 20.124 "
            "(14% hasta 15 BPC nominales; 8% por encima)."
        ),
    ]
    if ficto_6_aplicado:
        notas.append(
            "Se aplicó el incremento ficto del 6% a la base imponible de IRPF por superar 10 BPC."
        )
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
            "aportes_sociales": round(aportes_sociales, 2),
            "hijos": round(ded_hijos, 2),
            "hijos_discapacidad": round(ded_hijos_disc, 2),
            "cuota_hipoteca": round(ded_hipoteca, 2),
        },
        "desglose_franjas_irpf": desglose_franjas,
        "total_descuentos": total_descuentos,
        "sueldo_liquido": sueldo_liquido,
        "tasa_efectiva_total_pct": tasa_efectiva,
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


def calc_iass(jubilacion_nominal_uyu: float) -> dict[str, object]:
    """Calculate monthly IASS tax on pensions (Ley 20.124 progressive brackets)."""
    nominal = max(0.0, float(jubilacion_nominal_uyu))
    bps_data = fetch_bps_valores_live()
    bpc = float(_bps_vals(bps_data)["bpc"])

    iass_raw, desglose = _calc_progressive_brackets(nominal, bpc, _IASS_BRACKETS)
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
            (
                "El liquido_estimado es antes de FONASA pasivo u otros descuentos "
                "personales si corresponden."
            ),
            "Cálculo mensual sobre jubilación/pensión nominal en pesos uruguayos.",
        ],
    }


def _special_dismissal_info(
    esp_norm: str,
    nominal: float,
    ipd_base: float,
    ipd_con_inc: float,
) -> dict[str, object] | None:
    if esp_norm == "embarazo":
        adicional = round(6.0 * nominal, 2)
        return {
            "tipo": esp_norm,
            "ley": "Ley 11.577 (Art. 17)",
            "descripcion": (
                "Adicional de 6 meses de sueldo por despido de trabajadora grávida o puérpera."
            ),
            "adicional_uyu": adicional,
            "ipd_total_base_uyu": round(ipd_base + adicional, 2),
            "ipd_total_con_incidencias_est_uyu": round(ipd_con_inc + adicional, 2),
        }
    if esp_norm == "enfermedad":
        return {
            "tipo": esp_norm,
            "ley": "Ley 14.407 (Art. 23)",
            "descripcion": (
                "Doble IPD por despido durante enfermedad o dentro de los 30 días "
                "posteriores al alta."
            ),
            "adicional_uyu": ipd_base,
            "ipd_total_base_uyu": round(ipd_base * 2.0, 2),
            "ipd_total_con_incidencias_est_uyu": round(ipd_con_inc * 2.0, 2),
        }
    if esp_norm == "accidente_trabajo":
        return {
            "tipo": esp_norm,
            "ley": "Ley 16.074 (Art. 69)",
            "descripcion": (
                "Triple IPD por despido por accidente de trabajo o enfermedad profesional."
            ),
            "adicional_uyu": round(ipd_base * 2.0, 2),
            "ipd_total_base_uyu": round(ipd_base * 3.0, 2),
            "ipd_total_con_incidencias_est_uyu": round(ipd_con_inc * 3.0, 2),
        }
    return None


def calc_liquidacion_laboral(
    sueldo_nominal_uyu: float,
    anios_antiguedad: float,
    meses_semestre: int = 6,
    despido_especial: str | None = None,
) -> dict[str, object]:
    """Calculate aguinaldo, licencia, salario vacacional, and IPD (with special dismissals)."""
    nominal = max(0.0, float(sueldo_nominal_uyu))
    anios = max(0.0, float(anios_antiguedad))
    meses_sem = max(0, min(6, int(meses_semestre)))

    aguinaldo_nominal = round(nominal * meses_sem / 12.0, 2)
    sueldo_ref = calc_sueldo_liquido(nominal)
    if nominal > 0:
        tasa_seg_social = (
            float(cast("float", sueldo_ref["bps_jubilatorio"]))
            + float(cast("float", sueldo_ref["fonasa"]))
            + float(cast("float", sueldo_ref["frl"]))
        ) / nominal
    else:
        tasa_seg_social = 0.0
    aguinaldo_liquido_est = round(aguinaldo_nominal * (1.0 - tasa_seg_social), 2)

    whole_years = math.floor(anios)
    dias_licencia = (20 + (whole_years // 4)) if whole_years >= 5 else 20
    salario_vacacional = round((nominal / 30.0) * 0.80 * dias_licencia, 2)

    mensualidades_ipd = min(6, max(1, math.ceil(anios))) if anios > 0 else 0
    ipd_base = round(mensualidades_ipd * nominal, 2)
    ipd_con_inc = round(ipd_base * 1.233, 2)

    esp_norm = strip_accents(str(despido_especial or "")).strip().lower()
    esp_info = _special_dismissal_info(esp_norm, nominal, ipd_base, ipd_con_inc)
    ipd_final_base = float(cast("float", esp_info["ipd_total_base_uyu"])) if esp_info else ipd_base
    ipd_final_inc = (
        float(cast("float", esp_info["ipd_total_con_incidencias_est_uyu"]))
        if esp_info
        else ipd_con_inc
    )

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
        "ipd_con_incidencias_est": ipd_con_inc,
        "despido_especial": esp_info,
        "total_estimado_sin_incidencias": round(
            aguinaldo_nominal + salario_vacacional + ipd_final_base, 2
        ),
        "total_estimado_con_incidencias": round(
            aguinaldo_nominal + salario_vacacional + ipd_final_inc, 2
        ),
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
            (
                "ipd_con_incidencias_est aplica un factor estimado de 1,233 "
                "(alícuota de aguinaldo, licencia y salario vacacional)."
            ),
            (
                "El aguinaldo líquido estimado utiliza la tasa efectiva de seguridad social "
                "(BPS + FONASA + FRL) sin IRPF marginal."
            ),
            (
                "Para licencia gozada se considera salario vacacional estimado al 80% "
                "del jornal nominal diario x días de licencia."
            ),
        ],
    }
