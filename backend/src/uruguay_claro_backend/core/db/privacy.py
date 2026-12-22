"""Legacy C.I. privacy scrubbing for stored compras_estatales and jutep_omisos rows."""

from __future__ import annotations

import re
import sqlite3

from uruguay_claro_backend.core.db.connection import row_int, row_str
from uruguay_claro_backend.core.db.fts import rebuild_compras_fts
from uruguay_claro_backend.core.entity_ids import classify_provider_id, hash_ci, mask_ci

_DOC_RE = re.compile(r"Nro\s+DOCUMENTO:\s*(\d{6,8})", re.IGNORECASE)
_DIG_RE = re.compile(r"DIGITO:\s*(\d)", re.IGNORECASE)
_DOC_BLOCK_RE = re.compile(
    r"Nro\s+DOCUMENTO:\s*\d{6,8}(?:\s*[·•,;-]\s*DIGITO:\s*\d)?",
    re.IGNORECASE,
)
_BARE_CI_RE = re.compile(r"\b\d{7,8}\b")
_MIN_OMISO_CI_LEN = 6
_MAX_OMISO_CI_LEN = 8


def _scrub_compras_ci(conn: sqlite3.Connection) -> int:
    rows = conn.execute(
        """
        SELECT id, rut_proveedor
        FROM compras_estatales
        WHERE rut_proveedor IS NOT NULL
          AND TRIM(rut_proveedor) != ''
          AND rut_proveedor NOT LIKE '***%'
          AND (
              UPPER(rut_proveedor) LIKE 'C%'
              OR (LENGTH(TRIM(rut_proveedor)) IN (7, 8) AND TRIM(rut_proveedor) GLOB '[0-9]*')
          )
        """
    ).fetchall()
    updates: list[tuple[str, int]] = []
    for row in rows:
        info = classify_provider_id(row_str(row, "rut_proveedor"))
        if info["id_tipo"] == "CI_UY":
            updates.append((info["id_masked"], row_int(row, "id")))
    if not updates:
        return 0
    conn.executemany("UPDATE compras_estatales SET rut_proveedor = ? WHERE id = ?", updates)
    conn.commit()
    rebuild_compras_fts(conn)
    return len(updates)


def _extract_omiso_ci(raw_nom: str, raw_dig: str, raw_det: str) -> str:
    m_doc = _DOC_RE.search(raw_det)
    if m_doc:
        m_dg = _DIG_RE.search(raw_det)
        return m_doc.group(1) + (m_dg.group(1) if m_dg else "")
    if raw_nom.isdigit() and _MIN_OMISO_CI_LEN <= len(raw_nom) <= _MAX_OMISO_CI_LEN:
        return raw_nom + (raw_dig if len(raw_dig) == 1 and raw_dig.isdigit() else "")
    return ""


def _scrub_omisos_ci(conn: sqlite3.Connection) -> int:
    try:
        rows = conn.execute(
            """
            SELECT id, nombre, organismo_o_partido, cargo_o_departamento, detalle
            FROM jutep_omisos
            WHERE (nombre GLOB '[0-9]*' AND LENGTH(TRIM(nombre)) BETWEEN 6 AND 8)
               OR detalle LIKE '%Nro DOCUMENTO:%'
            """
        ).fetchall()
    except sqlite3.OperationalError:
        return 0

    updates: list[tuple[str, str, str, str, str, int]] = []
    for row in rows:
        raw_nom = row_str(row, "nombre").strip()
        raw_dig = row_str(row, "organismo_o_partido").strip()
        raw_det = row_str(row, "detalle")
        ci_full = _extract_omiso_ci(raw_nom, raw_dig, raw_det)
        if not ci_full:
            continue
        masked = mask_ci(ci_full)
        new_nom = row_str(row, "cargo_o_departamento").strip() if raw_nom.isdigit() else raw_nom
        new_org = "" if (len(raw_dig) == 1 and raw_dig.isdigit()) else raw_dig
        new_det = _BARE_CI_RE.sub(masked, _DOC_BLOCK_RE.sub(f"C.I.: {masked}", raw_det))
        updates.append(
            (
                new_nom[:180],
                new_org[:180],
                new_det[:300],
                masked,
                hash_ci(ci_full),
                row_int(row, "id"),
            )
        )
    if not updates:
        return 0
    conn.executemany(
        """
        UPDATE jutep_omisos
        SET nombre = ?, organismo_o_partido = ?, detalle = ?, ci_masked = ?, ci_hash = ?
        WHERE id = ?
        """,
        updates,
    )
    conn.commit()
    return len(updates)


def scrub_legacy_ci(conn: sqlite3.Connection) -> int:
    """Mask any plaintext Uruguayan C.I. in legacy ``compras_estatales`` and ``jutep_omisos``."""
    return _scrub_compras_ci(conn) + _scrub_omisos_ci(conn)
