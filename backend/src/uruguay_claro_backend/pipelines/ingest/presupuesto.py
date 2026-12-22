"""MEF national budget (gastos, recursos, puestos) and RC2025 execution ingestors."""

from __future__ import annotations

import csv
import io
import sqlite3
import tempfile
import urllib.request
import zipfile
from collections.abc import Iterable
from pathlib import Path

from uruguay_claro_backend.core.db import parse_uy_num
from uruguay_claro_backend.pipelines.ingest.http_utils import (
    BROWSER_UA,
    clean_int,
    http_get_bytes,
    norm_key,
)

BUDGET_CSVS: dict[str, str] = {
    "gastos": (
        "https://presupuestonacional.gub.uy/sites/default/files/2026-03/"
        "3.%20Presupuesto_2026-2029_VF.csv"
    ),
    "recursos": (
        "https://presupuestonacional.gub.uy/sites/default/files/2026-03/"
        "1.%20Recursos_2025-2029_VF.csv"
    ),
    "puestos": (
        "https://presupuestonacional.gub.uy/sites/default/files/2026-03/"
        "4.%20Puestos_de_trabajo_2025.csv"
    ),
}
_RC2025_ZIP_URL = (
    "https://www.gub.uy/ministerio-economia-finanzas/sites/ministerio-economia-finanzas/"
    "files/2026-07/Datos%20abiertos%20RC2025.zip"
)
_RC2025_SOURCE_PAGE = (
    "https://www.gub.uy/ministerio-economia-finanzas/datos-y-estadisticas/datos/"
    "rendicion-cuentas-balance-ejecucion-presupuestal-ejercicio-2025-datos"
)


def ingest_budget_gastos(conn: sqlite3.Connection) -> int:
    """Download and load ``presupuesto_gastos`` CSV."""
    raw = http_get_bytes(BUDGET_CSVS["gastos"], timeout=45.0).decode("latin-1", "replace")
    rows = [
        (
            int(parse_uy_num(r.get("AÑO") or r.get("ANO") or "2025")),
            r.get("INSTITUCION", ""),
            r.get("INST_DESC", ""),
            r.get("CLASIFICACION_INCISO", ""),
            r.get("UNIDAD_EJECUTORA", ""),
            r.get("UE_DESC", ""),
            r.get("AREA_PROGRAMATICA", ""),
            r.get("AREA_PROGRAMATICA_DESC", ""),
            r.get("PROGRAMA", ""),
            r.get("PROG_DESC", ""),
            r.get("PROYECTO", ""),
            r.get("PROY_DESC", ""),
            r.get("AGRUPADOR_DESC", ""),
            r.get("OBJETO_GASTO", ""),
            r.get("OBJGAS_DENOMINACION", ""),
            r.get("FINANCIAMIENTO", ""),
            r.get("TIPO_GASTO", ""),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_0") or r.get("MONTO_MON_NAC_ANO_0")),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_1") or r.get("MONTO_MON_NAC_ANO_1")),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_2") or r.get("MONTO_MON_NAC_ANO_2")),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_3") or r.get("MONTO_MON_NAC_ANO_3")),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_4") or r.get("MONTO_MON_NAC_ANO_4")),
        )
        for r in (norm_key(rr) for rr in csv.DictReader(io.StringIO(raw), delimiter=";"))
    ]
    if not rows:
        raise RuntimeError("MEF devolvió 0 filas para presupuesto_gastos.")
    conn.execute("DELETE FROM presupuesto_gastos;")
    conn.executemany(
        """
        INSERT INTO presupuesto_gastos(
            anio_base, institucion_cod, inst_desc, clasificacion_inciso,
            unidad_ejecutora, ue_desc, area_programatica_cod, area_programatica,
            programa_cod, programa_desc, proyecto_cod, proyecto_desc,
            agrupador_desc, objeto_gasto, objgas_denominacion, financiamiento,
            tipo_gasto, monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def ingest_budget_recursos(conn: sqlite3.Connection) -> int:
    """Download and load ``presupuesto_recursos`` CSV."""
    raw = http_get_bytes(BUDGET_CSVS["recursos"], timeout=45.0).decode("latin-1", "replace")
    rows = [
        (
            int(parse_uy_num(r.get("AÑO") or r.get("ANO") or "2025")),
            r.get("INCISO_RECAUD", ""),
            r.get("DESC_INCISO_RECAUD", ""),
            r.get("CLASIFICACION_INCISO_RECAUD", ""),
            r.get("UE_RECAUD", ""),
            r.get("DESC_UE_RECAUD", ""),
            r.get("REC_CAPITULO_DESCRIPCION", ""),
            r.get("REC_CLASE_DESCRIPCION", ""),
            r.get("RECURSO", ""),
            r.get("DESC_RECURSO", ""),
            r.get("FINANCIAMIENTO", ""),
            r.get("DESC_INST_TIT", ""),
            r.get("DESC_DESTINO", ""),
            r.get("AGRUPADOR_DESCRIPCION", ""),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_0") or r.get("MONTO_MON_NAC_ANO_0")),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_1") or r.get("MONTO_MON_NAC_ANO_1")),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_2") or r.get("MONTO_MON_NAC_ANO_2")),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_3") or r.get("MONTO_MON_NAC_ANO_3")),
            parse_uy_num(r.get("MONTO_MON_NAC_AÑO_4") or r.get("MONTO_MON_NAC_ANO_4")),
        )
        for r in (norm_key(rr) for rr in csv.DictReader(io.StringIO(raw), delimiter=";"))
    ]
    if not rows:
        raise RuntimeError("MEF devolvió 0 filas para presupuesto_recursos.")
    conn.execute("DELETE FROM presupuesto_recursos;")
    conn.executemany(
        """
        INSERT INTO presupuesto_recursos(
            anio_base, inciso_recaud, desc_inciso_recaud, clasificacion_inciso_recaud,
            ue_recaud, desc_ue_recaud, capitulo, clase, recurso_cod, desc_recurso,
            financiamiento, desc_inst_tit, destino, agrupador,
            monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def ingest_puestos_trabajo(conn: sqlite3.Connection) -> int:
    """Download and load ``puestos_trabajo`` CSV."""
    raw = http_get_bytes(BUDGET_CSVS["puestos"], timeout=45.0).decode("latin-1", "replace")
    rows = [
        (
            int(parse_uy_num(r.get("AÑO") or r.get("ANO") or "2025")),
            r.get("INCISO", ""),
            r.get("DESC_CORTA_INST", ""),
            r.get("UNIDAD_EJECUTORA", ""),
            r.get("DESC_UE", ""),
            r.get("PROGRAMA", ""),
            r.get("DESC_PROGRAMA", ""),
            r.get("DESC_REG", ""),
            r.get("ESCALAFON", ""),
            r.get("GRADO", ""),
            r.get("DENOMINACION", ""),
            r.get("SERIE", ""),
            int(parse_uy_num(r.get("OCUPADO"))),
            int(parse_uy_num(r.get("VACANTE"))),
            parse_uy_num(r.get("IMPORTE_TOT")),
        )
        for r in (norm_key(rr) for rr in csv.DictReader(io.StringIO(raw), delimiter=";"))
    ]
    if not rows:
        raise RuntimeError("MEF devolvió 0 filas para puestos_trabajo.")
    conn.execute("DELETE FROM puestos_trabajo;")
    conn.executemany(
        """
        INSERT INTO puestos_trabajo(
            anio, inciso, institucion, unidad_ejecutora, desc_ue,
            programa, desc_programa, desc_reg, escalafon, grado,
            denominacion, serie, ocupado, vacante, importe_tot
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    return len(rows)


Rc2025Row = tuple[
    int, str, str, str, str, str, str, str, str, float, float, float, float, float, float, str
]


def parse_rc2025_bal_gastos_rows(lines: Iterable[str], url_fuente: str) -> list[Rc2025Row]:
    """Stream-parse MEF RC2025 ``bal_gastos.csv`` and aggregate by inciso/UE/programa/tipo."""
    agg: dict[tuple[int, str, str, str, str], Rc2025Row] = {}
    for raw_r in csv.DictReader(lines, delimiter=";"):
        r = norm_key(raw_r)
        inc_raw = r.get("INCISO") or ""
        if not inc_raw.isdigit():
            continue
        ue_raw = r.get("UNIDAD_EJECUTORA") or ""
        anio = clean_int(r.get("ANIO") or r.get("AÑO") or "2025") or 2025
        inc_2d = str(int(inc_raw)).zfill(2)
        ue_3d = str(int(ue_raw)).zfill(3) if ue_raw.isdigit() else ue_raw
        prog_cod = r.get("PROGRAMA") or ""
        tipo_g = (r.get("TIPO_GASTO") or "").upper()
        key = (anio, inc_2d, ue_3d, prog_cod, tipo_g)
        prev = agg.get(key)
        c_ap = parse_uy_num(r.get("CREDITO_APERTURA"))
        m_ap = parse_uy_num(r.get("MODIF_APERTURA"))
        cred = parse_uy_num(r.get("CREDITO"))
        obli = parse_uy_num(r.get("OBLIGADO"))
        c_ant = parse_uy_num(r.get("CREDITO_ANTERIOR"))
        o_ant = parse_uy_num(r.get("OBLIGADO_ANTERIOR"))
        if prev is None:
            agg[key] = (
                anio,
                inc_2d,
                r.get("INST_DESC") or "",
                r.get("CLASIFICACION_INCISOS_DESC") or "",
                ue_3d,
                r.get("UE_DESC") or "",
                prog_cod,
                r.get("PROG_DESC") or "",
                tipo_g,
                c_ap,
                m_ap,
                cred,
                obli,
                c_ant,
                o_ant,
                url_fuente,
            )
        else:
            agg[key] = (
                *prev[:9],
                prev[9] + c_ap,
                prev[10] + m_ap,
                prev[11] + cred,
                prev[12] + obli,
                prev[13] + c_ant,
                prev[14] + o_ant,
                prev[15],
            )
    return list(agg.values())


def ingest_presupuesto_ejecucion(conn: sqlite3.Connection, *, zip_path: str | None = None) -> int:
    """Download MEF RC2025.zip (or read local ``zip_path``) and load executed budget."""
    downloaded_here = False
    target_zip = Path(zip_path) if zip_path else Path(tempfile.gettempdir()) / "rc2025.zip"
    if not (zip_path and target_zip.exists()):
        req = urllib.request.Request(_RC2025_ZIP_URL, headers={"User-Agent": BROWSER_UA})
        with urllib.request.urlopen(req, timeout=180.0) as resp, target_zip.open("wb") as fh:
            while chunk := resp.read(1024 * 1024):
                fh.write(chunk)
        downloaded_here = True

    try:
        with zipfile.ZipFile(target_zip, "r") as zf:
            bal_name = next(
                (n for n in zf.namelist() if n.lower().endswith("bal_gastos.csv")), None
            )
            if bal_name is None:
                raise RuntimeError("RC2025.zip no contiene bal_gastos.csv.")
            with zf.open(bal_name, "r") as bf:
                text_stream = io.TextIOWrapper(bf, encoding="latin-1", errors="replace", newline="")
                rows = parse_rc2025_bal_gastos_rows(text_stream, _RC2025_SOURCE_PAGE)
    finally:
        if downloaded_here:
            target_zip.unlink(missing_ok=True)

    if not rows:
        raise RuntimeError("RC2025 bal_gastos.csv devolvió 0 filas agregadas.")
    conn.execute("DELETE FROM presupuesto_ejecucion;")
    conn.executemany(
        """
        INSERT INTO presupuesto_ejecucion(
            anio, inciso_cod, inst_desc, clasificacion, ue_cod, ue_desc,
            programa_cod, prog_desc, tipo_gasto,
            credito_apertura, modif_apertura, credito, obligado,
            credito_anterior, obligado_anterior, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    return len(rows)
