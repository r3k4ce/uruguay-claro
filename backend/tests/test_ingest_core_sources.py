"""Tests for pipelines.ingest core sources (http_utils, arce, bcu_fx, presupuesto, parlamento)."""

from __future__ import annotations

import gzip
import json
import sqlite3
import zipfile
from pathlib import Path
from typing import cast

import pytest

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.pipelines.ingest.arce import (
    ingest_compras_estatales,
    parse_arce_ocds_release,
)
from uruguay_claro_backend.pipelines.ingest.bcu_fx import ingest_fx_oficial_bcu
from uruguay_claro_backend.pipelines.ingest.http_utils import (
    clean_float,
    clean_int,
    decode_csv_text,
    norm_key,
)
from uruguay_claro_backend.pipelines.ingest.parlamento import (
    ingest_parlamento,
    parse_parlamento_asistencias_csv,
    parse_parlamento_proyectos_csv,
    parse_parlamento_senadores_csv,
)
from uruguay_claro_backend.pipelines.ingest.presupuesto import (
    ingest_budget_gastos,
    ingest_budget_recursos,
    ingest_presupuesto_ejecucion,
    ingest_puestos_trabajo,
    parse_rc2025_bal_gastos_rows,
)


def _open_temp_db(tmp_path: Path, name: str = "ingest.db") -> sqlite3.Connection:
    conn = get_conn(readonly=False, db_path=tmp_path / name)
    init_db(conn)
    return conn


def test_http_utils_helpers() -> None:
    assert clean_int("1.234") == 1234
    assert clean_int("bad", default=7) == 7
    assert clean_float("12,5%") == 12.5
    assert clean_float("") == 0.0
    assert norm_key({" año ": " 2026 ", None: "x"}) == {"AÑO": "2026"}
    assert "á" in decode_csv_text("áéí".encode("latin-1"))


def test_arce_parse_and_ingest_local_gz(tmp_path: Path) -> None:
    rel_award: dict[str, object] = {
        "ocid": "ocds-yfs5dr-12345",
        "date": "2026-06-10T00:00:00Z",
        "buyer": {"id": "12-001", "name": "MSP"},
        "parties": [
            {"id": "12-001", "name": "UE 001", "roles": ["procuringEntity"]},
            {"id": "211337530015", "name": "Farma SA", "roles": ["supplier"]},
        ],
        "tender": {
            "procurementMethod": "direct",
            "procurementMethodDetails": "Compra Directa",
            "title": "Medicamentos",
            "description": "Adquisición de insumos",
        },
        "awards": [
            {
                "id": "aw1",
                "date": "2026-06-11",
                "value": {"amount": 50000, "currency": "UYU"},
                "suppliers": [{"id": "211337530015", "name": "Farma SA"}],
                "items": [{"quantity": 1, "unit": {"value": {"amount": 50000, "currency": "UYU"}}}],
            }
        ],
    }
    leg, adjs = parse_arce_ocds_release(rel_award, 2026, "2026-01-01")
    assert leg is not None
    assert leg[0] == "ocds-yfs5dr-12345"
    assert len(adjs) == 1
    assert adjs[0][12] == "211337530015"

    # C.I. supplier must be masked, never plaintext
    rel_ci: dict[str, object] = {
        "ocid": "ocds-yfs5dr-67890",
        "date": "2026-06-12",
        "buyer": {"id": "12-001", "name": "MSP"},
        "tender": {"procurementMethodDetails": "Compra Directa", "title": "Consultoría"},
        "awards": [
            {
                "date": "2026-06-12",
                "value": {"amount": 1000, "currency": "USD"},
                "suppliers": [{"id": "41234567", "name": "Persona Física"}],
            }
        ],
    }
    leg_ci, adjs_ci = parse_arce_ocds_release(rel_ci, 2026, "2026-01-01")
    assert leg_ci is not None
    assert str(leg_ci[10]).startswith("***")
    assert str(adjs_ci[0][12]).startswith("***")
    assert "41234567" not in str(adjs_ci[0])

    # Shared multi-supplier award avoids double-counting
    rel_shared: dict[str, object] = {
        "ocid": "ocds-yfs5dr-11111",
        "date": "2026-06-13",
        "buyer": {"id": "12-001", "name": "MSP"},
        "tender": {"procurementMethodDetails": "Licitación", "title": "Varios"},
        "awards": [
            {
                "date": "2026-06-13",
                "value": {"amount": 10000, "currency": "UYU"},
                "suppliers": [
                    {"id": "211337530015", "name": "A SA"},
                    {"id": "211337530023", "name": "B SA"},
                ],
            }
        ],
    }
    _, adjs_shared = parse_arce_ocds_release(rel_shared, 2026, "2026-01-01")
    assert len(adjs_shared) == 2
    assert adjs_shared[0][17] == 0.0
    assert adjs_shared[0][18] == "shared_award_unsplit"

    # Active open tender
    rel_open: dict[str, object] = {
        "ocid": "ocds-yfs5dr-22222",
        "date": "2026-12-01",
        "buyer": {"id": "12-001", "name": "MSP"},
        "tender": {"status": "active", "title": "Licitación Abierta"},
    }
    leg_open, adjs_open = parse_arce_ocds_release(rel_open, 2026, "2026-09-01")
    assert leg_open is not None
    assert leg_open[7] == "vigente"
    assert adjs_open == []

    # Ingest local gz file
    gz_file = tmp_path / "arce-2026.jsonl.gz"
    with gzip.open(gz_file, "wt", encoding="utf-8") as fh:
        fh.write(json.dumps(rel_award) + "\n")
        fh.write(json.dumps(rel_ci) + "\n")
    conn = _open_temp_db(tmp_path, "arce.db")
    try:
        cnt = ingest_compras_estatales(conn, gz_path=str(gz_file))
        assert cnt == 2
        row = conn.execute("SELECT COUNT(*) FROM compras_adjudicaciones").fetchone()
        assert int(cast("int", row[0])) == 2
    finally:
        conn.close()


def test_bcu_fx_ingest_and_apply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_query(
        _codes: list[int],
        fd: str,
        _fh: str,
    ) -> list[dict[str, object]]:
        return [
            {
                "fecha": fd,
                "iso": "USD",
                "compra_uyu": 40.0,
                "venta_uyu": 41.0,
                "valor_uyu": 41.0,
            }
        ]

    monkeypatch.setattr(
        "uruguay_claro_backend.pipelines.ingest.bcu_fx.query_bcu_range",
        _fake_query,
    )
    conn = _open_temp_db(tmp_path, "fx.db")
    try:
        conn.execute(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, fecha, moneda, monto, is_amount_anomaly
            ) VALUES ('o1', '2025-06-15', 'USD', 100.0, 0)
            """
        )
        conn.commit()
        total = ingest_fx_oficial_bcu(conn, years=(2025,))
        assert total >= 1
        row = conn.execute(
            "SELECT monto_uyu_bcu FROM compras_adjudicaciones WHERE ocid = 'o1'"
        ).fetchone()
        assert float(cast("float", row[0])) == 4100.0
    finally:
        conn.close()


def test_presupuesto_and_rc2025_ingest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gastos_csv = (
        "AÑO;INSTITUCION;INST_DESC;CLASIFICACION_INCISO;UNIDAD_EJECUTORA;UE_DESC;"
        "AREA_PROGRAMATICA;AREA_PROGRAMATICA_DESC;PROGRAMA;PROG_DESC;PROYECTO;PROY_DESC;"
        "AGRUPADOR_DESC;OBJETO_GASTO;OBJGAS_DENOMINACION;FINANCIAMIENTO;TIPO_GASTO;"
        "MONTO_MON_NAC_AÑO_0;MONTO_MON_NAC_AÑO_1;MONTO_MON_NAC_AÑO_2;"
        "MONTO_MON_NAC_AÑO_3;MONTO_MON_NAC_AÑO_4\n"
        "2025;12;MSP;Central;001;DGS;1;Salud;10;Rectoría;0;Base;Personal;011;Sueldos;11;F;"
        "100;110;120;130;140\n"
    ).encode("latin-1")
    recursos_csv = (
        "AÑO;INCISO_RECAUD;DESC_INCISO_RECAUD;CLASIFICACION_INCISO_RECAUD;UE_RECAUD;"
        "DESC_UE_RECAUD;REC_CAPITULO_DESCRIPCION;REC_CLASE_DESCRIPCION;RECURSO;DESC_RECURSO;"
        "FINANCIAMIENTO;DESC_INST_TIT;DESC_DESTINO;AGRUPADOR_DESCRIPCION;"
        "MONTO_MON_NAC_AÑO_0;MONTO_MON_NAC_AÑO_1;MONTO_MON_NAC_AÑO_2;"
        "MONTO_MON_NAC_AÑO_3;MONTO_MON_NAC_AÑO_4\n"
        "2025;05;MEF;Central;005;DGI;Tributos;Indirectos;1;IVA;11;MEF;RG;IVA;"
        "500;510;520;530;540\n"
    ).encode("latin-1")
    puestos_csv = (
        "AÑO;INCISO;DESC_CORTA_INST;UNIDAD_EJECUTORA;DESC_UE;PROGRAMA;DESC_PROGRAMA;"
        "DESC_REG;ESCALAFON;GRADO;DENOMINACION;SERIE;OCUPADO;VACANTE;IMPORTE_TOT\n"
        "2025;12;MSP;001;DGS;10;Salud;Presup;A;10;Médico;Med;5;1;500.000\n"
    ).encode("latin-1")

    def _fake_get(url: str, **_kw: object) -> bytes:
        if "Presupuesto" in url:
            return gastos_csv
        if "Recursos" in url:
            return recursos_csv
        return puestos_csv

    monkeypatch.setattr(
        "uruguay_claro_backend.pipelines.ingest.presupuesto.http_get_bytes",
        _fake_get,
    )
    bal_csv = (
        "ANIO;INCISO;INST_DESC;CLASIFICACION_INCISOS_DESC;UNIDAD_EJECUTORA;UE_DESC;"
        "PROGRAMA;PROG_DESC;TIPO_GASTO;CREDITO_APERTURA;MODIF_APERTURA;CREDITO;"
        "OBLIGADO;CREDITO_ANTERIOR;OBLIGADO_ANTERIOR\n"
        "2025;12;MSP;Central;1;DGS;10;Salud;F;100;0;100;95;90;88\n"
    )
    rc_rows = parse_rc2025_bal_gastos_rows(bal_csv.splitlines(), "https://mef.test")
    assert len(rc_rows) == 1
    assert rc_rows[0][1] == "12"
    assert rc_rows[0][12] == 95.0

    zip_path = tmp_path / "rc2025.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("bal_gastos.csv", bal_csv.encode("latin-1"))

    conn = _open_temp_db(tmp_path, "pres.db")
    try:
        assert ingest_budget_gastos(conn) == 1
        assert ingest_budget_recursos(conn) == 1
        assert ingest_puestos_trabajo(conn) == 1
        assert ingest_presupuesto_ejecucion(conn, zip_path=str(zip_path)) == 1
    finally:
        conn.close()


def test_parlamento_parsers_and_ingest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sen_csv = "Cuerpo,Cargo,Apellido, Nombre,Lema,Sustituciones\n"
    _ = sen_csv
    sen_rows = parse_parlamento_senadores_csv(
        'Cuerpo,Cargo,"Apellido, Nombre",Lema,Sustituciones\n'
        'Senado,Senador,"PEREZ, JUAN",Partido Demo,\n',
        "https://parl.test/sen",
    )
    assert len(sen_rows) == 1

    asist_rows = parse_parlamento_asistencias_csv(
        "Nombre,Citaciones,Asistencias,Porcentaje de asistencias,Faltas c/aviso\n"
        '"PEREZ, JUAN",10,9,90,0%,1\n',
        "Cámara de Senadores",
        "50",
        "https://parl.test/asist",
    )
    assert len(asist_rows) == 1
    assert asist_rows[0][4] == 9

    proy_rows = parse_parlamento_proyectos_csv(
        "Fecha,Asunto,Carpetas,Título\n2026/05/01,12345,100,Ley de transparencia\n",
        "https://parl.test/proy",
    )
    assert len(proy_rows) == 1

    csvs: dict[str, bytes] = {
        "DAremuneraciones.csv": (
            b"ESCALAFON,CARGO,PLAZAS,OCUPADOS,VACANTES,SUELDOBASICO,"
            b"DEDICACIONESPECIAL,GATOSREPRESENTACION\n"
            b"Q,Representante,99,99,0,290000,40000,15000\n"
        ),
        "remuneraciones.csv": (
            b"ESCALAFON;CARGO;PLAZAS;OCUPADOS;VACANTES;SUELDOBASICO;"
            b"DEDICACIONESPECIAL;GASTOSREPRESENTACION\n"
            b"Q;Senador;30;30;0;300000;50000;20000\n"
        ),
        "DAdiputadosNomina2.csv": (
            b"NOMBRE,GENERO,EDAD,PARTIDOPOLITICO,DEPARTAMENTO,HOJAVOTACION\n"
            b"GOMEZ ANA,F,45,Partido Demo,Canelones,100.0\n"
        ),
        "DApedidosInformes.csv": (
            b"ORGANISMO,FECHA,AUTORES,TEMA,ESTADO,URLOFICIO,URLCONTESTACION\n"
            b"MSP,2026/05/01,GOMEZ ANA,Ambulancias,Contestado,https://p/1,https://p/r1\n"
        ),
        "DAdiarioSesiones.csv": (
            b"LEGISLATURA,PERIODO,TIPO,SESION,SESIONTIPO,SESIONFECHA,DIARIO,URL\n"
            b"50,2,Ordinaria,1,Dip,2026/05/01,D1,https://p/d1.pdf\n"
        ),
        "comisiones/general/csv": (
            "CODIGO,CUERPO,TIPO,COMISION,CREACION,CESE\n"
            "C1,Cámara de Senadores,Permanente,Hacienda,2025-02-15,\n"
        ).encode(),
        "senadores/plenario/integracion/csv": (
            b'Cuerpo,Cargo,"Apellido, Nombre",Lema,Sustituciones\n'
            b'Senado,Senador,"PEREZ, JUAN",Partido Demo,\n'
        ),
        "asistencia-a-sesiones/csv": (
            b'Nombre,Citaciones,Asistencias,Porcentaje de asistencias\n"PEREZ, JUAN",10,9,90\n'
        ),
        "asuntos-entrados/csv": (
            "Fecha,Asunto,Carpetas,Título\n2026/05/01,12345,100,Proyecto transparencia\n"
        ).encode(),
    }

    def _fake_get(url: str, **_kw: object) -> bytes:
        for key, body in csvs.items():
            if key in url:
                return body
        return b""

    monkeypatch.setattr(
        "uruguay_claro_backend.pipelines.ingest.parlamento.http_get_bytes",
        _fake_get,
    )
    conn = _open_temp_db(tmp_path, "parl.db")
    try:
        counts = ingest_parlamento(conn)
        assert counts["parlamento_remuneraciones"] == 2
        assert counts["parlamento_diputados"] == 1
        assert counts["parlamento_pedidos"] == 1
        assert counts["parlamento_senadores"] == 1
        assert counts["parlamento_asistencias"] == 2
        assert counts["parlamento_proyectos"] == 1
    finally:
        conn.close()
