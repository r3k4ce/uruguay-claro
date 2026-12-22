"""Tests for SSRF-safe core.pdf_reader and hub.pdf_summary."""

from __future__ import annotations

import json
import urllib.request
from typing import Any
from unittest import mock

import pytest

from uruguay_claro_backend.core.pdf_reader import (
    OfficialRedirectHandler,
    PdfReadResult,
    is_allowed_official_url,
    read_official_pdf,
)
from uruguay_claro_backend.hub.pdf_summary import (
    clear_pdf_summary_cache,
    is_allowed_official_pdf_url,
    scrub_ci_from_text,
    summarize_official_pdf,
)


def _make_minimal_pdf(text: str) -> bytes:
    """Build a valid single-page PDF containing literal ASCII text."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream\nendobj\n"
        ),
        (b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(out)


def test_allowed_official_url_allowlist() -> None:
    for ok_url in (
        "https://www.gub.uy/junta-transparencia-etica-publica/sites/test.pdf",
        "https://parlamento.gub.uy/documentosyleyes/oficio.pdf",
        "https://documentos.diputados.gub.uy/oficios/123.pdf",
        "https://www.comprasestatales.gub.uy/consultas/doc.pdf",
        "https://www.tcr.gub.uy/resolucion.pdf",
        "https://www.impo.com.uy/bases/leyes/18331-2008.pdf",
    ):
        assert is_allowed_official_url(ok_url) is True
        assert is_allowed_official_pdf_url(ok_url) is True

    for bad_url in (
        "http://www.gub.uy/test.pdf",
        "http://127.0.0.1:8000/secret.pdf",
        "http://169.254.169.254/latest/meta-data",
        "https://evil.example.com/fake.pdf",
        "file:///etc/passwd",
        "",
    ):
        assert is_allowed_official_url(bad_url) is False
        assert is_allowed_official_pdf_url(bad_url) is False


def test_redirect_guard_blocks_disallowed_target() -> None:
    handler = OfficialRedirectHandler()
    req = urllib.request.Request("https://www.gub.uy/doc.pdf")
    with pytest.raises(ValueError, match="no permitida"):
        handler.redirect_request(
            req,
            fp=mock.MagicMock(),
            code=302,
            msg="Found",
            headers=mock.MagicMock(),
            newurl="https://evil.example.com/secret.pdf",
        )


def test_read_official_pdf_rejects_disallowed_url_and_extracts_digital_text() -> None:
    with pytest.raises(ValueError, match="no permitida"):
        read_official_pdf("https://evil.example.com/doc.pdf")

    pdf_bytes = _make_minimal_pdf("Hola Uruguay Claro 2026 documento oficial")

    class _FakeResp:
        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def read(self, _n: int = -1) -> bytes:
            return pdf_bytes

    fake_opener = mock.MagicMock()
    fake_opener.open.return_value = _FakeResp()
    with mock.patch("urllib.request.build_opener", return_value=fake_opener):
        res = read_official_pdf("https://www.gub.uy/doc.pdf")

    assert res["ok"] is True
    assert res["paginas"] == 1
    assert res["metodo_lectura"] == "pypdf_digital"
    assert res["sin_texto_extraible"] is False
    assert "Hola Uruguay Claro 2026 documento oficial" in res["texto"]


def test_scrub_ci_from_text_preserves_ruts() -> None:
    raw = (
        "Titular: PEREZ, JUAN\n"
        "C.I. 4.162.485-3\n"
        "Documento: 41624853\n"
        "Otro: 4.162.485-3\n"
        "RUT: 211337530015"
    )
    out = scrub_ci_from_text(raw)
    assert "4.162.485-3" not in out
    assert "41624853" not in out
    assert "***2485-3" in out
    assert "211337530015" in out
    assert scrub_ci_from_text("") == ""


def test_summarize_fallback_without_key_and_caches(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_pdf_summary_cache()
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    calls = 0

    def _fake_reader(_url: str) -> PdfReadResult:
        nonlocal calls
        calls += 1
        return {
            "ok": True,
            "paginas": 3,
            "metodo_lectura": "pypdf_digital",
            "sin_texto_extraible": False,
            "texto": "Apellidos: ETCHEVERRY LIMA\nDocumento: 41624853\nDeclara ACTIVIDAD",
            "error": "",
        }

    url = "https://www.gub.uy/junta-transparencia-etica-publica/sites/demo.pdf"
    res1 = summarize_official_pdf(url, title="MTOP Etcheverry", reader=_fake_reader)
    res2 = summarize_official_pdf(url, title="MTOP Etcheverry", reader=_fake_reader)

    assert res1["modo"] == "extracto_sin_ia"
    assert res1["paginas"] == 3
    assert "41624853" not in str(res1["extracto_literal"])
    assert "***2485-3" in str(res1["extracto_literal"])
    assert "OPENROUTER_API_KEY" in str(res1["aviso"])
    assert res2["modo"] == "extracto_sin_ia"
    assert calls == 1


def test_summarize_scanned_pdf_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_pdf_summary_cache()
    monkeypatch.setenv("OPENROUTER_API_KEY", "")

    def _fake_reader(_url: str) -> PdfReadResult:
        return {
            "ok": True,
            "paginas": 8,
            "metodo_lectura": "sin_texto",
            "sin_texto_extraible": True,
            "texto": "",
            "error": "",
        }

    res = summarize_official_pdf(
        "https://www.gub.uy/junta-transparencia-etica-publica/sites/scan.pdf",
        title="Senadora Scan",
        reader=_fake_reader,
    )
    assert res["modo"] == "escaneado_sin_ia"
    assert res["paginas"] == 8
    assert "escanead" in str(res["aviso"]).lower()


def test_summarize_ai_mode_scrubs_ci_and_disables_reasoning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_pdf_summary_cache()
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-fake")
    captured: list[dict[str, Any]] = []

    def _fake_reader(_url: str) -> PdfReadResult:
        return {
            "ok": True,
            "paginas": 4,
            "metodo_lectura": "pypdf_digital",
            "sin_texto_extraible": False,
            "texto": (
                "Apellidos: PEREZ\nC.I. 4.162.485-3\nActivos: $U 2.000.000\nFecha Valor: 04/07/2025"
            ),
            "error": "",
        }

    class _FakeResp:
        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def read(self) -> bytes:
            return json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": "- Fecha valor: 04/07/2025\n- Activos: $U 2.000.000"
                            }
                        }
                    ]
                }
            ).encode("utf-8")

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 25) -> _FakeResp:
        _ = timeout
        assert isinstance(req.data, bytes)
        captured.append(json.loads(req.data.decode("utf-8")))
        return _FakeResp()

    with mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        res = summarize_official_pdf(
            "https://www.gub.uy/junta-transparencia-etica-publica/sites/ai-demo.pdf",
            title="Demo AI",
            context="DDJJ",
            reader=_fake_reader,
        )

    assert res["modo"] == "ia"
    assert "04/07/2025" in str(res["resumen"])
    assert len(captured) == 1
    payload = captured[0]
    assert payload["max_tokens"] == 1200
    assert payload["reasoning"] == {"enabled": False}
    raw_sent = json.dumps(payload)
    assert "4.162.485-3" not in raw_sent
    assert "41624853" not in raw_sent
    assert "***2485-3" in raw_sent


def test_summarize_rejects_disallowed_url_and_handles_llm_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_pdf_summary_cache()
    with pytest.raises(ValueError, match="no permitida"):
        summarize_official_pdf("https://evil.example.com/a.pdf")

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-fake")

    def _fake_reader(_url: str) -> PdfReadResult:
        return {
            "ok": True,
            "paginas": 1,
            "metodo_lectura": "pypdf_digital",
            "sin_texto_extraible": False,
            "texto": "Documento oficial con texto suficiente para resumir.",
            "error": "",
        }

    with mock.patch("urllib.request.urlopen", side_effect=OSError("network down")):
        res = summarize_official_pdf(
            "https://www.gub.uy/fail-llm.pdf",
            title="Fail LLM",
            reader=_fake_reader,
        )
    assert res["modo"] == "extracto_sin_ia"
    assert "OSError" in str(res["aviso"])


def test_summarize_scanned_pdf_ocr_fallback_and_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_pdf_summary_cache()
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-ocr")

    def _scanned_reader(_url: str) -> PdfReadResult:
        return {
            "ok": True,
            "paginas": 2,
            "metodo_lectura": "sin_texto",
            "sin_texto_extraible": True,
            "texto": "",
            "error": "",
        }

    captured: list[dict[str, Any]] = []

    class _FakeResp:
        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def read(self) -> bytes:
            return json.dumps({"choices": [{"message": {"content": "- Activos: $U 100"}}]}).encode(
                "utf-8"
            )

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 25) -> _FakeResp:
        _ = timeout
        assert isinstance(req.data, bytes)
        captured.append(json.loads(req.data.decode("utf-8")))
        return _FakeResp()

    with (
        mock.patch(
            "uruguay_claro_backend.hub.pdf_summary.fetch_official_pdf_bytes",
            return_value=(b"%PDF-1.4\n" + b"0" * 300, ""),
        ),
        mock.patch(
            "uruguay_claro_backend.hub.pdf_summary.extract_pdf_text_via_ocr",
            return_value={
                "texto": "Apellidos: SILVA\nC.I. 4.162.485-3\nActivos totales $U 100",
                "metodo_lectura": "ocr_visual",
            },
        ),
        mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen),
    ):
        ok = summarize_official_pdf(
            "https://www.gub.uy/junta-transparencia-etica-publica/sites/ocr-ok.pdf",
            title="OCR OK",
            reader=_scanned_reader,
        )

    assert ok["modo"] == "ia"
    assert ok["metodo_lectura"] == "ocr_visual"
    assert "4.162.485-3" not in str(ok["extracto_literal"])
    assert "***2485-3" in json.dumps(captured[0])

    clear_pdf_summary_cache()
    with (
        mock.patch(
            "uruguay_claro_backend.hub.pdf_summary.fetch_official_pdf_bytes",
            return_value=(b"%PDF-1.4\n" + b"0" * 300, ""),
        ),
        mock.patch(
            "uruguay_claro_backend.hub.pdf_summary.extract_pdf_text_via_ocr",
            return_value={"error": "ocr failed"},
        ),
    ):
        fail = summarize_official_pdf(
            "https://www.gub.uy/junta-transparencia-etica-publica/sites/ocr-fail.pdf",
            title="OCR Fail",
            reader=_scanned_reader,
        )
    assert fail["modo"] == "escaneado_sin_texto"
