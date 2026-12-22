"""Tests for domain.mapa_estado, IMPO alias reconnection, and MTSS connector."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from email.message import Message
from typing import cast
from unittest.mock import patch

import pytest

from uruguay_claro_backend.connectors.fuentes_institucionales import (
    ImpoNormRequest,
    find_and_read_impo_norm_live,
    search_consejos_salarios_live,
)
from uruguay_claro_backend.connectors.institucionales.common import CACHE
from uruguay_claro_backend.domain.mapa_estado import (
    CURATED_IMPO_ALIASES,
    MAPA_COMPETENCIAS_UY,
    MECANISMOS_POLITICOS_UY,
    UY_LEGAL_SYNONYMS,
    expand_legal_synonyms,
    lookup_mapa_estado,
    lookup_mecanismo_politico,
    resolve_impo_alias,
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


def test_mapa_estado_catalogs_and_lookups() -> None:
    assert len(UY_LEGAL_SYNONYMS) > 20
    assert len(CURATED_IMPO_ALIASES) > 20
    assert len(MAPA_COMPETENCIAS_UY) > 10
    assert len(MECANISMOS_POLITICOS_UY) > 3

    syns = expand_legal_synonyms("me despidieron sin motivo", max_additions=4)
    assert isinstance(syns, list)
    assert expand_legal_synonyms("", max_additions=4) == []
    assert expand_legal_synonyms("despido", max_additions=0) == []

    luc = resolve_impo_alias("LUC")
    assert luc is not None
    assert luc[1] == "19889"
    assert resolve_impo_alias("") is None

    empty = lookup_mapa_estado("")
    assert empty["competencias"] == []
    assert empty["norma_impo_sugerida"] is None

    res = lookup_mapa_estado("despido trabajo salario", limit=3)
    assert cast("list[object]", res["competencias"])
    assert cast("list[str]", res["herramientas_sugeridas"])

    res_tcr = lookup_mapa_estado("gasto observado tribunal de cuentas tcr reiteracion", limit=3)
    mecs = cast("list[dict[str, object]]", res_tcr["mecanismos_politicos"])
    assert mecs
    assert lookup_mecanismo_politico("", limit=3) == []


def test_consumidor_impo_resolves_colloquial_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    CACHE.clear()

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 15.0) -> _FakeResp:
        _ = timeout
        if "impo.com.uy/bases/leyes/18381-2008?json=true" in req.full_url:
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
                                "nroArticulo": "15",
                                "tituloArticulo": "Plazo",
                                "textoArticulo": "Veinte días hábiles.",
                                "urlArticulo": "/bases/leyes/18381-2008/15",
                            }
                        ],
                    }
                ).encode("latin-1")
            )
        raise urllib.error.URLError("unexpected")

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    web_called = False

    def _web_search(_q: str) -> list[dict[str, str]]:
        nonlocal web_called
        web_called = True
        return []

    norma = find_and_read_impo_norm_live(
        ImpoNormRequest(query="ley de acceso a la informacion publica", articulo="15"),
        web_search_fn=_web_search,
    )
    assert norma["nro_norma"] == "18381"
    assert web_called is False


def test_search_consejos_salarios_live_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    CACHE.clear()
    catalog_html = (
        '<a href="/ministerio-trabajo-seguridad-social/tematica/10-comercio">'
        "10 Comercio en general</a>"
        '<a href="/ministerio-trabajo-seguridad-social/tematica/15-salud">'
        "15 Servicios de salud</a>"
    )
    detail_html = (
        "<main>"
        '<a href="/ministerio-trabajo-seguridad-social/tematica/10-1-tiendas">1 Tiendas</a>'
        '<a href="/sites/default/files/acta_ajuste_2026.pdf">Acta de ajuste salarial 2026</a>'
        '<a href="#top">Subir</a>'
        "</main>"
    )

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 12.0) -> _FakeResp:
        _ = timeout
        if "grupos-industria-comercio-actividades-general" in req.full_url:
            return _FakeResp(catalog_html.encode("utf-8"))
        return _FakeResp(detail_html.encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    by_alias = search_consejos_salarios_live("supermercado", limit=5)
    found = cast("list[dict[str, object]]", by_alias["grupos_encontrados"])
    assert any(g["grupo"] == 10 for g in found)
    details = cast("list[dict[str, object]]", by_alias["detalle_grupos"])
    assert details
    assert cast("list[object]", details[0]["documentos"])
    assert cast("list[object]", details[0]["subgrupos"])

    by_num = search_consejos_salarios_live("grupo 15", limit=3)
    assert by_num["grupo_solicitado"] == 15
    assert cast("list[dict[str, object]]", by_num["grupos_encontrados"])[0]["grupo"] == 15

    by_explicit = search_consejos_salarios_live("", grupo=21, limit=3)
    assert by_explicit["grupo_solicitado"] == 21
    assert cast("list[dict[str, object]]", by_explicit["grupos_encontrados"])[0]["grupo"] == 21

    all_res = search_consejos_salarios_live("", limit=25)
    assert cast("int", all_res["total_grupos_catalogo"]) >= 6

    CACHE.clear()
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
        err_res = search_consejos_salarios_live("domestica", limit=3)
    assert "aviso" in err_res
    assert cast("list[object]", err_res["grupos_encontrados"])
