"""Tests for all 12 /api/hub/* FastAPI endpoints and Ley 18.331 privacy enforcement."""

from __future__ import annotations

from pathlib import Path
from typing import cast
from unittest import mock

import pytest

from tests.http_client import ApiClient
from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.hub.resolver import resolve_entities
from uruguay_claro_backend.main import create_app


def _seed_api_db(db_path: Path) -> None:
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.execute(
            """
            INSERT INTO presupuesto_gastos(
                institucion_cod, inst_desc, clasificacion_inciso,
                unidad_ejecutora, ue_desc, monto_2026
            ) VALUES ('12', 'Ministerio de Salud Pública', 'Administración Central',
                      '001', 'Dirección General de Secretaría', 1000000)
            """
        )
        conn.execute(
            """
            INSERT INTO rupe_proveedores(
                id_raw, id_tipo, rut_12, id_masked, denominacion, departamento, estado, url_fuente
            ) VALUES ('211337530015', 'RUT_UY', '211337530015', '211337530015',
                      'ACME SA', 'Montevideo', 'ACTIVO', 'https://catalogodatos.gub.uy/')
            """
        )
        conn.execute(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw,
                tipo_compra, proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo,
                proveedor_id_masked, moneda, monto, is_amount_anomaly, url_oficial
            ) VALUES ('oc-api-1', 0, 2025, '2025-06-02', '12-001', 'MSP',
                      'Compra Directa', 'ACME SA', '211337530015', 'RUT_UY',
                      '211337530015', 'UYU', 100000.0, 0, 'https://comprasestatales.gub.uy/1')
            """
        )
        conn.execute(
            """
            INSERT INTO parlamento_diputados(
                nombre, genero, edad, partido, departamento, url_fuente
            ) VALUES ('PEREZ, ANA', 'F', 40, 'Partido Nacional', 'Montevideo', 'https://p.test')
            """
        )
        conn.execute(
            """
            INSERT INTO jutep_omisos(
                tipo_lista, nombre, apellido, organismo_o_partido, anio,
                ci_masked, ci_hash, url_fuente
            ) VALUES ('funcionario_omiso', 'JUAN OMISO', 'OMISO', 'MSP', '2025',
                      '***1234-5', 'hidden-hash', 'https://j.test')
            """
        )
        conn.commit()
        resolve_entities(conn)
    finally:
        conn.close()


def _as_dict(val: object) -> dict[str, object]:
    return cast("dict[str, object]", val)


def test_hub_api_endpoints_and_privacy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_path = tmp_path / "api.db"
    _seed_api_db(db_path)
    monkeypatch.setenv("URUGUAY_CLARO_DB_PATH", str(db_path))
    monkeypatch.setenv("READONLY_DB", "1")
    client = ApiClient(create_app(frontend_dist=tmp_path / "no-dist"))

    assert client.get("/api/hub/overview?anio=2025").status_code == 200
    routed = _as_dict(client.get("/api/hub/route?q=compras+del+MSP+2025").json())
    routes = cast("list[dict[str, str]]", routed["routes"])
    assert routes[0]["url"] == "/organismo/ministerio-de-salud-publica?anio=2025"

    assert client.get("/api/hub/search?q=MSP").status_code == 200
    orgs = _as_dict(client.get("/api/hub/organismos?include_ues=true&sort=nombre").json())
    assert cast("int", orgs["total"]) >= 1
    assert client.get("/api/hub/organismo/ministerio-de-salud-publica").status_code == 200
    assert client.get("/api/hub/organismo/no-existe").status_code == 404

    with mock.patch(
        "uruguay_claro_backend.api.hub.search_tcr_live",
        return_value={
            "items": [{"titulo": "Resolución TCR 1/2026", "url": "https://www.tcr.gub.uy/1.pdf"}],
            "necesita_complemento_web": False,
        },
    ):
        tcr = client.get("/api/hub/organismo/ministerio-de-salud-publica/tcr")
    assert tcr.status_code == 200
    tcr_body = _as_dict(tcr.json())
    assert tcr_body["disponible"] is True
    assert len(cast("list[object]", tcr_body["items"])) == 1

    with mock.patch(
        "uruguay_claro_backend.api.hub.search_tcr_live",
        side_effect=OSError("tcr timeout"),
    ):
        tcr_err = client.get("/api/hub/organismo/ministerio-de-salud-publica/tcr")
    assert tcr_err.status_code == 200
    tcr_err_body = _as_dict(tcr_err.json())
    assert tcr_err_body["disponible"] is False
    assert tcr_err_body["items"] == []
    assert "motivo_brecha" in tcr_err_body
    assert client.get("/api/hub/organismo/no-existe/tcr").status_code == 404

    provs = _as_dict(client.get("/api/hub/proveedores?moneda=UYU&anio=2025").json())
    assert provs["total"] == 1
    assert client.get("/api/hub/proveedor/211337530015").status_code == 200
    assert client.get("/api/hub/proveedor/999999999999").status_code == 404
    ci_block = client.get("/api/hub/proveedor/41234567")
    assert ci_block.status_code == 400
    assert "18.331" in str(_as_dict(ci_block.json())["detail"])

    personas = _as_dict(client.get("/api/hub/personas?camara=diputados").json())
    assert personas["total"] == 1
    items = cast("list[dict[str, object]]", personas["items"])
    slug = str(items[0]["slug"])
    assert client.get(f"/api/hub/persona/{slug}").status_code == 200
    assert client.get("/api/hub/persona/no-existe").status_code == 404

    jutep = _as_dict(client.get("/api/hub/jutep?tab=omisos&q=Omiso").json())
    assert jutep["total"] == 1
    assert "hidden-hash" not in str(jutep)


def test_hub_pdf_resumir_endpoint(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_path = tmp_path / "pdf.db"
    monkeypatch.setenv("URUGUAY_CLARO_DB_PATH", str(db_path))
    client = ApiClient(create_app(frontend_dist=tmp_path / "no-dist"))

    bad = client.post("/api/hub/pdf/resumir", json={"url_pdf": "https://evil.example.com/a.pdf"})
    assert bad.status_code == 400

    with mock.patch(
        "uruguay_claro_backend.api.hub.summarize_official_pdf",
        return_value={"modo": "extracto_sin_ia", "resumen": "", "paginas": 2},
    ):
        ok = client.post(
            "/api/hub/pdf/resumir",
            json={"url_pdf": "https://www.gub.uy/doc.pdf", "titulo": "Demo"},
        )
    assert ok.status_code == 200
    assert _as_dict(ok.json())["modo"] == "extracto_sin_ia"
