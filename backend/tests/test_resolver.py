"""Tests for modular hub.resolver package (Phase 1, 2, and 3 invariants)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.hub.resolver import (
    parse_buyer_inciso_ue,
    resolve_entities,
    split_pedido_autores,
)


def _seed_phase1(db_path: Path) -> None:
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.executemany(
            """
            INSERT INTO presupuesto_gastos(
                anio_base, institucion_cod, inst_desc, clasificacion_inciso,
                unidad_ejecutora, ue_desc, programa_cod, programa_desc,
                tipo_gasto, monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
            ) VALUES (2025, ?, ?, ?, ?, ?, '100', 'Prog', 'Funcionamiento', 100, 200, 200, 200, 200)
            """,
            [
                ("2", "Presidencia de la República", "Administración Central", "010", "AGESIC"),
                (
                    "5",
                    "Ministerio de Economía y Finanzas",
                    "Administración Central",
                    "002",
                    "Contaduría General de la Nación",
                ),
                (
                    "6",
                    "Ministerio de Relaciones Exteriores",
                    "Administración Central",
                    "001",
                    "Dirección General de Secretaría",
                ),
                (
                    "12",
                    "Ministerio de Salud Pública",
                    "Administración Central",
                    "001",
                    "Dirección General de Secretaría",
                ),
                (
                    "20",
                    "Intereses y otros Gastos de la Deuda",
                    "Otros Organismos",
                    "001",
                    "Contaduría General de la Nación",
                ),
                (
                    "21",
                    "Subsidios y Subvenciones",
                    "Otros Organismos",
                    "001",
                    "Ministerio de Relaciones Exteriores",
                ),
                (
                    "29",
                    "Administración de los Servicios de Salud del Estado",
                    "Organismos del Art. 220",
                    "005",
                    "Hospital Maciel",
                ),
            ],
        )
        conn.execute(
            """
            INSERT INTO rupe_proveedores(
                id_raw, id_tipo, rut_12, id_masked, ci_hash, denominacion,
                pais, domicilio, localidad, departamento, estado, corte_periodo, url_fuente
            ) VALUES ('211337530015', 'RUT_UY', '211337530015', '211337530015', '',
                      'EMPRESA OFICIAL RUPE S.A.', 'URUGUAY', 'Av 18 de Julio 1000',
                      'Montevideo', 'Montevideo', 'ACTIVO', 'Nov 2026', 'https://catalogodatos.gub.uy/')
            """
        )
        conn.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw, uc_raw,
                tipo_compra, metodo, estado, titulo,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo,
                proveedor_id_masked, proveedor_ci_hash,
                moneda, monto, monto_source, is_amount_anomaly, url_oficial
            ) VALUES (?, 0, 2026, '2026-06-01', ?, ?, ?, 'Compra Directa', 'direct',
                      'adjudicada', 'Test', ?, ?, ?, ?, ?, 'UYU', 50000, 'award_value', 0,
                      'https://comprasestatales.gub.uy/1')
            """,
            [
                (
                    "ocds-ambig",
                    "",
                    "Dirección General de Secretaría",
                    "Dirección General de Secretaría",
                    "EMPRESA VIEJO NOMBRE SA",
                    "211337530015",
                    "RUT_UY",
                    "211337530015",
                    "",
                ),
                (
                    "ocds-msp-ok",
                    "UY-INC-12-UE-001",
                    "Dirección General de Secretaría",
                    "Dirección General de Secretaría",
                    "EMPRESA VIEJO NOMBRE SA",
                    "R211337530015",
                    "OTRO",
                    "R211337530015",
                    "",
                ),
                (
                    "ocds-mrree",
                    "",
                    "Ministerio de Relaciones Exteriores",
                    "MRREE",
                    "PEREZ JUAN",
                    "C10670261",
                    "CI_UY",
                    "***7026-1",
                    "hash1",
                ),
                (
                    "ocds-cgn",
                    "",
                    "Contaduría General de la Nación",
                    "CGN",
                    "EMPRESA VIEJO NOMBRE SA",
                    "211337530015",
                    "RUT_UY",
                    "211337530015",
                    "",
                ),
                (
                    "ocds-maciel",
                    "",
                    "Hospital Maciel",
                    "Hospital Maciel",
                    "EMPRESA VIEJO NOMBRE SA",
                    "211337530015",
                    "RUT_UY",
                    "211337530015",
                    "",
                ),
                (
                    "ocds-correo",
                    "",
                    "Administración Nacional de Correos",
                    "Correo",
                    "EMPRESA VIEJO NOMBRE SA",
                    "211337530015",
                    "RUT_UY",
                    "211337530015",
                    "",
                ),
            ],
        )
        conn.execute(
            """
            INSERT INTO uaip_reservas(
                ckan_id, anio_informe, inciso_raw, organismo_raw, nombre_corto, reserva
            ) VALUES ('uaip-1', '2025', '12', 'Ministerio de Salud Pública', 'MSP', 'Res 1')
            """
        )
        conn.executemany(
            """
            INSERT INTO parlamento_diputados(
                nombre, genero, edad, partido, departamento, url_fuente
            )
            VALUES (?, 'M', 40, 'Partido Nacional', 'Montevideo', 'https://parlamento.test/dip')
            """,
            [
                ("SALLE LORIER, GUSTAVO",),
                ("SALLE, NICOLLE",),
                ("PEREZ, JUAN CARLOS",),
                ("PEREZ, JUAN JOSE",),
            ],
        )
        conn.execute(
            """
            INSERT INTO parlamento_pedidos(organismo, fecha, autores, tema, estado, url_fuente)
            VALUES ('Ministerio de Salud Pública', '2026-03-01',
                    'Gustavo Salle Lorier + Nicolle Salle + Juan Pérez + Persona Inexistente XYZ',
                    'Consulta test', 'Ingresado', 'https://parlamento.test/ped')
            """
        )
        conn.commit()
    finally:
        conn.close()


def test_resolver_helper_parsers() -> None:
    assert parse_buyer_inciso_ue("UY-INC-12-UE-001") == ("12", "001")
    assert parse_buyer_inciso_ue("12/001") == ("12", "001")
    assert parse_buyer_inciso_ue("INCISO_05") == ("05", "")
    assert parse_buyer_inciso_ue("") == ("", "")
    assert split_pedido_autores("A + B +  C ") == ["A", "B", "C"]
    assert split_pedido_autores("") == []


def test_resolver_phase1_invariants_and_idempotency(tmp_path: Path) -> None:
    db_path = tmp_path / "p1.db"
    _seed_phase1(db_path)
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        stats1 = resolve_entities(conn)
        cnt1 = cast("int", stats1["entities_total"])
        stats2 = resolve_entities(conn)
        cnt2 = cast("int", stats2["entities_total"])
        assert cnt1 == cnt2
        assert cnt1 > 0

        ambig = conn.execute(
            "SELECT organismo_entity_id FROM compras_adjudicaciones WHERE ocid='ocds-ambig'"
        ).fetchone()
        assert ambig["organismo_entity_id"] is None

        msp = conn.execute(
            "SELECT organismo_entity_id, ue_entity_id, proveedor_id_tipo, proveedor_id_raw "
            "FROM compras_adjudicaciones WHERE ocid='ocds-msp-ok'"
        ).fetchone()
        assert msp["organismo_entity_id"] == "org:inciso-12"
        assert msp["ue_entity_id"] == "ue:12-001"
        assert msp["proveedor_id_tipo"] == "RUT_UY"
        assert msp["proveedor_id_raw"] == "211337530015"

        mrree = conn.execute(
            "SELECT organismo_entity_id FROM compras_adjudicaciones WHERE ocid='ocds-mrree'"
        ).fetchone()
        assert mrree["organismo_entity_id"] == "org:inciso-06"

        cgn = conn.execute(
            "SELECT organismo_entity_id, ue_entity_id "
            "FROM compras_adjudicaciones WHERE ocid='ocds-cgn'"
        ).fetchone()
        assert cgn["organismo_entity_id"] == "org:inciso-05"
        assert cgn["ue_entity_id"] == "ue:05-002"

        maciel = conn.execute(
            "SELECT organismo_entity_id, ue_entity_id "
            "FROM compras_adjudicaciones WHERE ocid='ocds-maciel'"
        ).fetchone()
        assert maciel["organismo_entity_id"] == "org:inciso-29"
        assert maciel["ue_entity_id"] == "ue:29-005"

        prov = conn.execute(
            "SELECT canonical_name FROM entities WHERE entity_id='prov:rut-211337530015'"
        ).fetchone()
        assert prov["canonical_name"] == "EMPRESA OFICIAL RUPE S.A."
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM entities WHERE entity_type='proveedor' "
                "AND entity_id != 'prov:rut-211337530015'"
            ).fetchone()[0]
            == 0
        )

        pa_map = {
            str(r["autor_raw"]): r
            for r in conn.execute(
                "SELECT autor_raw, persona_entity_id, confidence FROM pedido_autores"
            ).fetchall()
        }
        assert pa_map["Gustavo Salle Lorier"]["confidence"] == "verified_rule"
        assert pa_map["Nicolle Salle"]["confidence"] == "verified_rule"
        assert (
            pa_map["Gustavo Salle Lorier"]["persona_entity_id"]
            != pa_map["Nicolle Salle"]["persona_entity_id"]
        )
        assert pa_map["Juan Pérez"]["persona_entity_id"] is None
        assert pa_map["Persona Inexistente XYZ"]["persona_entity_id"] is None

        uaip = conn.execute(
            "SELECT organismo_entity_id FROM uaip_reservas WHERE ckan_id='uaip-1'"
        ).fetchone()
        assert uaip["organismo_entity_id"] == "org:inciso-12"

        sm = conn.execute(
            "SELECT status, rows_after FROM sync_metadata WHERE source='entity_resolver'"
        ).fetchone()
        assert sm["status"] == "ok"
        assert sm["rows_after"] == cnt2
    finally:
        conn.close()


def test_resolver_phase2_senadores_asistencias_and_jutep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "p2.db"
    curated_path = tmp_path / "curated.json"
    curated_path.write_text("[]", encoding="utf-8")

    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.execute(
            """
            INSERT INTO parlamento_diputados(
                nombre, genero, edad, partido, departamento, url_fuente
            )
            VALUES ('PEREZ GOMEZ, ANA', 'F', 42, 'Nacional', 'Canelones', 'https://parl.test/d')
            """
        )
        conn.executemany(
            """
            INSERT INTO parlamento_senadores(cuerpo, cargo, nombre, lema, sustituciones, url_fuente)
            VALUES ('Cámara de Senadores', ?, ?, ?, '', 'https://parl.test/s')
            """,
            [
                ("Presidenta", "COSSE, CAROLINA", "PARTIDO FRENTE AMPLIO"),
                ("", "PEREZ GOMEZ, ANA", "PARTIDO COLORADO"),
                ("", "ALVAREZ LOPEZ, JUAN CARLOS", "PARTIDO FRENTE AMPLIO"),
            ],
        )
        conn.executemany(
            """
            INSERT INTO parlamento_asistencias(
                camara, legislatura, nombre, citaciones, asistencias, porcentaje_asistencias
            ) VALUES (?, '50', ?, 10, 9, 90.0)
            """,
            [
                ("Cámara de Representantes", "Perez Gomez, Ana"),
                ("Cámara de Senadores", "Perez Gomez, Ana"),
                ("Cámara de Senadores", "Cosse, Carolina"),
            ],
        )
        conn.executemany(
            """
            INSERT INTO jutep_declaraciones(
                nombre, cargo, organismo, categoria, anio, tipo_declaracion,
                titulo_pagina, url_pagina, url_pdf, apellidos_pdf, nombres_pdf, metodo_extraccion
            ) VALUES (?, ?, ?, 'DDJJ', 2025, 'inicio', ?, 'https://j.test', ?, ?, ?, ?)
            """,
            [
                (
                    "Alvarez",
                    "Senador/a",
                    "Cámara de Senadores",
                    "DDJJ - Cámara de Senadores 2025",
                    "https://j.test/alvarez-2025.pdf",
                    "ALVAREZ LOPEZ",
                    "JUAN CARLOS",
                    "pypdf_digital",
                ),
                (
                    "Cosse",
                    "Senador/a",
                    "Cámara de Senadores",
                    "DDJJ - Cámara de Senadores 2025",
                    "https://j.test/cosse-scan.pdf",
                    "",
                    "",
                    "escaneado_sin_texto",
                ),
                (
                    "Etcheverry ()",
                    "Presidente/a",
                    "",
                    "DDJJ - Ministerio de Transporte y Obras Públicas 2026",
                    "https://j.test/mtop-vicepresidenta-complementaria.pdf",
                    "ETCHEVERRY LIMA",
                    "LUCIA",
                    "pypdf_digital",
                ),
            ],
        )
        conn.execute(
            """
            INSERT INTO jutep_omisos(tipo_lista, nombre, apellido, ci_masked, ci_hash, url_fuente)
            VALUES ('funcionario_omiso', 'JUAN CARLOS ALVAREZ LOPEZ', 'ALVAREZ LOPEZ',
                    '***1234-5', 'abc', 'https://j.test/om')
            """
        )
        conn.commit()

        from uruguay_claro_backend.hub.resolver import jutep_links

        monkeypatch.setattr(jutep_links, "load_curated_person_links", dict)
        stats = resolve_entities(conn)
        by_type = cast("dict[str, int]", stats["entities_by_type"])
        assert by_type["persona"] == 4

        pers = conn.execute(
            "SELECT entity_id, slug, metadata_json FROM entities WHERE entity_type='persona'"
        ).fetchall()
        by_id = {str(r["entity_id"]): r for r in pers}
        dip_id = next(k for k in by_id if k.startswith("pers:dip-perez-gomez"))
        sen_id = next(k for k in by_id if k.startswith("pers:sen-perez-gomez"))
        cosse_id = next(k for k in by_id if "cosse" in k)
        alv_id = next(k for k in by_id if "alvarez" in k)
        assert str(by_id[sen_id]["slug"]).endswith("-senado")

        asist = {
            (str(r["camara"]), str(r["nombre"])): str(r["persona_entity_id"])
            for r in conn.execute(
                "SELECT camara, nombre, persona_entity_id FROM parlamento_asistencias"
            ).fetchall()
        }
        assert asist[("Cámara de Representantes", "Perez Gomez, Ana")] == dip_id
        assert asist[("Cámara de Senadores", "Perez Gomez, Ana")] == sen_id
        assert asist[("Cámara de Senadores", "Cosse, Carolina")] == cosse_id

        decs = {
            str(r["url_pdf"]): r
            for r in conn.execute(
                "SELECT url_pdf, nombre, cargo, tipo_declaracion, organismo, "
                "organismo_entity_id, persona_entity_id, match_confidence "
                "FROM jutep_declaraciones"
            ).fetchall()
        }
        assert decs["https://j.test/alvarez-2025.pdf"]["persona_entity_id"] == alv_id
        assert decs["https://j.test/alvarez-2025.pdf"]["match_confidence"] == "verified_rule"
        assert decs["https://j.test/cosse-scan.pdf"]["persona_entity_id"] is None
        mtop = decs["https://j.test/mtop-vicepresidenta-complementaria.pdf"]
        assert mtop["organismo_entity_id"] == "org:inciso-10"
        assert mtop["cargo"] == "Vicepresidente/a"
        assert mtop["tipo_declaracion"] == "complementaria"
        assert mtop["nombre"] == "Etcheverry"

        curated_path.write_text(
            json.dumps(
                [
                    {
                        "url_pdf": "https://j.test/cosse-scan.pdf",
                        "persona_entity_id": cosse_id,
                        "reason": "Manual",
                    }
                ]
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(
            jutep_links,
            "load_curated_person_links",
            lambda: {
                "https://j.test/cosse-scan.pdf": {
                    "persona_entity_id": cosse_id,
                    "reason": "Manual",
                }
            },
        )
        resolve_entities(conn)
        cosse_dec = conn.execute(
            "SELECT persona_entity_id, match_confidence FROM jutep_declaraciones "
            "WHERE url_pdf='https://j.test/cosse-scan.pdf'"
        ).fetchone()
        assert cosse_dec["persona_entity_id"] == cosse_id
        assert cosse_dec["match_confidence"] == "curated_manual"
    finally:
        conn.close()


def test_resolver_phase3_ejecucion_fx_and_foreign_dedup(tmp_path: Path) -> None:
    db_path = tmp_path / "p3.db"
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.execute(
            """
            INSERT INTO presupuesto_gastos(
                institucion_cod, inst_desc, clasificacion_inciso,
                unidad_ejecutora, ue_desc, monto_2026
            ) VALUES ('12', 'Ministerio de Salud Pública', 'Administración Central', '1',
                      'Dirección General de Secretaría', 1000000)
            """
        )
        conn.executemany(
            """
            INSERT INTO presupuesto_ejecucion(
                anio, inciso_cod, inst_desc, clasificacion, ue_cod, ue_desc,
                programa_cod, prog_desc, tipo_gasto, credito, obligado
            ) VALUES (2025, ?, ?, ?, ?, ?, '440', 'Prog', 'F', 1000.0, 900.0)
            """,
            [
                (
                    "12",
                    "Ministerio de Salud Pública",
                    "Administración Central",
                    "001",
                    "Dirección General de Secretaría",
                ),
                ("01", "Poder Legislativo", "Poder Legislativo", "001", "Cámara de Senadores"),
                ("20", "Deuda", "Contable", "001", "Deuda"),
            ],
        )
        conn.execute(
            "INSERT INTO fx_oficial_bcu(fecha, moneda, compra_uyu, venta_uyu, valor_uyu, fuente) "
            "VALUES ('2025-06-02', 'USD', 40.0, 41.0, 41.0, 'BCU')"
        )
        conn.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo, moneda, monto,
                is_amount_anomaly
            ) VALUES (?, 0, 2025, '2025-06-02', '12-001', 'MSP', ?, ?, ?, 'USD', ?, 0)
            """,
            [
                ("ocid-fx-1", "PROV SA", "211337530015", "RUT_UY", 100.0),
                ("ocid-ext-1", "EXT SA", "XARG30-54666656-1", "EXTRANJERO", 50.0),
                ("ocid-ext-2", "EXT SA", "XARG30546666561", "EXTRANJERO", 50.0),
            ],
        )
        conn.commit()

        stats = resolve_entities(conn)
        assert stats["ejec_matched"] == 2
        assert cast("float", stats["fx_covered_pct"]) > 0.0

        rows = {
            str(r["inciso_cod"]): (r["organismo_entity_id"], r["ue_entity_id"])
            for r in conn.execute(
                "SELECT inciso_cod, organismo_entity_id, ue_entity_id FROM presupuesto_ejecucion"
            ).fetchall()
        }
        assert rows["12"] == ("org:inciso-12", "ue:12-001")
        assert rows["01"][0] == "org:poder-legislativo"
        assert rows["20"][0] is None

        fx = conn.execute(
            "SELECT monto_uyu_bcu, fx_valor FROM compras_adjudicaciones WHERE ocid='ocid-fx-1'"
        ).fetchone()
        assert fx["monto_uyu_bcu"] == pytest.approx(4100.0)
        assert fx["fx_valor"] == pytest.approx(41.0)
    finally:
        conn.close()
