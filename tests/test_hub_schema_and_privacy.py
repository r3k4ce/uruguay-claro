"""TDD tests for canonical hub schema extensions and platform-wide C.I. privacy."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


EXPECTED_TABLES = {
    "entities",
    "entity_aliases",
    "entity_source_links",
    "entity_match_review",
    "entity_search_fts",
    "compras_adjudicaciones",
    "rupe_proveedores",
    "rupe_fts",
    "uaip_reservas",
    "pedido_autores",
}


class TestHubSchemaAndPrivacy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        import db

        self.db = db
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_init_db_creates_canonical_hub_tables(self):
        tables = {
            r[0]
            for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            ).fetchall()
        }
        missing = EXPECTED_TABLES - tables
        self.assertEqual(missing, set(), f"Missing tables: {missing}")

    def test_scrub_legacy_ci_masks_compras_estatales_and_fts(self):
        self.conn.execute(
            """
            INSERT INTO compras_estatales(
                ocid, anio, fecha, organismo, unidad_compradora, tipo_compra,
                metodo, estado, titulo, proveedor, rut_proveedor,
                monto, moneda, monto_uyu_est, url_oficial
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "ocds-yfs5dr-9991", 2026, "2026-12-10", "Hospital Maciel", "Hospital Maciel",
                "Compra Directa", "direct", "adjudicada", "Servicio de pintura",
                "PEREZ JUAN", "C10670261", 50000.0, "UYU", 50000.0,
                "https://www.comprasestatales.gub.uy/consultas/detalle/mostrar-llamado/1/id/9991",
            ),
        )
        self.conn.execute(
            """
            INSERT INTO compras_estatales(
                ocid, anio, fecha, organismo, unidad_compradora, tipo_compra,
                metodo, estado, titulo, proveedor, rut_proveedor,
                monto, moneda, monto_uyu_est, url_oficial
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "ocds-yfs5dr-9992", 2026, "2026-12-11", "Hospital Maciel", "Hospital Maciel",
                "Compra Directa", "direct", "adjudicada", "Insumos médicos",
                "EMPRESA SA", "211337530015", 80000.0, "UYU", 80000.0,
                "https://www.comprasestatales.gub.uy/consultas/detalle/mostrar-llamado/1/id/9992",
            ),
        )
        self.conn.commit()
        self.db.rebuild_compras_fts(self.conn)

        scrubbed = self.db.scrub_legacy_ci(self.conn)
        self.assertEqual(scrubbed, 1)

        rows = {
            r["ocid"]: r["rut_proveedor"]
            for r in self.conn.execute("SELECT ocid, rut_proveedor FROM compras_estatales").fetchall()
        }
        self.assertEqual(rows["ocds-yfs5dr-9991"], "***7026-1")
        self.assertEqual(rows["ocds-yfs5dr-9992"], "211337530015")

        # FTS must no longer match raw C.I.
        fts_hits = self.conn.execute(
            "SELECT COUNT(*) FROM compras_fts WHERE compras_fts MATCH '\"C10670261\"*'"
        ).fetchone()[0]
        self.assertEqual(fts_hits, 0)

    def test_legacy_queries_block_ci_search_and_mask_output(self):
        self.conn.execute(
            """
            INSERT INTO compras_estatales(
                ocid, anio, fecha, organismo, unidad_compradora, tipo_compra,
                metodo, estado, titulo, proveedor, rut_proveedor,
                monto, moneda, monto_uyu_est, url_oficial
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "ocds-yfs5dr-9993", 2026, "2026-12-12", "OSE", "OSE",
                "Compra Directa", "direct", "adjudicada", "Reparación",
                "LOPEZ ANA", "C25527049", 30000.0, "UYU", 30000.0,
                "https://www.comprasestatales.gub.uy/consultas/detalle/mostrar-llamado/1/id/9993",
            ),
        )
        self.conn.commit()
        self.db.rebuild_compras_fts(self.conn)

        recent = self.db.get_recent_compras(self.conn, limit=5)
        self.assertEqual(recent["items"][0]["rut_proveedor"], "***2704-9")
        self.assertNotIn("25527049", str(recent))

        res_blocked = self.db.query_compras_estatales(self.conn, proveedor="25527049")
        self.assertEqual(res_blocked["total_coincidentes"], 0)
        self.assertEqual(res_blocked["items"], [])
        self.assertTrue(res_blocked.get("blocked_privacy"))

        res_q_blocked = self.db.query_compras_estatales(self.conn, query="C25527049")
        self.assertEqual(res_q_blocked["total_coincidentes"], 0)
        self.assertTrue(res_q_blocked.get("blocked_privacy"))

        res_norm = self.db.query_compras_estatales(self.conn, organismo="OSE")
        self.assertEqual(res_norm["items"][0]["rut_proveedor"], "***2704-9")

    def test_search_rupe_live_blocks_ci_masks_output_and_crossrefs_per_currency(self):
        import fuentes_servicios as fs

        # Seed normalized compras_adjudicaciones (including 1 UYU + 1 USD + 1 quarantined anomaly)
        self.conn.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, organismo_raw, tipo_compra, estado,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo, proveedor_id_masked,
                moneda, monto, is_amount_anomaly, url_oficial
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                ("ocds-1", 0, 2026, "2026-05-01", "UTE", "Licitación Pública", "adjudicada",
                 "EMPRESA TEST SA", "211337530015", "RUT_UY", "211337530015", "UYU", 100000.0, 0, "https://comprasestatales.gub.uy/1"),
                ("ocds-2", 0, 2026, "2026-05-02", "UTE", "Licitación Pública", "adjudicada",
                 "EMPRESA TEST SA", "211337530015", "RUT_UY", "211337530015", "USD", 5000.0, 0, "https://comprasestatales.gub.uy/2"),
                ("ocds-3", 0, 2026, "2026-05-03", "UTE", "Licitación Abreviada", "adjudicada",
                 "EMPRESA TEST SA", "211337530015", "RUT_UY", "211337530015", "UYU", 9_999_999_999.0, 1, "https://comprasestatales.gub.uy/3"),
            ],
        )
        self.conn.commit()

        # Blocking C.I. query
        blocked = fs.search_rupe_live(rut="41624853", conn=self.conn)
        self.assertTrue(blocked.get("blocked_privacy"))
        self.assertEqual(blocked["proveedores"], [])

        fake_ckan = {
            "result": {
                "total": 2,
                "records": [
                    {
                        "identificacion_prov": "211337530015",
                        "denominacion_social_prov": "EMPRESA TEST SA",
                        "pais_prov": "URUGUAY",
                        "domicilio_fiscal": "Av. Italia 1234",
                        "localidad_prov": "Montevideo",
                        "departamento_prov": "Montevideo",
                        "estado_prov": "ACTIVO",
                    },
                    {
                        "identificacion_prov": "C10670261",
                        "denominacion_social_prov": "JUAN PEREZ",
                        "pais_prov": "URUGUAY",
                        "domicilio_fiscal": "Calle 1",
                        "localidad_prov": "Salto",
                        "departamento_prov": "Salto",
                        "estado_prov": "ACTIVO",
                    },
                ],
            }
        }
        with mock.patch.object(fs, "_resolve_latest_rupe_rid", return_value=("rid-1", "RUPE Nov 2026")), \
             mock.patch.object(fs, "_ckan_get", return_value=fake_ckan):
            res = fs.search_rupe_live(query="EMPRESA", conn=self.conn)

        self.assertEqual(len(res["proveedores"]), 2)
        emp = res["proveedores"][0]
        self.assertEqual(emp["compras_2026_count"], 2)
        self.assertEqual(emp["totales_por_moneda"]["UYU"], 100000.0)
        self.assertEqual(emp["totales_por_moneda"]["USD"], 5000.0)
        self.assertEqual(emp["anomalias_excluidas_count"], 1)

        person = res["proveedores"][1]
        self.assertEqual(person["rut_o_id"], "***7026-1")
        self.assertNotIn("10670261", str(res))


if __name__ == "__main__":
    unittest.main()
