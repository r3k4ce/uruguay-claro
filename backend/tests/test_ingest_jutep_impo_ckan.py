"""Tests for pipelines.ingest/{jutep,impo,ckan_tramites,runner}."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import cast

import pytest

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.pipelines.ingest.ckan_tramites import (
    ingest_ckan_transparencia,
    ingest_rupe,
    ingest_salud_msp,
    ingest_tramites_estado,
    ingest_uaip_reservas,
)
from uruguay_claro_backend.pipelines.ingest.impo import (
    fetch_and_index_impo_norma,
    ingest_curated_impo,
)
from uruguay_claro_backend.pipelines.ingest.jutep import (
    extract_jutep_page_title,
    ingest_jutep,
    parse_jutep_omisos_rows,
    parse_jutep_pdf_header_text,
)
from uruguay_claro_backend.pipelines.ingest.runner import main as runner_main


def _open_db(tmp_path: Path, name: str) -> sqlite3.Connection:
    conn = get_conn(readonly=False, db_path=tmp_path / name)
    init_db(conn)
    return conn


def test_jutep_helpers_and_ingest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    title, org = extract_jutep_page_title(
        "<html><head><title>Declaraciones Juradas de Bienes e Ingresos - UTE - "
        "(2020-2025) | JUTEP</title></head></html>"
    )
    assert "UTE" in title
    assert org == "UTE"

    hdr = parse_jutep_pdf_header_text(
        "Apellidos: PEREZ GOMEZ Documento: 41234567\n"
        "Nombres: JUAN\nDeclara INICIO\nFecha Valor: 01/03/2025"
    )
    assert hdr["apellidos_pdf"] == "PEREZ GOMEZ"
    assert hdr["nombres_pdf"] == "JUAN"
    assert hdr["tipo_declaracion_pdf"] == "INICIO"
    assert hdr["fecha_valor"] == "01/03/2025"

    omisos = parse_jutep_omisos_rows(
        "funcionario_omiso",
        [
            {
                "NOMBRE": "Carlos",
                "APELLIDO": "Demo",
                "NRO DOCUMENTO": "4123456",
                "DIGITO": "7",
                "ORGANISMO": "MSP",
                "INCISO": "12",
                "CARGO": "Director",
                "FECHA OMISION": "2025-04-01",
            }
        ],
        "https://catalogodatos.gub.uy/jutep",
    )
    assert len(omisos) == 1
    assert omisos[0][8].startswith("***")
    assert "4123456" not in omisos[0][7]
    assert omisos[0][9]

    cands = parse_jutep_omisos_rows(
        "candidato_incumplimiento",
        [
            {
                "NOMBRE": "Ana",
                "APELLIDO": "Candidata",
                "PARTIDO": "Partido Demo",
                "CANDIDATURA": "Edil",
                "FECHA DE INCUMPLIMIENTO": "2025-05-10",
            }
        ],
        "https://catalogodatos.gub.uy/jutep-cand",
    )
    assert len(cands) == 1

    hub_html = (
        '<a href="/junta-transparencia-etica-publica/comunicacion/publicaciones/'
        'publicacion-declaraciones-ute">UTE</a>'
    )
    sub_html = (
        "<html><head><title>Declaraciones Juradas de Bienes e Ingresos - UTE</title></head>"
        '<body><a href="/junta-transparencia-etica-publica/sites/default/files/'
        'perez_2025_inicio.pdf">Juan Pérez 2025 inicio</a></body></html>'
    )
    om_csv = (
        b"NOMBRE,APELLIDO,NRO DOCUMENTO,DIGITO,ORGANISMO,CARGO,FECHA OMISION\n"
        b"Carlos,Demo,4123456,7,MSP,Director,2025-04-01\n"
    )
    cand_csv = (
        b"NOMBRE,APELLIDO,PARTIDO,CANDIDATURA,FECHA DE INCUMPLIMIENTO\n"
        b"Ana,Candidata,Partido Demo,Edil,2025-05-10\n"
    )

    def _fake_get(url: str, **_kw: object) -> bytes:
        if "funcionarios-declarados-omisos" in url:
            return om_csv
        if "candidatos-en-incumplimiento" in url:
            return cand_csv
        if "publicacion-declaraciones-ute" in url:
            return sub_html.encode()
        if "publicacion-declaraciones-juradas-bienes-ingresos" in url:
            return hub_html.encode()
        return b""

    monkeypatch.setattr("uruguay_claro_backend.pipelines.ingest.jutep.http_get_bytes", _fake_get)
    conn = _open_db(tmp_path, "jutep.db")
    try:
        res = ingest_jutep(conn)
        assert res["jutep_declaraciones"] == 1
        assert res["jutep_omisos"] == 2
        row = conn.execute(
            "SELECT ci_masked FROM jutep_omisos WHERE tipo_lista='funcionario_omiso'"
        ).fetchone()
        assert str(row[0]).startswith("***")
    finally:
        conn.close()


def test_impo_fetch_and_curated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "tipoNorma": "Ley",
        "nroNorma": "18381",
        "anioNorma": 2008,
        "nombreNorma": "Acceso a la información pública",
        "articulos": [
            {
                "nroArticulo": "1",
                "tituloArticulo": "Objeto",
                "textoArticulo": "<p>Promover la transparencia.</p>",
                "urlArticulo": "/bases/leyes/18381-2008/1",
            },
            {
                "nroArticulo": "2",
                "tituloArticulo": "Información",
                "textoArticulo": "<p>Toda información estatal.</p>",
                "urlArticulo": "/bases/leyes/18381-2008/2",
            },
        ],
    }

    def _fake_get(_url: str, **_kw: object) -> bytes:
        return json.dumps(payload).encode("latin-1")

    monkeypatch.setattr("uruguay_claro_backend.pipelines.ingest.impo.http_get_bytes", _fake_get)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    conn = _open_db(tmp_path, "impo.db")
    try:
        meta = fetch_and_index_impo_norma(conn, "leyes", "18381", 2008)
        assert meta["articulos_count"] == 2

        # Second fetch drops article 2 -> stale article removed
        raw_arts = cast("list[dict[str, str]]", payload["articulos"])
        payload["articulos"] = [raw_arts[0]]
        meta2 = fetch_and_index_impo_norma(conn, "leyes", "18381", 2008)
        assert meta2["articulos_count"] == 1
        cnt = conn.execute(
            "SELECT COUNT(*) FROM articulos WHERE norma_id='leyes/18381-2008'"
        ).fetchone()
        assert int(cast("int", cnt[0])) == 1

        def _noop_sleep(_s: float) -> None:
            return None

        monkeypatch.setattr(
            "uruguay_claro_backend.pipelines.ingest.impo.CURATED_IMPO_NORMS",
            [("leyes", "18381", "2008", "Acceso")],
        )
        monkeypatch.setattr("uruguay_claro_backend.pipelines.ingest.impo.time.sleep", _noop_sleep)
        ingest_curated_impo(conn, only_missing=True)
    finally:
        conn.close()


def test_ckan_tramites_rupe_uaip_salud(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ckan_resp = {
        "result": {
            "count": 1,
            "results": [
                {
                    "id": "ds-1",
                    "name": "presupuesto-msp",
                    "title": "Presupuesto MSP",
                    "organization": {"title": "MEF"},
                    "notes": "<p>Datos abiertos</p>",
                    "metadata_modified": "2026-10-01T10:00:00",
                    "resources": [
                        {"id": "r1", "name": "CSV", "format": "csv", "url": "https://x/a.csv"}
                    ],
                    "groups": [{"name": "transparencia"}],
                }
            ],
        }
    }
    tram_csv = (
        b"id;nombre_tramite;institucion_nombre;ques_es;requisitos_generales;tiene_costo;valor;unidad;url\n"
        b"t1;Pasaporte;DNIC;Renovar pasaporte;CI vigente;Si;1;UR;https://www.gub.uy/t1\n"
    )
    rupe_pkg = {
        "result": {
            "resources": [
                {
                    "id": "rupe-1",
                    "name": "Proveedores Nov 2026",
                    "url": "https://catalogodatos.gub.uy/rupe.csv",
                    "datastore_active": True,
                }
            ]
        }
    }
    rupe_csv = (
        b"identificacion_prov;denominacion_social_prov;pais_prov;departamento_prov;estado_prov\n"
        b"211337530015;ACME SA;Uruguay;Montevideo;ACTIVO\n"
        b"41234567;Persona Fisica;Uruguay;Canelones;ACTIVO\n"
    )
    uaip_csv = (
        b"A\xc3\xb1o Informe;Mes informe;Nombre Inciso;"
        b"Nombre Unidad Ejecutora o dependencia u organismo;Reserva;Contenido tematico\n"
        b"2026;10;MSP;DIGESA;Total;Expediente reservado\n"
    )
    msp_pkg = {
        "result": {
            "resources": [
                {"name": "Estructura básica", "format": "CSV", "url": "https://msp/basica.csv"},
                {"name": "Tiempos de espera", "format": "CSV", "url": "https://msp/espera.csv"},
            ]
        }
    }
    msp_basica = (
        b"Id_Institucion;Nombre;Nombre completo;Tipo;Total usuarios;Periodo\n"
        b"p1;CASMU;CASMU IAMPP;IAMPP;170000;2025\n"
    )
    msp_espera = b"Id_Institucion;Periodo;TE-MG - SinDisc pres-telem\np1;2025;1,5\n"

    def _fake_get(url: str, **_kw: object) -> bytes:
        if "package_search" in url:
            return json.dumps(ckan_resp).encode()
        if "tramites.csv" in url:
            return tram_csv
        if "arce-registro-unico-de-proveedores" in url:
            return json.dumps(rupe_pkg).encode()
        if "rupe.csv" in url:
            return rupe_csv
        if "datastore/dump/" in url:
            return uaip_csv
        if "msp-a-tu-servicio" in url:
            return json.dumps(msp_pkg).encode()
        if "basica.csv" in url:
            return msp_basica
        if "espera.csv" in url:
            return msp_espera
        return b""

    monkeypatch.setattr(
        "uruguay_claro_backend.pipelines.ingest.ckan_tramites.http_get_bytes", _fake_get
    )
    conn = _open_db(tmp_path, "misc.db")
    try:
        assert ingest_ckan_transparencia(conn, max_packages=100, embed=False) == 1
        assert ingest_tramites_estado(conn, embed=False) == 1
        assert ingest_rupe(conn) == 2
        ci_row = conn.execute(
            "SELECT id_raw, id_masked FROM rupe_proveedores WHERE id_tipo='CI_UY'"
        ).fetchone()
        assert str(ci_row[0]).startswith("cihash:")
        assert str(ci_row[1]).startswith("***")
        assert ingest_uaip_reservas(conn) == 1
        salud_counts = ingest_salud_msp(conn)
        assert salud_counts["salud_prestadores"] == 1
        assert salud_counts["salud_indicadores"] == 1
    finally:
        conn.close()


def test_runner_cli_help_and_dispatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc:
        runner_main(["--help"])
    assert exc.value.code == 0
    assert "rupe" in capsys.readouterr().out

    called: list[str] = []

    def _mark(name: str) -> object:
        def _fn(_conn: sqlite3.Connection) -> int:
            called.append(name)
            return 1

        return _fn

    monkeypatch.setenv("URUGUAY_CLARO_DB_PATH", str(tmp_path / "cli.db"))
    monkeypatch.setattr(
        "uruguay_claro_backend.pipelines.ingest.runner.ingest_rupe",
        _mark("rupe"),
    )
    runner_main(["--sources", "rupe"])
    assert called == ["rupe"]
