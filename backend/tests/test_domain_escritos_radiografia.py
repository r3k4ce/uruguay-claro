"""Tests for domain.escritos and domain.radiografia modules."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.domain.escritos import EscritoParams, redactar_escrito_oficial
from uruguay_claro_backend.domain.radiografia import analizar_incentivos_publicos


@pytest.fixture
def radiografia_db(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    conn = get_conn(readonly=False, db_path=tmp_path / "rad.db")
    init_db(conn)
    conn.executemany(
        """
        INSERT INTO compras_estatales (
            ocid, fecha, organismo, tipo_compra, proveedor, rut_proveedor,
            moneda, monto, titulo
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "c1",
                "2026-04-01",
                "Ministerio de Salud Pública",
                "Compra Directa",
                "Alfa SA",
                "211337530015",
                "UYU",
                50000.0,
                "Insumos",
            ),
            (
                "c2",
                "2026-04-02",
                "Ministerio de Salud Pública",
                "Compra por Excepción",
                "Beta SRL",
                "219999990019",
                "UYU",
                30000.0,
                "Equipos",
            ),
            (
                "c3",
                "2026-04-03",
                "Ministerio de Salud Pública",
                "Licitación Pública",
                "Alfa SA",
                "211337530015",
                "USD",
                10000.0,
                "Ambulancia",
            ),
            (
                "c4",
                "2026-04-04",
                "Ministerio de Salud Pública",
                "Compra Directa",
                "Persona X",
                "41234567",
                "UYU",
                15000.0,
                "Servicio",
            ),
            (
                "c5",
                "2026-04-05",
                "Ministerio de Salud Pública",
                "Adjudicación ARCE",
                "Alfa SA",
                "211337530015",
                "UYU",
                20000.0,
                "Adjudicación",
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO puestos_trabajo (
            anio, inciso, unidad_ejecutora, institucion, desc_ue,
            escalafon, ocupado, vacante, importe_tot
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                2025,
                "12",
                "001",
                "Ministerio de Salud Pública",
                "Dirección General",
                "P",
                1,
                0,
                250000.0,
            ),
            (
                2025,
                "12",
                "001",
                "Ministerio de Salud Pública",
                "Dirección General",
                "Q",
                3,
                1,
                600000.0,
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO parlamento_pedidos (
            organismo, fecha, autores, tema, estado, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "Ministerio de Salud Pública",
                "2026-01-10",
                "Dip. Uno",
                "Hospitales",
                "CONTESTADO",
                "https://parlamento.gub.uy/1",
            ),
            (
                "Ministerio de Salud Pública",
                "2026-01-15",
                "Dip. Dos",
                "Insumos",
                "VENCIDO",
                "https://parlamento.gub.uy/2",
            ),
            (
                "Ministerio de Salud Pública",
                "2026-02-01",
                "Dip. Tres",
                "Ambulancias",
                "SIN CONTESTAR",
                "https://parlamento.gub.uy/3",
            ),
        ],
    )
    conn.executemany(
        """
        INSERT INTO jutep_omisos (
            tipo_lista, nombre, organismo_o_partido, cargo_o_departamento, detalle, url_fuente
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "funcionario_omiso",
                "Juan Perez",
                "MSP",
                "DIRECTOR",
                "DENOMINACION DEL CARGO: DIRECTOR · MINISTERIO DE SALUD PUBLICA",
                "https://www.gub.uy/junta-transparencia-etica-publica/",
            ),
            (
                "candidato_incumplimiento",
                "Ana Lopez",
                "PARTIDO DEMO",
                "",
                "PARTIDO: PARTIDO DEMO · MINISTERIO DE SALUD PUBLICA",
                "https://www.gub.uy/junta-transparencia-etica-publica/",
            ),
        ],
    )
    conn.commit()
    yield conn
    conn.close()


def test_redactar_escrito_oficial_all_templates_and_invalid() -> None:
    bad = redactar_escrito_oficial("invalido")
    assert "error" in bad

    aip = redactar_escrito_oficial(
        "acceso_informacion",
        EscritoParams(
            organismo_o_empresa="MSP",
            asunto="Contratos de insumos",
            solicitud="Copia de resoluciones 2026",
            hechos="Se detectaron varias compras directas.",
            nombre_solicitante="María Gómez",
        ),
    )
    assert aip["tipo"] == "acceso_informacion"
    assert "Ley N° 18.381" in str(aip["texto_escrito"])
    assert cast("dict[str, object]", aip["plazos"])["plazo_base_habiles"] == 20
    assert "Nombre completo" not in cast("list[str]", aip["campos_a_completar"])

    cons = redactar_escrito_oficial(
        "defensa_consumidor", EscritoParams(organismo_o_empresa="Tienda X")
    )
    assert "Ley N° 17.250" in str(cons["texto_escrito"])

    fake_bps: dict[str, object] = {
        "valores": {"bpc": 6864.0, "tope_16713_c": 288836.0},
        "fecha_actualizacion": "2026-01",
        "desde_vivo": False,
        "url_fuente": "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478",
    }
    with patch(
        "uruguay_claro_backend.domain.calculos.laboral.fetch_bps_valores_live",
        return_value=fake_bps,
    ):
        lab = redactar_escrito_oficial(
            "reclamo_laboral",
            EscritoParams(
                organismo_o_empresa="Empresa SA",
                sueldo_nominal_uyu=60000.0,
                anios_antiguedad=3.0,
                meses_semestre=6,
            ),
        )
    assert "Aguinaldo proporcional" in str(lab["texto_escrito"])
    assert "$U 30.000" in str(lab["texto_escrito"])
    assert "20 días" in str(lab["texto_escrito"])

    pet = redactar_escrito_oficial("peticion_administrativa")
    assert "Art. 318" in str(pet["texto_escrito"])
    assert "Organismo o empresa destinataria" in cast("list[str]", pet["campos_a_completar"])

    for sec in ("energia_agua", "telecomunicaciones", "salud", "bancos_financiero"):
        reg = redactar_escrito_oficial("reclamo_regulador", EscritoParams(sector=sec))
        assert reg["tipo"] == "reclamo_regulador"
        assert str(reg["texto_escrito"]).startswith("Montevideo")


def test_analizar_incentivos_publicos_all_enfoques(radiografia_db: sqlite3.Connection) -> None:
    fake_uaip: dict[str, object] = {
        "total_reservada": 4,
        "informacion_reservada": [{"titulo": "Res. 1"}],
    }
    fake_tcr: dict[str, object] = {"items": [{"titulo": "Obs. TCR 1"}]}

    with (
        patch(
            "uruguay_claro_backend.connectors.fuentes_institucionales.search_uaip_live",
            return_value=fake_uaip,
        ),
        patch(
            "uruguay_claro_backend.connectors.fuentes_institucionales.search_tcr_live",
            return_value=fake_tcr,
        ),
    ):
        pan = analizar_incentivos_publicos("panoramica", conn=radiografia_db)
        assert pan["enfoque"] == "panoramica"
        assert len(cast("list[str]", pan["resumen_ejecutivo"])) >= 3

        comp_all = analizar_incentivos_publicos("compras_discrecionalidad", conn=radiografia_db)
        assert comp_all["total_procedimientos_clasificados"] == 4
        assert comp_all["directa_y_excepcion_cantidad"] == 3
        assert "montos_por_moneda_y_procedimiento" in comp_all

        comp_org = analizar_incentivos_publicos(
            "compras_discrecionalidad", organismo="MSP", conn=radiografia_db
        )
        top_provs = cast("dict[str, dict[str, object]]", comp_org["top_proveedores_por_moneda"])
        assert "UYU" in top_provs
        assert "USD" in top_provs
        # Verify Ley 18.331 privacy masking for C.I.-like proveedor ID
        uyu_list = cast("list[dict[str, object]]", top_provs["UYU"]["top_proveedores"])
        persona_row = next(p for p in uyu_list if p["proveedor"] == "Persona X")
        assert str(persona_row["rut"]).startswith("***")

        cargos = analizar_incentivos_publicos(
            "cargos_confianza", organismo="MSP", conn=radiografia_db
        )
        assert cargos["total_ocupados_p_y_q"] == 4
        assert cargos["total_vacantes_p_y_q"] == 1

        peds = analizar_incentivos_publicos(
            "pedidos_sin_respuesta", organismo="MSP", conn=radiografia_db
        )
        assert peds["total_pedidos"] == 3
        assert peds["sin_respuesta_o_vencidos"] == 2
        assert peds["tasa_no_respuesta_pct"] == 66.7

        ctrl = analizar_incentivos_publicos(
            "control_y_transparencia", organismo="MSP", conn=radiografia_db
        )
        jutep_b = cast("dict[str, object]", ctrl["jutep_omisos"])
        assert jutep_b["total_registros"] == 2
        assert cast("dict[str, object]", ctrl["uaip_informacion_reservada"])["total_reservada"] == 4
        assert (
            len(
                cast(
                    "list[object]",
                    cast("dict[str, object]", ctrl["tcr_actuaciones_recientes"])["items"],
                )
            )
            == 1
        )

        fallback = analizar_incentivos_publicos("otro_desconocido", conn=radiografia_db)
        assert fallback["enfoque"] == "panoramica"
