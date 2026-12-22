"""Tests for modular hub.queries package (exact JSON contracts, FX, privacy, empty DB)."""

from __future__ import annotations

from pathlib import Path
from typing import cast

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.hub.queries import (
    JutepSearchFilters,
    OrganismoListFilters,
    PersonaListFilters,
    ProveedorListFilters,
    get_hub_overview,
    get_organismo_profile,
    get_persona_profile,
    get_proveedor_profile,
    list_organismos,
    list_personas,
    list_proveedores,
    search_hub,
    search_jutep_hub,
)
from uruguay_claro_backend.hub.resolver import resolve_entities


def _seed_hub(db_path: Path) -> None:
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.execute(
            """
            INSERT INTO presupuesto_gastos(
                anio_base, institucion_cod, inst_desc, clasificacion_inciso,
                unidad_ejecutora, ue_desc, programa_cod, programa_desc,
                tipo_gasto, monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
            ) VALUES (
                2025, '12', 'Ministerio de Salud Pública', 'Administración Central',
                '001', 'Dirección General de Secretaría', '440', 'Atención de Salud',
                'Funcionamiento', 0, 1000000, 1100000, 1200000, 1300000
            )
            """
        )
        conn.execute(
            """
            INSERT INTO presupuesto_ejecucion(
                anio, inciso_cod, inst_desc, clasificacion, ue_cod, ue_desc,
                programa_cod, prog_desc, tipo_gasto, credito_apertura, modif_apertura,
                credito, obligado, credito_anterior, obligado_anterior
            ) VALUES (
                2025, '12', 'Ministerio de Salud Pública', 'Administración Central',
                '001', 'Dirección General de Secretaría', '440', 'Atención de Salud',
                'F', 900000, 100000, 1000000, 965000, 950000, 920000
            )
            """
        )
        conn.executemany(
            """
            INSERT INTO puestos_trabajo(
                anio, inciso, institucion, unidad_ejecutora, desc_ue,
                escalafon, grado, denominacion, ocupado, vacante, importe_tot
            ) VALUES (2025, '12', 'MSP', '001', 'DGS', ?, '1', ?, ?, ?, ?)
            """,
            [("P", "Ministro", 1, 0, 350000), ("Q", "Director", 2, 1, 400000)],
        )
        conn.execute(
            """
            INSERT INTO rupe_proveedores(
                id_raw, id_tipo, rut_12, id_masked, ci_hash, denominacion,
                pais, domicilio, localidad, departamento, estado, corte_periodo, url_fuente
            ) VALUES (
                '211337530015', 'RUT_UY', '211337530015', '211337530015', '',
                'EMPRESA OFICIAL RUPE S.A.', 'URUGUAY', 'Av Italia 1000',
                'Montevideo', 'Montevideo', 'ACTIVO', 'Nov 2026', 'https://catalogodatos.gub.uy/'
            )
            """
        )
        conn.execute(
            "INSERT INTO fx_oficial_bcu(fecha, moneda, compra_uyu, venta_uyu, valor_uyu, fuente) "
            "VALUES ('2025-06-02', 'USD', 40.0, 41.0, 41.0, 'BCU')"
        )
        conn.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw,
                tipo_compra, metodo, estado, titulo,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo, proveedor_id_masked,
                moneda, monto, is_amount_anomaly, anomaly_reason, url_oficial
            ) VALUES (?, 0, ?, ?, 'UY-INC-12-UE-001', 'MSP', ?, 'direct', 'adjudicada',
                      'Compra test', 'EMPRESA OFICIAL RUPE S.A.', '211337530015', 'RUT_UY',
                      '211337530015', ?, ?, ?, ?, 'https://comprasestatales.gub.uy/1')
            """,
            [
                ("oc-1", 2025, "2025-06-02", "Compra Directa", "UYU", 100000.0, 0, ""),
                ("oc-2", 2025, "2025-06-02", "Licitación Pública", "USD", 1000.0, 0, ""),
                ("oc-3", 2026, "2026-01-10", "Compra Directa", "UYU", 50000.0, 0, ""),
                (
                    "oc-anom",
                    2026,
                    "2026-01-11",
                    "Licitación Abreviada",
                    "UYU",
                    9_999_999_999.0,
                    1,
                    "Anomalia",
                ),
            ],
        )
        conn.execute(
            """
            INSERT INTO parlamento_diputados(
                nombre, genero, edad, partido, departamento, url_fuente
            )
            VALUES (
                'PEREZ GOMEZ, ANA', 'F', 42, 'Partido Nacional', 'Montevideo', 'https://p.test/d'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO parlamento_senadores(cuerpo, cargo, nombre, lema, url_fuente)
            VALUES ('Cámara de Senadores', 'Presidenta', 'COSSE, CAROLINA', 'Frente Amplio',
                    'https://p.test/s')
            """
        )
        conn.execute(
            """
            INSERT INTO parlamento_remuneraciones(
                camara, escalafon, cargo, total_nominal, url_fuente
            )
            VALUES (
                'Cámara de Representantes', 'P', 'Representante Nacional', 350000, 'https://p.test/r'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO parlamento_asistencias(
                camara, legislatura, nombre, citaciones, asistencias, porcentaje_asistencias
            ) VALUES ('Cámara de Representantes', '50', 'Perez Gomez, Ana', 10, 9, 90.0)
            """
        )
        conn.execute(
            """
            INSERT INTO parlamento_pedidos(organismo, fecha, autores, tema, estado, url_fuente)
            VALUES ('Ministerio de Salud Pública', '2026-03-01', 'Ana Perez Gomez',
                    'Medicamentos', 'VENCIDO', 'https://p.test/ped')
            """
        )
        conn.execute(
            """
            INSERT INTO uaip_reservas(
                ckan_id, anio_informe, mes_informe, inciso_raw, organismo_raw,
                nombre_corto, reserva, resolucion, fecha_resolucion
            ) VALUES ('u-1', '2025', '05', '12', 'Ministerio de Salud Pública',
                      'MSP', 'Reserva 1', 'Res 10', '2025-05-01')
            """
        )
        conn.execute(
            """
            INSERT INTO jutep_declaraciones(
                nombre, cargo, organismo, anio, tipo_declaracion, titulo_pagina,
                url_pagina, url_pdf, apellidos_pdf, nombres_pdf, metodo_extraccion
            ) VALUES (
                'Perez', 'Diputado/a', 'Cámara de Representantes', 2025, 'inicio',
                'DDJJ - Cámara de Representantes 2025', 'https://j.test/p',
                'https://j.test/perez.pdf', 'PEREZ GOMEZ', 'ANA', 'pypdf_digital'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO jutep_omisos(
                tipo_lista, nombre, apellido, organismo_o_partido, cargo_o_departamento,
                anio, fecha_omision, ci_masked, ci_hash, detalle, url_fuente
            ) VALUES (
                'funcionario_omiso', 'JUAN OMISO', 'OMISO', 'MSP', 'Director',
                '2025', '2025-07-01', '***1234-5', 'secret-hash', 'Omiso', 'https://j.test/om'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO tramites_estado(id, nombre, institucion, que_es, url_tramite)
            VALUES ('tr-1', 'Carné de salud', 'MSP', 'Certificado', 'https://gub.uy/tr/1')
            """
        )
        conn.execute(
            """
            INSERT INTO datasets_catalogo(id, name, title, organization, url)
            VALUES ('ds-1', 'salud', 'Datos de Salud', 'MSP', 'https://catalogodatos.gub.uy/ds/1')
            """
        )
        conn.commit()
        resolve_entities(conn)
    finally:
        conn.close()


def test_overview_and_search_on_empty_db(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        ov = get_hub_overview(conn)
        counts = cast("dict[str, int]", ov["counts"])
        assert counts["organismos"] == 0
        assert ov["ejecucion_2025_disponible"] is False

        sr = search_hub(conn, "")
        assert sr["organismos"] == []
        assert sr["blocked_privacy"] is False

        blocked = search_hub(conn, "4.162.485-3")
        assert blocked["blocked_privacy"] is True
        assert "18.331" in str(blocked["aviso"])
    finally:
        conn.close()


def test_overview_and_search_on_populated_db(tmp_path: Path) -> None:
    db_path = tmp_path / "full.db"
    _seed_hub(db_path)
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        ov = get_hub_overview(conn, anio=2025)
        assert ov["compras_anio_filtro"] == 2025
        assert ov["ejecucion_2025_disponible"] is True
        totals = cast("dict[str, dict[str, object]]", ov["compras_totales_por_moneda"])
        assert totals["UYU"]["total"] == 100000.0
        assert totals["USD"]["total"] == 1000.0

        res_msp = search_hub(conn, "MSP")
        orgs = cast("list[dict[str, object]]", res_msp["organismos"])
        assert any(o["slug"] == "ministerio-de-salud-publica" for o in orgs)

        res_rut = search_hub(conn, "211337530015", entity_type="proveedor")
        provs = cast("list[dict[str, object]]", res_rut["proveedores"])
        assert provs[0]["rut"] == "211337530015"
    finally:
        conn.close()


def test_organismo_list_and_profile(tmp_path: Path) -> None:
    db_path = tmp_path / "org.db"
    _seed_hub(db_path)
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        lst = list_organismos(
            conn,
            OrganismoListFilters(q="Salud", include_ues=True, sort="presupuesto"),
        )
        assert cast("int", lst["total"]) >= 1

        assert get_organismo_profile(conn, "no-existe") is None

        prof = get_organismo_profile(conn, "ministerio-de-salud-publica", anio=2025)
        assert prof is not None
        pres = cast("dict[str, object]", prof["presupuesto"])
        assert pres["disponible"] is True
        ejec = cast("dict[str, object]", prof["presupuesto_ejecutado"])
        assert ejec["disponible"] is True
        assert ejec["ejecucion_pct"] == 96.5
        puestos = cast("dict[str, object]", prof["puestos"])
        assert puestos["disponible"] is True
        compras = cast("dict[str, object]", prof["compras"])
        assert compras["disponible"] is True
        equiv = cast("dict[str, object]", compras["equivalente_uyu_bcu"])
        assert equiv["disponible"] is True
        assert equiv["total_uyu_bcu"] == 141000.0
        uaip = cast("dict[str, object]", prof["uaip_reservas"])
        assert uaip["disponible"] is True
        pedidos = cast("dict[str, object]", prof["pedidos_informes"])
        assert pedidos["sin_respuesta_o_vencidos"] == 1
    finally:
        conn.close()


def test_proveedor_list_and_profile(tmp_path: Path) -> None:
    db_path = tmp_path / "prov.db"
    _seed_hub(db_path)
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        blocked = list_proveedores(conn, ProveedorListFilters(q="41624853"))
        assert blocked["blocked_privacy"] is True

        lst = list_proveedores(
            conn,
            ProveedorListFilters(
                departamento="Montevideo",
                estado="ACTIVO",
                moneda="UYU",
                anio=2025,
                sort="monto",
            ),
        )
        assert lst["total"] == 1

        assert get_proveedor_profile(conn, "41624853") is None
        assert get_proveedor_profile(conn, "no-existe") is None

        prof = get_proveedor_profile(conn, "211337530015", anio=2025)
        assert prof is not None
        rupe = cast("dict[str, object]", prof["rupe"])
        assert rupe["disponible"] is True
        assert rupe["estado"] == "ACTIVO"
        assert prof["anomalias_excluidas_count"] == 0
        equiv = cast("dict[str, object]", prof["equivalente_uyu_bcu"])
        assert equiv["total_uyu_bcu"] == 141000.0

        prof_all = get_proveedor_profile(conn, "211337530015")
        assert prof_all is not None
        assert prof_all["anomalias_excluidas_count"] == 1
    finally:
        conn.close()


def test_personas_and_jutep_explorer(tmp_path: Path) -> None:
    db_path = tmp_path / "pers.db"
    _seed_hub(db_path)
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        dip_list = list_personas(
            conn, PersonaListFilters(camara="diputados", partido="Partido Nacional")
        )
        assert dip_list["total"] == 1
        dip_items = cast("list[dict[str, object]]", dip_list["items"])
        dip_slug = str(dip_items[0]["slug"])

        sen_list = list_personas(conn, PersonaListFilters(camara="senadores"))
        assert sen_list["total"] == 1
        sen_items = cast("list[dict[str, object]]", sen_list["items"])
        sen_prof = get_persona_profile(conn, str(sen_items[0]["slug"]))
        assert sen_prof is not None
        assert cast("dict[str, object]", sen_prof["pedidos_informes"])["disponible"] is False

        assert get_persona_profile(conn, "no-existe") is None
        prof = get_persona_profile(conn, dip_slug)
        assert prof is not None
        assert cast("dict[str, object]", prof["escala_salarial_cargo"])["disponible"] is True
        assert cast("dict[str, object]", prof["asistencias"])["disponible"] is True
        assert cast("dict[str, object]", prof["declaraciones_jutep"])["disponible"] is True
        assert cast("dict[str, object]", prof["pedidos_informes"])["total_pedidos"] == 1

        blocked_j = search_jutep_hub(conn, JutepSearchFilters(q="41624853"))
        assert blocked_j["blocked_privacy"] is True

        decs = search_jutep_hub(
            conn, JutepSearchFilters(tab="declaraciones", q="Perez", anio="2025")
        )
        assert decs["total"] == 1

        omisos = search_jutep_hub(
            conn,
            JutepSearchFilters(tab="omisos", q="Omiso", anio="2025", tipo="funcionario_omiso"),
        )
        assert omisos["total"] == 1
        om_items = cast("list[dict[str, object]]", omisos["items"])
        assert om_items[0]["ci_masked"] == "***1234-5"
        assert "secret-hash" not in str(omisos)
    finally:
        conn.close()
