"""TDD tests for Phase 3 entity resolution: presupuesto_ejecucion linking + BCU FX invocation."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestPhase3Resolver(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "res3.db"
        import db
        import resolver

        self.db = db
        self.resolver = resolver
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)

        self.conn.execute(
            """
            INSERT INTO presupuesto_gastos(institucion_cod, inst_desc, clasificacion_inciso, unidad_ejecutora, ue_desc, monto_2026)
            VALUES ('12', 'Ministerio de Salud Pública', 'Administración Central', '1', 'Dirección General de Secretaría', 1000000)
            """
        )
        self.conn.executemany(
            """
            INSERT INTO presupuesto_ejecucion(
                anio, inciso_cod, inst_desc, clasificacion, ue_cod, ue_desc,
                programa_cod, prog_desc, tipo_gasto, credito, obligado
            ) VALUES (2025, ?, ?, ?, ?, ?, '440', 'Prog', 'F', 1000.0, 900.0)
            """,
            [
                ("12", "Ministerio de Salud Pública", "Administración Central", "001", "Dirección General de Secretaría"),
                ("01", "Poder Legislativo", "Poder Legislativo", "001", "Cámara de Senadores"),
                ("20", "Intereses y Otros Gastos de la Deuda", "Contable", "001", "Deuda"),
            ],
        )
        self.conn.execute(
            "INSERT INTO fx_oficial_bcu(fecha, moneda, compra_uyu, venta_uyu, valor_uyu, fuente) VALUES ('2025-06-02', 'USD', 40.0, 41.0, 41.0, 'BCU')"
        )
        self.conn.execute(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo, moneda, monto, is_amount_anomaly
            ) VALUES ('ocid-fx-1', 0, 2025, '2025-06-02', '12-001', 'MSP', 'PROV SA', '211337530015', 'RUT_UY', 'USD', 100.0, 0)
            """
        )
        # Foreign supplier with/without hyphens must merge cleanly (no canonical_key UNIQUE collision)
        self.conn.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo, moneda, monto, is_amount_anomaly
            ) VALUES (?, 0, 2025, '2025-06-02', '12-001', 'MSP', 'EXT SA', ?, 'EXTRANJERO', 'USD', 50.0, 0)
            """,
            [("ocid-ext-1", "XARG30-54666656-1"), ("ocid-ext-2", "XARG30546666561")],
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_resolver_links_ejecucion_and_applies_fx(self):
        stats = self.resolver.resolve_entities(self.conn)
        self.assertEqual(stats["ejec_matched"], 2)
        self.assertGreater(stats["fx_covered_pct"], 0.0)

        rows = {
            r["inciso_cod"]: (r["organismo_entity_id"], r["ue_entity_id"])
            for r in self.conn.execute("SELECT inciso_cod, organismo_entity_id, ue_entity_id FROM presupuesto_ejecucion").fetchall()
        }
        self.assertEqual(rows["12"], ("org:inciso-12", "ue:12-001"))
        self.assertEqual(rows["01"][0], "org:poder-legislativo")
        self.assertIsNone(rows["20"][0])

        fx = self.conn.execute("SELECT monto_uyu_bcu, fx_valor FROM compras_adjudicaciones WHERE ocid='ocid-fx-1'").fetchone()
        self.assertAlmostEqual(fx["monto_uyu_bcu"], 4100.0)
        self.assertAlmostEqual(fx["fx_valor"], 41.0)


if __name__ == "__main__":
    unittest.main()
