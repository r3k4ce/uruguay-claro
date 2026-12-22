"""Tests for pipelines.updater atomic staging swap, rollback, and GCS sync."""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import urllib.request
from pathlib import Path
from typing import cast

import pytest

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.pipelines.updater import (
    main as updater_main,
)
from uruguay_claro_backend.pipelines.updater import (
    pull_db_from_gcs,
    push_db_to_gcs,
    run_sync,
    seed_metadata,
    select_due_sources,
)


def _create_seed_db(db_path: Path) -> None:
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.execute(
            """
            INSERT INTO compras_estatales(
                ocid, anio, fecha, organismo, unidad_compradora, tipo_compra,
                metodo, estado, titulo, proveedor, rut_proveedor,
                monto, moneda, monto_uyu_est, url_oficial
            ) VALUES ('ocds-seed', 2026, '2026-10-01', 'OSE', 'OSE', 'Compra Directa',
                      'direct', 'adjudicada', 'Materiales', 'TEST SA', '211337530015',
                      10000, 'UYU', 10000, 'https://comprasestatales.gub.uy/1')
            """
        )
        conn.commit()
    finally:
        conn.close()


def test_seed_metadata_and_select_due(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "seed.db"
    monkeypatch.setenv("URUGUAY_CLARO_SYNC_LOCK", str(tmp_path / "sync.lock"))
    _create_seed_db(db_path)

    seeded = seed_metadata(db_path=db_path)
    assert seeded["status"] == "ok"
    assert cast("int", seeded["seeded"]) == 12

    # Second seed is idempotent
    assert seed_metadata(db_path=db_path)["seeded"] == 0

    conn = get_conn(readonly=True, db_path=db_path)
    try:
        due_daily = select_due_sources(conn, tier="daily")
        assert "compras" in due_daily
        assert "salud" not in due_daily
        due_auto = select_due_sources(conn, mode="auto")
        assert "compras" not in due_auto
        assert "salud" in due_auto
        due_force = select_due_sources(conn, sources=["compras", "jutep"], force=True)
        assert due_force == ["compras", "jutep"]
        with pytest.raises(ValueError, match="desconocida"):
            select_due_sources(conn, sources=["no_existe"])
    finally:
        conn.close()


def test_updater_runs_resolver_before_swap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "live.db"
    monkeypatch.setenv("URUGUAY_CLARO_SYNC_LOCK", str(tmp_path / "sync.lock"))
    _create_seed_db(db_path)

    def _fake_compras(conn: sqlite3.Connection) -> int:
        conn.execute(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw, uc_raw,
                tipo_compra, metodo, estado, titulo,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo,
                proveedor_id_masked, proveedor_ci_hash,
                moneda, monto, monto_source, is_amount_anomaly, anomaly_reason, url_oficial
            ) VALUES ('ocds-u1', 0, 2026, '2026-10-01', '', 'OSE', 'OSE', 'Compra Directa',
                      'direct', 'adjudicada', 'Materiales', 'TEST SA', '211337530015', 'RUT_UY',
                      '211337530015', '', 'UYU', 10000, 'award_value', 0, '',
                      'https://comprasestatales.gub.uy/1')
            """
        )
        conn.commit()
        return 1

    res = run_sync(
        sources=["compras"],
        force=True,
        db_path=db_path,
        source_overrides={"compras": _fake_compras},
    )
    assert res["status"] == "ok"

    c_chk = get_conn(readonly=True, db_path=db_path)
    try:
        ent_cnt = c_chk.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
        assert int(cast("int", ent_cnt)) > 20
        sm = c_chk.execute(
            "SELECT status FROM sync_metadata WHERE source='entity_resolver'"
        ).fetchone()
        assert sm is not None
        assert str(sm["status"]) == "ok"
    finally:
        c_chk.close()


def test_updater_rollbacks_failed_and_dropped_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "rb.db"
    monkeypatch.setenv("URUGUAY_CLARO_SYNC_LOCK", str(tmp_path / "sync.lock"))
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.executemany(
            """
            INSERT INTO compras_estatales(
                ocid, anio, fecha, organismo, titulo, moneda, monto, url_oficial
            ) VALUES (?, 2026, '2026-10-01', 'OSE', 'Item', 'UYU', 100, 'https://a')
            """,
            [(f"o-{i}",) for i in range(10)],
        )
        conn.commit()
    finally:
        conn.close()

    def _drop_rows(c: sqlite3.Connection) -> int:
        c.execute("DELETE FROM compras_estatales;")
        c.execute(
            """
            INSERT INTO compras_estatales(
                ocid, anio, fecha, organismo, titulo, moneda, monto, url_oficial
            ) VALUES ('only-one', 2026, '2026-10-01', 'OSE', 'Item', 'UYU', 100, 'https://a')
            """
        )
        c.commit()
        return 1

    res = run_sync(
        sources=["compras"],
        force=True,
        db_path=db_path,
        source_overrides={"compras": _drop_rows},
    )
    assert res["status"] == "failed"
    assert res["updated"] is False

    c_chk = get_conn(readonly=True, db_path=db_path)
    try:
        cnt = int(
            cast("int", c_chk.execute("SELECT COUNT(*) FROM compras_estatales").fetchone()[0])
        )
        assert cnt == 10
        sm = c_chk.execute("SELECT status FROM sync_metadata WHERE source='compras'").fetchone()
        assert str(sm["status"]) == "failed"
    finally:
        c_chk.close()


class _FakeResp:
    def __init__(self, body: bytes) -> None:
        self._buf = io.BytesIO(body)

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def close(self) -> None:
        pass

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def test_gcs_pull_push_and_sha_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src_db = tmp_path / "remote.db"
    _create_seed_db(src_db)
    db_bytes = src_db.read_bytes()
    good_sha = hashlib.sha256(db_bytes).hexdigest()

    monkeypatch.setenv("GCS_ACCESS_TOKEN", "fake-token")
    uploaded: list[str] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 30.0) -> _FakeResp:
        _ = timeout
        if req.get_method() == "POST":
            uploaded.append(req.full_url)
            return _FakeResp(b"{}")
        if "manifest.json" in req.full_url:
            return _FakeResp(json.dumps({"sha256": good_sha, "updated_at": "2026-12-21Z"}).encode())
        return _FakeResp(db_bytes)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    push_res = push_db_to_gcs("test-bucket", "prefix", db_path=src_db, summary={"ok": True})
    assert push_res["pushed"] is True
    assert len(uploaded) == 2

    dest_db = tmp_path / "dest.db"
    pull_ok = pull_db_from_gcs("test-bucket", "prefix", dest_path=dest_db)
    assert pull_ok["updated"] is True
    assert dest_db.exists()

    # Matching SHA skips download
    pull_skip = pull_db_from_gcs("test-bucket", "prefix", dest_path=dest_db)
    assert pull_skip["updated"] is False
    assert pull_skip["status"] == "up_to_date"

    # Mismatched SHA rejected
    def _bad_manifest(req: urllib.request.Request, timeout: float = 30.0) -> _FakeResp:
        _ = timeout
        if "manifest.json" in req.full_url:
            return _FakeResp(json.dumps({"sha256": "deadbeef"}).encode())
        return _FakeResp(db_bytes)

    monkeypatch.setattr(urllib.request, "urlopen", _bad_manifest)
    pull_bad = pull_db_from_gcs("test-bucket", "prefix", dest_path=tmp_path / "bad.db")
    assert pull_bad["updated"] is False
    assert "SHA-256" in str(pull_bad["error"])


def test_updater_cli_help_and_status(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc:
        updater_main(["--help"])
    assert exc.value.code == 0
    assert "--status" in capsys.readouterr().out

    db_path = tmp_path / "cli.db"
    _create_seed_db(db_path)
    monkeypatch.setenv("URUGUAY_CLARO_DB_PATH", str(db_path))
    updater_main(["--status"])
    out = capsys.readouterr().out
    assert "compras" in out
