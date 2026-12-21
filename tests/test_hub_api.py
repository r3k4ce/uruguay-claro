"""TDD tests for hub_queries.py and FastAPI /api/hub/* + SPA deep-link routes."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestHubApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_hub.db"
        import db
        import resolver

        self.db = db
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)
        self._seed()
        resolver.resolve_entities(self.conn)
        self.conn.commit()
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def _seed(self):
        c = self.conn
        c.executemany(
            """
            INSERT INTO presupuesto_gastos(
                anio_base, institucion_cod, inst_desc, clasificacion_inciso,
                unidad_ejecutora, ue_desc, programa_cod, programa_desc,
                tipo_gasto, monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
            ) VALUES (2025, ?, ?, ?, ?, ?, '100', 'Atención de salud', 'Funcionamiento', 1000, 1200, 1300, 1400, 1500)
            """,
            [
                ("12", "Ministerio de Salud Pública", "Administración Central", "001", "Dirección General de Secretaría"),
                ("29", "Administración de los Servicios de Salud del Estado", "Organismos del Art. 220", "001", "Dirección de Administración"),
                ("29", "Administración de los Servicios de Salud del Estado", "Organismos del Art. 220", "005", "Hospital Maciel"),
            ],
        )
        c.execute(
            """
            INSERT INTO puestos_trabajo(
                anio, inciso, institucion, unidad_ejecutora, desc_ue,
                escalafon, grado, denominacion, ocupado, vacante, importe_tot
            ) VALUES (2025, '12', 'MSP', '001', 'Dirección General de Secretaría', 'P', '1', 'Ministro', 1, 0, 350000)
            """
        )
        c.execute(
            """
            INSERT INTO rupe_proveedores(
                id_raw, id_tipo, rut_12, id_masked, ci_hash, denominacion,
                pais, domicilio, localidad, departamento, estado, corte_periodo, url_fuente
            ) VALUES
            ('211337530015', 'RUT_UY', '211337530015', '211337530015', '', 'PROVEEDOR SALUD SA', 'URUGUAY', 'Av Italia 100', 'Montevideo', 'Montevideo', 'ACTIVO', 'Nov 2026', 'https://catalogodatos.gub.uy/'),
            ('210129120014', 'RUT_UY', '210129120014', '210129120014', '', 'SOLO RUPE SRL', 'URUGUAY', 'Calle 2', 'Salto', 'Salto', 'ACTIVO', 'Nov 2026', 'https://catalogodatos.gub.uy/')
            """
        )
        db_mod = self.db
        db_mod.rebuild_rupe_fts(c)
        c.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw, uc_raw,
                tipo_compra, metodo, estado, titulo,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo, proveedor_id_masked, proveedor_ci_hash,
                moneda, monto, monto_source, is_amount_anomaly, anomaly_reason, url_oficial
            ) VALUES (?, 0, 2026, '2026-08-01', ?, ?, ?, ?, 'direct', 'adjudicada', 'Insumos',
                      ?, ?, ?, ?, ?, ?, ?, 'award_value', ?, ?, 'https://www.comprasestatales.gub.uy/consultas/detalle/mostrar-llamado/1/id/1')
            """,
            [
                ("ocds-a1", "UY-INC-29-UE-005", "Hospital Maciel", "Hospital Maciel", "Compra Directa",
                 "PROVEEDOR SALUD SA", "211337530015", "RUT_UY", "211337530015", "", "UYU", 200000.0, 0, ""),
                ("ocds-a2", "UY-INC-29-UE-005", "Hospital Maciel", "Hospital Maciel", "Licitación Pública",
                 "PROVEEDOR SALUD SA", "211337530015", "RUT_UY", "211337530015", "", "USD", 10000.0, 0, ""),
                # Quarantined UTE anomaly
                ("ocds-u1", "", "UTE", "UTE", "Licitación Abreviada",
                 "PROVEEDOR SALUD SA", "211337530015", "RUT_UY", "211337530015", "", "UYU", 12_265_830_000.0, 1, "LA superior a $U 500M"),
                # C.I. supplier
                ("ocds-c1", "", "OSE", "OSE", "Compra Directa",
                 "JUAN PEREZ", "***7026-1", "CI_UY", "***7026-1", "hash1", "UYU", 15000.0, 0, ""),
            ],
        )
        c.execute(
            """
            INSERT INTO parlamento_diputados(nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente)
            VALUES ('SALLE LORIER, GUSTAVO', 'Varón', 65, 'Identidad Soberana', 'Montevideo', '18010', 'https://catalogodatos.gub.uy/')
            """
        )
        c.execute(
            """
            INSERT INTO parlamento_remuneraciones(camara, escalafon, cargo, plazas, ocupados, vacantes, total_nominal, url_fuente)
            VALUES ('Cámara de Representantes', 'P - Político', 'Representante Nacional', 99, 99, 0, 399346.0, 'https://catalogodatos.gub.uy/')
            """
        )
        c.execute(
            """
            INSERT INTO parlamento_pedidos(organismo, fecha, autores, tema, estado, url_oficio, url_contestacion, url_fuente)
            VALUES ('MINISTERIO DE SALUD PÚBLICA', '2026-07-10', 'Gustavo Salle Lorier', 'Compra de medicamentos', 'VENCIDO', 'https://parlamento.gub.uy/oficio', '', 'https://catalogodatos.gub.uy/')
            """
        )
        c.execute(
            """
            INSERT INTO tramites_estado(id, nombre, institucion, institucion_padre, url_tramite)
            VALUES ('tr-1', 'Carné de salud', 'MSP', 'Ministerio de Salud Pública', 'https://www.gub.uy/tramites/carne-salud')
            """
        )
        db_mod.rebuild_tramites_fts(c)
        c.execute(
            """
            INSERT INTO uaip_reservas(ckan_id, anio_informe, inciso_raw, organismo_raw, reserva, contenido_tematico, url_fuente)
            VALUES ('u-1', '2025', 'Ministerio de Salud Pública', 'MSP', 'Reserva', 'Contrato reservado', 'https://catalogodatos.gub.uy/')
            """
        )
        c.commit()

    def test_overview_excludes_anomalies_and_separates_currencies(self):
        import hub_queries  # type: ignore

        ov = hub_queries.get_hub_overview(self.conn)
        self.assertEqual(ov["compras_totales_por_moneda"]["UYU"]["total"], 215000.0)
        self.assertEqual(ov["compras_totales_por_moneda"]["USD"]["total"], 10000.0)
        self.assertEqual(ov["anomalias_excluidas_count"], 1)
        self.assertGreater(ov["counts"]["organismos"], 20)
        self.assertEqual(ov["counts"]["personas"], 1)

    def test_search_blocks_ci_and_finds_entities_plus_rupe_fallback(self):
        import hub_queries  # type: ignore

        blocked = hub_queries.search_hub(self.conn, "41624853")
        self.assertTrue(blocked["blocked_privacy"])
        self.assertEqual(blocked["organismos"], [])
        self.assertEqual(blocked["proveedores"], [])

        res_org = hub_queries.search_hub(self.conn, "ASSE")
        self.assertTrue(any(o["slug"] == "asse" for o in res_org["organismos"]))

        # RUPE-only supplier (no ARCE awards) found via rupe_fts fallback
        res_rupe = hub_queries.search_hub(self.conn, "SOLO RUPE")
        self.assertTrue(any(p["rut"] == "210129120014" for p in res_rupe["proveedores"]))

    def test_organismo_rollup_vs_ue_and_non_applicable_honesty(self):
        import hub_queries  # type: ignore

        # Parent ASSE consolidates Hospital Maciel purchase without double counting
        asse = hub_queries.get_organismo_profile(self.conn, "asse")
        self.assertIsNotNone(asse)
        self.assertEqual(asse["compras"]["totales_por_moneda"]["UYU"]["total"], 200000.0)
        self.assertEqual(asse["compras"]["totales_por_moneda"]["USD"]["total"], 10000.0)
        self.assertEqual(asse["puestos"]["disponible"], False)  # Art. 220 not in Admin Central puestos
        self.assertTrue(asse["puestos"]["motivo_brecha"])
        self.assertTrue(any(u["canonical_name"] == "Hospital Maciel" for u in asse["identidad"]["child_ues"]))

        # Child UE Hospital Maciel links back to parent ASSE
        maciel_slug = [u["slug"] for u in asse["identidad"]["child_ues"] if u["canonical_name"] == "Hospital Maciel"][0]
        maciel = hub_queries.get_organismo_profile(self.conn, maciel_slug)
        self.assertIsNotNone(maciel)
        self.assertEqual(maciel["identidad"]["parent"]["slug"], "asse")
        self.assertEqual(maciel["compras"]["totales_por_moneda"]["UYU"]["total"], 200000.0)

        # UTE (Art. 221): Presupuesto and Puestos are unavailable (not 0), anomaly excluded from totals
        ute = hub_queries.get_organismo_profile(self.conn, "ute")
        self.assertIsNotNone(ute)
        self.assertFalse(ute["presupuesto"]["disponible"])
        self.assertFalse(ute["puestos"]["disponible"])
        self.assertEqual(ute["compras"]["anomalias_excluidas_count"], 1)
        self.assertNotIn("UYU", ute["compras"]["totales_por_moneda"])

        # MSP: has Presupuesto, Puestos P/Q, Pedidos with clickable author, Trámite, UAIP
        msp = hub_queries.get_organismo_profile(self.conn, "ministerio-de-salud-publica")
        self.assertIsNotNone(msp)
        self.assertTrue(msp["presupuesto"]["disponible"])
        self.assertTrue(msp["puestos"]["disponible"])
        self.assertEqual(msp["puestos"]["escalafones_pq"]["total_ocupados"], 1)
        self.assertEqual(msp["pedidos_informes"]["total_pedidos"], 1)
        self.assertEqual(msp["pedidos_informes"]["tasa_no_respuesta_pct"], 100.0)
        self.assertEqual(msp["pedidos_informes"]["items"][0]["autores_resueltos"][0]["slug"], "gustavo-salle-lorier")
        self.assertEqual(msp["uaip_reservas"]["total"], 1)
        self.assertEqual(msp["tramites"]["total"], 1)

    def test_proveedor_and_persona_profiles_and_readonly_mode(self):
        import hub_queries  # type: ignore

        ro_conn = self.db.get_conn(readonly=True, db_path=self.db_path)
        try:
            prov = hub_queries.get_proveedor_profile(ro_conn, "211337530015")
            self.assertIsNotNone(prov)
            self.assertEqual(prov["rupe"]["estado"], "ACTIVO")
            self.assertEqual(prov["totales_por_moneda"]["UYU"]["total"], 200000.0)
            self.assertEqual(prov["anomalias_excluidas_count"], 1)
            self.assertEqual(prov["concentracion_por_moneda"]["UYU"][0]["organismo_slug"], "asse")
            self.assertEqual(prov["concentracion_por_moneda"]["UYU"][0]["pct_total"], 100.0)

            # RUPE-only supplier still renders cleanly with 0 ARCE 2026 awards
            solo = hub_queries.get_proveedor_profile(ro_conn, "210129120014")
            self.assertIsNotNone(solo)
            self.assertEqual(solo["rupe"]["denominacion"], "SOLO RUPE SRL")
            self.assertEqual(solo["totales_por_moneda"], {})

            # C.I. rejected
            self.assertIsNone(hub_queries.get_proveedor_profile(ro_conn, "C10670261"))

            # Persona profile
            pers = hub_queries.get_persona_profile(ro_conn, "gustavo-salle-lorier")
            self.assertIsNotNone(pers)
            self.assertEqual(pers["pedidos_informes"]["total_pedidos"], 1)
            self.assertEqual(pers["pedidos_informes"]["por_organismo"][0]["organismo_slug"], "ministerio-de-salud-publica")
            self.assertEqual(pers["escala_salarial_cargo"]["total_nominal"], 399346.0)
            self.assertTrue(len(pers["brechas_conocidas"]) >= 2)
        finally:
            ro_conn.close()

    def test_qa_regressions_budget_zero_uaip_dedup_snippets_and_counts(self):
        import hub_queries

        # 1. Seed a 0-amount award for PROVEEDOR SALUD SA (mirrors IZASA 197 + 2 = 199)
        self.conn.execute(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw, uc_raw,
                tipo_compra, metodo, estado, titulo,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo, proveedor_id_masked, proveedor_ci_hash,
                moneda, monto, monto_source, is_amount_anomaly, anomaly_reason, url_oficial
            ) VALUES ('ocds-zero', 0, 2026, '2026-08-05', 'UY-INC-29-UE-005', 'Hospital Maciel', 'Hospital Maciel',
                      'Compra Directa', 'direct', 'adjudicada', 'Sin monto <(>test<)>',
                      'PROVEEDOR SALUD SA', '211337530015', 'RUT_UY', '211337530015', '', 'UYU', 0.0, 'none', 0, '',
                      'https://www.comprasestatales.gub.uy/consultas/detalle/mostrar-llamado/1/id/99')
            """
        )
        # 2. Seed all-zero 2025 budget for MSP
        self.conn.execute("UPDATE presupuesto_gastos SET monto_2025 = 0 WHERE institucion_cod = '12'")
        # 3. Seed duplicate UAIP 2016 row + malformed year row
        self.conn.execute(
            """
            INSERT INTO uaip_reservas(ckan_id, anio_informe, mes_informe, inciso_raw, organismo_raw, reserva, contenido_tematico, resolucion, url_fuente)
            VALUES
              ('u-dup-1', '2016', '2', 'Ministerio de Salud Pública', 'MSP', 'Reserva', 'Tema dup', 'RES 1', 'https://catalogodatos.gub.uy/'),
              ('u-dup-2', '2016', '2', 'Ministerio de Salud Pública', 'MSP', 'Reserva', 'Tema dup', 'RES 1', 'https://catalogodatos.gub.uy/'),
              ('u-bad-yr', 'BCU - plan', '2', 'Ministerio de Salud Pública', 'MSP', 'Reserva', 'Basura', 'S/D', 'https://catalogodatos.gub.uy/')
            """
        )
        self.conn.execute(
            "UPDATE tramites_estado SET que_es = 'Permite gestionar el carné de salud laboral en Uruguay.' WHERE id = 'tr-1'"
        )
        self.db.rebuild_tramites_fts(self.conn)
        import resolver
        resolver.resolve_entities(self.conn)
        self.conn.commit()

        # Verify proveedor counts reconcile con_monto vs sin_monto
        prov = hub_queries.get_proveedor_profile(self.conn, "211337530015")
        uyu = prov["totales_por_moneda"]["UYU"]
        self.assertEqual(uyu["cantidad_con_monto"], 1)
        self.assertEqual(uyu["cantidad_sin_monto"], 1)
        self.assertEqual(uyu["cantidad"], 2)

        # Verify 2025=0 omitted from MSP budget years
        msp = hub_queries.get_organismo_profile(self.conn, "ministerio-de-salud-publica")
        self.assertNotIn("2025", msp["presupuesto"]["totales_por_anio"])
        self.assertIn("2026", msp["presupuesto"]["totales_por_anio"])

        # Verify UAIP deduplicated + malformed year removed + warning present for 2016 rows
        uaip = msp["uaip_reservas"]
        self.assertEqual(uaip["total"], 2)  # 'u-1' (2025) + 1 deduped '2016' row (u-bad-yr dropped!)
        self.assertTrue(uaip.get("calidad_aviso"))

        # Verify search returns tramite snippet
        sr = hub_queries.search_hub(self.conn, "carne")
        self.assertTrue(sr["tramites"])
        self.assertIn("carné de salud", sr["tramites"][0].get("extracto", "").lower())

    def test_app_routes_registered(self):
        import app as app_mod

        paths = {r.path for r in app_mod.app.routes}
        for expected in (
            "/api/hub/overview",
            "/api/hub/search",
            "/api/hub/organismos",
            "/api/hub/organismo/{slug}",
            "/api/hub/organismo/{slug}/tcr",
            "/api/hub/proveedores",
            "/api/hub/proveedor/{rut}",
            "/api/hub/personas",
            "/api/hub/persona/{slug}",
            "/organismos",
            "/organismo/{slug}",
            "/proveedores",
            "/proveedor/{rut}",
            "/personas",
            "/persona/{slug}",
        ):
            self.assertIn(expected, paths)


if __name__ == "__main__":
    unittest.main()
