"""Tests for connectors.institucionales / fuentes_institucionales."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from email.message import Message
from typing import cast

import pytest

from uruguay_claro_backend.connectors.fuentes_institucionales import (
    ImpoNormRequest,
    fetch_parametros_oficiales_live,
    find_and_read_impo_norm_live,
    search_defensa_consumidor_live,
    search_tcr_live,
    search_uaip_live,
)


class _FakeResp:
    def __init__(self, body: bytes, *, status: int = 200, url: str = "https://www.gub.uy/") -> None:
        self._buf = io.BytesIO(body)
        self.status = status
        self._url = url
        self.headers = Message()
        self.headers["Content-Type"] = "text/html; charset=utf-8"

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def geturl(self) -> str:
        return self._url

    def close(self) -> None:
        pass

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def _route_institucional(url: str) -> _FakeResp:
    if "7fb4c8d9-8db4-41bf-aac0-254368269d24" in url:
        return _FakeResp(
            json.dumps(
                {
                    "success": True,
                    "result": {
                        "records": [
                            {
                                "_id": 10,
                                "producto": "Gasolina Súper 95",
                                "fecha_vigencia": "2026-12-01",
                                "fecha_cierre": "2026-11-30",
                                "total_precio_ex_planta_2": "78,5",
                            }
                        ]
                    },
                }
            ).encode()
        )
    if "c486544e-0fca-4f6f-8403-3ee379a868f4" in url:
        return _FakeResp(
            json.dumps(
                {
                    "success": True,
                    "result": {
                        "records": [
                            {
                                "_id": 5,
                                "Producto": "Gasoil 50S",
                                "Ano": 2026,
                                "Mes": 12,
                                "Valor": "50,2",
                                "Unidad": "$/lt",
                            }
                        ]
                    },
                }
            ).encode()
        )
    if "d2f97ce8-6023-4f2a-92a0-7744a7075e15" in url:
        return _FakeResp(
            json.dumps(
                {
                    "success": True,
                    "result": {
                        "total": 1,
                        "records": [
                            {
                                "Año Informe": "2026",
                                "Nombre Unidad Ejecutora o dependencia u organismo": "MSP",
                                "Reserva": "Total",
                            }
                        ],
                    },
                }
            ).encode()
        )
    if "03e4e104-5a4a-4597-988f-7ba6df749ff8" in url:
        return _FakeResp(
            json.dumps(
                {
                    "success": True,
                    "result": {
                        "total": 1,
                        "records": [
                            {
                                "id.producto": "1",
                                "producto": "Leche",
                                "marca": "Conaprole",
                                "nombre": "Leche 1L",
                            }
                        ],
                    },
                }
            ).encode()
        )
    if "26a1743a-2a63-4712-a220-a5a19879e748" in url:
        return _FakeResp(
            json.dumps({"success": True, "result": {"total": 250, "records": []}}).encode()
        )
    if "unidad-acceso-informacion-publica" in url:
        html = (
            '<a href="/unidad-acceso-informacion-publica/institucional/'
            'normativa/resolucion-10-2026">'
            "Resolución 10/2026 sobre acceso</a>"
        )
        return _FakeResp(html.encode())
    if "ministerio-economia-finanzas/comunicacion/noticias" in url:
        html = (
            "<main>"
            '<a href="/ministerio-economia-finanzas/comunicacion/noticias/alerta-consumidor">'
            "Alerta para consumidores uruguayos</a>"
            "</main>"
        )
        return _FakeResp(html.encode())
    if "tcr.gub.uy" in url:
        html = (
            '<a href="documentos/res_msp_2026.pdf">'
            "Resolución 123/2026 observación Ministerio de Salud Pública</a>"
        )
        return _FakeResp(html.encode())
    if "impo.com.uy/bases/leyes/18381-2008?json=true" in url:
        return _FakeResp(
            json.dumps(
                {
                    "id": "leyes/18381-2008",
                    "tipoNorma": "Ley",
                    "nroNorma": "18381",
                    "anioNorma": "2008",
                    "nombreNorma": "Acceso a la información pública",
                    "articulos": [
                        {
                            "nroArticulo": "1",
                            "tituloArticulo": "Objeto",
                            "textoArticulo": "Promover la transparencia.",
                            "urlArticulo": "/bases/leyes/18381-2008/1",
                        },
                        {
                            "nroArticulo": "2",
                            "tituloArticulo": "Información pública",
                            "textoArticulo": "Toda información estatal.",
                            "urlArticulo": "/bases/leyes/18381-2008/2",
                        },
                    ],
                }
            ).encode("latin-1")
        )
    raise urllib.error.URLError("unrouted")


def test_parametros_uaip_tcr_consumidor_impo(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_urlopen(req: urllib.request.Request, timeout: float = 14.0) -> _FakeResp:
        _ = timeout
        return _route_institucional(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    comb = fetch_parametros_oficiales_live("combustibles")
    comb_data = cast("dict[str, object]", comb["combustibles"])
    assert cast("list[object]", comb_data["ursea_ppi_consumidor"])
    assert cast("list[object]", comb_data["ancap_precios_pe"])

    invalid = fetch_parametros_oficiales_live("otra")
    assert "error" in invalid

    uaip = search_uaip_live(query="acceso", incluir_reservada=True, limit=5)
    assert cast("list[object]", uaip["items"])
    assert uaip["total_reservada"] == 1

    tcr = search_tcr_live(organismo="Ministerio de Salud Pública", limit=5)
    tcr_items = cast("list[dict[str, object]]", tcr["items"])
    assert tcr_items
    assert tcr_items[0]["es_pdf"] is True

    dc = search_defensa_consumidor_live(query="leche", modo="todos", limit=5)
    sipc = cast("dict[str, object]", dc["sipc"])
    assert sipc["total_productos_encontrados"] == 1
    assert sipc["total_establecimientos_sipc"] == 250
    assert cast("list[object]", dc["noticias_mef"])

    norma = find_and_read_impo_norm_live(
        ImpoNormRequest(tipo="ley", nro="18381", anio="2008", articulo="1")
    )
    assert norma["nro_norma"] == "18381"
    arts = cast("list[dict[str, object]]", norma["articulos"])
    assert len(arts) == 2
    assert arts[0]["nro_articulo"] == "1"


def test_tcr_and_impo_error_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail(_req: urllib.request.Request, timeout: float = 12.0) -> _FakeResp:
        _ = timeout
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", _fail)
    tcr = search_tcr_live(organismo="Organismo Inexistente", limit=5)
    assert tcr["items"] == []
    assert "aviso" in tcr

    bad_impo = find_and_read_impo_norm_live(ImpoNormRequest(query=""))
    assert "error" in bad_impo

    def _fake_web_search(_q: str) -> list[dict[str, str]]:
        return [{"url": "https://www.impo.com.uy/bases/leyes/19889-2020"}]

    miss = find_and_read_impo_norm_live(
        ImpoNormRequest(query="LUC"), web_search_fn=_fake_web_search
    )
    assert "error" in miss
