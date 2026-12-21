"""TDD tests for Phase 2 Hub queries & API endpoints (/personas?camara=..., /persona, /organismo DDJJ, /jutep)."""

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


class TestPhase2HubApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "api2.db"
        self.curated_path = Path(self.tmp.name) / "curated.json"
        self.curated_path.write_text("[]", encoding="utf-8")

        import db
        import resolver
        import hub_queries

        self.db = db
        self.hq = hub_queries
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)

        # Remuneraciones
        self.conn.execute(
            """
            INSERT INTO parlamento_remuneraciones(camara, escalafon, cargo, total_nominal, url_fuente)
            VALUES ('Cámara de Senadores', 'A', 'Vicepresidente', 797987.0, 'https://parlamento.test/rem-s')
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_remuneraciones(camara, escalafon, cargo, total_nominal, url_fuente)
            VALUES ('Cámara de Senadores', 'A', 'Senador', 399346.0, 'https://parlamento.test/rem-s')
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_remuneraciones(camara, escalafon, cargo, total_nominal, url_fuente)
            VALUES ('Cámara de Representantes', 'A', 'Representante Nacional', 350000.0, 'https://parlamento.test/rem-d')
            """
        )
        # Legislators
        self.conn.execute(
            """
            INSERT INTO parlamento_senadores(cuerpo, cargo, nombre, lema, sustituciones, url_fuente)
            VALUES ('Cámara de Senadores', 'Presidenta', 'Cosse, Carolina', 'PARTIDO FRENTE AMPLIO', '', 'https://parlamento.test/sen')
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_senadores(cuerpo, cargo, nombre, lema, sustituciones, url_fuente)
            VALUES ('Cámara de Senadores', '', 'Alvarez, Juan', 'PARTIDO FRENTE AMPLIO', '', 'https://parlamento.test/sen')
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_diputados(nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente)
            VALUES ('GOMEZ, LUIS', 'M', 50, 'Nacional', 'Montevideo', '404', 'https://parlamento.test/dip')
            """
        )
        # Attendance
        self.conn.execute(
            """
            INSERT INTO parlamento_asistencias(
                camara, legislatura, nombre, citaciones, asistencias, porcentaje_asistencias,
                faltas_con_aviso, faltas_sin_aviso, no_citado_licencia, pasajes_presidente
            ) VALUES ('Cámara de Senadores', '50', 'Alvarez, Juan', 20, 19, 95.0, 1, 0, 2, 0)
            """
        )
        # Proyectos
        self.conn.execute(
            """
            INSERT INTO parlamento_proyectos(fecha, asunto, carpetas, titulo, url_ficha, url_fuente)
            VALUES ('2026-12-15', '176916', 'CSS: 786 / 2026', 'PROCEDIMIENTOS ADMINISTRATIVOS. Regulación',
                    'https://parlamento.gub.uy/documentosyleyes/ficha-asunto/176916', 'https://parlamento.test/proy')
            """
        )
        # JUTEP DDJJ & Omisos
        self.conn.execute(
            """
            INSERT INTO jutep_declaraciones(
                nombre, cargo, organismo, categoria, anio, tipo_declaracion,
                titulo_pagina, url_pagina, url_pdf, apellidos_pdf, nombres_pdf, metodo_extraccion
            ) VALUES (
                'Alvarez', 'Senador/a', 'Cámara de Senadores', 'Declaraciones Juradas', 2025, 'inicio',
                'DDJJ - Cámara de Senadores 2025', 'https://jutep.test/s', 'https://jutep.test/alvarez.pdf',
                'ALVAREZ', 'JUAN', 'pypdf_digital'
            )
            """
        )
        self.conn.execute(
            """
            INSERT INTO jutep_declaraciones(
                nombre, cargo, organismo, categoria, anio, tipo_declaracion,
                titulo_pagina, url_pagina, url_pdf, apellidos_pdf, nombres_pdf, metodo_extraccion
            ) VALUES (
                'Etcheverry', 'Ministro/a', 'Ministerio de Transporte y Obras Públicas', 'Declaraciones Juradas', 2026, 'inicio',
                'DDJJ - Ministerio de Transporte y Obras Públicas 2026', 'https://jutep.test/mtop', 'https://jutep.test/mtop.pdf',
                'ETCHEVERRY LIMA', 'LUCIA INES', 'pypdf_digital'
            )
            """
        )
        self.conn.execute(
            """
            INSERT INTO jutep_omisos(
                tipo_lista, nombre, apellido, organismo_o_partido, cargo_o_departamento,
                anio, fecha_omision, detalle, ci_masked, ci_hash, url_fuente
            ) VALUES (
                'funcionario_omiso', 'ANA LAURA GADEA', 'GADEA', 'INTENDENCIA MUNICIPAL DE DURAZNO', 'DIRECTORA',
                '2000', '2000-06-16', 'C.I.: ***2485-3 · Fecha omisión: 2000-06-16', '***2485-3', 'deadbeef', 'https://jutep.test/om'
            )
            """
        )
        self.conn.commit()
        db.rebuild_proyectos_fts(self.conn)
        db.rebuild_jutep_fts(self.conn)
        with mock.patch.object(resolver, "PERSON_LINKS_CURATED_PATH", self.curated_path):
            resolver.resolve_entities(self.conn)
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_overview_search_personas_organismo_and_jutep(self):
        ov = self.hq.get_hub_overview(self.conn)
        self.assertEqual(ov["counts"]["senadores"], 2)
        self.assertEqual(ov["counts"]["diputados"], 1)
        self.assertEqual(ov["counts"]["proyectos_ley"], 1)
        self.assertEqual(ov["counts"]["jutep_declaraciones"], 2)
        self.assertEqual(ov["counts"]["jutep_omisos"], 1)

        sr = self.hq.search_hub(self.conn, q="procedimientos administrativos")
        self.assertEqual(len(sr["proyectos"]), 1)
        self.assertEqual(sr["proyectos"][0]["asunto"], "176916")

        # Personas filter by camara
        sen_list = self.hq.list_personas(self.conn, camara="senadores")
        self.assertEqual(sen_list["total"], 2)
        dip_list = self.hq.list_personas(self.conn, camara="diputados")
        self.assertEqual(dip_list["total"], 1)

        # Vicepresidenta salary scale
        cosse = self.hq.get_persona_profile(self.conn, "carolina-cosse")
        self.assertIsNotNone(cosse)
        self.assertEqual(cosse["escala_salarial_cargo"]["total_nominal"], 797987.0)
        self.assertFalse(cosse["pedidos_informes"]["disponible"])
        self.assertIn("Senado", cosse["pedidos_informes"]["motivo_brecha"])

        # Senator attendance + DDJJ
        alv = self.hq.get_persona_profile(self.conn, "juan-alvarez")
        self.assertIsNotNone(alv)
        self.assertEqual(alv["escala_salarial_cargo"]["total_nominal"], 399346.0)
        self.assertTrue(alv["asistencias"]["disponible"])
        self.assertEqual(alv["asistencias"]["citaciones"], 20)
        self.assertTrue(alv["declaraciones_jutep"]["disponible"])
        self.assertEqual(len(alv["declaraciones_jutep"]["items"]), 1)

        # Organismo DDJJ de autoridades
        mtop = self.hq.get_organismo_profile(self.conn, "ministerio-de-transporte-y-obras-publicas")
        self.assertIsNotNone(mtop)
        self.assertTrue(mtop["declaraciones_jutep"]["disponible"])
        self.assertEqual(mtop["declaraciones_jutep"]["total"], 1)

        # JUTEP explorer + privacy block
        jd = self.hq.search_jutep_hub(self.conn, tab="declaraciones", q="Alvarez")
        self.assertEqual(jd["total"], 1)
        self.assertEqual(jd["items"][0]["persona_slug"], "juan-alvarez")

        jo = self.hq.search_jutep_hub(self.conn, tab="omisos", q="Gadea")
        self.assertEqual(jo["total"], 1)
        self.assertEqual(jo["items"][0]["ci_masked"], "***2485-3")
        self.assertNotIn("ci_hash", jo["items"][0])

        jb = self.hq.search_jutep_hub(self.conn, tab="omisos", q="41624853")
        self.assertTrue(jb["blocked_privacy"])
        self.assertEqual(jb["items"], [])


if __name__ == "__main__":
    unittest.main()
