"""TDD tests for entity_ids.py (RUT DGI validation, C.I. privacy, slugs, OCDS anomalies)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestEntityIds(unittest.TestCase):
    def _mod(self):
        import entity_ids  # type: ignore

        return entity_ids

    def test_norm_text_and_slugify(self):
        m = self._mod()
        self.assertEqual(m.norm_text("Administración de Salud Pública"), "administracion de salud publica")
        self.assertEqual(m.norm_text("  ÓSE — Agua! "), "ose agua")
        self.assertEqual(
            m.slugify_uy("Ministerio de Salud Pública"),
            "ministerio-de-salud-publica",
        )
        self.assertEqual(
            m.slugify_uy("ABBONDANZA MENDARO, FLORENCIA"),
            "abbondanza-mendaro-florencia",
        )
        self.assertTrue(len(m.slugify_uy("a " * 100, max_len=40)) <= 40)

    def test_is_valid_uy_rut(self):
        m = self._mod()
        # Real RUTs observed in data/uruguay_claro.db
        self.assertTrue(m.is_valid_uy_rut("211337530015"))
        self.assertTrue(m.is_valid_uy_rut("210129120014"))
        self.assertTrue(m.is_valid_uy_rut("130073350018"))
        # Invalid check digit
        self.assertFalse(m.is_valid_uy_rut("211337530014"))
        # Wrong length / non-digits / invalid dept prefix
        self.assertFalse(m.is_valid_uy_rut("21133753001"))
        self.assertFalse(m.is_valid_uy_rut("2113375300150"))
        self.assertFalse(m.is_valid_uy_rut("991337530015"))
        self.assertFalse(m.is_valid_uy_rut("001337530015"))
        self.assertFalse(m.is_valid_uy_rut("21133753001A"))

    def test_mask_and_hash_ci(self):
        m = self._mod()
        masked = m.mask_ci("41624853")
        self.assertEqual(masked, "***2485-3")
        self.assertNotIn("41624853", masked)
        self.assertEqual(m.mask_ci("C10670261"), "***7026-1")
        self.assertEqual(m.mask_ci("4.162.485-3"), "***2485-3")
        self.assertEqual(m.mask_ci("3177638"), "***7763-8")

        h1 = m.hash_ci("41624853")
        h2 = m.hash_ci("C41624853")
        h3 = m.hash_ci("4.162.485-3")
        self.assertEqual(h1, h2)
        self.assertEqual(h1, h3)
        self.assertEqual(len(h1), 64)
        self.assertNotIn("41624853", h1)

    def test_is_ci_query(self):
        m = self._mod()
        self.assertTrue(m.is_ci_query("41624853"))
        self.assertTrue(m.is_ci_query("4.162.485-3"))
        self.assertTrue(m.is_ci_query("4162485-3"))
        self.assertTrue(m.is_ci_query("C10670261"))
        self.assertTrue(m.is_ci_query("c25527049"))
        self.assertTrue(m.is_ci_query("buscar 41624853"))
        # Must NOT false-positive on RUTs, years, law numbers, or text
        self.assertFalse(m.is_ci_query("211337530015"))
        self.assertFalse(m.is_ci_query("19889"))
        self.assertFalse(m.is_ci_query("2026"))
        self.assertFalse(m.is_ci_query("ASSE"))
        self.assertFalse(m.is_ci_query("Ley 18331"))
        self.assertFalse(m.is_ci_query("ocds-yfs5dr-1315467"))

    def test_classify_provider_id_preserves_prefix_letters(self):
        m = self._mod()
        # Explicit RU/ prefix stripped
        r1 = m.classify_provider_id("RU/211337530015")
        self.assertEqual(r1["id_tipo"], "RUT_UY")
        self.assertEqual(r1["rut_12"], "211337530015")
        self.assertEqual(r1["id_clean"], "211337530015")
        self.assertEqual(r1["id_masked"], "211337530015")
        self.assertEqual(r1["ci_hash"], "")

        # UY-RUT- prefix stripped
        r2 = m.classify_provider_id("UY-RUT-210129120014")
        self.assertEqual(r2["id_tipo"], "RUT_UY")
        self.assertEqual(r2["rut_12"], "210129120014")

        # Real ARCE OCDS prefix: single 'R' followed by exact 12-digit RUT (e.g. R211337530015)
        r_arce = m.classify_provider_id("R211337530015")
        self.assertEqual(r_arce["id_tipo"], "RUT_UY")
        self.assertEqual(r_arce["rut_12"], "211337530015")
        self.assertEqual(r_arce["id_clean"], "211337530015")

        # CRITICAL: Must NOT strip leading U/R characters from non-prefix strings (no lstrip("RU/"))
        r3 = m.classify_provider_id("URU12345")
        self.assertEqual(r3["id_clean"], "URU12345")
        self.assertEqual(r3["id_tipo"], "OTRO")

        # C.I. classified, masked, hashed, never exposed raw in id_clean or id_masked
        r4 = m.classify_provider_id("C10670261")
        self.assertEqual(r4["id_tipo"], "CI_UY")
        self.assertEqual(r4["rut_12"], "")
        self.assertEqual(r4["id_masked"], "***7026-1")
        self.assertEqual(r4["id_clean"], "***7026-1")
        self.assertNotIn("10670261", r4["id_clean"])
        self.assertNotIn("10670261", r4["id_masked"])
        self.assertEqual(len(r4["ci_hash"]), 64)

        # Foreign ID
        r5 = m.classify_provider_id("XCHN91370220MA3TL8R74W")
        self.assertEqual(r5["id_tipo"], "EXTRANJERO")
        self.assertEqual(r5["id_clean"], "XCHN91370220MA3TL8R74W")

        # Other / empty
        r6 = m.classify_provider_id("T99479")
        self.assertEqual(r6["id_tipo"], "OTRO")
        r7 = m.classify_provider_id("")
        self.assertEqual(r7["id_tipo"], "SIN_ID")

    def test_detect_amount_anomaly(self):
        m = self._mod()
        # Real UTE LA anomaly: $U 12.26B
        flagged, reason = m.detect_amount_anomaly("Licitación Abreviada", "UYU", 12_265_830_000)
        self.assertTrue(flagged)
        self.assertTrue(reason)

        # Normal LA: $U 12M
        flagged2, _ = m.detect_amount_anomaly("Licitación Abreviada", "UYU", 12_000_000)
        self.assertFalse(flagged2)

        # Legitimate large LP: $U 200M
        flagged3, _ = m.detect_amount_anomaly("Licitación Pública", "UYU", 200_000_000)
        self.assertFalse(flagged3)

        # Extreme CD in UYU
        flagged4, _ = m.detect_amount_anomaly("Compra Directa", "UYU", 30_000_000)
        self.assertTrue(flagged4)

        # Extreme CD in USD
        flagged5, _ = m.detect_amount_anomaly("Compra Directa", "USD", 750_000)
        self.assertTrue(flagged5)

        # Discrepancy >100x between award.value and items sum
        flagged6, reason6 = m.detect_amount_anomaly(
            "Licitación Pública", "UYU", 500_000_000, award_value=500_000_000, items_sum=1_000_000
        )
        self.assertTrue(flagged6)
        self.assertIn("Discrepancia", reason6)

        # Single award > 50B UYU regardless of procedure
        flagged7, _ = m.detect_amount_anomaly("Licitación Pública", "UYU", 55_000_000_000)
        self.assertTrue(flagged7)


if __name__ == "__main__":
    unittest.main()
