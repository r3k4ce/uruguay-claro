"""Facade re-exporting live institutional connectors."""

from uruguay_claro_backend.connectors.institucionales import (
    ImpoNormRequest,
    fetch_parametros_oficiales_live,
    find_and_read_impo_norm_live,
    search_consejos_salarios_live,
    search_defensa_consumidor_live,
    search_tcr_live,
    search_uaip_live,
)

__all__ = [
    "ImpoNormRequest",
    "fetch_parametros_oficiales_live",
    "find_and_read_impo_norm_live",
    "search_consejos_salarios_live",
    "search_defensa_consumidor_live",
    "search_tcr_live",
    "search_uaip_live",
]
