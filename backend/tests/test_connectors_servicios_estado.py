"""Tests for connectors.fuentes_servicios and connectors.fuentes_estado."""

from __future__ import annotations

import io
import json
import sqlite3
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from typing import cast

import pytest

from uruguay_claro_backend.connectors.fuentes_estado import (
    fetch_arce_rss_live,
    fetch_diario_oficial_live,
    get_uruguay_concursa_detail,
    read_jutep_pdf_live,
    search_bjn_live,
    search_uruguay_concursa_live,
)
from uruguay_claro_backend.connectors.fuentes_servicios import (
    RupeSearchParams,
    fetch_inumet_alertas_live,
    fetch_tarifas_publicas_live,
    search_centros_anep_live,
    search_cobertura_salud_live,
    search_rupe_live,
    search_seguridad_mi_live,
)
from uruguay_claro_backend.core.db import get_conn, init_db


class _FakeResp:
    def __init__(
        self,
        body: bytes,
        *,
        url: str = "https://www.gub.uy/",
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._buf = io.BytesIO(body)
        self._url = url
        self.status = status
        self.headers = Message()
        for k, v in (headers or {}).items():
            self.headers[k] = v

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


def _make_rupe_db(tmp_path: Path) -> sqlite3.Connection:
    conn = get_conn(readonly=False, db_path=tmp_path / "rupe.db")
    init_db(conn)
    conn.executemany(
        """
        INSERT INTO compras_adjudicaciones (
            ocid, proveedor_id_raw, moneda, monto, is_amount_anomaly
        ) VALUES (?, ?, ?, ?, ?)
        """,
        [
            ("o1", "211337530015", "UYU", 1000.0, 0),
            ("o2", "211337530015", "USD", 250.0, 0),
            ("o3", "211337530015", "UYU", 999999999.0, 1),
        ],
    )
    conn.commit()
    return conn


def test_rupe_live_privacy_and_cross_ref(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blocked = search_rupe_live(RupeSearchParams(query="4.123.456-7"))
    assert blocked["blocked_privacy"] is True
    assert blocked["proveedores"] == []

    def _fake_urlopen(
        req: urllib.request.Request,
        timeout: float = 14.0,
        *,
        context: object = None,
    ) -> _FakeResp:
        _ = timeout, context
        if "package_show" in req.full_url:
            body = {
                "result": {
                    "resources": [
                        {
                            "id": "rid-123",
                            "name": "RUPE Nov 2026",
                            "format": "CSV",
                            "datastore_active": True,
                        }
                    ]
                }
            }
            return _FakeResp(json.dumps(body).encode("utf-8"))
        body = {
            "result": {
                "total": 2,
                "records": [
                    {
                        "identificacion_prov": "211337530015",
                        "denominacion_social_prov": "Empresa Demo SA",
                        "pais_prov": "Uruguay",
                        "departamento_prov": "Montevideo",
                        "estado_prov": "ACTIVO",
                    },
                    {
                        "identificacion_prov": "41234567",
                        "denominacion_social_prov": "Persona Física",
                        "pais_prov": "Uruguay",
                        "departamento_prov": "Canelones",
                        "estado_prov": "ACTIVO",
                    },
                ],
            }
        }
        return _FakeResp(json.dumps(body).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    conn = _make_rupe_db(tmp_path)
    try:
        res = search_rupe_live(RupeSearchParams(query="Demo", conn=conn))
    finally:
        conn.close()

    assert res["total_coincidentes"] == 2
    provs = cast("list[dict[str, object]]", res["proveedores"])
    assert provs[0]["compras_2026_count"] == 2
    assert provs[0]["totales_por_moneda"] == {"UYU": 1000.0, "USD": 250.0}
    assert provs[0]["anomalias_excluidas_count"] == 1
    assert str(provs[1]["rut_o_id"]).startswith("***")


def test_servicios_tarifas_salud_anep_seguridad_inumet(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fake_urlopen(
        req: urllib.request.Request,
        timeout: float = 14.0,
        *,
        context: object = None,
    ) -> _FakeResp:
        _ = timeout, context
        url = req.full_url
        if "formulario-terapeutico-medicamentos" in url:
            html = (
                '<a href="/ministerio-salud-publica/institucional/normativa/ordenanza-ftm-2026">'
                "Ordenanza FTM actualización 2026</a>"
            )
            return _FakeResp(html.encode("utf-8"))
        if "inumet.gub.uy" in url:
            js = (
                'var alerta = {"titulo": "Advertencia amarilla",'
                ' "descripcion": "Vientos fuertes", "pathPdf": "/riesgo/pdf/a.pdf"};'
            )
            return _FakeResp(js.encode("utf-8"))
        if "datastore_search_sql" in url:
            return _FakeResp(
                json.dumps({"result": {"records": [{"anio": "2025", "cantidad": 12}]}}).encode(
                    "utf-8"
                )
            )
        return _FakeResp(
            json.dumps(
                {
                    "result": {
                        "total": 1,
                        "records": [
                            {
                                "Prestacion": "Consulta",
                                "Sinonimo 1": "Medicina General",
                                "nombre": "Liceo Nro 1",
                                "depto": "MONTEVIDEO",
                                "ANO": "2025",
                                "DEPARTAMENTO": "MONTEVIDEO",
                            }
                        ],
                    }
                }
            ).encode("utf-8")
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    tarifas = fetch_tarifas_publicas_live()
    assert len(cast("list[object]", tarifas["canales_oficiales"])) >= 4

    salud = search_cobertura_salud_live("medicina", limit=5)
    assert salud["total_pias"] == 1
    assert salud["ftm_actualizaciones"]

    anep = search_centros_anep_live(departamento="Montevideo", subsistema="dges", limit=5)
    assert cast("list[object]", anep["centros"])

    seg = search_seguridad_mi_live(departamento="Montevideo", anio=2025, tipo="homicidios")
    assert seg["total_registros"] == 1

    inumet = fetch_inumet_alertas_live()
    assert inumet["activo"] is True
    assert str(inumet["url_pdf"]).endswith("/riesgo/pdf/a.pdf")


def _route_estado_response(url: str) -> _FakeResp:
    routes: list[tuple[str, bytes, str]] = [
        (
            "llamados/find",
            json.dumps(
                {
                    "cntTotal": 1,
                    "ListaLlamados": [
                        {"LlaId": 99, "LlaNum": "1/2026", "CarNom": "Analista", "Inciso": "MEF"}
                    ],
                }
            ).encode("utf-8"),
            url,
        ),
        (
            "llamados/get",
            json.dumps(
                {"ListaLlamados": [{"LlaId": 99, "CarNom": "Analista", "LlaReqExc": "Título"}]}
            ).encode("utf-8"),
            url,
        ),
        (
            "bjn.poderjudicial.gub.uy",
            json.dumps(
                {
                    "hits": {
                        "total": {"value": 1, "relation": "eq"},
                        "hits": [
                            {
                                "_source": {
                                    "numero": "12/2026",
                                    "fecha": 1700000000000,
                                    "sede": "SCJ",
                                    "texto": "Sentencia sobre acceso a la información pública.",
                                    "materias": ["Administrativo"],
                                }
                            }
                        ],
                    }
                }
            ).encode("utf-8"),
            url,
        ),
        (
            "comprasestatales.gub.uy/consultas/rss",
            (
                "<rss><channel><item><title>Licitación Ambulancias</title>"
                "<link>https://www.comprasestatales.gub.uy/1</link>"
                "<description>Compra pública MSP</description></item></channel></rss>"
            ).encode(),
            url,
        ),
    ]
    for marker, body, resp_url in routes:
        if marker in url:
            return _FakeResp(body, url=resp_url)
    if "diariooficial" in url and url.endswith(".pdf"):
        return _FakeResp(b"%PDF-1.4\n" + b"0" * 300, url=url)
    if "diariooficial" in url:
        return _FakeResp(b"ok", url="https://www.impo.com.uy/diariooficial/2026/12/18/")
    if "junta-transparencia-etica-publica" in url:
        return _FakeResp(b"%PDF-1.4\n" + b"0" * 300, url=url)
    raise urllib.error.URLError("unexpected")


def test_concursa_bjn_diario_jutep_rss(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_urlopen(req: urllib.request.Request, timeout: float = 15.0) -> _FakeResp:
        _ = timeout
        return _route_estado_response(req.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    c_res = search_uruguay_concursa_live(query="Analista", estado="Abierto", limit=5)
    assert c_res["total"] == 1
    det = get_uruguay_concursa_detail("99")
    assert isinstance(det["llamado"], dict)

    bjn = search_bjn_live("acceso información", limit=3)
    assert bjn["total"] == 1

    # Mock pypdf extraction for Diario Oficial & JUTEP PDF tests
    class _FakePage:
        def __init__(self, text: str) -> None:
            self._text = text

        def extract_text(self) -> str:
            return self._text

    class _FakeReader:
        def __init__(self, _bio: object) -> None:
            self.pages = [
                _FakePage("Nº 31.000\nPODER EJECUTIVO\n1 - Decreto sobre presupuesto Pág. 2")
            ]

    monkeypatch.setattr(
        "uruguay_claro_backend.connectors.fuentes_estado.PdfReader",
        _FakeReader,
    )
    do = fetch_diario_oficial_live(seccion="indice", query="presupuesto")
    assert do["fecha_edicion"] == "2026-12-18"
    assert do["numero_edicion"] == "31.000"

    blocked_pdf = read_jutep_pdf_live("https://evil.example.com/ddjj.pdf")
    assert "error" in blocked_pdf

    ok_pdf = read_jutep_pdf_live(
        "https://www.gub.uy/junta-transparencia-etica-publica/sites/test.pdf"
    )
    assert ok_pdf["metodo_lectura"] == "texto_digital"

    rss = fetch_arce_rss_live("ambulancias", limit=5)
    assert rss["geo_blocked"] is False
    assert rss["total"] == 1


def test_bjn_rate_limit_and_jutep_ocr_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_429(_req: urllib.request.Request, timeout: float = 15.0) -> _FakeResp:
        _ = timeout
        raise urllib.error.HTTPError(
            "https://bjn.poderjudicial.gub.uy/api/search",
            429,
            "Too Many Requests",
            Message(),
            io.BytesIO(b"{}"),
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_429)
    limited = search_bjn_live("tributario", limit=3)
    assert limited.get("rate_limited") is True

    class _EmptyPage:
        def extract_text(self) -> str:
            return ""

    class _EmptyReader:
        def __init__(self, _bio: object) -> None:
            self.pages = [_EmptyPage()]

    def _ok_pdf(_req: urllib.request.Request, timeout: float = 20.0) -> _FakeResp:
        _ = timeout
        return _FakeResp(b"%PDF-1.4\n" + b"0" * 300)

    def _fake_ocr(_data: bytes, *, filename: str = "documento.pdf") -> dict[str, str]:
        _ = filename
        return {
            "texto": "Declaración jurada extraída por OCR visual con texto suficiente.",
            "metodo_lectura": "ocr_visual",
        }

    monkeypatch.setattr(urllib.request, "urlopen", _ok_pdf)
    monkeypatch.setattr(
        "uruguay_claro_backend.connectors.fuentes_estado.PdfReader",
        _EmptyReader,
    )
    monkeypatch.setattr(
        "uruguay_claro_backend.connectors.fuentes_estado.extract_pdf_text_via_ocr",
        _fake_ocr,
    )
    ocr_doc = read_jutep_pdf_live(
        "https://www.gub.uy/junta-transparencia-etica-publica/sites/scan.pdf"
    )
    assert ocr_doc["metodo_lectura"] == "ocr_visual"
