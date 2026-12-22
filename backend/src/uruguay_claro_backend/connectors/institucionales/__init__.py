"""Live institutional connectors package (parametros, UAIP, TCR, consumidor, IMPO)."""

from uruguay_claro_backend.connectors.institucionales.consumidor_impo import (
    ImpoNormRequest,
    find_and_read_impo_norm_live,
    search_defensa_consumidor_live,
)
from uruguay_claro_backend.connectors.institucionales.mtss import (
    search_consejos_salarios_live,
)
from uruguay_claro_backend.connectors.institucionales.parametros import (
    fetch_parametros_oficiales_live,
)
from uruguay_claro_backend.connectors.institucionales.transparencia import (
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
