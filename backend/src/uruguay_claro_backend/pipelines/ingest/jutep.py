"""JUTEP sworn declarations and non-compliant officials/candidates ingestor."""

from __future__ import annotations

import concurrent.futures
import io
import re
import sqlite3
import urllib.error
import urllib.parse
from typing import cast

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from uruguay_claro_backend.core.db import clean_html, rebuild_jutep_fts
from uruguay_claro_backend.core.entity_ids import hash_ci, mask_ci
from uruguay_claro_backend.hub.resolver.jutep_links import (
    clean_jutep_nombre,
    extract_organismo_from_jutep_title,
)
from uruguay_claro_backend.pipelines.ingest.http_utils import decode_csv_rows, http_get_bytes

_HUB_URL = (
    "https://www.gub.uy/junta-transparencia-etica-publica/"
    "politicas-y-gestion/publicacion-declaraciones-juradas-bienes-ingresos"
)
_TEMATICA_URL = (
    "https://www.gub.uy/junta-transparencia-etica-publica/"
    "tematica/sistema-de-declaraciones-juradas-electronicas"
)
_OMISOS_CSV_URL = (
    "https://catalogodatos.gub.uy/dataset/83d67528-aa57-4d7e-8141-027054d5352e/"
    "resource/e8903a2c-b53f-4f5c-9ea5-496e2cf58810/download/funcionarios-declarados-omisos-1.csv"
)
_OMISOS_SRC_URL = "https://catalogodatos.gub.uy/dataset/jutep-funcionarios_declarados_omisos"
_CAND_CSV_URL = (
    "https://catalogodatos.gub.uy/dataset/7def6b2b-c499-4223-b7d5-5ae695d31d13/"
    "resource/78446455-0f68-483b-8f16-5209922cc59b/download/candidatos-en-incumplimiento.csv"
)
_CAND_SRC_URL = (
    "https://catalogodatos.gub.uy/dataset/"
    "jutep-candidatos_a_elecciones_departamentales_2025_en_incumplimiento"
)

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.I | re.S)
_APELLIDOS_RE = re.compile(r"Apellidos?\s*:\s*([^\r\n]+)", re.I)
_NOMBRES_RE = re.compile(r"Nombres?\s*:\s*([^\r\n]+)", re.I)
_STOP_HDR_RE = re.compile(r"\b(?:Apellidos?|Nombres?|Documento|C\.?\s*I\.?|Declara|Fecha)\b", re.I)
_DECLARA_RE = re.compile(r"Declara\s+([A-ZÁÉÍÓÚÑ]+)", re.I)
_FECHA_VALOR_RE = re.compile(r"Fecha\s+Valor\s*:\s*(\d{1,2}/\d{1,2}/\d{4})", re.I)
_YEAR_RE = re.compile(r"(19|20)\d{2}")
_YEAR_20_RE = re.compile(r"(20\d{2})")
_WS_RE = re.compile(r"\s+")
_DIGITS_RE = re.compile(r"\D+")
_PUB_LINK_RE = re.compile(r'href=["\']([^"\']*/comunicacion/publicaciones/[^"\']+)["\']', re.I)
_DEC_LINK_RE = re.compile(
    r'href=["\']([^"\']*/comunicacion/publicaciones/publicacion-declaraciones[^"\']*)["\']',
    re.I,
)
_PDF_ANCHOR_RE = re.compile(
    r'<a[^>]+href=["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\'][^>]*>(.*?)</a>',
    re.I | re.S,
)
_STRIP_NAME_RE = re.compile(
    r"\b(20\d{2}|cese|inicio|bienal|ddjj|declaracion|jurada|diputado|diputada|"
    r"senador|senadora|ministro|ministra|pdf|modificada|rectificativa|complementaria)\b",
    re.I,
)
_CARGO_MAP = (
    ("senador", "Senador/a"),
    ("diputad", "Diputado/a"),
    ("representante", "Representante Nacional"),
    ("ministr", "Ministro/a"),
    ("subsecretari", "Subsecretario/a"),
    ("intendent", "Intendente/a"),
    ("edil", "Edil"),
    ("alcald", "Alcalde/sa"),
    ("vicepresident", "Vicepresidente/a"),
    ("presidente", "Presidente/a"),
    ("director", "Director/a"),
    ("juez", "Juez/a"),
    ("fiscal", "Fiscal"),
)

OmisoRow = tuple[str, str, str, str, str, str, str, str, str, str, str]


def extract_jutep_page_title(page_html: str) -> tuple[str, str]:
    """Extract ``(clean_title, organismo_label)`` from HTML ``<title>`` or ``<h1>``."""
    m = _TITLE_RE.search(page_html) or _H1_RE.search(page_html)
    raw_t = _WS_RE.sub(" ", clean_html(m.group(1))).strip() if m else ""
    clean_t = raw_t.split("|", 1)[0].strip()
    return clean_t[:240], extract_organismo_from_jutep_title(clean_t)[:180]


def parse_jutep_pdf_header_text(text: str) -> dict[str, str]:
    """Extract non-sensitive header fields from digital JUTEP PDF page-1 text."""
    out = {
        "apellidos_pdf": "",
        "nombres_pdf": "",
        "tipo_declaracion_pdf": "",
        "fecha_valor": "",
    }
    m_ap = _APELLIDOS_RE.search(text)
    if m_ap:
        ap = _WS_RE.sub(" ", m_ap.group(1)).strip(" :-,.")
        out["apellidos_pdf"] = _STOP_HDR_RE.split(ap)[0].strip()[:120]
    m_nm = _NOMBRES_RE.search(text)
    if m_nm:
        nm = _WS_RE.sub(" ", m_nm.group(1)).strip(" :-,.")
        out["nombres_pdf"] = _STOP_HDR_RE.split(nm)[0].strip()[:120]
    m_td = _DECLARA_RE.search(text)
    if m_td:
        out["tipo_declaracion_pdf"] = m_td.group(1).upper().strip()[:40]
    m_fv = _FECHA_VALOR_RE.search(text)
    if m_fv:
        out["fecha_valor"] = m_fv.group(1).strip()[:20]
    return out


def _map_single_omiso(tipo_lista: str, raw_r: dict[str, str], src_url: str) -> OmisoRow | None:
    r = {_WS_RE.sub(" ", k.strip()).upper(): v.strip() for k, v in raw_r.items() if k}
    nom = r.get("NOMBRE") or r.get("NOMBRES") or ""
    ap = r.get("APELLIDO") or r.get("APELLIDOS") or ""
    full_name = _WS_RE.sub(" ", f"{nom} {ap}").strip()
    if not full_name:
        return None
    if tipo_lista == "funcionario_omiso":
        doc = _DIGITS_RE.sub("", r.get("NRO DOCUMENTO") or "")
        dig = _DIGITS_RE.sub("", r.get("DIGITO") or "")
        ci_raw = f"{doc}{dig}" if doc else ""
        ci_masked = mask_ci(ci_raw) if ci_raw else ""
        ci_hash_val = hash_ci(ci_raw) if ci_raw else ""
        org = r.get("ORGANISMO") or r.get("INCISO") or ""
        cargo = r.get("DENOMINACION DEL CARGO") or r.get("CARGO") or ""
        fecha = r.get("FECHA OMISION") or ""
        m_yr = _YEAR_RE.search(fecha)
        det_parts = [p for p in (f"C.I.: {ci_masked}" if ci_masked else "",) if p]
        inciso = r.get("INCISO") or ""
        if inciso and inciso.upper() != org.upper():
            det_parts.append(f"Inciso: {inciso}")
        if fecha:
            det_parts.append(f"Fecha omisión: {fecha}")
        return (
            tipo_lista,
            full_name[:180],
            ap[:120],
            org[:180],
            cargo[:160],
            m_yr.group(0) if m_yr else "",
            fecha[:40],
            " - ".join(det_parts)[:300],
            ci_masked,
            ci_hash_val,
            src_url,
        )
    org = r.get("PARTIDO") or r.get("LEMA") or ""
    cargo = r.get("CANDIDATURA") or r.get("DEPARTAMENTO") or ""
    fecha = r.get("FECHA DE INCUMPLIMIENTO") or r.get("FECHA") or ""
    m_yr = _YEAR_RE.search(fecha)
    cand_parts: list[str] = []
    if cargo:
        cand_parts.append(f"Candidatura: {cargo}")
    if org:
        cand_parts.append(f"Partido: {org}")
    if fecha:
        cand_parts.append(f"Fecha: {fecha}")
    return (
        tipo_lista,
        full_name[:180],
        ap[:120],
        org[:180],
        cargo[:160],
        m_yr.group(0) if m_yr else "",
        fecha[:40],
        " - ".join(cand_parts)[:300],
        "",
        "",
        src_url,
    )


def parse_jutep_omisos_rows(
    tipo_lista: str,
    records: list[dict[str, str]],
    src_url: str,
) -> list[OmisoRow]:
    """Parse JUTEP omisos/candidatos CSV rows with strict C.I. masking and hashing."""
    rows: list[OmisoRow] = []
    for rec in records:
        mapped = _map_single_omiso(tipo_lista, rec, src_url)
        if mapped is not None:
            rows.append(mapped)
    return rows


def _detect_tipo_dec(low_file: str, low_all: str) -> str:
    for kw, lbl in (
        ("complementaria", "complementaria"),
        ("cese", "cese"),
        ("inicio", "inicio"),
        ("asunc", "inicio"),
        ("ingreso", "inicio"),
    ):
        if kw in low_file:
            return lbl
    if "candidat" in low_all:
        return "candidato"
    if "peri" in low_file or "bienal" in low_file:
        return "periodica"
    return "cese" if "cese" in low_all else ""


def _parse_jutep_pdf_meta(
    link_text: str,
    pdf_url: str,
    page_title: str,
) -> tuple[str, str, str, int | None, str]:
    fname = (
        urllib.parse.unquote(pdf_url.rsplit("/", 1)[-1]).removesuffix(".pdf").removesuffix(".PDF")
    )
    fname_clean = re.sub(r"[_-]+", " ", fname).strip()
    raw_name = _WS_RE.sub(" ", link_text).strip()
    label = (
        raw_name
        if (
            len(raw_name) >= 4
            and "pdf" not in raw_name.lower()
            and "descargar" not in raw_name.lower()
        )
        else fname_clean
    )
    m_yr = _YEAR_20_RE.search(f"{fname_clean} {page_title}")
    anio = int(m_yr.group(1)) if m_yr else None
    low_all = f"{label} {fname_clean} {page_title}".lower()
    tipo_dec = _detect_tipo_dec(f"{label} {fname_clean}".lower(), low_all)
    org = extract_organismo_from_jutep_title(page_title)
    cargo = next((lbl for kw, lbl in _CARGO_MAP if kw in low_all), "")
    nombre = clean_jutep_nombre(_STRIP_NAME_RE.sub("", label))
    if len(nombre) < 3:
        nombre = clean_jutep_nombre(fname_clean)[:120]
    return nombre[:180], cargo[:100], org[:180], anio, tipo_dec


def _extract_pdf_page1(url_pdf: str) -> tuple[str, str, str]:
    try:
        raw = http_get_bytes(url_pdf, timeout=20.0, browser_ua=True, max_bytes=6_000_000)
        reader = PdfReader(io.BytesIO(raw))
        txt = (reader.pages[0].extract_text() or "").strip() if reader.pages else ""
    except (urllib.error.URLError, TimeoutError, OSError, PdfReadError, ValueError):
        return "", "", "error_lectura"
    if len(txt) < 25:
        return "", "", "escaneado_sin_texto"
    meta = parse_jutep_pdf_header_text(txt)
    return meta["apellidos_pdf"], meta["nombres_pdf"], "pypdf_digital"


def _scrape_jutep_page(url: str) -> tuple[str, list[tuple[str, str]], list[str]]:
    try:
        body = http_get_bytes(url, timeout=15.0, max_bytes=500_000).decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        return "", [], []
    title, _ = extract_jutep_page_title(body)
    pdfs: list[tuple[str, str]] = []
    for m in _PDF_ANCHOR_RE.finditer(body):
        href = m.group(1)
        ltxt = _WS_RE.sub(" ", clean_html(m.group(2))).strip()
        full_pdf = href if href.startswith("http") else f"https://www.gub.uy{href}"
        if "junta-transparencia-etica-publica" in full_pdf:
            pdfs.append((full_pdf.split("?", 1)[0], ltxt))
    subs = [
        (h if h.startswith("http") else f"https://www.gub.uy{h}").split("#", 1)[0].split("?", 1)[0]
        for h in _DEC_LINK_RE.findall(body)
    ]
    return title, pdfs, subs


def _discover_seed_pages() -> set[str]:
    seeds: set[str] = set()
    try:
        hub_html = http_get_bytes(_HUB_URL, timeout=15.0, max_bytes=500_000).decode(
            "utf-8", "replace"
        )
        for href in _PUB_LINK_RE.findall(hub_html):
            full = href if href.startswith("http") else f"https://www.gub.uy{href}"
            if "junta-transparencia-etica-publica" in full:
                seeds.add(full.split("#", 1)[0].split("?", 1)[0])
    except (urllib.error.URLError, TimeoutError, OSError):
        pass
    for pg in range(6):
        try:
            th = http_get_bytes(
                f"{_TEMATICA_URL}?page={pg}", timeout=15.0, max_bytes=500_000
            ).decode("utf-8", "replace")
            for href in _DEC_LINK_RE.findall(th):
                full = href if href.startswith("http") else f"https://www.gub.uy{href}"
                seeds.add(full.split("#", 1)[0].split("?", 1)[0])
        except (urllib.error.URLError, TimeoutError, OSError):
            break
    return seeds


def _crawl_declarations() -> dict[str, tuple[str, str, str, str, int | None, str, str, str, str]]:
    seeds = _discover_seed_pages()
    visited: set[str] = set()
    next_wave: set[str] = set()
    dec_rows: dict[str, tuple[str, str, str, str, int | None, str, str, str, str]] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(_scrape_jutep_page, u): u for u in seeds}
        for fut in concurrent.futures.as_completed(futs):
            u = futs[fut]
            visited.add(u)
            title, pdfs, subs = fut.result()
            for pdf_url, ltxt in pdfs:
                if pdf_url not in dec_rows:
                    nombre, cargo, org, anio, tipo_dec = _parse_jutep_pdf_meta(ltxt, pdf_url, title)
                    dec_rows[pdf_url] = (
                        nombre,
                        cargo,
                        org,
                        "Declaraciones Juradas",
                        anio,
                        tipo_dec,
                        title[:240],
                        u,
                        pdf_url,
                    )
            for s in subs:
                if s not in visited and len(next_wave) < 120:
                    next_wave.add(s)

    if next_wave:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(_scrape_jutep_page, u): u for u in list(next_wave)[:120]}
            for fut in concurrent.futures.as_completed(futs):
                u = futs[fut]
                title, pdfs, _ = fut.result()
                for pdf_url, ltxt in pdfs:
                    if pdf_url not in dec_rows:
                        nombre, cargo, org, anio, tipo_dec = _parse_jutep_pdf_meta(
                            ltxt, pdf_url, title
                        )
                        dec_rows[pdf_url] = (
                            nombre,
                            cargo,
                            org,
                            "Declaraciones Juradas",
                            anio,
                            tipo_dec,
                            title[:240],
                            u,
                            pdf_url,
                        )
    return dec_rows


def ingest_jutep(conn: sqlite3.Connection, *, extract_headers: bool = False) -> dict[str, int]:
    """Index JUTEP sworn asset declarations (PDF links) and masked omisos/candidatos CSVs."""
    dec_rows = _crawl_declarations()
    if not dec_rows:
        raise RuntimeError("JUTEP devolvió 0 declaraciones juradas.")

    final_dec_rows: list[tuple[object, ...]] = []
    for base in dec_rows.values():
        ap, nm, metodo = _extract_pdf_page1(base[8]) if extract_headers else ("", "", "")
        final_dec_rows.append((*base, ap, nm, metodo))

    conn.execute("DELETE FROM jutep_declaraciones;")
    conn.executemany(
        """
        INSERT INTO jutep_declaraciones(
            nombre, cargo, organismo, categoria, anio, tipo_declaracion,
            titulo_pagina, url_pagina, url_pdf, apellidos_pdf, nombres_pdf, metodo_extraccion
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        final_dec_rows,
    )
    conn.commit()
    rebuild_jutep_fts(conn)

    omiso_rows: list[OmisoRow] = []
    for tipo_lista, csv_url, src_url in (
        ("funcionario_omiso", _OMISOS_CSV_URL, _OMISOS_SRC_URL),
        ("candidato_incumplimiento", _CAND_CSV_URL, _CAND_SRC_URL),
    ):
        try:
            raw = http_get_bytes(csv_url, timeout=30.0)
            omiso_rows.extend(parse_jutep_omisos_rows(tipo_lista, decode_csv_rows(raw), src_url))
        except (urllib.error.URLError, TimeoutError, OSError):
            continue

    if omiso_rows:
        conn.execute("DELETE FROM jutep_omisos;")
        conn.executemany(
            """
            INSERT INTO jutep_omisos(
                tipo_lista, nombre, apellido, organismo_o_partido, cargo_o_departamento,
                anio, fecha_omision, detalle, ci_masked, ci_hash, url_fuente
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            omiso_rows,
        )
        conn.commit()
    return {
        "jutep_declaraciones": len(final_dec_rows),
        "jutep_omisos": len(cast("list[object]", omiso_rows)),
    }
