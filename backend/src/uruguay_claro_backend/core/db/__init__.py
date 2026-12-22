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
    rebuild_compras_fts,
    rebuild_entity_search_fts,
    rebuild_jutep_fts,
    rebuild_proyectos_fts,
    rebuild_rupe_fts,
)
from uruguay_claro_backend.core.db.privacy import scrub_legacy_ci
from uruguay_claro_backend.core.db.schema import init_db

__all__ = [
    "get_conn",
    "get_db_file_signature",
    "get_sync_metadata",
    "init_db",
    "rebuild_compras_fts",
    "rebuild_entity_search_fts",
    "rebuild_jutep_fts",
    "rebuild_proyectos_fts",
    "rebuild_rupe_fts",
    "row_float",
    "row_int",
    "row_opt_str",
    "row_str",
    "row_to_dict",
    "scrub_legacy_ci",
]
