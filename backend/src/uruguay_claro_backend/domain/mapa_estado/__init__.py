"""Public API for Uruguay's state competency map, legal synonyms, and IMPO aliases."""

from uruguay_claro_backend.domain.mapa_estado.catalog_competencias import MAPA_COMPETENCIAS_UY
from uruguay_claro_backend.domain.mapa_estado.catalog_mecanismos import MECANISMOS_POLITICOS_UY
from uruguay_claro_backend.domain.mapa_estado.catalog_synonyms import (
    CURATED_IMPO_ALIASES,
    UY_LEGAL_SYNONYMS,
)
from uruguay_claro_backend.domain.mapa_estado.lookup import (
    expand_legal_synonyms,
    lookup_mapa_estado,
    lookup_mecanismo_politico,
    resolve_impo_alias,
)

__all__ = [
    "CURATED_IMPO_ALIASES",
    "MAPA_COMPETENCIAS_UY",
    "MECANISMOS_POLITICOS_UY",
    "UY_LEGAL_SYNONYMS",
    "expand_legal_synonyms",
    "lookup_mapa_estado",
    "lookup_mecanismo_politico",
    "resolve_impo_alias",
]
