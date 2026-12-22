"""Tests for api.legacy_data and api.legacy_live FastAPI routers."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest
from fastapi import FastAPI

from tests.http_client import ApiClient, ApiResponse
from uruguay_claro_backend.api.legacy_data import router as legacy_data_router
from uruguay_claro_backend.api.legacy_live import router as legacy_live_router
from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.core.db.fts import rebuild_articulos_fts


@pytest.fixture
def router_db_path(tmp_path: Path) -> Path:
    db_path = tmp_path / "legacy_api.db"
    conn = get_conn(readonly=False, db_path=db_path)
    init_db(conn)
    conn.execute(
        """
        INSERT INTO normas (
            id, tipo, slug, tipo_norma, nro_norma, anio_norma, nombre_norma,
            url_oficial, url_json, articulos_count
        )
        VALUES (
            'leyes/18381-2008', 'leyes', 'leyes/18381-2008', 'Ley', '18381', 2008,
            'Acceso a la información pública',
            'https://www.impo.com.uy/bases/leyes/18381-2008',
            'https://www.impo.com.uy/bases/leyes/18381-2008?json=true', 1
        )
        """
    )
    conn.execute(
        """
        INSERT INTO articulos (
            norma_id, nro_articulo, titulo_articulo, texto_articulo, url_articulo
        )
        VALUES (
            'leyes/18381-2008', '1', 'Objeto', 'Promover la transparencia administrativa.',
            'https://www.impo.com.uy/bases/leyes/18381-2008/1'
        )
        """
    )
    conn.commit()
    rebuild_articulos_fts(conn)
    conn.close()
    return db_path


@pytest.fixture
def client(router_db_path: Path) -> Iterator[ApiClient]:
    app = FastAPI()
    app.include_router(legacy_data_router)
    app.include_router(legacy_live_router)

    def _open_conn(*_a: object, **_kw: object) -> sqlite3.Connection:
        return get_conn(readonly=True, db_path=router_db_path)

    with (
        patch("uruguay_claro_backend.api.legacy_data.get_conn", side_effect=_open_conn),
        patch("uruguay_claro_backend.api.legacy_live.get_conn", side_effect=_open_conn),
    ):
        yield ApiClient(app)


def _json_dict(res: ApiResponse) -> dict[str, object]:
    data = res.json()
    assert isinstance(data, dict)
    return cast("dict[str, object]", data)


def test_legacy_data_endpoints(client: ApiClient) -> None:
    normas = client.get("/api/normas")
    assert normas.status_code == 200
    assert len(cast("list[object]", _json_dict(normas)["normas"])) == 1

    buscar = client.get("/api/normas/buscar?q=transparencia&mode=lexical")
    assert buscar.status_code == 200
    assert cast("int", _json_dict(buscar)["total"]) >= 1

    det = client.get("/api/normas/detalle?id=leyes/18381-2008")
    assert det.status_code == 200
    assert len(cast("list[object]", _json_dict(det)["articulos"])) == 1

    missing = client.get("/api/normas/detalle?id=leyes/99999-2099")
    assert missing.status_code == 404

    pres = client.get("/api/presupuesto/resumen?anio=2026")
    assert pres.status_code == 200
    assert _json_dict(pres)["anio"] == 2026

    p_bus = client.get("/api/presupuesto/buscar?q=Salud&anio=2026")
    assert p_bus.status_code == 200

    parl = client.get("/api/parlamento/resumen")
    assert parl.status_code == 200
    assert "counts" in _json_dict(parl)

    ped = client.get("/api/parlamento/pedidos?q=hospital")
    assert ped.status_code == 200

    dip = client.get("/api/parlamento/diputados?q=gomez")
    assert dip.status_code == 200

    salud = client.get("/api/salud/prestadores?limit=10")
    assert salud.status_code == 200
    assert "prestadores" in _json_dict(salud)

    jutep = client.get("/api/jutep?q=demo")
    assert jutep.status_code == 200

    fresh = client.get("/api/freshness")
    assert fresh.status_code == 200
    assert "sincronizadas" in _json_dict(fresh)


def test_legacy_live_endpoints_and_safety(client: ApiClient) -> None:
    # SSRF rejection on /api/documento/pdf
    bad_pdf = client.get("/api/documento/pdf?url=https://evil.example.com/secret.pdf")
    assert bad_pdf.status_code == 400

    # Valid /api/documento/pdf streaming with mocked official PDF bytes
    with patch(
        "uruguay_claro_backend.api.legacy_live.fetch_official_pdf_bytes",
        return_value=(b"%PDF-1.4\nhello", ""),
    ):
        ok_pdf = client.get("/api/documento/pdf?url=https://www.gub.uy/doc.pdf")
    assert ok_pdf.status_code == 200
    assert ok_pdf.headers["content-type"] == "application/pdf"

    # Fetch error -> 502 and non-PDF -> 415
    with patch(
        "uruguay_claro_backend.api.legacy_live.fetch_official_pdf_bytes",
        return_value=(b"", "timeout"),
    ):
        assert client.get("/api/documento/pdf?url=https://www.gub.uy/doc.pdf").status_code == 502

    with patch(
        "uruguay_claro_backend.api.legacy_live.fetch_official_pdf_bytes",
        return_value=(b"<html>not a pdf</html>", ""),
    ):
        assert client.get("/api/documento/pdf?url=https://www.gub.uy/doc.pdf").status_code == 415

    # C.I. privacy block on /api/rupe
    with patch(
        "uruguay_claro_backend.api.legacy_live.search_rupe_live",
        return_value={"blocked_privacy": True, "proveedores": []},
    ):
        rupe_ci = client.get("/api/rupe?q=4.123.456-7")
    assert rupe_ci.status_code == 200
    assert _json_dict(rupe_ci)["blocked_privacy"] is True

    # Calculator & Escritos POST
    calc = client.post("/api/calcular", json={"tipo": "edad_jubilatoria", "anio_nacimiento": 1990})
    assert calc.status_code == 200
    assert _json_dict(calc)["edad_minima_comun"] == 65

    bad_calc = client.post("/api/calcular", json={"tipo": "no_existe"})
    assert bad_calc.status_code == 400

    esc = client.post(
        "/api/escritos/generar",
        json={"tipo": "acceso_informacion", "organismo_o_empresa": "MSP"},
    )
    assert esc.status_code == 200
    assert "Ley N° 18.381" in str(_json_dict(esc)["texto_escrito"])

    # Mocked live GET endpoints
    with (
        patch(
            "uruguay_claro_backend.api.legacy_live.fetch_parametros_oficiales_live",
            return_value={"categoria": "todos"},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.fetch_macro_indicators",
            return_value={"ine": {}},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_ckan_live",
            return_value=([], 0, "indice_local"),
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.query_ckan_resource_live",
            return_value={"modo": "datastore", "filas": []},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_parlamento_proyectos_live",
            return_value=[],
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_parlamento_leyes_promulgadas_live",
            return_value=[],
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_parlamento_llamados_live",
            return_value=[],
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_parlamento_pedidos_live",
            return_value=[],
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_uruguay_concursa_live",
            return_value={"llamados": []},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.get_uruguay_concursa_detail",
            return_value={"llamado": {"id": "1"}},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.fetch_diario_oficial_live",
            return_value={"items": []},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_consejos_salarios_live",
            return_value={"grupos_encontrados": []},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_defensa_consumidor_live",
            return_value={"sipc": {}},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_uaip_live",
            return_value={"items": []},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_tcr_live",
            return_value={"items": []},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.read_jutep_pdf_live",
            return_value={"url_pdf": "https://www.gub.uy/j.pdf", "texto": "ok", "paginas": 1},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.search_bjn_live",
            return_value={"total": 0, "items": []},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.find_and_read_impo_norm_live",
            return_value={"nro_norma": "18381"},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.read_official_document_live",
            return_value={"texto": "ok"},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.read_official_page_view",
            return_value={"titulo": "ok"},
        ),
        patch(
            "uruguay_claro_backend.api.legacy_live.fetch_inumet_alertas_live",
            return_value={"activo": False},
        ),
    ):
        assert client.get("/api/parametros").status_code == 200
        assert client.get("/api/economia").status_code == 200
        assert client.get("/api/catalogo/buscar?q=arce").status_code == 200
        assert client.get("/api/catalogo/recurso?resource_id=rid-1").status_code == 200
        assert client.get("/api/catalogo/recurso").status_code == 400
        assert client.get("/api/parlamento/proyectos").status_code == 200
        assert client.get("/api/semana?refresh=true").status_code == 200
        assert client.get("/api/concursos").status_code == 200
        assert client.get("/api/concursos/99").status_code == 200
        assert client.get("/api/mtss/consejos").status_code == 200
        assert client.get("/api/consumidor").status_code == 200
        assert client.get("/api/consumidor/establecimientos").status_code == 200
        assert client.get("/api/uaip").status_code == 200
        assert client.get("/api/tcr").status_code == 200
        assert (
            client.post("/api/jutep/leer", json={"url_pdf": "https://www.gub.uy/j.pdf"}).status_code
            == 200
        )
        assert client.get("/api/jurisprudencia").status_code == 200
        assert client.get("/api/impo/vivo?nro=18381&anio=2008").status_code == 200
        assert (
            client.post("/api/documento/leer", json={"url": "https://www.gub.uy/d.pdf"}).status_code
            == 200
        )
        assert client.get("/api/documento/vista?url=https://www.gub.uy/p").status_code == 200
        assert client.get("/api/servicios?categoria=clima").status_code == 200
        assert client.get("/api/servicios?categoria=invalida").status_code == 400
