"""Parlamento del Uruguay open CSV ingestion pipeline."""

from __future__ import annotations

import csv
import io
import re
import sqlite3
import urllib.error
import urllib.parse

from uruguay_claro_backend.core.db import (
    parse_uy_num,
    rebuild_pedidos_fts,
    rebuild_proyectos_fts,
)
from uruguay_claro_backend.pipelines.ingest.http_utils import (
    clean_float,
    clean_int,
    decode_csv_text,
    http_get_bytes,
    norm_key,
)

PARLAMENTO_CSVS: dict[str, str] = {
    "remun_senado": (
        "https://catalogodatos.gub.uy/dataset/b3c8e0f4-288a-448f-96d8-5a230b0f069c/"
        "resource/055ed2a2-55b5-446f-8be5-93b90a2e71c7/download/remuneraciones.csv"
    ),
    "remun_diputados": "https://documentos.diputados.gub.uy/docs/DAremuneraciones.csv",
    "nomina_diputados": "https://documentos.diputados.gub.uy/docs/DAdiputadosNomina2.csv",
    "nomina_senadores": "https://parlamento.gub.uy/camarasycomisiones/senadores/plenario/integracion/csv",
    "pedidos_diputados": "https://documentos.diputados.gub.uy/docs/DApedidosInformes.csv",
    "diario_diputados": "https://documentos.diputados.gub.uy/docs/DAdiarioSesiones.csv",
    "comisiones_senado": (
        "https://parlamento.gub.uy/camarasycomisiones/comisiones/general/csv?Cms_Cpo_Codigo=S"
    ),
    "comisiones_diputados": (
        "https://parlamento.gub.uy/camarasycomisiones/comisiones/general/csv?Cms_Cpo_Codigo=D"
    ),
    "asistencias_diputados": (
        "https://parlamento.gub.uy/camarasycomisiones/representantes/transparencia/"
        "datos-abiertos/asistencia-a-sesiones/csv?Fecha_desde=2025-02-15&Fecha_hasta=2030-02-14"
        "&page&_format=csv"
    ),
    "asistencias_senadores": (
        "https://parlamento.gub.uy/camarasycomisiones/senadores/transparencia/"
        "datos-abiertos/asistencia-a-sesiones/csv?Fecha_desde=2025-02-15&Fecha_hasta=2030-02-14"
        "&page&_format=csv"
    ),
    "proyectos_l50": (
        "https://parlamento.gub.uy/camarasycomisiones/senadores/transparencia/"
        "datos-abiertos/asuntos-entrados/csv?Cpo_Codigo=All&Fechadesde=2025-02-15"
        "&Fechahasta=2030-02-14&page&_format=csv"
    ),
}

_NON_ALNUM_SLASH_RE = re.compile(r"[^A-Z0-9/]")
_WS_RE = re.compile(r"\s+")

AsistenciaRow = tuple[str, str, str, int, int, float, int, float, int, float, int, int, str]


def parse_parlamento_senadores_csv(
    text: str,
    url_fuente: str,
) -> list[tuple[str, str, str, str, str, str]]:
    """Parse Cámara de Senadores integration CSV into DB insert tuples."""
    rows: list[tuple[str, str, str, str, str, str]] = []
    for rr in csv.DictReader(io.StringIO(text), delimiter=","):
        cleaned = {_WS_RE.sub(" ", k.strip()): (v or "").strip() for k, v in rr.items() if k}
        nombre = (
            cleaned.get("Apellido, Nombre")
            or cleaned.get("APELLIDO, NOMBRE")
            or cleaned.get("Nombre")
            or ""
        ).strip()
        if not nombre or nombre in (",", "-"):
            continue
        rows.append(
            (
                (cleaned.get("Cuerpo") or "Cámara de Senadores").strip(),
                (cleaned.get("Cargo") or "").strip(),
                nombre[:180],
                (cleaned.get("Lema") or "").strip()[:120],
                (cleaned.get("Sustituciones") or "").strip()[:400],
                url_fuente,
            )
        )
    return rows


def parse_parlamento_asistencias_csv(
    text: str,
    camara: str,
    legislatura: str,
    url_fuente: str,
) -> list[AsistenciaRow]:
    """Parse Parlamento attendance CSV into DB insert tuples."""
    rows: list[AsistenciaRow] = []
    for rr in csv.DictReader(io.StringIO(text), delimiter=","):
        r: dict[str, str] = {}
        for k, v in rr.items():
            if not k:
                continue
            kn = _NON_ALNUM_SLASH_RE.sub("", _WS_RE.sub(" ", k.replace("\t", " ").strip()).upper())
            r[kn] = (v or "").strip()
        nombre = r.get("NOMBRE", "").strip()
        if not nombre or not nombre.replace(",", "").strip():
            continue
        rows.append(
            (
                camara,
                legislatura,
                nombre[:180],
                clean_int(r.get("CITACIONES")),
                clean_int(r.get("ASISTENCIAS")),
                round(clean_float(r.get("PORCENTAJEDEASISTENCIAS")), 2),
                clean_int(r.get("FALTASC/AVISO") or r.get("FALTASCONAVISO")),
                round(clean_float(r.get("PORCENTAJEDEFALTAS")), 2),
                clean_int(r.get("CANTIDADDEFALTASSINAVISO") or r.get("FALTASSINAVISO")),
                round(clean_float(r.get("PORCENTAJEDEFALTASS/AVISO")), 2),
                clean_int(r.get("NOCITADOPORLICENCIA")),
                clean_int(
                    r.get("PASAJESAPRESIDENTEDELAREPÚBLICA")
                    or r.get("PASAJESAPRESIDENTEDELAREPUBLICA")
                ),
                url_fuente,
            )
        )
    return rows


def parse_parlamento_proyectos_csv(
    text: str,
    url_fuente: str,
) -> list[tuple[str, str, str, str, str, str]]:
    """Parse Parlamento ``asuntos entrados`` / bills CSV."""
    rows: list[tuple[str, str, str, str, str, str]] = []
    seen: set[str] = set()
    for rr in csv.DictReader(io.StringIO(text), delimiter=","):
        r = norm_key(rr)
        asunto = r.get("ASUNTO") or ""
        titulo = r.get("TITULO") or r.get("TÍTULO") or ""
        if not asunto or not titulo or asunto in seen:
            continue
        seen.add(asunto)
        fecha = (r.get("FECHA") or "").replace("/", "-")[:20]
        carpetas = _WS_RE.sub(" ", r.get("CARPETAS") or "")[:240]
        url_ficha = (
            f"https://parlamento.gub.uy/documentosyleyes/ficha-asunto/{urllib.parse.quote(asunto)}"
        )
        rows.append((fecha, asunto, carpetas, titulo[:500], url_ficha, url_fuente))
    return rows


def _ingest_remuneraciones(conn: sqlite3.Connection) -> int:
    raw_s = decode_csv_text(http_get_bytes(PARLAMENTO_CSVS["remun_senado"], timeout=30.0))
    rem_rows: list[tuple[object, ...]] = []
    for r in (norm_key(rr) for rr in csv.DictReader(io.StringIO(raw_s), delimiter=";")):
        cargo = r.get("CARGO", "")
        if not cargo:
            continue
        bas = parse_uy_num(r.get("SUELDOBASICO"))
        ded = parse_uy_num(r.get("DEDICACIÓNESPECIAL") or r.get("DEDICACIONESPECIAL"))
        gas = parse_uy_num(r.get("GASTOSREPRESENTACIÓN") or r.get("GASTOSREPRESENTACION"))
        rem_rows.append(
            (
                "Cámara de Senadores",
                r.get("ESCALAFON", ""),
                cargo,
                clean_int(r.get("PLAZAS")),
                clean_int(r.get("OCUPADOS")),
                clean_int(r.get("VACANTES")),
                bas,
                ded,
                gas,
                bas + ded + gas,
                "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-remuneraciones-de-la-camara-de-senadores",
            )
        )
    raw_d = decode_csv_text(http_get_bytes(PARLAMENTO_CSVS["remun_diputados"], timeout=30.0))
    for r in (norm_key(rr) for rr in csv.DictReader(io.StringIO(raw_d), delimiter=",")):
        cargo = r.get("CARGO", "")
        if not cargo:
            continue
        bas = parse_uy_num(r.get("SUELDOBASICO"))
        ded = parse_uy_num(r.get("DEDICACIONESPECIAL") or r.get("DEDICACIÓNESPECIAL"))
        gas = parse_uy_num(
            r.get("GATOSREPRESENTACION")
            or r.get("GASTOSREPRESENTACION")
            or r.get("GASTOSREPRESENTACIÓN")
        )
        rem_rows.append(
            (
                "Cámara de Representantes",
                r.get("ESCALAFON", ""),
                cargo,
                clean_int(r.get("PLAZAS")),
                clean_int(r.get("OCUPADOS")),
                clean_int(r.get("VACANTES")),
                bas,
                ded,
                gas,
                bas + ded + gas,
                "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-remuneraciones-de-la-camara-de-representantes",
            )
        )
    conn.execute("DELETE FROM parlamento_remuneraciones;")
    conn.executemany(
        """
        INSERT INTO parlamento_remuneraciones(
            camara, escalafon, cargo, plazas, ocupados, vacantes,
            sueldo_basico, dedicacion_especial, gastos_representacion,
            total_nominal, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rem_rows,
    )
    conn.commit()
    return len(rem_rows)


def _ingest_diputados(conn: sqlite3.Connection) -> int:
    raw = decode_csv_text(http_get_bytes(PARLAMENTO_CSVS["nomina_diputados"], timeout=30.0))
    rows: list[tuple[object, ...]] = []
    for r in (norm_key(rr) for rr in csv.DictReader(io.StringIO(raw), delimiter=",")):
        nombre = r.get("NOMBRE") or ""
        if not nombre:
            continue
        hoja = (r.get("HOJAVOTACION") or "").removesuffix(".0")
        rows.append(
            (
                nombre,
                r.get("GENERO") or r.get("GÉNERO") or "",
                clean_int(r.get("EDAD")),
                r.get("PARTIDOPOLITICO") or "",
                r.get("DEPARTAMENTO") or "",
                hoja,
                "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-nomina-de-representantes-nacionales",
            )
        )
    conn.execute("DELETE FROM parlamento_diputados;")
    conn.executemany(
        """
        INSERT INTO parlamento_diputados(
            nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def _ingest_pedidos(conn: sqlite3.Connection) -> int:
    raw = decode_csv_text(http_get_bytes(PARLAMENTO_CSVS["pedidos_diputados"], timeout=45.0))
    rows = [
        (
            r.get("ORGANISMO") or "",
            (r.get("FECHA") or "").replace("/", "-"),
            r.get("AUTORES") or "",
            r.get("TEMA") or "",
            r.get("ESTADO") or "",
            r.get("URLOFICIO") or "",
            r.get("URLCONTESTACION") or "",
            "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-pedidos-de-informes-de-la-camara-de-representantes",
        )
        for r in (norm_key(rr) for rr in csv.DictReader(io.StringIO(raw), delimiter=","))
        if r.get("TEMA")
    ]
    conn.execute("DELETE FROM parlamento_pedidos;")
    conn.executemany(
        """
        INSERT INTO parlamento_pedidos(
            organismo, fecha, autores, tema, estado, url_oficio, url_contestacion, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    rebuild_pedidos_fts(conn)
    return len(rows)


def _ingest_diarios(conn: sqlite3.Connection) -> int:
    raw = decode_csv_text(http_get_bytes(PARLAMENTO_CSVS["diario_diputados"], timeout=30.0))
    rows = [
        (
            r.get("LEGISLATURA") or "",
            r.get("PERIODO") or "",
            r.get("TIPO") or "",
            r.get("SESION") or "",
            r.get("SESIONTIPO") or "",
            (r.get("SESIONFECHA") or "").replace("/", "-"),
            r.get("DIARIO") or "",
            r.get("URL") or "",
        )
        for r in (norm_key(rr) for rr in csv.DictReader(io.StringIO(raw), delimiter=","))
        if r.get("URL") or r.get("DIARIO")
    ]
    conn.execute("DELETE FROM parlamento_diarios;")
    conn.executemany(
        """
        INSERT INTO parlamento_diarios(
            legislatura, periodo, tipo, sesion, sesion_tipo, sesion_fecha, diario, url_pdf
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def _ingest_comisiones(conn: sqlite3.Connection) -> int:
    rows: list[tuple[str, str, str, str, str, str, str]] = []
    specs = (
        (
            "comisiones_senado",
            "Cámara de Senadores",
            "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-comisiones-de-la-camara-de-senadores",
        ),
        (
            "comisiones_diputados",
            "Cámara de Representantes",
            "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-comisiones-de-la-camara-de-representantes",
        ),
    )
    for key, default_cuerpo, src_url in specs:
        raw = decode_csv_text(http_get_bytes(PARLAMENTO_CSVS[key], timeout=30.0))
        for r in (norm_key(rr) for rr in csv.DictReader(io.StringIO(raw), delimiter=",")):
            nombre = r.get("COMISIÓN") or r.get("COMISION") or ""
            if not nombre:
                continue
            rows.append(
                (
                    r.get("CÓDIGO") or r.get("CODIGO") or "",
                    r.get("CUERPO") or default_cuerpo,
                    r.get("TIPO") or "",
                    nombre,
                    r.get("CREACIÓN") or r.get("CREACION") or "",
                    r.get("CESE") or "",
                    src_url,
                )
            )
    conn.execute("DELETE FROM parlamento_comisiones;")
    conn.executemany(
        """
        INSERT INTO parlamento_comisiones(
            codigo, cuerpo, tipo, comision, creacion, cese, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def _ingest_senadores(conn: sqlite3.Connection) -> int:
    sen_url = PARLAMENTO_CSVS["nomina_senadores"]
    rows = parse_parlamento_senadores_csv(
        decode_csv_text(http_get_bytes(sen_url, timeout=30.0, browser_ua=True)),
        sen_url,
    )
    if not rows:
        return 0
    conn.execute("DELETE FROM parlamento_senadores;")
    conn.executemany(
        """
        INSERT INTO parlamento_senadores(cuerpo, cargo, nombre, lema, sustituciones, url_fuente)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def _ingest_asistencias(conn: sqlite3.Connection) -> int:
    rows: list[AsistenciaRow] = []
    for key, camara_lbl in (
        ("asistencias_diputados", "Cámara de Representantes"),
        ("asistencias_senadores", "Cámara de Senadores"),
    ):
        aurl = PARLAMENTO_CSVS[key]
        raw = decode_csv_text(http_get_bytes(aurl, timeout=30.0, browser_ua=True))
        rows.extend(parse_parlamento_asistencias_csv(raw, camara_lbl, "50", aurl))
    if not rows:
        return 0
    conn.execute("DELETE FROM parlamento_asistencias;")
    conn.executemany(
        """
        INSERT INTO parlamento_asistencias(
            camara, legislatura, nombre, citaciones, asistencias, porcentaje_asistencias,
            faltas_con_aviso, porcentaje_faltas_aviso, faltas_sin_aviso,
            porcentaje_faltas_sin_aviso, no_citado_licencia, pasajes_presidente, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def _ingest_proyectos(conn: sqlite3.Connection) -> int:
    url = PARLAMENTO_CSVS["proyectos_l50"]
    rows = parse_parlamento_proyectos_csv(
        decode_csv_text(http_get_bytes(url, timeout=45.0, browser_ua=True)),
        url,
    )
    if not rows:
        return 0
    conn.execute("DELETE FROM parlamento_proyectos;")
    conn.executemany(
        """
        INSERT OR IGNORE INTO parlamento_proyectos(
            fecha, asunto, carpetas, titulo, url_ficha, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    rebuild_proyectos_fts(conn)
    return len(rows)


def ingest_parlamento(conn: sqlite3.Connection) -> dict[str, int]:
    """Download and index official open datasets from Parlamento del Uruguay."""
    jobs = (
        ("parlamento_remuneraciones", _ingest_remuneraciones),
        ("parlamento_diputados", _ingest_diputados),
        ("parlamento_pedidos", _ingest_pedidos),
        ("parlamento_diarios", _ingest_diarios),
        ("parlamento_comisiones", _ingest_comisiones),
        ("parlamento_senadores", _ingest_senadores),
        ("parlamento_asistencias", _ingest_asistencias),
        ("parlamento_proyectos", _ingest_proyectos),
    )
    counts: dict[str, int] = {}
    for name, fn in jobs:
        try:
            count = fn(conn)
            if count:
                counts[name] = count
        except (urllib.error.URLError, TimeoutError, OSError, sqlite3.Error):
            continue
    return counts
