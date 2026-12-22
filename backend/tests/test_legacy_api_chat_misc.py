"""Tests for api.chat, api.misc, and full create_app() route mounting."""

from __future__ import annotations

import io
import sqlite3
import time
from collections.abc import Iterator
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute

from tests.http_client import ApiClient, ApiResponse
from uruguay_claro_backend.api import misc as misc_mod
from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.main import create_app


class _FakeWavResp:
    def __init__(self, body: bytes) -> None:
        self._buf = io.BytesIO(body)

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def __enter__(self) -> _FakeWavResp:
        return self

    def __exit__(self, *_args: object) -> None:
        pass


def _json_dict(res: ApiResponse) -> dict[str, object]:
    data = res.json()
    assert isinstance(data, dict)
    return cast("dict[str, object]", data)


@pytest.fixture
def full_client(tmp_path: Path) -> Iterator[ApiClient]:
    db_path = tmp_path / "full_app.db"
    conn = get_conn(readonly=False, db_path=db_path)
    init_db(conn)
    conn.execute(
        """
        INSERT INTO compras_estatales (
            ocid, fecha, organismo, tipo_compra, proveedor, rut_proveedor, moneda, monto, titulo
        ) VALUES (
            'c1', '2026-04-01', 'MSP', 'Compra Directa', 'Alfa', '211337530015', 'UYU', 100.0,
            'Ambulancias hospital'
        )
        """
    )
    conn.execute(
        """
        INSERT INTO parlamento_pedidos (organismo, fecha, autores, tema, estado, url_fuente)
        VALUES (
            'MSP', '2026-04-02', 'Dip. Uno', 'Ambulancias', 'PENDIENTE',
            'https://parlamento.gub.uy/1'
        )
        """
    )
    conn.commit()
    conn.close()

    def _open_conn(*_a: object, **_kw: object) -> sqlite3.Connection:
        return get_conn(readonly=True, db_path=db_path)

    with patch("uruguay_claro_backend.api.misc.get_conn", side_effect=_open_conn):
        yield ApiClient(create_app())


def _collect_api_routes(app: FastAPI) -> list[APIRoute]:
    collected: list[APIRoute] = []
    for route in app.routes:
        if isinstance(route, APIRoute):
            collected.append(route)
            continue
        orig = getattr(route, "original_router", None)
        sub_routes = getattr(orig, "routes", None)
        if isinstance(sub_routes, list):
            collected.extend(
                sub for sub in cast("list[object]", sub_routes) if isinstance(sub, APIRoute)
            )
    return collected


def test_create_app_has_zero_route_collisions() -> None:
    app = create_app()
    seen: set[tuple[str, str]] = set()
    collisions: list[tuple[str, str]] = []
    for route in _collect_api_routes(app):
        for method in route.methods or set():
            key = (method, route.path)
            if key in seen:
                collisions.append(key)
            seen.add(key)
    assert collisions == []
    assert len(seen) == 83
    assert ("GET", "/api/hub/overview") in seen
    assert ("GET", "/api/health") in seen
    assert ("POST", "/api/chat") in seen
    assert ("POST", "/api/tts") in seen
    assert ("POST", "/api/admin/sync") in seen
    assert ("GET", "/herramientas") in seen
    assert ("GET", "/asistente") in seen
    assert ("GET", "/calculadoras") in seen
    assert ("GET", "/fuentes") in seen
    assert ("GET", "/favicon.svg") in seen
    assert ("GET", "/manifest.json") in seen


def test_chat_sync_stream_and_jobs(full_client: ApiClient) -> None:
    fake_done: dict[str, object] = {
        "answer": "Respuesta demo",
        "citations": [],
        "steps": [],
        "round_notes": [],
        "widgets": [],
        "depth_used": "rapido",
        "followups": [],
        "tools_used": [],
        "model": "test",
        "mode": "simple",
        "scope": "all",
        "elapsed_ms": 5,
    }
    with (
        patch("uruguay_claro_backend.api.chat.run_rag_chat", return_value=fake_done),
        patch(
            "uruguay_claro_backend.api.chat.stream_rag_chat",
            return_value=iter(
                [{"type": "delta", "content": "Hola"}, {"type": "done", **fake_done}]
            ),
        ),
    ):
        sync_res = full_client.post("/api/chat", json={"message": "hola"})
        assert sync_res.status_code == 200
        assert _json_dict(sync_res)["answer"] == "Respuesta demo"

        sse = full_client.post("/api/chat/stream", json={"message": "hola"})
        assert sse.status_code == 200
        assert "text/event-stream" in sse.headers["content-type"]
        assert "data: " in sse.text

        job_res = full_client.post("/api/chat/jobs", json={"message": "hola"})
        assert job_res.status_code == 200
        job_id = str(_json_dict(job_res)["job_id"])
        time.sleep(0.05)
        polled = full_client.get(f"/api/chat/jobs/{job_id}?cursor=0")
        assert polled.status_code == 200
        assert _json_dict(polled)["done"] is True
        assert full_client.post(f"/api/chat/jobs/{job_id}/cancel").status_code == 200

    assert full_client.get("/api/chat/jobs/no-existe").status_code == 404
    assert _json_dict(full_client.post("/api/chat/jobs/no-existe/cancel"))["status"] == "missing"

    with patch("uruguay_claro_backend.api.chat.run_rag_chat", side_effect=RuntimeError("boom")):
        assert full_client.post("/api/chat", json={"message": "hola"}).status_code == 502


def test_tts_topics_and_admin_sync(full_client: ApiClient) -> None:
    misc_mod.clear_tts_cache()
    with patch.dict("os.environ", {"OPENROUTER_API_KEY": ""}, clear=False):
        assert full_client.post("/api/tts", json={"text": "Hola"}).status_code == 503

    with patch.dict("os.environ", {"OPENROUTER_API_KEY": "k"}, clear=False):
        assert full_client.post("/api/tts", json={"text": "```code```"}).status_code == 400
        wav = b"RIFF" + b"\x00" * 60
        with patch("urllib.request.urlopen", return_value=_FakeWavResp(wav)):
            r1 = full_client.post("/api/tts", json={"text": "Hola **Uruguay** [1] $U 100"})
            r2 = full_client.post("/api/tts", json={"text": "Hola **Uruguay** [1] $U 100"})
        assert r1.status_code == 200
        assert r1.headers["x-audio-cache"] == "miss"
        assert r2.status_code == 200
        assert r2.headers["x-audio-cache"] == "hit"

    with patch(
        "uruguay_claro_backend.api.misc.esta_semana",
        return_value={
            "actualizado_en": "2026-04-02T00:00:00Z",
            "leyes": [
                {
                    "titulo": "Ley de ambulancias",
                    "fecha": "2026-04-01",
                    "url": "https://impo.com.uy/1",
                }
            ],
            "llamados": [],
            "pedidos": [],
            "concursos": [],
            "compras": [],
            "diario_oficial": {"items": []},
        },
    ):
        temas = full_client.post("/api/temas/novedades", json={"topics": ["ambulancias"]})
        assert temas.status_code == 200
        temas_list = cast("list[dict[str, object]]", _json_dict(temas)["temas"])
        assert cast("int", temas_list[0]["total"]) >= 1
        empty_t = full_client.post("/api/temas/novedades", json={"topics": []})
        assert _json_dict(empty_t)["temas"] == []

    # Admin sync auth enforcement
    with patch.dict(
        "os.environ",
        {"SYNC_ADMIN_TOKEN": "secret-123", "ADMIN_SYNC_TOKEN": ""},
        clear=False,
    ):
        assert full_client.post("/api/admin/sync").status_code == 403
        assert (
            full_client.post("/api/admin/sync", headers={"X-Sync-Token": "wrong"}).status_code
            == 403
        )
        with patch("uruguay_claro_backend.api.misc.run_sync", return_value={"status": "ok"}):
            ok = full_client.post(
                "/api/admin/sync?tier=auto", headers={"X-Sync-Token": "secret-123"}
            )
        assert ok.status_code == 200
        assert _json_dict(ok)["status"] == "started"
