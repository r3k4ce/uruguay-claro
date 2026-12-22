"""SQLite connection factory, read-only guards, and typed row extraction helpers."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import cast

from uruguay_claro_backend.config import get_db_path, is_readonly_db
from uruguay_claro_backend.core.entity_ids import norm_text


def get_db_file_signature(db_path: Path | str | None = None) -> tuple[int, int]:
    """Return ``(inode, mtime_ns)`` for detecting atomic DB file swaps."""
    target = Path(db_path) if db_path is not None else get_db_path()
    try:
        st = os.stat(target)
    except OSError:
        return (0, 0)
    return (int(st.st_ino), int(st.st_mtime_ns))


def get_conn(
    readonly: bool | None = None,
    db_path: Path | str | None = None,
) -> sqlite3.Connection:
    """Open a SQLite connection with ``sqlite3.Row`` factory and ``NORM`` SQL function."""
    target = Path(db_path) if db_path is not None else get_db_path()
    ro = is_readonly_db() if readonly is None else readonly
    if ro and target.exists():
        conn = sqlite3.connect(
            f"file:{target}?mode=ro&immutable=1",
            uri=True,
            timeout=30.0,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON;")
        conn.create_function("NORM", 1, norm_text)
        return conn
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.create_function("NORM", 1, norm_text)
    return conn


def _row_value(row: sqlite3.Row, key: str) -> object:
    return cast("object", row[key])


def row_str(row: sqlite3.Row, key: str, default: str = "") -> str:
    """Extract a string column value from a ``sqlite3.Row`` safely."""
    val = _row_value(row, key)
    if val is None:
        return default
    return str(val)


def row_opt_str(row: sqlite3.Row, key: str) -> str | None:
    """Extract an optional string column value from a ``sqlite3.Row``."""
    val = _row_value(row, key)
    if val is None:
        return None
    return str(val)


def row_int(row: sqlite3.Row, key: str, default: int = 0) -> int:
    """Extract an integer column value from a ``sqlite3.Row`` safely."""
    val = _row_value(row, key)
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str):
        try:
            return int(val)
        except ValueError:
            return default
    return default


def row_float(row: sqlite3.Row, key: str, default: float = 0.0) -> float:
    """Extract a float column value from a ``sqlite3.Row`` safely."""
    val = _row_value(row, key)
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        try:
            return float(val)
        except ValueError:
            return default
    return default


def row_to_dict(row: sqlite3.Row) -> dict[str, object]:
    """Convert a ``sqlite3.Row`` to a strictly typed dictionary."""
    keys = row.keys()
    return {k: _row_value(row, k) for k in keys}


def get_sync_metadata(conn: sqlite3.Connection) -> list[dict[str, object]]:
    """Return all ``sync_metadata`` rows safely (returns ``[]`` if table is absent)."""
    try:
        rows = conn.execute(
            """
            SELECT source, tier, interval_hours, last_attempt_at, last_success_at,
                   status, rows_before, rows_after, duration_ms, detail
            FROM sync_metadata
            ORDER BY interval_hours ASC, source ASC
            """
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    return [row_to_dict(r) for r in rows]
