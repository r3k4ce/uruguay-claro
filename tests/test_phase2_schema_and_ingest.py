"""TDD tests for Phase 2 schema extensions, JUTEP privacy guards, and Parlamento/JUTEP parsers."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


EXPECTED_PHASE2_TABLES = {
    "parlamento_senadores",
    "parlamento_asistencias",
    "parlamento_proyectos",
    "parlamento_proyectos_fts",
    "jutep_pdf_meta",
}


class TestPhase2SchemaAndPrivacy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "phase2.db"
        import db

        self.db = db
        self.conn = db.get_conn(readonly=False, db_path=self.db_path)
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_init_db_creates_phase2_tables_and_columns(self):
        tables = {
            r[0]
            for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            ).fetchall()
        }
        missing = EXPECTED_PHASE2_TABLES - tables
        self.assertEqual(missing, set(), f"Missing Phase 2 tables: {missing}")

        dec_cols = {
            r[1] for r in self.conn.execute("PRAGMA table_info(jutep_declaraciones)").fetchall()
        }
        for col in (
            "organismo_entity_id",
            "persona_entity_id",
            "match_confidence",
            "apellidos_pdf",
            "nombres_pdf",
            "metodo_extraccion",
        ):
            self.assertIn(col, dec_cols)

        om_cols = {
            r[1] for r in self.conn.execute("PRAGMA table_info(jutep_omisos)").fetchall()
        }
        for col in ("ci_masked", "ci_hash", "apellido", "fecha_omision"):
            self.assertIn(col, om_cols)

    def test_scrub_legacy_ci_masks_jutep_omisos_and_blocks_ci_search(self):
        self.conn.execute(
            """
            INSERT INTO jutep_omisos(tipo_lista, nombre, organismo_o_partido, cargo_o_departamento, anio, detalle, url_fuente)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "funcionario_omiso",
                "4162485",
                "3",
                "ANA LAURA",
                "GADEA",
                "Nro DOCUMENTO: 4162485 · DIGITO: 3 · NOMBRE: ANA LAURA · APELLIDO: GADEA",
                "https://catalogodatos.gub.uy/dataset/jutep-funcionarios_declarados_omisos",
            ),
        )
        self.conn.commit()

        scrubbed = self.db.scrub_legacy_ci(self.conn)
        self.assertGreaterEqual(scrubbed, 1)

        row = self.conn.execute(
            "SELECT nombre, organismo_o_partido, cargo_o_departamento, detalle, ci_masked, ci_hash FROM jutep_omisos LIMIT 1"
        ).fetchone()
        self.assertNotIn("4162485", str(row["nombre"]))
        self.assertNotIn("4162485", str(row["detalle"]))
        self.assertEqual(row["ci_masked"], "***2485-3")
        self.assertTrue(len(str(row["ci_hash"])) == 64)

        res = self.db.search_jutep(self.conn, query="41624853")
        self.assertTrue(res.get("blocked_privacy"))
        self.assertEqual(res.get("omisos"), [])
        self.assertEqual(res.get("declaraciones"), [])

    def test_rebuild_proyectos_fts_matches_title(self):
        self.conn.execute(
            """
            INSERT INTO parlamento_proyectos(fecha, asunto, carpetas, titulo, url_ficha, url_fuente)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "2026-12-15",
                "176916",
                "CSS: 786 / 2026",
                "PROCEDIMIENTOS ADMINISTRATIVOS. Regulación (PROYECTO DE LEY)",
                "https://parlamento.gub.uy/documentosyleyes/ficha-asunto/176916",
                "https://parlamento.gub.uy/",
            ),
        )
        self.conn.commit()
        self.db.rebuild_proyectos_fts(self.conn)
        hits = self.conn.execute(
            "SELECT COUNT(*) FROM parlamento_proyectos_fts WHERE parlamento_proyectos_fts MATCH '\"administrativos\"*'"
        ).fetchone()[0]
        self.assertEqual(hits, 1)


class TestPhase2Parsers(unittest.TestCase):
    def test_parse_parlamento_senadores_csv(self):
        import ingest

        sample = (
            'Cuerpo,Cargo,"Apellido, Nombre",Lema,Sustituciones\n'
            '"Cámara de Senadores",Presidenta,"Cosse, Carolina","PARTIDO FRENTE AMPLIO",\n'
            '"Cámara de Senadores",,"Abracinskas, Lilian","PARTIDO FRENTE AMPLIO","Abracinskas, Lilian sustituye al Senador Andrade, Oscar"\n'
            '"Cámara de Senadores",,,"PARTIDO NACIONAL",\n'
        )
        rows = ingest.parse_parlamento_senadores_csv(sample, "https://example.test/sen")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][1], "Presidenta")
        self.assertEqual(rows[0][2], "Cosse, Carolina")
        self.assertEqual(rows[0][3], "PARTIDO FRENTE AMPLIO")
        self.assertEqual(rows[1][2], "Abracinskas, Lilian")

    def test_parse_parlamento_asistencias_csv_strips_tab_and_skips_blank(self):
        import ingest

        sample = (
            'Nombre,Citaciones,Asistencias,"Porcentaje de asistencias","Faltas c/Aviso\t",'
            '"Porcentaje de faltas","Cantidad de faltas sin aviso","Porcentaje de faltas s/ aviso",'
            '"No citado por Licencia","Pasajes a Presidente de la República"\n'
            '",",4,4,100,0,0,0,0,0,0\n'
            '"Abbondanza Mendaro, Florencia",16,15,93.75,1,6.25,0,0,2,0\n'
            '"",1,1,100,0,0,0,0,0,0\n'
        )
        rows = ingest.parse_parlamento_asistencias_csv(
            sample, "Cámara de Representantes", "50", "https://example.test/asist"
        )
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r[0], "Cámara de Representantes")
        self.assertEqual(r[2], "Abbondanza Mendaro, Florencia")
        self.assertEqual(r[3], 16)
        self.assertEqual(r[4], 15)
        self.assertAlmostEqual(r[5], 93.75, places=2)
        self.assertEqual(r[6], 1)  # faltas_con_aviso
        self.assertEqual(r[8], 0)  # faltas_sin_aviso
        self.assertEqual(r[10], 2)  # no_citado_licencia

    def test_parse_parlamento_proyectos_csv(self):
        import ingest

        sample = (
            'Fecha,Asunto,Carpetas,Titulo\n'
            '2026-12-15,176093,"CSS   : 790 / 2026","BAMIDAL S.A. SEGURO DE DESEMPLEO (PROYECTO DE LEY)"\n'
            '2026-12-14,,"CSS : 1 / 2026","Sin asunto"\n'
        )
        rows = ingest.parse_parlamento_proyectos_csv(sample, "https://example.test/proy")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "176093")
        self.assertEqual(rows[0][4], "https://parlamento.gub.uy/documentosyleyes/ficha-asunto/176093")

    def test_extract_jutep_page_title_uses_title_tag(self):
        import ingest

        html = (
            "<html><head><title>Publicación de Declaraciones Juradas de Bienes e Ingresos - "
            "Cámara de Senadores 2025 | Junta de Transparencia y Ética Pública</title></head>"
            "<body><h1>Junta de Transparencia y Ética Pública</h1></body></html>"
        )
        title, org = ingest.extract_jutep_page_title(html)
        self.assertIn("Cámara de Senadores 2025", title)
        self.assertEqual(org, "Cámara de Senadores")

    def test_extract_organismo_from_jutep_title_handles_year_ranges_and_spacing(self):
        import ingest

        cases = [
            (
                "Publicación de Declaraciones Juradas de Bienes e Ingresos - Ministerio de Transporte y Obras Públicas (2025-2030)",
                "Ministerio de Transporte y Obras Públicas",
            ),
            (
                "Publicación de Declaraciones Juradas de Bienes e Ingresos - UTE - (2020-2025)",
                "UTE",
            ),
            (
                "Publicación Declaraciones Juradas de Bienes e Ingresos -Administración de los Servicios de Salud del Estado (2025-2030)",
                "Administración de los Servicios de Salud del Estado",
            ),
            (
                "Publicación de Declaraciones Juradas de Bienes e Ingresos - Administración Nacional de Educación Pública - (2020-2025)",
                "Administración Nacional de Educación Pública",
            ),
            (
                "Publicación de Declaraciones Juradas de Bienes e Ingresos - Banco de la República Oriental del Uruguay - (2020-2025)",
                "Banco de la República Oriental del Uruguay",
            ),
            (
                "Publicación de Declaraciones Juradas de Bienes e Ingresos - ANCAP - (2020-2025)",
                "ANCAP",
            ),
            (
                "Publicación de Declaraciones Juradas de Bienes e Ingresos -Ministerio de Vivienda y Ordenamiento Territorial (2020-2025)",
                "Ministerio de Vivienda y Ordenamiento Territorial",
            ),
        ]
        for title, expected in cases:
            self.assertEqual(ingest.extract_organismo_from_jutep_title(title), expected, title)

    def test_parse_jutep_pdf_meta_cleans_filename_artifacts(self):
        import ingest

        for raw_label, expected_nom in (
            ("Balcarcel ()", "Balcarcel"),
            ("Reisch y", "Reisch"),
            ("Borbonet +", "Borbonet"),
            ("Senadora Bianchi 2025 y complementaria", "Bianchi"),
            ("MTOP Peris Subsecretaria 0", "MTOP Peris Subsecretaria"),
            ("Acta 01 06 (26", "Acta 01 06"),
            ("Acta de Apertura 24 de julio de", "Acta de Apertura 24 de julio"),
        ):
            nom, _cargo, org, _anio, _td = ingest._parse_jutep_pdf_meta(
                raw_label,
                "https://www.gub.uy/junta-transparencia-etica-publica/sites/test.pdf",
                "Publicación de Declaraciones Juradas de Bienes e Ingresos - UTE - (2020-2025)",
            )
            self.assertEqual(nom, expected_nom, raw_label)
            self.assertEqual(org, "UTE")

        # Vicepresidente must not collapse into Presidente, and complementaria must not be masked by "Ingresos" in title
        _n1, cargo_vp, _o1, _a1, td_comp = ingest._parse_jutep_pdf_meta(
            "Ferrari UTE Vicepresidente complementaria 2025",
            "https://www.gub.uy/junta-transparencia-etica-publica/sites/ferrari_vicepresidente_complementaria_2025.pdf",
            "Publicación de Declaraciones Juradas de Bienes e Ingresos - UTE - (2025-2030)",
        )
        self.assertEqual(cargo_vp, "Vicepresidente/a")
        self.assertEqual(td_comp, "complementaria")

    def test_parse_jutep_pdf_header_text_extracts_name_without_ci(self):
        import ingest

        text = (
            "JUNTA DE TRANSPARENCIA Y ÉTICA PÚBLICA\n"
            "Apellidos: ETCHEVERRY LIMA\n"
            "Nombres: LUCIA INES\n"
            "Documento: 4.162.485-3\n"
            "Declara ACTIVIDAD\n"
            "Fecha Valor: 04/07/2025\n"
        )
        meta = ingest.parse_jutep_pdf_header_text(text)
        self.assertEqual(meta["apellidos_pdf"], "ETCHEVERRY LIMA")
        self.assertEqual(meta["nombres_pdf"], "LUCIA INES")
        self.assertEqual(meta["tipo_declaracion_pdf"], "ACTIVIDAD")
        self.assertEqual(meta["fecha_valor"], "04/07/2025")
        self.assertNotIn("4.162.485-3", str(meta))
        self.assertNotIn("4162485", str(meta))

    def test_parse_jutep_omisos_rows_uses_real_headers_and_masks_ci(self):
        import ingest

        omisos_recs = [
            {
                "Nro DOCUMENTO": "4162485",
                "DIGITO": "3",
                "NOMBRE": "ANA LAURA",
                "APELLIDO": "GADEA",
                "DENOMINACION DEL CARGO": "DIRECTORA GENERAL",
                "FECHA OMISION": "2000-06-16",
                "ORGANISMO": "INTENDENCIA MUNICIPAL DE DURAZNO",
                "INCISO": "GOBIERNO DEPARTAMENTAL DE DURAZNO",
            }
        ]
        cand_recs = [
            {
                "NOMBRE": "RAFAEL",
                "APELLIDO": "RIVERO",
                "FECHA DE INCUMPLIMIENTO": "2025-02-06",
                "CANDIDATURA": "CANDIDATO INTENDENCIA CERRO LARGO",
                "PARTIDO": "PARTIDO CABILDO ABIERTO DEPARTAMENTALES 2025",
            }
        ]
        parsed_om = ingest.parse_jutep_omisos_rows("funcionario_omiso", omisos_recs, "https://example.test/om")
        self.assertEqual(len(parsed_om), 1)
        row = parsed_om[0]
        # tuple: tipo_lista, nombre, apellido, org_o_partido, cargo_o_depto, anio, fecha_omision, detalle, ci_masked, ci_hash, url_fuente
        self.assertEqual(row[1], "ANA LAURA GADEA")
        self.assertEqual(row[2], "GADEA")
        self.assertEqual(row[3], "INTENDENCIA MUNICIPAL DE DURAZNO")
        self.assertEqual(row[4], "DIRECTORA GENERAL")
        self.assertEqual(row[5], "2000")
        self.assertEqual(row[6], "2000-06-16")
        self.assertNotIn("4162485", row[7])
        self.assertEqual(row[8], "***2485-3")
        self.assertEqual(len(row[9]), 64)

        parsed_cd = ingest.parse_jutep_omisos_rows("candidato_incumplimiento", cand_recs, "https://example.test/cd")
        self.assertEqual(len(parsed_cd), 1)
        crow = parsed_cd[0]
        self.assertEqual(crow[1], "RAFAEL RIVERO")
        self.assertEqual(crow[3], "PARTIDO CABILDO ABIERTO DEPARTAMENTALES 2025")
        self.assertEqual(crow[4], "CANDIDATO INTENDENCIA CERRO LARGO")
        self.assertEqual(crow[5], "2025")
        self.assertEqual(crow[8], "")
        self.assertEqual(crow[9], "")


if __name__ == "__main__":
    unittest.main()
