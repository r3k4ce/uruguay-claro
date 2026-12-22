"""Legacy SQLite query modules migrated from monolithic db.py."""

from uruguay_claro_backend.core.db.legacy.normas import (
    get_article_neighbors,
    search_articles,
    search_articles_hybrid,
    search_cached_catalog,
    search_datasets_hybrid,
    search_tramites_fts,
    search_tramites_hybrid,
)
from uruguay_claro_backend.core.db.legacy.parlamento import (
    PedidosSearchFilter,
    query_parlamento_comisiones,
    query_parlamento_diputados,
    query_parlamento_remuneraciones,
    search_parlamento_diarios,
    search_parlamento_pedidos,
)
from uruguay_claro_backend.core.db.legacy.presupuesto import (
    PRESUPUESTO_GASTOS_SOURCE_URL,
    BudgetQuery,
    HeadcountQuery,
    query_budget,
    query_headcount,
)
from uruguay_claro_backend.core.db.legacy.transparencia import (
    ComprasQuery,
    JutepSearchFilter,
    SaludQuery,
    get_recent_compras,
    query_compras_estatales,
    query_salud_prestadores,
    search_jutep,
)

__all__ = [
    "PRESUPUESTO_GASTOS_SOURCE_URL",
    "BudgetQuery",
    "ComprasQuery",
    "HeadcountQuery",
    "JutepSearchFilter",
    "PedidosSearchFilter",
    "SaludQuery",
    "get_article_neighbors",
    "get_recent_compras",
    "query_budget",
    "query_compras_estatales",
    "query_headcount",
    "query_parlamento_comisiones",
    "query_parlamento_diputados",
    "query_parlamento_remuneraciones",
    "query_salud_prestadores",
    "search_articles",
    "search_articles_hybrid",
    "search_cached_catalog",
    "search_datasets_hybrid",
    "search_jutep",
    "search_parlamento_diarios",
    "search_parlamento_pedidos",
    "search_tramites_fts",
    "search_tramites_hybrid",
]
