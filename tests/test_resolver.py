"""TDD tests for resolver.py and organismos_uy.json."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestResolver(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_res.db"
        import db

        self.db = db
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)
        self._seed_fixture()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def _seed_fixture(self):
        c = self.conn
        # Presupuesto gastos: Incisos 02, 05, 06, 12, 20 (accounting), 21 (accounting), 24 (accounting), 29 (ASSE)
        c.executemany(
            """
            INSERT INTO presupuesto_gastos(
                anio_base, institucion_cod, inst_desc, clasificacion_inciso,
                unidad_ejecutora, ue_desc, programa_cod, programa_desc,
                tipo_gasto, monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
            ) VALUES (2025, ?, ?, ?, ?, ?, '100', 'Programa Test', 'Funcionamiento', 100, 200, 200, 200, 200)
            """,
            [
                ("2", "Presidencia de la República", "Administración Central", "010", "Agencia de Gobierno Electrónico y Sociedad de la Información y del Conocimiento"),
                ("5", "Ministerio de Economía y Finanzas", "Administración Central", "002", "Contaduría General de la Nación"),
                ("5", "Ministerio de Economía y Finanzas", "Administración Central", "005", "Dirección General Impositiva"),
                ("6", "Ministerio de Relaciones Exteriores", "Administración Central", "001", "Dirección General de Secretaría"),
                ("12", "Ministerio de Salud Pública", "Administración Central", "001", "Dirección General de Secretaría"),
                ("20", "Intereses y otros Gastos de la Deuda", "Otros Organismos", "001", "Contaduría General de la Nación"),
                ("21", "Subsidios y Subvenciones", "Otros Organismos", "001", "Ministerio de Relaciones Exteriores"),
                ("24", "Diversos Créditos", "Otros Organismos", "001", "Presidencia de la República"),
                ("29", "Administración de los Servicios de Salud del Estado", "Organismos del Art. 220", "001", "Dirección de Administración"),
                ("29", "Administración de los Servicios de Salud del Estado", "Organismos del Art. 220", "005", "Hospital Maciel"),
            ],
        )
        # Puestos trabajo
        c.execute(
            """
            INSERT INTO puestos_trabajo(
                anio, inciso, institucion, unidad_ejecutora, desc_ue,
                escalafon, grado, denominacion, ocupado, vacante, importe_tot
            ) VALUES (2025, '12', 'MSP', '001', 'Dirección General de Secretaría', 'P', '1', 'Ministro', 1, 0, 350000)
            """
        )
        # RUPE
        c.execute(
            """
            INSERT INTO rupe_proveedores(
                id_raw, id_tipo, rut_12, id_masked, ci_hash, denominacion,
                pais, domicilio, localidad, departamento, estado, corte_periodo, url_fuente
            ) VALUES ('211337530015', 'RUT_UY', '211337530015', '211337530015', '',
                      'EMPRESA OFICIAL RUPE S.A.', 'URUGUAY', 'Av 18 de Julio 1000',
                      'Montevideo', 'Montevideo', 'ACTIVO', 'Nov 2026', 'https://catalogodatos.gub.uy/')
            """
        )
        # Compras adjudicaciones
        c.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw, uc_raw,
                tipo_compra, metodo, estado, titulo,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo, proveedor_id_masked, proveedor_ci_hash,
                moneda, monto, monto_source, is_amount_anomaly, url_oficial
            ) VALUES (?, 0, 2026, '2026-06-01', ?, ?, ?, 'Compra Directa', 'direct', 'adjudicada', 'Test',
                      ?, ?, ?, ?, ?, 'UYU', 50000, 'award_value', 0, 'https://comprasestatales.gub.uy/1')
            """,
            [
                # 1. Ambiguous without buyer_id_raw -> must stay NULL + go to review
                ("ocds-ambig", "", "Dirección General de Secretaría", "Dirección General de Secretaría",
                 "EMPRESA VIEJO NOMBRE SA", "211337530015", "RUT_UY", "211337530015", ""),
                # 2. Disambiguated WITH buyer_id_raw pointing to Inciso 12 UE 001 (MSP)
                ("ocds-msp-ok", "UY-INC-12-UE-001", "Dirección General de Secretaría", "Dirección General de Secretaría",
                 "EMPRESA VIEJO NOMBRE SA", "211337530015", "RUT_UY", "211337530015", ""),
                # 3. Accounting inciso collision must resolve uniquely to MRREE
                ("ocds-mrree", "", "Ministerio de Relaciones Exteriores", "Ministerio de Relaciones Exteriores",
                 "EMPRESA VIEJO NOMBRE SA", "211337530015", "RUT_UY", "211337530015", ""),
                # 4. Contaduría General de la Nación must resolve uniquely to UE under MEF (not Inciso 20)
                ("ocds-cgn", "", "Contaduría General de la Nación", "Contaduría General de la Nación",
                 "EMPRESA VIEJO NOMBRE SA", "211337530015", "RUT_UY", "211337530015", ""),
                # 5. Correo typo alias
                ("ocds-correo", "", "Adminstración Nacional de Correos", "Adminstración Nacional de Correos",
                 "EMPRESA VIEJO NOMBRE SA", "211337530015", "RUT_UY", "211337530015", ""),
                # 6. UE child (Hospital Maciel under ASSE) + C.I. supplier (no entity created!)
                ("ocds-maciel", "", "Hospital Maciel", "Hospital Maciel",
                 "JUAN PEREZ", "***7026-1", "CI_UY", "***7026-1", "abc123hash"),
            ],
        )
        # UAIP reservas
        c.execute(
            """
            INSERT INTO uaip_reservas(
                ckan_id, anio_informe, mes_informe, inciso_raw, organismo_raw,
                nombre_corto, grupo_organismos, reserva, contenido_tematico, url_fuente
            ) VALUES ('uaip-1', '2025', '06', 'Ministerio de Salud Pública', 'Dirección General de Secretaría',
                      'MSP', 'Administración Central', 'Reserva', 'Expediente reservado', 'https://catalogodatos.gub.uy/')
            """
        )
        # Trámites
        c.execute(
            """
            INSERT INTO tramites_estado(id, nombre, institucion, institucion_padre, url_tramite)
            VALUES ('tr-1', 'Trámite de prueba', 'MSP', 'Ministerio de Salud Pública', 'https://www.gub.uy/tramites/1')
            """
        )
        # Datasets
        c.execute(
            """
            INSERT INTO datasets_catalogo(id, name, title, organization, url)
            VALUES ('ds-1', 'ds-test', 'Dataset MSP', 'Ministerio de Salud Publica', 'https://catalogodatos.gub.uy/dataset/ds-test')
            """
        )
        # Parlamento diputados & pedidos
        c.executemany(
            """
            INSERT INTO parlamento_diputados(nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente)
            VALUES (?, 'Varón', 50, ?, 'Montevideo', '1', 'https://catalogodatos.gub.uy/')
            """,
            [
                ("SALLE LORIER, GUSTAVO", "Identidad Soberana"),
                ("SALLE, NICOLLE", "Identidad Soberana"),
                ("PEREZ GOMEZ, JUAN", "Nacional"),
                ("PEREZ SILVA, JUAN", "Frente Amplio"),
            ],
        )
        c.executemany(
            """
            INSERT INTO parlamento_pedidos(organismo, fecha, autores, tema, estado, url_fuente)
            VALUES (?, '2026-05-01', ?, 'Pedido de prueba', 'VENCIDO', 'https://catalogodatos.gub.uy/')
            """,
            [
                ("MINISTERIO DE SALUD PÚBLICA", "Gustavo Salle Lorier +  Nicolle Salle"),
                ("MINISTERIO DE SALUD PÚBLICA", "Juan Pérez"),  # ambiguous!
                ("MINISTERIO DE SALUD PÚBLICA", "Persona Inexistente XYZ"),  # unmatched!
            ],
        )
        c.commit()

    def test_resolve_entities_idempotent_and_strict(self):
        import resolver  # type: ignore

        stats1 = resolver.resolve_entities(self.conn)
        cnt1 = self.conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
        ids1 = {r[0] for r in self.conn.execute("SELECT entity_id FROM entities").fetchall()}

        # Re-run must be strictly idempotent
        stats2 = resolver.resolve_entities(self.conn)
        cnt2 = self.conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
        ids2 = {r[0] for r in self.conn.execute("SELECT entity_id FROM entities").fetchall()}
        self.assertEqual(cnt1, cnt2)
        self.assertEqual(ids1, ids2)
        self.assertGreater(stats1["entities_by_type"]["organismo"], 20)
        self.assertEqual(stats2["entities_by_type"]["persona"], 4)

        # Ambiguous "Dirección General de Secretaría" without buyer_id stays NULL and queued in review
        ambig = self.conn.execute(
            "SELECT organismo_entity_id, ue_entity_id FROM compras_adjudicaciones WHERE ocid='ocds-ambig'"
        ).fetchone()
        self.assertIsNone(ambig["organismo_entity_id"])
        rev_ambig = self.conn.execute(
            "SELECT COUNT(*) FROM entity_match_review WHERE source_table='compras_adjudicaciones' AND raw_label='Dirección General de Secretaría'"
        ).fetchone()[0]
        self.assertGreaterEqual(rev_ambig, 1)

        # Disambiguated WITH buyer_id_raw resolves to MSP + UE 12-001
        msp_row = self.conn.execute(
            "SELECT organismo_entity_id, ue_entity_id FROM compras_adjudicaciones WHERE ocid='ocds-msp-ok'"
        ).fetchone()
        self.assertEqual(msp_row["organismo_entity_id"], "org:inciso-12")
        self.assertEqual(msp_row["ue_entity_id"], "ue:12-001")

        # Accounting Incisos 20-24 do NOT cause ambiguity
        mrree = self.conn.execute(
            "SELECT organismo_entity_id FROM compras_adjudicaciones WHERE ocid='ocds-mrree'"
        ).fetchone()
        self.assertEqual(mrree["organismo_entity_id"], "org:inciso-06")

        cgn = self.conn.execute(
            "SELECT organismo_entity_id, ue_entity_id FROM compras_adjudicaciones WHERE ocid='ocds-cgn'"
        ).fetchone()
        self.assertEqual(cgn["organismo_entity_id"], "org:inciso-05")
        self.assertEqual(cgn["ue_entity_id"], "ue:05-002")

        # Known typo alias for Correo Uruguayo resolves cleanly
        correo = self.conn.execute(
            "SELECT organismo_entity_id FROM compras_adjudicaciones WHERE ocid='ocds-correo'"
        ).fetchone()
        self.assertEqual(correo["organismo_entity_id"], "org:correo")

        # Hospital Maciel UE resolves with parent ASSE (org:inciso-29)
        maciel = self.conn.execute(
            "SELECT organismo_entity_id, ue_entity_id FROM compras_adjudicaciones WHERE ocid='ocds-maciel'"
        ).fetchone()
        self.assertEqual(maciel["organismo_entity_id"], "org:inciso-29")
        self.assertEqual(maciel["ue_entity_id"], "ue:29-005")
        maciel_ent = self.conn.execute(
            "SELECT entity_type, parent_entity_id FROM entities WHERE entity_id='ue:29-005'"
        ).fetchone()
        self.assertEqual(maciel_ent["entity_type"], "ue")
        self.assertEqual(maciel_ent["parent_entity_id"], "org:inciso-29")

        # Provider canonical name comes from RUPE; C.I. supplier creates NO entity
        prov = self.conn.execute(
            "SELECT canonical_name, canonical_key FROM entities WHERE entity_id='prov:rut-211337530015'"
        ).fetchone()
        self.assertIsNotNone(prov)
        self.assertEqual(prov["canonical_name"], "EMPRESA OFICIAL RUPE S.A.")
        ci_prov_cnt = self.conn.execute(
            "SELECT COUNT(*) FROM entities WHERE entity_type='proveedor' AND entity_id != 'prov:rut-211337530015'"
        ).fetchone()[0]
        self.assertEqual(ci_prov_cnt, 0)
        # C.I. must not appear in entity_search_fts
        ci_fts = self.conn.execute(
            "SELECT COUNT(*) FROM entity_search_fts WHERE entity_search_fts MATCH '\"7026\"*'"
        ).fetchone()[0]
        self.assertEqual(ci_fts, 0)

        # Pedido co-authors split by '+' match uniquely; ambiguous/unmatched stay NULL + review
        pa_rows = self.conn.execute(
            "SELECT autor_raw, persona_entity_id, confidence FROM pedido_autores ORDER BY autor_raw"
        ).fetchall()
        pa_map = {r["autor_raw"]: r for r in pa_rows}
        self.assertIsNotNone(pa_map["Gustavo Salle Lorier"]["persona_entity_id"])
        self.assertEqual(pa_map["Gustavo Salle Lorier"]["confidence"], "verified_rule")
        self.assertIsNotNone(pa_map["Nicolle Salle"]["persona_entity_id"])
        self.assertNotEqual(
            pa_map["Gustavo Salle Lorier"]["persona_entity_id"],
            pa_map["Nicolle Salle"]["persona_entity_id"],
        )
        self.assertIsNone(pa_map["Juan Pérez"]["persona_entity_id"])
        self.assertIsNone(pa_map["Persona Inexistente XYZ"]["persona_entity_id"])

        rev_pers = self.conn.execute(
            "SELECT raw_label FROM entity_match_review WHERE source_table='parlamento_pedidos'"
        ).fetchall()
        rev_labels = {r[0] for r in rev_pers}
        self.assertIn("Juan Pérez", rev_labels)
        self.assertIn("Persona Inexistente XYZ", rev_labels)

        # UAIP reserva resolved to MSP
        uaip_ent = self.conn.execute(
            "SELECT organismo_entity_id FROM uaip_reservas WHERE ckan_id='uaip-1'"
        ).fetchone()
        self.assertEqual(uaip_ent["organismo_entity_id"], "org:inciso-12")

        # sync_metadata records entity_resolver
        sm = self.conn.execute(
            "SELECT status, rows_after FROM sync_metadata WHERE source='entity_resolver'"
        ).fetchone()
        self.assertIsNotNone(sm)
        self.assertEqual(sm["status"], "ok")
        self.assertEqual(sm["rows_after"], cnt2)


if __name__ == "__main__":
    unittest.main()
