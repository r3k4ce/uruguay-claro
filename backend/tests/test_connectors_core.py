"""Tests for core.pdf_ocr and connectors/{http_client,economia,documentos_oficiales}."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from email.message import Message
from typing import Any, cast

import pytest

from uruguay_claro_backend.connectors.documentos_oficiales import (
    is_allowed_document_url,
    read_official_document_live,
    read_official_page_view,
)
from uruguay_claro_backend.connectors.economia import (
    BcuRatesRequest,
    fetch_bcu_rates,
    fetch_bcu_ultimo_cierre,
    fetch_macro_indicators,
)
from uruguay_claro_backend.connectors.http_client import (
    TtlCache,
    fetch_text,
    post_text,
    strip_accents,
)
from uruguay_claro_backend.core.pdf_ocr import clean_ocr_markdown, extract_pdf_text_via_ocr


class _FakeHttpResponse:
    def __init__(
        self,
        body: bytes,
        *,
        url: str = "https://www.gub.uy/doc.html",
        headers: dict[str, str] | None = None,
    ) -> None:
        self._buf = io.BytesIO(body)
        self._url = url
        self.headers = Message()
        for k, v in (headers or {}).items():
            self.headers[k] = v

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def geturl(self) -> str:
        return self._url

    def close(self) -> None:
        pass

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def test_ttl_cache_expiry_and_eviction() -> None:
    now = [100.0]
    cache: TtlCache[str] = TtlCache(max_entries=2, clock=lambda: now[0])
    cache.set("a", "one")
    cache.set("b", "two")
    assert cache.get("a", ttl_seconds=10.0) == "one"
    cache.set("c", "three")
    assert cache.get("b", ttl_seconds=10.0) is None
    assert cache.get("a", ttl_seconds=10.0) == "one"
    now[0] = 120.0
    assert cache.get("a", ttl_seconds=10.0) is None
    assert strip_accents("Información Pública Ñ") == "Informacion Publica N"


def test_http_client_fetch_and_post(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_urlopen(_req: urllib.request.Request, timeout: float = 15.0) -> _FakeHttpResponse:
        _ = timeout
        return _FakeHttpResponse(
            b"hola mundo", headers={"Content-Type": "text/plain; charset=utf-8"}
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    assert fetch_text("https://www.gub.uy/test") == "hola mundo"
    assert post_text("https://www.gub.uy/soap", "<xml/>", headers={"SOAPAction": "test"}) == (
        "hola mundo"
    )


def test_pdf_ocr_missing_key_empty_and_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    res_no_key = extract_pdf_text_via_ocr(b"x" * 300)
    assert "error" in res_no_key

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    res_empty = extract_pdf_text_via_ocr(b"short")
    assert "error" in res_empty

    ocr_payload = {
        "choices": [
            {
                "message": {
                    "annotations": [
                        {
                            "file": {
                                "content": [
                                    {
                                        "type": "text",
                                        "text": (
                                            "<file>| Col A | Col B |\n|---|---|\n| | |\n"
                                            "| Dato 1 | Texto largo para validar OCR |</file>"
                                        ),
                                    }
                                ]
                            }
                        }
                    ]
                }
            }
        ]
    }

    def _fake_open(
        _req: urllib.request.Request, timeout: float = 45.0, **_kw: Any
    ) -> _FakeHttpResponse:
        _ = timeout
        return _FakeHttpResponse(json.dumps(ocr_payload).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", _fake_open)
    ok = extract_pdf_text_via_ocr(b"%PDF-" + b"0" * 300, filename="ddjj.pdf")
    assert ok.get("metodo_lectura") == "ocr_visual"
    assert "Dato 1" in str(ok.get("texto"))
    assert "<file>" not in str(ok.get("texto"))

    cleaned = clean_ocr_markdown("<file>\n| A | B |\n|---|---|\n| - | - |\n| 1 | 2 |\n</file>")
    assert "| - | - |" not in cleaned
    assert "| 1 | 2 |" in cleaned


def test_pdf_ocr_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    def _fail(_req: urllib.request.Request, timeout: float = 45.0, **_kw: Any) -> _FakeHttpResponse:
        _ = timeout
        raise urllib.error.HTTPError("https://openrouter.ai", 502, "Bad Gateway", Message(), None)

    monkeypatch.setattr(urllib.request, "urlopen", _fail)
    res = extract_pdf_text_via_ocr(b"%PDF-" + b"0" * 300)
    assert "HTTP 502" in str(res.get("error"))


def test_economia_bcu_and_macro(monkeypatch: pytest.MonkeyPatch) -> None:
    cierre_xml = "<xml><Fecha>2026-12-18</Fecha></xml>"
    rates_xml = """
    <resp>
      <datoscotizaciones.dato>
        <Fecha>2026-12-17</Fecha><Moneda>2225</Moneda><TCC>39.0</TCC><TCV>40.0</TCV><ArbAct>1.0</ArbAct>
      </datoscotizaciones.dato>
      <datoscotizaciones.dato>
        <Fecha>2026-12-18</Fecha><Moneda>2225</Moneda><TCC>40.0</TCC><TCV>41.0</TCV><ArbAct>1.0</ArbAct>
      </datoscotizaciones.dato>
      <datoscotizaciones.dato>
        <Fecha>2026-12-18</Fecha><Moneda>9800</Moneda><TCC>6.2</TCC><TCV>6.2</TCV><ArbAct>0.0</ArbAct>
      </datoscotizaciones.dato>
      <datoscotizaciones.dato>
        <Fecha>2026-12-18</Fecha><Moneda>9900</Moneda><TCC>1800.0</TCC><TCV>1800.0</TCV><ArbAct>0.0</ArbAct>
      </datoscotizaciones.dato>
    </resp>
    """
    ine_html = "<ul><li>Índice de precios del consumo (IPC): 5,2% anual</li></ul>"
    mef_html = (
        "<p>En los doce meses cerrados a octubre el resultado fiscal fue -3,1% del PIB.</p>"
        '<a href="/sites/default/files/informe.pdf">Informe Fiscal Octubre</a>'
    )

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 12.0) -> _FakeHttpResponse:
        _ = timeout
        url = req.full_url
        if "awsultimocierre" in url:
            return _FakeHttpResponse(cierre_xml.encode("utf-8"))
        if "awsbcucotizaciones" in url:
            return _FakeHttpResponse(rates_xml.encode("utf-8"))
        if "instituto-nacional-estadistica" in url:
            return _FakeHttpResponse(ine_html.encode("utf-8"))
        return _FakeHttpResponse(mef_html.encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    assert fetch_bcu_ultimo_cierre(force_refresh=True) == "2026-12-18"

    rates = fetch_bcu_rates(
        BcuRatesRequest(
            monedas=["dolar", "UI", "UR"],
            fecha_desde="2026-12-17",
            fecha_hasta="2026-12-18",
            monto=100.0,
            moneda_origen="USD",
            force_refresh=True,
        )
    )
    assert "error" not in rates
    conv = rates.get("conversion")
    assert isinstance(conv, dict)
    assert conv["resultado_uyu"] == 4100.0
    variaciones = rates.get("variaciones")
    assert isinstance(variaciones, list)
    assert variaciones[0]["variacion_pct"] == 2.5

    macro = fetch_macro_indicators(force_refresh=True)
    assert isinstance(macro["ine"], dict)
    assert isinstance(macro["mef"], dict)
    assert macro["mef"]["resumen"]


def test_economia_handles_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail(_req: urllib.request.Request, timeout: float = 12.0) -> _FakeHttpResponse:
        _ = timeout
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", _fail)
    res = fetch_bcu_rates(BcuRatesRequest(monedas="USD", force_refresh=True))
    assert "error" in res


def test_documentos_ssrf_and_html_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    assert is_allowed_document_url("https://www.gub.uy/test.pdf") is True
    assert is_allowed_document_url("https://www.ute.com.uy/tarifas.pdf") is True
    assert is_allowed_document_url("http://www.gub.uy/test.pdf") is False
    assert is_allowed_document_url("https://169.254.169.254/latest/meta-data") is False
    assert is_allowed_document_url("https://localhost/secret") is False
    assert is_allowed_document_url("https://evil.example.com/doc.pdf") is False

    blocked = read_official_document_live("https://169.254.169.254/secret")
    assert "error" in blocked

    sample_html = (
        "<html><head><title>Resolución | Gub.uy</title></head><body><main>"
        '<h1 class="Page-title">Informe Oficial</h1>'
        '<div class="Page-date">2026-12-01</div>'
        "<p>Contenido detallado sobre presupuesto público y transparencia estatal.</p>"
        '<a href="/archivos/anexo.pdf">Descargar Anexo PDF</a>'
        "</main></body></html>"
    )

    class _FakeOpener:
        def open(self, _req: urllib.request.Request, timeout: float = 20.0) -> _FakeHttpResponse:
            _ = timeout
            return _FakeHttpResponse(
                sample_html.encode("utf-8"),
                url="https://www.gub.uy/ministerio/informe",
                headers={"Content-Type": "text/html; charset=utf-8"},
            )

    def _make_opener(*_handlers: object) -> _FakeOpener:
        return _FakeOpener()

    monkeypatch.setattr(urllib.request, "build_opener", _make_opener)
    doc = read_official_document_live("https://www.gub.uy/ministerio/informe", query="presupuesto")
    assert doc["tipo_documento"] == "pagina_web"
    assert "presupuesto" in str(doc["texto"]).lower()
    pdfs = cast("list[object]", doc["pdfs_enlazados"])
    assert len(pdfs) == 1

    page = read_official_page_view("https://www.gub.uy/ministerio/informe")
    assert page["tipo"] == "pagina"
    assert page["titulo"] == "Informe Oficial"
    assert page["fecha"] == "2026-12-01"
