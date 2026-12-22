"""Public API for deterministic Uruguayan civic/financial calculations."""

from uruguay_claro_backend.domain.calculos.bps_live import (
    BPS_VALORES_URL,
    fetch_bps_valores_live,
)
from uruguay_claro_backend.domain.calculos.dispatcher import ejecutar_calculo_uruguay
from uruguay_claro_backend.domain.calculos.laboral import (
    calc_iass,
    calc_liquidacion_laboral,
    calc_sueldo_liquido,
)
from uruguay_claro_backend.domain.calculos.plazos_moneda import (
    calc_actualizacion_monetaria,
    calc_plazo_habil,
)
from uruguay_claro_backend.domain.calculos.tarifas_vivienda import (
    calc_edad_jubilatoria,
    calc_multa_sucive,
    calc_reajuste_alquiler,
    calc_regimen_independiente,
    calc_tarifa_ute,
    fetch_sucive_calendario_live,
    fetch_ute_tarifas_live,
)

__all__ = [
    "BPS_VALORES_URL",
    "calc_actualizacion_monetaria",
    "calc_edad_jubilatoria",
    "calc_iass",
    "calc_liquidacion_laboral",
    "calc_multa_sucive",
    "calc_plazo_habil",
    "calc_reajuste_alquiler",
    "calc_regimen_independiente",
    "calc_sueldo_liquido",
    "calc_tarifa_ute",
    "ejecutar_calculo_uruguay",
    "fetch_bps_valores_live",
    "fetch_sucive_calendario_live",
    "fetch_ute_tarifas_live",
]
