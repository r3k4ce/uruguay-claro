"""Unified dispatcher for deterministic Uruguayan calculations."""

from __future__ import annotations

from collections.abc import Callable

from uruguay_claro_backend.domain.calculos.bps_live import strip_accents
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
)

_ALIASES: dict[str, str] = {
    "alquiler": "reajuste_alquiler",
    "jubilacion": "edad_jubilatoria",
    "ute": "tarifa_ute",
    "monotributo": "regimen_independiente",
    "sucive": "multa_sucive",
}

_DISPATCH: dict[str, Callable[..., dict[str, object]]] = {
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


def ejecutar_calculo_uruguay(
    tipo: str,
    params: dict[str, object] | None = None,
) -> dict[str, object]:
    """Execute a deterministic Uruguayan calculation by canonical type or alias."""
    tipo_norm = strip_accents(str(tipo or "")).strip().lower()
    tipo_norm = _ALIASES.get(tipo_norm, tipo_norm)

    fn = _DISPATCH.get(tipo_norm)
    if fn is None:
        return {
            "error": (
                f"Tipo de cálculo no reconocido: {tipo!r}. "
                f"Valores válidos: {tuple(_DISPATCH.keys())}."
            )
        }

    call_kwargs = dict(params or {})
    if (
        tipo_norm == "iass"
        and "jubilacion_nominal_uyu" not in call_kwargs
        and "nominal_uyu" in call_kwargs
    ):
        call_kwargs["jubilacion_nominal_uyu"] = call_kwargs.pop("nominal_uyu")
    elif (
        tipo_norm == "liquidacion_laboral"
        and "sueldo_nominal_uyu" not in call_kwargs
        and "nominal_uyu" in call_kwargs
    ):
        call_kwargs["sueldo_nominal_uyu"] = call_kwargs.pop("nominal_uyu")

    try:
        resultado = fn(**call_kwargs)
        resultado.setdefault("tipo_calculo", tipo_norm)
    except (TypeError, ValueError) as exc:
        return {"error": f"Parámetros inválidos para '{tipo_norm}': {exc}"}
    return resultado
