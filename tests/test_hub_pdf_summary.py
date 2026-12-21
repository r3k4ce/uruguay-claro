"""TDD tests for on-demand official PDF summarizer (hub_pdf.py + POST /api/hub/pdf/resumir)."""

from __future__ import annotations

import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestHubPdfSummary(unittest.TestCase):
    def test_allowed_official_pdf_url_allowlist(self):
        import hub_pdf

        for ok_url in (
            "https://www.gub.uy/junta-transparencia-etica-publica/sites/test.pdf",
            "https://parlamento.gub.uy/documentosyleyes/oficio.pdf",
            "https://documentos.diputados.gub.uy/oficios/123.pdf",
            "https://www.comprasestatales.gub.uy/consultas/doc.pdf",
            "https://www.tcr.gub.uy/resolucion.pdf",
            "https://www.impo.com.uy/bases/leyes/18331-2008.pdf",
        ):
            self.assertTrue(hub_pdf.is_allowed_official_pdf_url(ok_url), ok_url)

        for bad_url in (
            "http://www.gub.uy/test.pdf",
            "http://127.0.0.1:8000/secret.pdf",
            "http://169.254.169.254/latest/meta-data",
            "https://evil.example.com/fake.pdf",
            "file:///etc/passwd",
            "",
        ):
            self.assertFalse(hub_pdf.is_allowed_official_pdf_url(bad_url), bad_url)

    def test_scrub_ci_from_text_masks_formatted_and_labeled_cis(self):
        import hub_pdf

        raw = "Titular: PEREZ, JUAN\nC.I. 4.162.485-3\nDocumento: 41624853\nOtro: 4.162.485-3\nRUT: 211337530015"
        out = hub_pdf.scrub_ci_from_text(raw)
        self.assertNotIn("4.162.485-3", out)
        self.assertNotIn("41624853", out)
        self.assertIn("***2485-3", out)
        self.assertIn("211337530015", out)

    def test_fallback_without_openrouter_key_returns_scrubbed_literal_excerpt(self):
        import hub_pdf

        hub_pdf._clear_cache_for_tests()
        fake_pdf = {
            "url_pdf": "https://www.gub.uy/junta-transparencia-etica-publica/sites/demo.pdf",
            "paginas": 3,
            "sin_texto_extraible": False,
            "metodo_lectura": "pypdf_digital",
            "texto": "Apellidos: ETCHEVERRY LIMA\nNombres: LUCIA\nDocumento: 41624853\nDeclara ACTIVIDAD",
        }
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}, clear=False), \
             mock.patch("fuentes_estado.read_jutep_pdf_live", return_value=fake_pdf):
            res = hub_pdf.summarize_official_pdf(fake_pdf["url_pdf"], title="MTOP Etcheverry")

        self.assertEqual(res["modo"], "extracto_sin_ia")
        self.assertEqual(res["paginas"], 3)
        self.assertNotIn("41624853", res["extracto_literal"])
        self.assertIn("***2485-3", res["extracto_literal"])
        self.assertIn("OPENROUTER_API_KEY", res["aviso"])

    def test_scanned_pdf_without_key_returns_escaneado_sin_ia(self):
        import hub_pdf

        hub_pdf._clear_cache_for_tests()
        fake_pdf = {
            "url_pdf": "https://www.gub.uy/junta-transparencia-etica-publica/sites/scan.pdf",
            "paginas": 8,
            "sin_texto_extraible": True,
            "metodo_lectura": "sin_texto",
            "texto": "",
            "nota": "PDF escaneado como imagen.",
        }
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}, clear=False), \
             mock.patch("fuentes_estado.read_jutep_pdf_live", return_value=fake_pdf):
            res = hub_pdf.summarize_official_pdf(fake_pdf["url_pdf"], title="Senadora Scan")

        self.assertEqual(res["modo"], "escaneado_sin_ia")
        self.assertEqual(res["paginas"], 8)
        self.assertIn("escanead", res["aviso"].lower())

    def test_ai_mode_calls_openrouter_with_scrubbed_text_only(self):
        import hub_pdf

        hub_pdf._clear_cache_for_tests()
        fake_pdf = {
            "url_pdf": "https://www.gub.uy/junta-transparencia-etica-publica/sites/ai-demo.pdf",
            "paginas": 4,
            "sin_texto_extraible": False,
            "metodo_lectura": "pypdf_digital",
            "texto": "Apellidos: PEREZ\nC.I. 4.162.485-3\nActivos declarados: $U 2.000.000\nFecha Valor: 04/07/2025",
        }
        captured_bodies: list[bytes] = []

        class _FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(
                    {"choices": [{"message": {"content": "- Fecha valor: 04/07/2025\n- Activos declarados: $U 2.000.000"}}]}
                ).encode("utf-8")

        def _fake_urlopen(req, timeout=25):
            captured_bodies.append(req.data)
            return _FakeResp()

        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-test-fake"}, clear=False), \
             mock.patch("fuentes_estado.read_jutep_pdf_live", return_value=fake_pdf), \
             mock.patch("urllib.request.urlopen", side_effect=_fake_urlopen):
            res = hub_pdf.summarize_official_pdf(fake_pdf["url_pdf"], title="Demo AI")

        self.assertEqual(res["modo"], "ia")
        self.assertIn("04/07/2025", res["resumen"])
        self.assertTrue(len(captured_bodies) == 1)
        sent_text = captured_bodies[0].decode("utf-8")
        self.assertNotIn("4.162.485-3", sent_text)
        self.assertNotIn("41624853", sent_text)
        self.assertIn("***2485-3", sent_text)

    def test_app_registers_hub_pdf_resumir_route(self):
        import app

        paths = {r.path for r in app.app.routes}
        self.assertIn("/api/hub/pdf/resumir", paths)


if __name__ == "__main__":
    unittest.main()
