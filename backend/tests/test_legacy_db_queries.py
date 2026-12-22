"""Tests for core.db.legacy SQLite query modules."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

from uruguay_claro_backend.core.db import (
    get_conn,
    init_db,
    rebuild_articulos_fts,
    rebuild_compras_fts,
    rebuild_datasets_fts,
    rebuild_jutep_fts,
    rebuild_pedidos_fts,
    rebuild_tramites_fts,
)
from uruguay_claro_backend.core.db.legacy import (
    BudgetQuery,
    ComprasQuery,
    HeadcountQuery,
    JutepSearchFilter,
    PedidosSearchFilter,
    SaludQuery,
    get_article_neighbors,
    get_recent_compras,
    query_budget,
    query_compras_estatales,
    query_headcount,
    query_parlamento_comisiones,
    query_parlamento_diputados,
    query_parlamento_remuneraciones,
    query_salud_prestadores,
    search_articles,
    search_articles_hybrid,
    search_cached_catalog,
    search_datasets_hybrid,
    search_jutep,
    search_parlamento_diarios,
    search_parlamento_pedidos,
    search_tramites_fts,
    search_tramites_hybrid,
)


def _seed_legacy_db(conn: sqlite3.Connection) -> None:
    conn.executemany(
        """
        INSERT INTO normas (
            id, tipo, slug, tipo_norma, nro_norma, anio_norma, nombre_norma,
            fecha_promulgacion, fecha_publicacion, url_oficial, url_json, referencias_norma
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "ley_18381",
                "leyes",
                "18381-2008",
                "Ley",
                "18381",
                2008,
                "Derecho de acceso a la información pública",
                "2008-10-17",
                "2008-11-07",
                "https://www.impo.com.uy/bases/leyes/18381-2008",
                "https://www.impo.com.uy/bases/leyes/18381-2008?json=true",
                "Reglamentada por Decreto 232/010",
            ),
            (
                "ley_18331",
                "leyes",
                "18331-2008",
                "Ley",
                "18331",
                2008,
                "Protección de datos personales",
                "2008-08-11",
                "2008-08-18",
                "https://www.impo.com.uy/bases/leyes/18331-2008",
                "https://www.impo.com.uy/bases/leyes/18331-2008?json=true",
                "",
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO articulos (
            id, norma_id, nro_articulo, sec_articulo, titulos_articulo,
            titulo_articulo, texto_articulo, url_articulo, notas_articulo
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                1,
                "ley_18381",
                "1",
                "I",
                "Disposiciones generales",
                "Objeto de la ley",
                "La presente ley tiene por objeto promover la transparencia y el acceso.",
                "https://www.impo.com.uy/bases/leyes/18381-2008/1",
                "Vigente",
            ),
            (
                2,
                "ley_18381",
                "2",
                "I",
                "Disposiciones generales",
                "Información pública",
                "Se considera información pública toda la que emane de un organismo estatal.",
                "https://www.impo.com.uy/bases/leyes/18381-2008/2",
                "",
            ),
            (
                3,
                "ley_18381",
                "3",
                "I",
                "Disposiciones generales",
                "Derecho de acceso",
                "Toda persona física o jurídica tiene derecho a solicitar información.",
                "https://www.impo.com.uy/bases/leyes/18381-2008/3",
                "",
            ),
            (
                4,
                "ley_18331",
                "1",
                "I",
                "Principios",
                "Protección de datos",
                "El derecho a la protección de datos personales es inherente a la persona.",
                "https://www.impo.com.uy/bases/leyes/18331-2008/1",
                "",
            ),
        ],
    )
    rebuild_articulos_fts(conn)

    conn.executemany(
        """
        INSERT INTO datasets_catalogo (
            id, name, title, organization, notes, metadata_modified,
            formats, groups, url, resources_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "ds1",
                "presupuesto-msp",
                "Presupuesto MSP",
                "MEF",
                "Ejecución presupuestal de salud pública",
                "2026-10-01",
                "CSV,JSON",
                "transparencia,salud",
                "https://catalogodatos.gub.uy/dataset/presupuesto-msp",
                json.dumps([{"name": "CSV", "format": "CSV"}]),
            ),
            (
                "ds2",
                "turismo-anual",
                "Estadísticas de turismo",
                "MINTUR",
                "Arribos internacionales por frontera",
                "2026-09-01",
                "CSV",
                "turismo",
                "https://catalogodatos.gub.uy/dataset/turismo-anual",
                "not-json",
            ),
        ],
    )
    rebuild_datasets_fts(conn)

    conn.executemany(
        """
        INSERT INTO tramites_estado (
            id, nombre, institucion, institucion_padre, que_es, requisitos,
            tiene_costo, costo_detalle, canales, como_se_hace, direcciones,
            url_tramite, url_online, email, actualizado
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "tr1",
                "Renovación de pasaporte uruguayo",
                "DNIC",
                "Ministerio del Interior",
                "Obtener o renovar el pasaporte común.",
                "Cédula de identidad vigente.",
                "Si",
                "1 UR",
                "Presencial",
                "Agendar día y hora en línea.",
                "Rincón 665",
                "https://www.gub.uy/tramites/pasaporte",
                "https://www.gub.uy/tramites/pasaporte/iniciar",
                "info@dnic.gub.uy",
                "2026-08-01",
            ),
            (
                "tr2",
                "Certificado de antecedentes judiciales",
                "DNPC",
                "Ministerio del Interior",
                "Constancia de antecedentes penales.",
                "Cédula vigente.",
                "Si",
                "0.1 UR",
                "En línea",
                "Solicitar y abonar en red de cobranza.",
                "",
                "https://www.gub.uy/tramites/antecedentes",
                "",
                "",
                "2026-08-10",
            ),
        ],
    )
    rebuild_tramites_fts(conn)

    conn.executemany(
        """
        INSERT INTO presupuesto_gastos (
            area_programatica, inst_desc, ue_desc, programa_desc, proyecto_desc,
            objgas_denominacion, tipo_gasto, agrupador_desc,
            monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "Salud",
                "Ministerio de Salud Pública",
                "Dirección General de la Salud",
                "Rectoría sanitaria",
                "Vigilancia",
                "Retribuciones",
                "Funcionamiento",
                "Servicios Personales",
                900.0,
                1000.0,
                1100.0,
                1200.0,
                1300.0,
            ),
            (
                "Educación",
                "ANEP",
                "DGEIP",
                "Educación primaria",
                "Escuelas",
                "Equipamiento",
                "Inversiones",
                "Inversiones",
                500.0,
                600.0,
                650.0,
                700.0,
                750.0,
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO presupuesto_recursos (
            capitulo, clase, desc_recurso, agrupador, destino, desc_inciso_recaud,
            desc_inst_tit, monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "Ingresos Tributarios",
                "Impuestos Indirectos",
                "IVA",
                "IVA",
                "Rentas Generales",
                "MEF",
                "DGI",
                2000.0,
                2200.0,
                2300.0,
                2400.0,
                2500.0,
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO puestos_trabajo (
            institucion, desc_ue, desc_programa, escalafon, desc_reg,
            denominacion, ocupado, vacante, importe_tot
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("MSP", "DIGESA", "Salud", "A", "Presupuestado", "Médico", 10, 2, 1200000.0),
            ("MSP", "DIGESA", "Salud", "P", "Confianza", "Director", 2, 0, 500000.0),
        ],
    )

    conn.executemany(
        """
        INSERT INTO parlamento_remuneraciones (
            camara, escalafon, cargo, plazas, ocupados, vacantes,
            sueldo_basico, dedicacion_especial, gastos_representacion,
            total_nominal, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "Cámara de Senadores",
                "Q",
                "Senador",
                30,
                30,
                0,
                300000.0,
                50000.0,
                20000.0,
                370000.0,
                "https://parlamento.gub.uy/senado",
            ),
            (
                "Cámara de Representantes",
                "Q",
                "Representante",
                99,
                99,
                0,
                290000.0,
                40000.0,
                15000.0,
                345000.0,
                "https://parlamento.gub.uy/diputados",
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO parlamento_pedidos (
            id, organismo, fecha, autores, tema, estado,
            url_oficio, url_contestacion, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                1,
                "Ministerio de Salud Pública",
                "2026-06-15",
                "Juan Pérez",
                "Compra de ambulancias rurales",
                "Contestado",
                "https://parlamento.gub.uy/oficio/1",
                "https://parlamento.gub.uy/resp/1",
                "https://parlamento.gub.uy/pedidos",
            ),
            (
                2,
                "Ministerio del Interior",
                "2026-07-20",
                "Ana Gómez",
                "Patrulleros en Canelones",
                "Sin respuesta",
                "https://parlamento.gub.uy/oficio/2",
                "",
                "https://parlamento.gub.uy/pedidos",
            ),
        ],
    )
    rebuild_pedidos_fts(conn)

    conn.executemany(
        """
        INSERT INTO parlamento_diputados (
            nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "Ana María Gómez",
                "F",
                45,
                "Partido Demo",
                "Canelones",
                "100",
                "https://parlamento.gub.uy/dip/1",
            ),
            (
                "Juan Carlos Pérez",
                "M",
                52,
                "Partido Otro",
                "Montevideo",
                "200",
                "https://parlamento.gub.uy/dip/2",
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO parlamento_diarios (
            legislatura, periodo, tipo, sesion, sesion_tipo, sesion_fecha, diario, url_pdf
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "50",
                "2",
                "Ordinaria",
                "12",
                "Cámara de Representantes",
                "2026-05-10",
                "Diario 12",
                "https://parlamento.gub.uy/diario/12.pdf",
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO parlamento_comisiones (
            codigo, cuerpo, tipo, comision, creacion, cese, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "C1",
                "Cámara de Senadores",
                "Permanente",
                "Hacienda",
                "2025-02-15",
                "",
                "https://parlamento.gub.uy/c1",
            ),
            (
                "C2",
                "Cámara de Representantes",
                "Especial",
                "Antigua",
                "2020-02-15",
                "2024-12-01",
                "https://parlamento.gub.uy/c2",
            ),
        ],
    )

    conn.executemany(
        """
        INSERT INTO compras_estatales (
            ocid, anio, fecha, estado, organismo, unidad_compradora, tipo_compra,
            titulo, proveedor, rut_proveedor, monto, moneda, monto_uyu_est, url_oficial
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "ocds-1",
                2026,
                "2026-12-05",
                "adjudicada",
                "Ministerio de Salud Pública",
                "UE 102",
                "Licitación Pública",
                "Adquisición de medicamentos oncológicos",
                "Farma SA",
                "211337530015",
                100000.0,
                "UYU",
                100000.0,
                "https://www.comprasestatales.gub.uy/1",
            ),
            (
                "ocds-2",
                2026,
                "2026-12-06",
                "adjudicada",
                "Ministerio de Salud Pública",
                "UE 102",
                "Compra Directa",
                "Servicios de consultoría informática",
                "Consultor Persona",
                "41234567",
                2000.0,
                "USD",
                80000.0,
                "https://www.comprasestatales.gub.uy/2",
            ),
        ],
    )
    rebuild_compras_fts(conn)

    conn.executemany(
        """
        INSERT INTO salud_prestadores (
            id_institucion, nombre, nombre_completo, tipo, web,
            usuarios_fonasa, usuarios_no_fonasa, total_usuarios,
            anio_datos, periodo_datos, vias_asignacion, recordatorio_cita, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "p1",
                "CASMU",
                "CASMU IAMPP",
                "IAMPP",
                "https://casmu.com.uy",
                150000,
                20000,
                170000,
                2025,
                "2025-12",
                "Web",
                "SMS",
                "https://atuservicio.msp.gub.uy",
            ),
            (
                "p2",
                "Asociación Española",
                "Asociación Española Primera de Socorros Mutuos",
                "IAMPP",
                "https://asesp.com.uy",
                180000,
                30000,
                210000,
                2025,
                "2025-12",
                "Web",
                "Email",
                "https://atuservicio.msp.gub.uy",
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO salud_indicadores (
            id_institucion, nombre_prestador, categoria, indicador, etiqueta, valor,
            valor_texto, unidad, anio, periodo
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "p1",
                "CASMU",
                "espera",
                "espera_med_gen",
                "Espera Medicina General",
                1.5,
                "1.5",
                "días",
                2025,
                "2025-12",
            ),
            (
                "p2",
                "Asociación Española",
                "espera",
                "espera_med_gen",
                "Espera Medicina General",
                0.8,
                "0.8",
                "días",
                2025,
                "2025-12",
            ),
        ],
    )

    conn.executemany(
        """
        INSERT INTO jutep_declaraciones (
            id, nombre, cargo, organismo, categoria, anio,
            tipo_declaracion, titulo_pagina, url_pagina, url_pdf
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                1,
                "Víctor Aldaya",
                "Diputado",
                "Parlamento",
                "Poder Legislativo",
                2025,
                "Inicial",
                "Aldaya 2025 Diputado",
                "https://www.gub.uy/jutep/1",
                "https://www.gub.uy/jutep/aldaya_2025.pdf",
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO jutep_omisos (
            tipo_lista, nombre, apellido, organismo_o_partido, cargo_o_departamento,
            anio, fecha_omision, detalle, ci_masked, ci_hash, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "funcionario_omiso",
                "Carlos Omiso",
                "Omiso",
                "Intendencia Demo",
                "Director",
                2025,
                "2025-05-01",
                "No presentó DDJJ",
                "***567",
                "hash123",
                "https://www.gub.uy/jutep/omisos",
            ),
            (
                "candidato_incumplimiento",
                "Luis Candidato",
                "Candidato",
                "Partido Demo",
                "Montevideo",
                2025,
                "2025-06-01",
                "Incumplimiento electoral",
                "***890",
                "hash456",
                "https://www.gub.uy/jutep/candidatos",
            ),
        ],
    )
    rebuild_jutep_fts(conn)
    conn.commit()


@pytest.fixture
def legacy_conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    db_file = tmp_path / "legacy.db"
    conn = get_conn(readonly=False, db_path=db_file)
    try:
        init_db(conn)
        _seed_legacy_db(conn)
        yield conn
    finally:
        conn.close()


def test_search_articles_and_neighbors(legacy_conn: sqlite3.Connection) -> None:
    hits = search_articles(legacy_conn, "transparencia acceso", nro_norma="18.381", limit=5)
    assert len(hits) == 1
    assert hits[0]["nro_articulo"] == "1"
    assert hits[0]["notas_vigencia"] == "Vigente"

    or_hits = search_articles(legacy_conn, "inexistente transparencia", limit=5)
    assert any(h["nro_norma"] == "18381" for h in or_hits)

    by_num = search_articles(legacy_conn, "", nro_norma="18331", limit=5)
    assert len(by_num) == 1
    assert by_num[0]["nro_norma"] == "18331"

    nb = get_article_neighbors(legacy_conn, "ley_18381", 2)
    assert "anterior" in nb
    assert "siguiente" in nb


def _none_embed(_q: str) -> list[float] | None:
    return None


def _fake_embed(_q: str) -> list[float] | None:
    return [0.1, 0.2]


def _fake_art_vec(
    _conn: sqlite3.Connection,
    _vec: list[float],
    *,
    top_k: int = 12,
    allowed_norma_ids: set[str] | None = None,
) -> list[tuple[int, float]]:
    _ = (top_k, allowed_norma_ids)
    return [(4, 0.91), (2, 0.85)]


def _fake_ds_vec(
    _conn: sqlite3.Connection,
    _vec: list[float],
    *,
    top_k: int = 12,
) -> list[tuple[str, float]]:
    _ = top_k
    return [("ds2", 0.88)]


def _fake_tr_vec(
    _conn: sqlite3.Connection,
    _vec: list[float],
    *,
    top_k: int = 12,
) -> list[tuple[str, float]]:
    _ = top_k
    return [("tr2", 0.9)]


def test_search_articles_hybrid_fallback_and_rrf(
    legacy_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "uruguay_claro_backend.core.db.legacy.normas.embed_query",
        _none_embed,
    )
    lex = search_articles_hybrid(legacy_conn, "información pública", limit=5, mode="hybrid")
    assert lex
    assert lex[0]["match_type"] == "lexico"

    monkeypatch.setattr(
        "uruguay_claro_backend.core.db.legacy.normas.embed_query",
        _fake_embed,
    )
    monkeypatch.setattr(
        "uruguay_claro_backend.core.db.legacy.normas.search_vector",
        _fake_art_vec,
    )
    hyb = search_articles_hybrid(legacy_conn, "información pública", limit=5, mode="hybrid")
    by_id = {cast("int", h["id"]): h for h in hyb}
    assert by_id[2]["match_type"] == "hibrido"
    assert by_id[4]["match_type"] == "semantico"

    sem = search_articles_hybrid(legacy_conn, "datos", nro_norma="18331", limit=5, mode="semantic")
    assert sem
    assert sem[0]["match_type"] == "semantico"


def test_catalog_and_tramites_hybrid(
    legacy_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cat = search_cached_catalog(legacy_conn, "presupuesto", solo_transparencia=True, limit=5)
    assert len(cat) == 1
    assert cat[0]["id"] == "ds1"

    cat_all = search_cached_catalog(legacy_conn, "", limit=5)
    assert len(cat_all) == 2

    monkeypatch.setattr(
        "uruguay_claro_backend.core.db.legacy.normas.embed_query",
        _fake_embed,
    )
    monkeypatch.setattr(
        "uruguay_claro_backend.core.db.legacy.normas.search_dataset_vector",
        _fake_ds_vec,
    )
    ds_hyb = search_datasets_hybrid(legacy_conn, "presupuesto", solo_transparencia=False, limit=5)
    assert {d["id"] for d in ds_hyb} == {"ds1", "ds2"}

    tr_hits = search_tramites_fts(legacy_conn, "pasaporte", limit=5)
    assert len(tr_hits) == 1
    assert tr_hits[0]["id"] == "tr1"
    assert search_tramites_fts(legacy_conn, "", limit=5)

    monkeypatch.setattr(
        "uruguay_claro_backend.core.db.legacy.normas.search_tramite_vector",
        _fake_tr_vec,
    )
    tr_hyb = search_tramites_hybrid(legacy_conn, "pasaporte", limit=5)
    assert {t["id"] for t in tr_hyb} == {"tr1", "tr2"}


def test_budget_and_headcount(legacy_conn: sqlite3.Connection) -> None:
    g_area = query_budget(legacy_conn, BudgetQuery(area="Salud", agrupar_por="institucion"))
    assert g_area["tipo_filtro"] == "area_programatica_exacta"
    assert g_area["total_filtrado_uyu"] == 1000.0
    assert g_area["total_general_uyu"] == 1600.0

    g_txt = query_budget(legacy_conn, BudgetQuery(filtro="ANEP", anio=2027))
    assert g_txt["tipo_filtro"] == "texto_amplio"
    assert g_txt["total_filtrado_uyu"] == 650.0

    rec = query_budget(
        legacy_conn, BudgetQuery(tabla="recursos", filtro="IVA", agrupar_por="clase")
    )
    assert rec["tabla"] == "recursos"
    assert rec["total_filtrado_uyu"] == 2200.0

    hc = query_headcount(legacy_conn, HeadcountQuery(escalafon="P", agrupar_por="denominacion"))
    res = cast("dict[str, object]", hc["resumen"])
    assert res["ocupados"] == 2
    assert res["importe_mensual_total_uyu"] == 500000.0


def test_parlamento_queries(legacy_conn: sqlite3.Connection) -> None:
    rem = query_parlamento_remuneraciones(legacy_conn, filtro="Senador", camara="Senado")
    items = cast("list[dict[str, object]]", rem["items"])
    assert len(items) == 1
    assert items[0]["cargo"] == "Senador"

    ped = search_parlamento_pedidos(
        legacy_conn, PedidosSearchFilter(query="MSP", estado="Contestado")
    )
    assert ped["total_coincidentes"] == 1
    assert ped["contestados"] == 1

    ped_fts = search_parlamento_pedidos(legacy_conn, PedidosSearchFilter(query="patrulleros"))
    assert ped_fts["total_coincidentes"] == 1

    dip = query_parlamento_diputados(legacy_conn, filtro="Dr. Gómez")
    assert dip["total"] == 1
    assert dip.get("busqueda_aproximada_apellido") is True

    diarios = search_parlamento_diarios(legacy_conn, query="Ordinaria", anio=2026)
    assert diarios["total"] == 1

    coms = query_parlamento_comisiones(legacy_conn, camara="senado", solo_vigentes=True)
    assert coms["total"] == 1


def test_compras_privacy_and_grouping(legacy_conn: sqlite3.Connection) -> None:
    blocked = query_compras_estatales(legacy_conn, ComprasQuery(query="4.123.456-7"))
    assert blocked["blocked_privacy"] is True
    assert blocked["items"] == []

    blocked_prov = query_compras_estatales(legacy_conn, ComprasQuery(proveedor="41234567"))
    assert blocked_prov["blocked_privacy"] is True

    res = query_compras_estatales(legacy_conn, ComprasQuery(organismo="MSP", ordenar_por="fecha"))
    assert res["total_coincidentes"] == 2
    tot = cast("dict[str, dict[str, object]]", res["totales_por_moneda"])
    assert set(tot.keys()) == {"UYU", "USD"}
    items = cast("list[dict[str, object]]", res["items"])
    assert any(str(i["rut_proveedor"]).startswith("***") for i in items)
    assert not any(str(i["rut_proveedor"]) == "41234567" for i in items)

    grouped = query_compras_estatales(legacy_conn, ComprasQuery(agrupar_por="tipo_compra"))
    assert grouped["agrupar_por"] == "tipo_compra"
    assert len(cast("list[object]", grouped["items"])) == 2

    recent = get_recent_compras(legacy_conn, limit=5)
    recent_items = cast("list[dict[str, object]]", recent["items"])
    assert len(recent_items) == 2
    assert not any(str(i["rut_proveedor"]) == "41234567" for i in recent_items)


def test_salud_and_jutep(legacy_conn: sqlite3.Connection) -> None:
    ranking = query_salud_prestadores(
        legacy_conn, SaludQuery(indicador="medicina general", categoria="espera")
    )
    assert ranking["modo"] == "ranking_indicador"
    r_items = cast("list[dict[str, object]]", ranking["items"])
    assert r_items[0]["prestador"] == "Asociación Española"

    cmp = query_salud_prestadores(legacy_conn, SaludQuery(prestadores=["espanola", "casmu"]))
    assert cmp["modo"] == "comparacion"
    assert cmp["total"] == 2

    blocked = search_jutep(legacy_conn, JutepSearchFilter(query="4.123.456-7"))
    assert blocked["blocked_privacy"] is True

    found = search_jutep(legacy_conn, JutepSearchFilter(query="Juan Aldaya"))
    assert found["total_declaraciones_indice"] == 1
    assert len(cast("list[object]", found["declaraciones"])) == 1
    assert found.get("busqueda_aproximada_apellido") is True

    om = search_jutep(legacy_conn, JutepSearchFilter(tipo="omisos"))
    assert len(cast("list[object]", om["omisos"])) == 1
    assert len(cast("list[object]", om["declaraciones"])) == 0
