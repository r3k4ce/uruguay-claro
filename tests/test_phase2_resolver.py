"""TDD tests for Phase 2 entity resolution: Senadores, cross-chamber asistencias, strict JUTEP linking."""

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


class TestPhase2Resolver(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "res2.db"
        self.curated_path = Path(self.tmp.name) / "curated.json"
        self.curated_path.write_text("[]", encoding="utf-8")

        import db
        import resolver

        self.db = db
        self.resolver = resolver
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)

        # Seed 1 Diputado + 1 Senador + Vicepresidenta
        self.conn.execute(
            """
            INSERT INTO parlamento_diputados(nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente)
            VALUES ('PEREZ GOMEZ, ANA', 'F', 42, 'Nacional', 'Canelones', '404', 'https://parlamento.test/dip')
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_senadores(cuerpo, cargo, nombre, lema, sustituciones, url_fuente)
            VALUES ('Cámara de Senadores', 'Presidenta', 'COSSE, CAROLINA', 'PARTIDO FRENTE AMPLIO', '', 'https://parlamento.test/sen')
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_senadores(cuerpo, cargo, nombre, lema, sustituciones, url_fuente)
            VALUES ('Cámara de Senadores', '', 'PEREZ GOMEZ, ANA', 'PARTIDO COLORADO', '', 'https://parlamento.test/sen')
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_senadores(cuerpo, cargo, nombre, lema, sustituciones, url_fuente)
            VALUES ('Cámara de Senadores', '', 'ALVAREZ LOPEZ, JUAN CARLOS', 'PARTIDO FRENTE AMPLIO', '', 'https://parlamento.test/sen')
            """
        )

        # Attendance rows — same name in BOTH chambers must NOT cross-link!
        self.conn.execute(
            """
            INSERT INTO parlamento_asistencias(camara, legislatura, nombre, citaciones, asistencias, porcentaje_asistencias)
            VALUES ('Cámara de Representantes', '50', 'Perez Gomez, Ana', 10, 9, 90.0)
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_asistencias(camara, legislatura, nombre, citaciones, asistencias, porcentaje_asistencias)
            VALUES ('Cámara de Senadores', '50', 'Perez Gomez, Ana', 20, 18, 90.0)
            """
        )
        self.conn.execute(
            """
            INSERT INTO parlamento_asistencias(camara, legislatura, nombre, citaciones, asistencias, porcentaje_asistencias)
            VALUES ('Cámara de Senadores', '50', 'Cosse, Carolina', 30, 29, 96.7)
            """
        )

        # JUTEP declarations:
        # 1. Digital PDF matching unique Senador (MUST link verified_rule)
        self.conn.execute(
            """
            INSERT INTO jutep_declaraciones(
                nombre, cargo, organismo, categoria, anio, tipo_declaracion,
                titulo_pagina, url_pagina, url_pdf, apellidos_pdf, nombres_pdf, metodo_extraccion
            ) VALUES (
                'Alvarez', 'Senador/a', 'Cámara de Senadores', 'Declaraciones Juradas', 2025, 'inicio',
                'DDJJ - Cámara de Senadores 2025', 'https://jutep.test/s', 'https://jutep.test/alvarez-2025.pdf',
                'ALVAREZ LOPEZ', 'JUAN CARLOS', 'pypdf_digital'
            )
            """
        )
        # 2. Scanned PDF surname-only (MUST NOT auto-link, MUST go to entity_match_review)
        self.conn.execute(
            """
            INSERT INTO jutep_declaraciones(
                nombre, cargo, organismo, categoria, anio, tipo_declaracion,
                titulo_pagina, url_pagina, url_pdf, apellidos_pdf, nombres_pdf, metodo_extraccion
            ) VALUES (
                'Cosse', 'Senador/a', 'Cámara de Senadores', 'Declaraciones Juradas', 2025, 'inicio',
                'DDJJ - Cámara de Senadores 2025', 'https://jutep.test/s', 'https://jutep.test/cosse-scan.pdf',
                '', '', 'escaneado_sin_texto'
            )
            """
        )
        # 3. Digital PDF for Minister of MTOP (must resolve organismo_entity_id, NOT link to any legislator)
        self.conn.execute(
            """
            INSERT INTO jutep_declaraciones(
                nombre, cargo, organismo, categoria, anio, tipo_declaracion,
                titulo_pagina, url_pagina, url_pdf, apellidos_pdf, nombres_pdf, metodo_extraccion
            ) VALUES (
                'Etcheverry', 'Ministro/a', 'Ministerio de Transporte y Obras Públicas', 'Declaraciones Juradas', 2026, 'inicio',
                'DDJJ - Ministerio de Transporte y Obras Públicas 2026', 'https://jutep.test/mtop', 'https://jutep.test/mtop-2026.pdf',
                'ETCHEVERRY LIMA', 'LUCIA INES', 'pypdf_digital'
            )
            """
        )
        # 4. Omiso matching a legislator name (MUST NEVER auto-link)
        self.conn.execute(
            """
            INSERT INTO jutep_omisos(tipo_lista, nombre, apellido, organismo_o_partido, cargo_o_departamento, anio, ci_masked, ci_hash, url_fuente)
            VALUES ('funcionario_omiso', 'JUAN CARLOS ALVAREZ LOPEZ', 'ALVAREZ LOPEZ', 'OTRO ORGANISMO', 'DIRECTOR', '2019', '***1234-5', 'abc', 'https://jutep.test/om')
            """
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_senadores_cross_chamber_asistencias_and_strict_jutep_linking(self):
        with mock.patch.object(self.resolver, "PERSON_LINKS_CURATED_PATH", self.curated_path):
            stats = self.resolver.resolve_entities(self.conn)

        self.assertEqual(stats["entities_by_type"]["persona"], 4)

        # Distinct slugs on dip/sen homonym
        pers = self.conn.execute(
            "SELECT entity_id, slug, metadata_json FROM entities WHERE entity_type='persona'"
        ).fetchall()
        by_id = {r["entity_id"]: r for r in pers}
        dip_id = [k for k in by_id if k.startswith("pers:dip-perez-gomez")][0]
        sen_id = [k for k in by_id if k.startswith("pers:sen-perez-gomez")][0]
        self.assertNotEqual(by_id[dip_id]["slug"], by_id[sen_id]["slug"])
        self.assertTrue(by_id[sen_id]["slug"].endswith("-senado"))

        # Check Vicepresidenta / Presidenta del Senado role preserved
        cosse_id = [k for k in by_id if "cosse" in k][0]
        cosse_meta = json.loads(by_id[cosse_id]["metadata_json"])
        self.assertEqual(cosse_meta["cargo"], "Presidenta")
        self.assertEqual(cosse_meta["partido"], "Frente Amplio")

        # Cross-chamber attendance isolation
        asist_rows = self.conn.execute(
            "SELECT camara, nombre, persona_entity_id, match_confidence FROM parlamento_asistencias"
        ).fetchall()
        asist_map = {(r["camara"], r["nombre"]): (r["persona_entity_id"], r["match_confidence"]) for r in asist_rows}
        self.assertEqual(asist_map[("Cámara de Representantes", "Perez Gomez, Ana")][0], dip_id)
        self.assertEqual(asist_map[("Cámara de Senadores", "Perez Gomez, Ana")][0], sen_id)
        self.assertEqual(asist_map[("Cámara de Senadores", "Cosse, Carolina")][0], cosse_id)

        # JUTEP declarations linking
        decs = {
            r["url_pdf"]: dict(r)
            for r in self.conn.execute(
                "SELECT url_pdf, organismo_entity_id, persona_entity_id, match_confidence FROM jutep_declaraciones"
            ).fetchall()
        }
        alv_id = [k for k in by_id if "alvarez" in k][0]
        self.assertEqual(decs["https://jutep.test/alvarez-2025.pdf"]["persona_entity_id"], alv_id)
        self.assertEqual(decs["https://jutep.test/alvarez-2025.pdf"]["match_confidence"], "verified_rule")
        self.assertEqual(decs["https://jutep.test/alvarez-2025.pdf"]["organismo_entity_id"], "org:poder-legislativo")

        self.assertIsNone(decs["https://jutep.test/cosse-scan.pdf"]["persona_entity_id"])
        self.assertEqual(decs["https://jutep.test/cosse-scan.pdf"]["organismo_entity_id"], "org:poder-legislativo")

        self.assertIsNone(decs["https://jutep.test/mtop-2026.pdf"]["persona_entity_id"])
        self.assertEqual(decs["https://jutep.test/mtop-2026.pdf"]["organismo_entity_id"], "org:inciso-10")

        # Scanned legislative PDF logged in entity_match_review
        rev = self.conn.execute(
            "SELECT raw_label, source_table FROM entity_match_review WHERE source_table='jutep_declaraciones'"
        ).fetchall()
        self.assertEqual(len(rev), 1)
        self.assertIn("Cosse", rev[0]["raw_label"])

        # Curated manual override works cleanly
        self.curated_path.write_text(
            json.dumps(
                [
                    {
                        "url_pdf": "https://jutep.test/cosse-scan.pdf",
                        "persona_entity_id": cosse_id,
                        "reason": "Verificado manualmente contra firma PDF",
                    }
                ]
            ),
            encoding="utf-8",
        )
        with mock.patch.object(self.resolver, "PERSON_LINKS_CURATED_PATH", self.curated_path):
            self.resolver.resolve_entities(self.conn)
        cosse_dec = self.conn.execute(
            "SELECT persona_entity_id, match_confidence FROM jutep_declaraciones WHERE url_pdf='https://jutep.test/cosse-scan.pdf'"
        ).fetchone()
        self.assertEqual(cosse_dec["persona_entity_id"], cosse_id)
        self.assertEqual(cosse_dec["match_confidence"], "curated_manual")


if __name__ == "__main__":
    unittest.main()
