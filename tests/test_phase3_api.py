"""TDD tests for Phase 3 Hub queries, multi-year ARCE filters, executed budget, and deterministic router."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestPhase3ApiAndRouter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "api3.db"
        import db
        import hub_queries
        import ingest
        import resolver

        self.db = db
        self.hq = hub_queries
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)

        self.conn.executemany(
            "INSERT INTO fx_oficial_bcu(fecha, moneda, compra_uyu, venta_uyu, valor_uyu, fuente) VALUES (?, ?, ?, ?, ?, 'BCU')",
            [
                ("2024-06-10", "USD", 38.0, 39.0, 39.0),
                ("2025-06-10", "USD", 40.0, 41.0, 41.0),
                ("2026-06-10", "USD", 42.0, 43.0, 43.0),
                ("2026-06-10", "UI", 6.5, 6.5, 6.5),
            ],
        )
        self.conn.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw,
                tipo_compra, proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo,
                moneda, monto, is_amount_anomaly
            ) VALUES (?, 0, ?, ?, ?, ?, ?, 'EMPRESA SA', '211337530015', 'RUT_UY', ?, ?, 0)
            """,
            [
                ("ocid-24-msp", 2024, "2024-06-10", "12-001", "MSP", "Compra Directa", "USD", 100.0),
                ("ocid-25-msp", 2025, "2025-06-10", "12-001", "MSP", "Licitación Abreviada", "UYU", 5000.0),
                ("ocid-26-msp", 2026, "2026-06-10", "12-001", "MSP", "Compra Directa", "USD", 200.0),
                ("ocid-24-ute", 2024, "2024-06-10", "", "UTE", "Compra Directa", "UYU", 8000.0),
            ],
        )
        self.conn.execute(
            """
            INSERT INTO presupuesto_ejecucion(
                anio, inciso_cod, inst_desc, clasificacion, ue_cod, ue_desc,
                programa_cod, prog_desc, tipo_gasto, credito_apertura, modif_apertura,
                credito, obligado, credito_anterior, obligado_anterior
            ) VALUES (
                2025, '12', 'Ministerio de Salud Pública', 'Administración Central',
                '001', 'Dirección General', '440', 'Atención Integral', 'F',
                9000000.0, 500000.0, 9500000.0, 9120000.0, 8500000.0, 8200000.0
            )
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_senadores(cuerpo, cargo, nombre, lema, sustituciones, url_fuente)
            VALUES ('Cámara de Senadores', 'Presidenta', 'Cosse, Carolina', 'PARTIDO FRENTE AMPLIO', '', 'https://parlamento.test/s')
            """
        )
        self.conn.commit()
        resolver.resolve_entities(self.conn)
        ingest.apply_bcu_fx_to_adjudicaciones(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_overview_organismo_proveedor_multi_year_and_rc2025(self):
        ov = self.hq.get_hub_overview(self.conn)
        self.assertEqual(ov["compras_anios_disponibles"], [2026, 2025, 2024])
        self.assertTrue(ov["ejecucion_2025_disponible"])
        self.assertIn("USD", ov["fx_ultimo"])

        msp_all = self.hq.get_organismo_profile(self.conn, "ministerio-de-salud-publica")
        self.assertEqual(len(msp_all["compras"]["evolucion_anual"]), 3)
        self.assertTrue(msp_all["presupuesto_ejecutado"]["disponible"])
        self.assertAlmostEqual(msp_all["presupuesto_ejecutado"]["ejecucion_pct"], 96.0, places=1)
        self.assertAlmostEqual(msp_all["compras"]["equivalente_uyu_bcu"]["total_uyu_bcu"], 3900.0 + 5000.0 + 8600.0)

        msp_2024 = self.hq.get_organismo_profile(self.conn, "ministerio-de-salud-publica", anio=2024)
        self.assertEqual(msp_2024["compras"]["anio_filtro"], 2024)
        self.assertAlmostEqual(msp_2024["compras"]["totales_por_moneda"]["USD"]["total"], 100.0)
        self.assertNotIn("UYU", msp_2024["compras"]["totales_por_moneda"])

        ute = self.hq.get_organismo_profile(self.conn, "ute")
        self.assertFalse(ute["presupuesto_ejecutado"]["disponible"])
        self.assertIn("Art. 221", ute["presupuesto_ejecutado"]["motivo_brecha"])

        provs_24 = self.hq.list_proveedores(self.conn, moneda="UYU", anio=2024)
        self.assertEqual(provs_24["total"], 1)
        p_prof = self.hq.get_proveedor_profile(self.conn, "211337530015", anio=2026)
        self.assertAlmostEqual(p_prof["totales_por_moneda"]["USD"]["total"], 200.0)
        self.assertEqual(len(p_prof["evolucion_anual"]), 3)
        self.assertAlmostEqual(p_prof["equivalente_uyu_bcu"]["total_uyu_bcu"], 8600.0)

    def test_deterministic_natural_language_router(self):
        import hub_router

        r1 = hub_router.route_natural_question(self.conn, "cuánto ejecutó el MSP en 2025")
        self.assertFalse(r1["blocked_privacy"])
        self.assertEqual(r1["routes"][0]["url"], "/organismo/ministerio-de-salud-publica")

        r2 = hub_router.route_natural_question(self.conn, "compras directas de UTE en 2024")
        self.assertEqual(r2["routes"][0]["url"], "/organismo/ute?anio=2024")

        r3 = hub_router.route_natural_question(self.conn, "declaraciones juradas de omisos")
        self.assertEqual(r3["routes"][0]["url"], "/jutep?tab=omisos")

        r4 = hub_router.route_natural_question(self.conn, "senadores asistencia")
        self.assertEqual(r4["routes"][0]["url"], "/personas?camara=senadores")

        r_priv = hub_router.route_natural_question(self.conn, "buscar cedula 41624853")
        self.assertTrue(r_priv["blocked_privacy"])
        self.assertEqual(r_priv["routes"], [])


if __name__ == "__main__":
    unittest.main()
