"""Health check endpoint router."""

from __future__ import annotations

import os
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends

from uruguay_claro_backend import project_name
from uruguay_claro_backend.api.deps import get_db_conn
from uruguay_claro_backend.config import get_db_path, is_readonly_db
from uruguay_claro_backend.core.db import get_sync_metadata

router = APIRouter(tags=["health"])

_HEALTH_TABLES: tuple[str, ...] = (
    "entities",
    "entity_aliases",
    "compras_adjudicaciones",
    "rupe_proveedores",
    "presupuesto_gastos",
    "presupuesto_ejecucion",
    "puestos_trabajo",
    "parlamento_diputados",
    "parlamento_senadores",
    "parlamento_pedidos",
    "jutep_declaraciones",
    "jutep_omisos",
)


def _safe_table_count(conn: sqlite3.Connection, table: str) -> int:
    try:
        row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row[0]) if row is not None and row[0] is not None else 0


@router.get("/api/health")
def health(conn: Annotated[sqlite3.Connection, Depends(get_db_conn)]) -> dict[str, object]:
    """Return service status, DB readiness, row counts, and OpenRouter configuration state."""
    db_path = get_db_path()
    meta_rows = get_sync_metadata(conn)
    ok_count = sum(1 for r in meta_rows if r.get("status") in ("ok", "seeded"))
    return {
        "status": "ok",
        "project": project_name(),
        "db_exists": db_path.is_file(),
        "readonly_db": is_readonly_db(),
        "openrouter_configured": bool(os.environ.get("OPENROUTER_API_KEY", "").strip()),
        "sync_sources_ok": ok_count,
        "counts": {tbl: _safe_table_count(conn, tbl) for tbl in _HEALTH_TABLES},
    }
