"""Tests for core.db connection, canonical schema, FTS rebuilds, and privacy scrubber."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from uruguay_claro_backend.core.db import (
    get_conn,
    get_db_file_signature,
    get_sync_metadata,
    init_db,
    rebuild_compras_fts,
    rebuild_entity_search_fts,
    rebuild_jutep_fts,
    rebuild_proyectos_fts,
    rebuild_rupe_fts,
    row_float,
    row_int,
    row_opt_str,
    row_str,
    row_to_dict,
    scrub_legacy_ci,
)

EXPECTED_TABLES: frozenset[str] = frozenset(
    {
        "normas",
        "articulos",
        "presupuesto_gastos",
        "presupuesto_recursos",
        "puestos_trabajo",
        "datasets_catalogo",
        "tramites_estado",
        "parlamento_remuneraciones",
        "parlamento_diputados",
        "parlamento_pedidos",
        "parlamento_diarios",
        "parlamento_comisiones",
        "parlamento_senadores",
        "parlamento_asistencias",
        "parlamento_proyectos",
        "parlamento_proyectos_fts",
        "compras_estatales",
        "compras_fts",
        "compras_adjudicaciones",
        "salud_prestadores",
        "salud_indicadores",
        "jutep_declaraciones",
        "jutep_omisos",
        "jutep_pdf_meta",
        "sync_metadata",
        "entities",
        "entity_aliases",
        "entity_source_links",
        "entity_match_review",
        "entity_search_fts",
        "rupe_proveedores",
        "rupe_fts",
        "uaip_reservas",
        "pedido_autores",
        "fx_oficial_bcu",
        "presupuesto_ejecucion",
    }
)


def test_init_db_creates_all_canonical_tables_idempotently(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        init_db(conn)
        tables = {
            str(r[0])
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            ).fetchall()
        }
        assert EXPECTED_TABLES - tables == set()
    finally:
        conn.close()


def test_readonly_conn_rejects_writes_and_creates_no_wal_sidecars(tmp_path: Path) -> None:
    db_path = tmp_path / "ro.db"
    rw = get_conn(readonly=False, db_path=db_path)
    init_db(rw)
    rw.close()

    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{db_path}{suffix}")
        if sidecar.exists():
            sidecar.unlink()

    ro = get_conn(readonly=True, db_path=db_path)
    try:
        with pytest.raises(sqlite3.OperationalError):
            ro.execute("CREATE TABLE should_fail (id INTEGER)")
        with pytest.raises(sqlite3.OperationalError):
            ro.execute(
                "INSERT INTO sync_metadata(source, tier, interval_hours) VALUES ('a', 'daily', 24)"
            )
    finally:
        ro.close()

    assert not Path(f"{db_path}-wal").exists()
    assert not Path(f"{db_path}-shm").exists()


def test_db_file_signature_and_row_helpers(tmp_path: Path) -> None:
    missing = tmp_path / "missing.db"
    assert get_db_file_signature(missing) == (0, 0)

    db_path = tmp_path / "sig.db"
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        ino, mtime = get_db_file_signature(db_path)
        assert ino > 0
        assert mtime > 0
        row = conn.execute("SELECT 'hola' AS s, NULL AS n, 42 AS i, 3.5 AS f").fetchone()
        assert row_str(row, "s") == "hola"
        assert row_str(row, "n", "fallback") == "fallback"
        assert row_opt_str(row, "n") is None
        assert row_opt_str(row, "s") == "hola"
        assert row_int(row, "i") == 42
        assert row_int(row, "n", 7) == 7
        assert row_float(row, "f") == 3.5
        assert row_float(row, "n", 1.2) == 1.2
        assert row_to_dict(row) == {"s": "hola", "n": None, "i": 42, "f": 3.5}
    finally:
        conn.close()


def test_get_sync_metadata_handles_missing_and_populated(tmp_path: Path) -> None:
    db_path = tmp_path / "meta.db"
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        assert get_sync_metadata(conn) == []
        init_db(conn)
        conn.execute(
            "INSERT INTO sync_metadata(source, tier, interval_hours, status) "
            "VALUES ('arce', 'daily', 24, 'ok')"
        )
        conn.commit()
        rows = get_sync_metadata(conn)
        assert len(rows) == 1
        assert rows[0]["source"] == "arce"
        assert rows[0]["status"] == "ok"
    finally:
        conn.close()


def test_scrub_legacy_ci_masks_compras_and_jutep_omisos(tmp_path: Path) -> None:
    db_path = tmp_path / "scrub.db"
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.executemany(
            """
            INSERT INTO compras_estatales(
                ocid, anio, fecha, organismo, unidad_compradora, tipo_compra,
                metodo, estado, titulo, proveedor, rut_proveedor,
                monto, moneda, monto_uyu_est, url_oficial
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    "ocds-yfs5dr-9991",
                    2026,
                    "2026-12-10",
                    "Hospital Maciel",
                    "Hospital Maciel",
                    "Compra Directa",
                    "direct",
                    "adjudicada",
                    "Servicio",
                    "PEREZ JUAN",
                    "C10670261",
                    50000.0,
                    "UYU",
                    50000.0,
                    "https://www.comprasestatales.gub.uy/1",
                ),
                (
                    "ocds-yfs5dr-9992",
                    2026,
                    "2026-12-11",
                    "Hospital Maciel",
                    "Hospital Maciel",
                    "Compra Directa",
                    "direct",
                    "adjudicada",
                    "Insumos",
                    "EMPRESA SA",
                    "211337530015",
                    80000.0,
                    "UYU",
                    80000.0,
                    "https://www.comprasestatales.gub.uy/2",
                ),
            ],
        )
        conn.execute(
            """
            INSERT INTO jutep_omisos(
                tipo_lista, nombre, organismo_o_partido, cargo_o_departamento,
                anio, detalle, url_fuente
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "omisos",
                "4162485",
                "3",
                "PEREZ JUAN",
                "2025",
                "Nro DOCUMENTO: 4162485 - DIGITO: 3",
                "https://www.gub.uy/jutep",
            ),
        )
        conn.commit()
        rebuild_compras_fts(conn)

        scrubbed = scrub_legacy_ci(conn)
        assert scrubbed == 2

        compras = {
            str(r["ocid"]): str(r["rut_proveedor"])
            for r in conn.execute("SELECT ocid, rut_proveedor FROM compras_estatales").fetchall()
        }
        assert compras["ocds-yfs5dr-9991"] == "***7026-1"
        assert compras["ocds-yfs5dr-9992"] == "211337530015"

        fts_hits = int(
            conn.execute(
                "SELECT COUNT(*) FROM compras_fts WHERE compras_fts MATCH '\"C10670261\"*'"
            ).fetchone()[0]
        )
        assert fts_hits == 0

        om = conn.execute(
            "SELECT nombre, organismo_o_partido, detalle, ci_masked, ci_hash FROM jutep_omisos"
        ).fetchone()
        assert om["nombre"] == "PEREZ JUAN"
        assert om["organismo_o_partido"] == ""
        assert om["ci_masked"] == "***2485-3"
        assert "4162485" not in str(om["detalle"])
        assert len(str(om["ci_hash"])) == 64
    finally:
        conn.close()


def test_fts_rebuilders_populate_indexes(tmp_path: Path) -> None:
    db_path = tmp_path / "fts.db"
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.execute(
            """
            INSERT INTO entities(
                entity_id, entity_type, slug, canonical_name, short_name,
                canonical_key, subtitle, updated_at
            ) VALUES ('org:msp', 'organismo', 'msp', 'Ministerio de Salud', 'MSP',
                      'UY-INCISO-12', 'Inciso 12', '2026-12-21T00:00:00Z')
            """
        )
        conn.execute(
            """
            INSERT INTO entity_aliases(entity_id, alias_raw, alias_norm, source, match_rule)
            VALUES ('org:msp', 'Salud Publica', 'salud publica', 'catalog', 'exact')
            """
        )
        conn.execute(
            """
            INSERT INTO rupe_proveedores(
                id_raw, id_tipo, rut_12, id_masked, denominacion, url_fuente
            ) VALUES ('211337530015', 'RUT_UY', '211337530015', '211337530015',
                      'ACME URUGUAY SA', 'https://www.gub.uy/arce')
            """
        )
        conn.execute(
            """
            INSERT INTO jutep_declaraciones(nombre, cargo, organismo, anio, url_pdf)
            VALUES ('JUAN PEREZ', 'Director', 'MSP', 2025, 'https://www.gub.uy/jutep/1.pdf')
            """
        )
        conn.execute(
            """
            INSERT INTO parlamento_proyectos(fecha, asunto, carpetas, titulo)
            VALUES ('2026-01-01', '100', '100/2026', 'Ley de transparencia')
            """
        )
        conn.commit()

        rebuild_entity_search_fts(conn)
        rebuild_rupe_fts(conn)
        rebuild_jutep_fts(conn)
        rebuild_proyectos_fts(conn)

        assert (
            conn.execute(
                "SELECT COUNT(*) FROM entity_search_fts WHERE entity_search_fts MATCH 'salud'"
            ).fetchone()[0]
            == 1
        )
        assert (
            conn.execute("SELECT COUNT(*) FROM rupe_fts WHERE rupe_fts MATCH 'acme'").fetchone()[0]
            == 1
        )
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM jutep_declaraciones_fts "
                "WHERE jutep_declaraciones_fts MATCH 'perez'"
            ).fetchone()[0]
            == 1
        )
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM parlamento_proyectos_fts "
                "WHERE parlamento_proyectos_fts MATCH 'transparencia'"
            ).fetchone()[0]
            == 1
        )
    finally:
        conn.close()


def test_get_conn_allows_cross_thread_use_and_close(tmp_path: Path) -> None:
    db_path = tmp_path / "threaded.db"
    rw = get_conn(readonly=False, db_path=db_path)
    init_db(rw)
    rw.close()

    def _use_and_close(c: sqlite3.Connection) -> str:
        try:
            row = c.execute("SELECT NORM('Árbol')").fetchone()
            return str(row[0])
        finally:
            c.close()

    for readonly in (False, True):
        conn = get_conn(readonly=readonly, db_path=db_path)
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(_use_and_close, conn).result()
        assert result == "arbol"
