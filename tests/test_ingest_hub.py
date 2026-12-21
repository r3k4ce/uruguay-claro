"""TDD tests for ARCE OCDS multi-supplier/currency parsing, anomaly quarantine, RUPE/UAIP ingestors, and updater hook."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestIngestHub(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_ing.db"
        import db
        import ingest

        self.db = db
        self.ingest = ingest
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_parse_arce_multi_supplier_and_multi_currency(self):
        rel = {
            "ocid": "ocds-yfs5dr-555001",
            "date": "2026-07-10T12:00:00Z",
            "buyer": {"id": "UY-INC-12-UE-001", "name": "Dirección General de Secretaría"},
            "parties": [
                {"id": "UY-INC-12-UE-001", "name": "Dirección General de Secretaría", "roles": ["buyer", "procuringEntity"]},
                {"id": "RU/211337530015", "name": "PROVEEDOR ALFA SA", "roles": ["supplier"]},
                {"id": "UY-RUT-210129120014", "name": "PROVEEDOR BETA SRL", "roles": ["supplier"]},
            ],
            "tender": {
                "title": "Compra de equipamiento",
                "procurementMethod": "open",
                "procurementMethodDetails": "Licitación Pública",
            },
            "awards": [
                {
                    "id": "aw-1",
                    "date": "2026-07-11T10:00:00Z",
                    "suppliers": [{"id": "RU/211337530015", "name": "PROVEEDOR ALFA SA"}],
                    "items": [
                        {"quantity": 2, "unit": {"value": {"amount": 50000, "currency": "UYU"}}},
                        {"quantity": 1, "unit": {"value": {"amount": 3000, "currency": "USD"}}},
                    ],
                },
                {
                    "id": "aw-2",
                    "date": "2026-07-12T10:00:00Z",
                    "suppliers": [{"id": "UY-RUT-210129120014", "name": "PROVEEDOR BETA SRL"}],
                    "value": {"amount": 75000, "currency": "UYU"},
                    "items": [
                        {"quantity": 1, "unit": {"value": {"amount": 75000, "currency": "UYU"}}},
                    ],
                },
            ],
        }
        leg_row, adj_rows = self.ingest.parse_arce_ocds_release(rel, active_year=2026, vigente_cutoff="2026-09-01")
        self.assertIsNotNone(leg_row)
        self.assertEqual(len(adj_rows), 3)

        # Tuple layout (22 items):
        # 0:ocid, 1:award_idx, 2:anio, 3:fecha, 4:buyer_id_raw, 5:organismo_raw, 6:uc_raw,
        # 7:tipo_compra, 8:metodo, 9:estado, 10:titulo,
        # 11:proveedor_nombre_raw, 12:proveedor_id_raw, 13:proveedor_id_tipo,
        # 14:proveedor_id_masked, 15:proveedor_ci_hash,
        # 16:moneda, 17:monto, 18:monto_source, 19:is_amount_anomaly, 20:anomaly_reason, 21:url_oficial
        alfa_uyu = [r for r in adj_rows if r[12] == "211337530015" and r[16] == "UYU"][0]
        alfa_usd = [r for r in adj_rows if r[12] == "211337530015" and r[16] == "USD"][0]
        beta_uyu = [r for r in adj_rows if r[12] == "210129120014" and r[16] == "UYU"][0]

        self.assertEqual(alfa_uyu[4], "UY-INC-12-UE-001")
        self.assertEqual(alfa_uyu[17], 100000.0)
        self.assertEqual(alfa_uyu[18], "items_sum")
        self.assertEqual(alfa_usd[17], 3000.0)
        self.assertEqual(beta_uyu[17], 75000.0)
        self.assertEqual(beta_uyu[18], "award_value")

    def test_parse_arce_quarantines_ute_la_anomaly(self):
        rel = {
            "ocid": "ocds-yfs5dr-1315467",
            "date": "2026-04-13T10:00:00Z",
            "buyer": {"id": "UY-ENT-UTE", "name": "Administración Nacional de Usinas y Trasmisiones Eléctricas"},
            "tender": {
                "title": "Servicios técnicos",
                "procurementMethod": "selective",
                "procurementMethodDetails": "Licitación Abreviada",
            },
            "awards": [
                {
                    "id": "aw-1",
                    "date": "2026-04-13T10:00:00Z",
                    "suppliers": [{"id": "211337530015", "name": "ESTILO S R L"}],
                    "items": [{"quantity": 1000, "unit": {"value": {"amount": 12265830, "currency": "UYU"}}}],
                }
            ],
        }
        _leg, adj_rows = self.ingest.parse_arce_ocds_release(rel, active_year=2026, vigente_cutoff="2026-09-01")
        self.assertEqual(len(adj_rows), 1)
        row = adj_rows[0]
        self.assertEqual(row[17], 12_265_830_000.0)
        self.assertEqual(row[19], 1)  # is_amount_anomaly
        self.assertTrue(row[20])  # anomaly_reason

    def test_parse_arce_masks_ci_supplier(self):
        rel = {
            "ocid": "ocds-yfs5dr-900001",
            "date": "2026-05-01T10:00:00Z",
            "buyer": {"id": "", "name": "OSE"},
            "tender": {"title": "Pintura", "procurementMethodDetails": "Compra Directa"},
            "awards": [
                {
                    "id": "aw-1",
                    "date": "2026-05-02T10:00:00Z",
                    "suppliers": [{"id": "C10670261", "name": "JUAN PEREZ"}],
                    "value": {"amount": 40000, "currency": "UYU"},
                }
            ],
        }
        leg_row, adj_rows = self.ingest.parse_arce_ocds_release(rel, active_year=2026, vigente_cutoff="2026-09-01")
        self.assertIsNotNone(leg_row)
        self.assertEqual(leg_row[10], "***7026-1")  # legacy rut_proveedor masked
        self.assertNotIn("10670261", str(leg_row))

        row = adj_rows[0]
        self.assertEqual(row[12], "***7026-1")  # proveedor_id_raw masked
        self.assertEqual(row[13], "CI_UY")
        self.assertEqual(row[14], "***7026-1")
        self.assertEqual(len(row[15]), 64)  # ci_hash
        self.assertNotIn("10670261", str(row))

    def test_ingest_rupe_and_uaip_from_mocked_ckan(self):
        fake_pkg = json.dumps({
            "success": True,
            "result": {
                "resources": [
                    {
                        "id": "res-rupe-1",
                        "name": "Registro de Proveedores - Diciembre 2026",
                        "format": "CSV",
                        "url": "https://catalogodatos.gub.uy/fake/rupe.csv",
                        "datastore_active": True,
                    }
                ]
            },
        }).encode("utf-8")
        fake_rupe_csv = (
            "identificacion_prov,denominacion_social_prov,pais_prov,domicilio_fiscal,localidad_prov,departamento_prov,estado_prov\n"
            "211337530015,EMPRESA TEST SA,URUGUAY,Av. Italia 1234,Montevideo,Montevideo,ACTIVO\n"
            "C10670261,PEREZ JUAN,URUGUAY,Calle 1,Salto,Salto,ACTIVO\n"
        ).encode("utf-8")
        fake_uaip_csv = (
            "Año Informe,Mes informe,Nombre Inciso,Nombre Unidad Ejecutora o dependencia u organismo,Nombre corto,Grupo de organismos,Reserva,Contenido tematico,Resolucion,Fecha Resolucion,Comentarios\n"
            "2025,06,Ministerio de Salud Pública,Dirección General de Secretaría,MSP,Administración Central,Reserva,Expediente clínico,RES 10/2025,2025-06-01,\n"
        ).encode("utf-8")

        def fake_get(url, timeout=25):
            if "package_show" in url:
                return fake_pkg
            if "rupe.csv" in url:
                return fake_rupe_csv
            if "d2f97ce8" in url or "uaip" in url.lower():
                return fake_uaip_csv
            raise ValueError(f"Unexpected URL: {url}")

        with mock.patch.object(self.ingest, "_http_get_bytes", side_effect=fake_get):
            rupe_cnt = self.ingest.ingest_rupe(self.conn)
            uaip_cnt = self.ingest.ingest_uaip_reservas(self.conn)

        self.assertEqual(rupe_cnt, 2)
        self.assertEqual(uaip_cnt, 1)

        # C.I. must be masked & not searchable in rupe_fts
        raw_hits = self.conn.execute(
            "SELECT COUNT(*) FROM rupe_proveedores WHERE id_raw LIKE '%10670261%' OR id_masked LIKE '%10670261%'"
        ).fetchone()[0]
        self.assertEqual(raw_hits, 0)
        fts_ci = self.conn.execute(
            "SELECT COUNT(*) FROM rupe_fts WHERE rupe_fts MATCH '\"10670261\"*'"
        ).fetchone()[0]
        self.assertEqual(fts_ci, 0)
        fts_ok = self.conn.execute(
            "SELECT COUNT(*) FROM rupe_fts WHERE rupe_fts MATCH '\"EMPRESA\"*'"
        ).fetchone()[0]
        self.assertEqual(fts_ok, 1)

    def test_updater_runs_resolver_before_swap(self):
        import updater

        def fake_compras(conn):
            conn.execute(
                """
                INSERT INTO compras_estatales(
                    ocid, anio, fecha, organismo, unidad_compradora, tipo_compra,
                    metodo, estado, titulo, proveedor, rut_proveedor,
                    monto, moneda, monto_uyu_est, url_oficial
                ) VALUES ('ocds-u1', 2026, '2026-10-01', 'OSE', 'OSE', 'Compra Directa',
                          'direct', 'adjudicada', 'Materiales', 'TEST SA', '211337530015',
                          10000, 'UYU', 10000, 'https://comprasestatales.gub.uy/1')
                """
            )
            conn.execute(
                """
                INSERT INTO compras_adjudicaciones(
                    ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw, uc_raw,
                    tipo_compra, metodo, estado, titulo,
                    proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo, proveedor_id_masked, proveedor_ci_hash,
                    moneda, monto, monto_source, is_amount_anomaly, anomaly_reason, url_oficial
                ) VALUES ('ocds-u1', 0, 2026, '2026-10-01', '', 'OSE', 'OSE', 'Compra Directa', 'direct', 'adjudicada',
                          'Materiales', 'TEST SA', '211337530015', 'RUT_UY', '211337530015', '', 'UYU', 10000,
                          'award_value', 0, '', 'https://comprasestatales.gub.uy/1')
                """
            )
            conn.commit()
            return 1

        res = updater.run_sync(
            sources=["compras"],
            force=True,
            db_path=self.db_path,
            source_overrides={"compras": fake_compras},
        )
        self.assertEqual(res["status"], "ok")

        c_chk = self.db.get_conn(readonly=True, db_path=self.db_path)
        try:
            ent_cnt = c_chk.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
            self.assertGreater(ent_cnt, 20)
            sm = c_chk.execute("SELECT status FROM sync_metadata WHERE source='entity_resolver'").fetchone()
            self.assertIsNotNone(sm)
            self.assertEqual(sm["status"], "ok")
        finally:
            c_chk.close()


if __name__ == "__main__":
    unittest.main()
