"""TDD tests for Phase 3 schema, multi-year ARCE year sanitization, BCU FX conversion, and RC2025 parser."""

from __future__ import annotations

import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestPhase3SchemaAndIngest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "phase3.db"
        import db
        import ingest

        self.db = db
        self.ingest = ingest
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_init_db_creates_phase3_tables_and_columns(self):
        tables = {
            r[0]
            for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            ).fetchall()
        }
        self.assertIn("fx_oficial_bcu", tables)
        self.assertIn("presupuesto_ejecucion", tables)

        cadj_cols = {
            r[1] for r in self.conn.execute("PRAGMA table_info(compras_adjudicaciones)").fetchall()
        }
        for col in ("monto_uyu_bcu", "fx_fecha", "fx_valor"):
            self.assertIn(col, cadj_cols)

    def test_parse_arce_ocds_sanitizes_malformed_years(self):
        rel = {
            "ocid": "ocds-yfs5dr-badyear-1",
            "date": "0025-05-10T10:00:00Z",
            "buyer": {"id": "12-1", "name": "Ministerio de Salud Pública"},
            "tender": {"title": "Servicio", "procurementMethod": "direct", "procurementMethodDetails": "Compra Directa"},
            "awards": [
                {
                    "id": "a1",
                    "status": "active",
                    "date": "0206-03-01T00:00:00Z",
                    "value": {"amount": 10000, "currency": "UYU"},
                    "suppliers": [{"id": "UY-RUT-211337530015", "name": "PROVEEDOR SA"}],
                }
            ],
        }
        leg_row, adj_rows = self.ingest.parse_arce_ocds_release(rel, active_year=2025, vigente_cutoff="2025-01-01")
        self.assertIsNotNone(leg_row)
        self.assertEqual(leg_row[1], 2025)
        self.assertEqual(adj_rows[0][2], 2025)

    def test_parse_rc2025_bal_gastos_rows_aggregates_and_trims(self):
        csv_text = (
            "ANIO;INCISO;INST_DESC;INST_DESC_CORTA;INST_SIGLA;CLASIFICACION_INCISOS_VALOR;"
            "CLASIFICACION_INCISOS_ORDEN;CLASIFICACION_INCISOS_DESC;UNIDAD_EJECUTORA;UE_DESC;"
            "AREA_PROGRAMATICA;AREA_PROGRAMATICA_DESC;PROGRAMA;PROG_DESC;NRO_AGRUPADOR;"
            "AGRUPADOR_DESC;PROYECTO;PROY_DESC;GRUPO;GRUPO_DESC;SUBGRUPO;SUBGRUPO_DESC;"
            "OBJETO_DEL_GASTO;AUXILIAR;OBJGAS_DENOMINACION;OBJETO_DEL_GASTO_AUXILIAR;"
            "OBJETO_DEL_GASTO_AUXILIAR_DESC;FINANCIAMIENTO;FINANCIAMIENTO_DESC;"
            "AGRUPADOR_NO_REASIGNA;AREA_PROGRAMATICA_ORDEN;TIPO_GASTO;CREDITO_APERTURA;"
            "MODIF_APERTURA;CREDITO;OBLIGADO;CREDITO_ANTERIOR;OBLIGADO_ANTERIOR\n"
            "2025;12;Ministerio de Salud Pública   ;MSP;MSP;A;1;Administración Central   ;"
            "1;Dirección General   ;1;Salud;440;Atención Integral   ;1;X;0;P;0;G;0;S;1;0;O;10;D;11;RG;0;1;F;"
            "1000;200;1200;900;800;750\n"
            "2025;12;Ministerio de Salud Pública   ;MSP;MSP;A;1;Administración Central   ;"
            "1;Dirección General   ;1;Salud;440;Atención Integral   ;1;X;0;P;1;G;0;S;2;0;O;20;D;11;RG;0;1;F;"
            "500;0;500;400;200;200\n"
            "2025;1;Poder Legislativo   ;Pod.Leg.;PL;D;4;Poder Legislativo   ;"
            "1;Cámara de Senadores   ;2;Leg;320;Legislación   ;1;X;0;P;0;G;0;S;1;0;O;10;D;11;RG;0;1;I;"
            "300;0;300;250;280;240\n"
        )
        rows = self.ingest.parse_rc2025_bal_gastos_rows(io.StringIO(csv_text), "https://mef.test/rc2025.zip")
        self.assertEqual(len(rows), 2)
        by_key = {(r[1], r[4], r[6], r[8]): r for r in rows}
        msp = by_key[("12", "001", "440", "F")]
        self.assertEqual(msp[2], "Ministerio de Salud Pública")
        self.assertEqual(msp[9], 1500.0)   # credito_apertura
        self.assertEqual(msp[10], 200.0)   # modif_apertura
        self.assertEqual(msp[11], 1700.0)  # credito
        self.assertEqual(msp[12], 1300.0)  # obligado
        self.assertEqual(msp[13], 1000.0)  # credito_anterior
        self.assertEqual(msp[14], 950.0)   # obligado_anterior
        pl = by_key[("01", "001", "320", "I")]
        self.assertEqual(pl[12], 250.0)

    def test_apply_bcu_fx_converts_using_prior_business_day_and_skips_anomalies(self):
        self.conn.executemany(
            "INSERT INTO fx_oficial_bcu(fecha, moneda, compra_uyu, venta_uyu, valor_uyu, fuente) VALUES (?, ?, ?, ?, ?, 'BCU')",
            [
                ("2025-05-09", "USD", 40.0, 41.0, 41.0),
                ("2025-05-09", "UI", 6.25, 6.25, 6.25),
            ],
        )
        # 1) Weekend USD award (2025-05-11 Sunday) -> must use 2025-05-09 rate 41.0
        # 2) UYU award -> fx_valor=1.0, monto_uyu_bcu=monto
        # 3) Anomalous USD award -> monto_uyu_bcu stays NULL
        # 4) UI award -> uses UI 6.25
        self.conn.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, moneda, monto, is_amount_anomaly
            ) VALUES (?, 0, 2025, ?, ?, ?, ?)
            """,
            [
                ("ocid-usd-wknd", "2025-05-11", "USD", 100.0, 0),
                ("ocid-uyu", "2025-05-11", "UYU", 5000.0, 0),
                ("ocid-anom", "2025-05-09", "USD", 999999999.0, 1),
                ("ocid-ui", "2025-05-10", "UI", 200.0, 0),
            ],
        )
        self.conn.commit()

        updated = self.ingest.apply_bcu_fx_to_adjudicaciones(self.conn)
        self.assertGreaterEqual(updated, 3)

        got = {
            r["ocid"]: dict(r)
            for r in self.conn.execute(
                "SELECT ocid, monto_uyu_bcu, fx_fecha, fx_valor FROM compras_adjudicaciones"
            ).fetchall()
        }
        self.assertAlmostEqual(got["ocid-usd-wknd"]["monto_uyu_bcu"], 4100.0)
        self.assertEqual(got["ocid-usd-wknd"]["fx_fecha"], "2025-05-09")
        self.assertAlmostEqual(got["ocid-usd-wknd"]["fx_valor"], 41.0)
        self.assertAlmostEqual(got["ocid-uyu"]["monto_uyu_bcu"], 5000.0)
        self.assertAlmostEqual(got["ocid-uyu"]["fx_valor"], 1.0)
        self.assertIsNone(got["ocid-anom"]["monto_uyu_bcu"])
        self.assertAlmostEqual(got["ocid-ui"]["monto_uyu_bcu"], 1250.0)


if __name__ == "__main__":
    unittest.main()
