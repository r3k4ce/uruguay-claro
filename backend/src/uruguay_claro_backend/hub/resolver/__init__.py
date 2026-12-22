"""Deterministic entity resolution package for Uruguay Claro's Hub."""

from uruguay_claro_backend.hub.resolver.helpers import (
    ACCOUNTING_INCISOS,
    parse_buyer_inciso_ue,
    split_pedido_autores,
)
from uruguay_claro_backend.hub.resolver.runner import main, resolve_entities

__all__ = [
    "ACCOUNTING_INCISOS",
    "main",
    "parse_buyer_inciso_ue",
    "resolve_entities",
    "split_pedido_autores",
]
