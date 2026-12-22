"""Core SQLite database package for Uruguay Claro."""

from uruguay_claro_backend.core.db.connection import (
    get_conn,
    get_db_file_signature,
    get_sync_metadata,
    row_float,
    row_int,
    row_opt_str,
    row_str,
    row_to_dict,
)
from uruguay_claro_backend.core.db.fts import (
    index_single_norma_fts,
    rebuild_articulos_fts,
    rebuild_compras_fts,
    rebuild_datasets_fts,
    rebuild_entity_search_fts,
    rebuild_jutep_fts,
    rebuild_pedidos_fts,
    rebuild_proyectos_fts,
    rebuild_rupe_fts,
    rebuild_tramites_fts,
)
from uruguay_claro_backend.core.db.privacy import scrub_legacy_ci
from uruguay_claro_backend.core.db.schema import init_db
from uruguay_claro_backend.core.db.text_utils import (
    SPANISH_STOPWORDS,
    UY_ACRONYMS,
    clean_html,
    expand_query_for_search,
    expand_uy_filter_variants,
    extract_tokens,
    normalize_nro_norma,
    parse_uy_num,
    safe_fts_expr,
)

__all__ = [
    "SPANISH_STOPWORDS",
    "UY_ACRONYMS",
    "clean_html",
    "expand_query_for_search",
    "expand_uy_filter_variants",
    "extract_tokens",
    "get_conn",
    "get_db_file_signature",
    "get_sync_metadata",
    "index_single_norma_fts",
    "init_db",
    "normalize_nro_norma",
    "parse_uy_num",
    "rebuild_articulos_fts",
    "rebuild_compras_fts",
    "rebuild_datasets_fts",
    "rebuild_entity_search_fts",
    "rebuild_jutep_fts",
    "rebuild_pedidos_fts",
    "rebuild_proyectos_fts",
    "rebuild_rupe_fts",
    "rebuild_tramites_fts",
    "row_float",
    "row_int",
    "row_opt_str",
    "row_str",
    "row_to_dict",
    "safe_fts_expr",
    "scrub_legacy_ci",
]
