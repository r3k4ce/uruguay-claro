"""Tests for GET /api/health and FastAPI SPA serving contract."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest

from tests.http_client import ApiClient
from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.main import create_app


def test_health_on_empty_initialized_db(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    conn = get_conn(readonly=False, db_path=db_path)
    init_db(conn)
    conn.close()

    monkeypatch.setenv("URUGUAY_CLARO_DB_PATH", str(db_path))
    monkeypatch.setenv("READONLY_DB", "1")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    client = ApiClient(create_app(frontend_dist=tmp_path / "no-dist"))
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = cast("dict[str, object]", resp.json())
    assert body["status"] == "ok"
    assert body["project"] == "uruguay-claro"
    assert body["db_exists"] is True
    assert body["readonly_db"] is True
    assert body["openrouter_configured"] is False
    counts = cast("dict[str, int]", body["counts"])
    assert counts["entities"] == 0


def test_spa_routes_without_and_with_frontend_dist(tmp_path: Path) -> None:
    no_dist_client = ApiClient(create_app(frontend_dist=tmp_path / "missing"))
    for path in (
        "/",
        "/organismos",
        "/organismo/msp",
        "/proveedores",
        "/proveedor/211337530015",
        "/personas",
        "/persona/ana-perez",
        "/jutep",
    ):
        assert no_dist_client.get(path).status_code == 404

    assert no_dist_client.get("/static/index.html").status_code == 404

    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>Hub React</body></html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")

    dist_client = ApiClient(create_app(frontend_dist=dist_dir))
    for path in ("/", "/organismos", "/organismo/msp", "/proveedores", "/jutep"):
        resp = dist_client.get(path)
        assert resp.status_code == 200
        assert "Hub React" in resp.text
    assert dist_client.get("/assets/app.js").status_code == 200
    assert dist_client.get("/static/index.html").status_code == 404
