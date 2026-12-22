"""Resolve JUTEP declarations against organisms and sitting legislators (zero false positives)."""

from __future__ import annotations

import re
import sqlite3

from uruguay_claro_backend.catalog.loader import load_curated_person_links
from uruguay_claro_backend.core.db.connection import row_int, row_str
from uruguay_claro_backend.core.db.fts import rebuild_jutep_fts
from uruguay_claro_backend.core.entity_ids import norm_text
from uruguay_claro_backend.hub.resolver.helpers import ResolverContext, SourceLinkSpec

_TRAILING_YEAR_RE = re.compile(
    r"\s*[-\u2013:]?\s*\(?\s*20\d{2}\s*(?:[-\u2013/]\s*20\d{2})?\s*\)?\s*$"
)
_INGRESOS_RE = re.compile(r"ingresos\s*[-\u2013:]\s*(.+)$", re.IGNORECASE)
_DASH_RE = re.compile(r"[-\u2013]\s*(.+)$")
_STRIP_EDGE_CHARS = " -\u2013:_,."
_STRIP_NAME_CHARS = " -\u2013_,.+()"
_MIN_ORG_LEN = 3
_MIN_LEG_YEAR = 2025
_IGNORED_ORG_TITLES: frozenset[str] = frozenset(
    {"declaraciones juradas", "publicacion declaraciones juradas", "actas de apertura"}
)


def extract_organismo_from_jutep_title(clean_title: str) -> str:
    """Extract organism label from JUTEP HTML ``<title>`` text."""
    title = re.sub(r"\s+", " ", clean_title).split("|", 1)[0].strip()
    if not title:
        return ""
    title = _TRAILING_YEAR_RE.sub("", title).strip(_STRIP_EDGE_CHARS)
    m_ing = _INGRESOS_RE.search(title)
    if m_ing:
        org = m_ing.group(1)
    else:
        m_dash = _DASH_RE.search(title)
        org = m_dash.group(1) if m_dash else ""
    org = re.sub(r"\s+", " ", _TRAILING_YEAR_RE.sub("", org)).strip(_STRIP_EDGE_CHARS)
    low = norm_text(org)
    if len(org) < _MIN_ORG_LEN or low in _IGNORED_ORG_TITLES:
        return "" if "actas de apertura" in low else org[:180]
    return org[:180]


def clean_jutep_nombre(raw_nombre: str) -> str:
    """Remove empty parentheses, orphan ``(``, Drupal ``0`` suffixes, and dangling connectors."""
    s = re.sub(r"\s+", " ", re.sub(r"\(\s*\)", "", raw_nombre)).strip(_STRIP_NAME_CHARS)
    s = re.sub(r"\s+0$", "", s)
    s = re.sub(r"(?:\s+(?:y|\+|e|de|del))+$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*\([^)]*$", "", s)
    return re.sub(r"\s+", " ", s).strip(_STRIP_NAME_CHARS)


def _resolve_jutep_org(ctx: ResolverContext, j_org: str, extracted_org: str) -> str | None:
    cands = [c for c in (j_org, extracted_org) if c]
    leg_keys = ("senadores", "representantes", "diputados", "poder legislativo", "parlamento")
    for cand in cands:
        cand_n = norm_text(cand)
        if any(k in cand_n for k in leg_keys) and "org:poder-legislativo" in ctx.entity_type_map:
            return "org:poder-legislativo"
        oe, ue, _ = ctx.resolve_org_label(cand)
        if oe:
            return ue or oe
    return None


def _match_digital_legislator(
    ctx: ResolverContext,
    jid: int,
    row: sqlite3.Row,
    j_url: str,
    chamber_flags: tuple[bool, bool],
) -> tuple[str | None, str]:
    is_sen, is_dip = chamber_flags
    j_ap = row_str(row, "apellidos_pdf").strip()
    j_nm = row_str(row, "nombres_pdf").strip()
    j_met = row_str(row, "metodo_extraccion").strip()
    if j_met != "pypdf_digital" or not j_ap or not j_nm:
        label_org = row_str(row, "organismo") or row_str(row, "titulo_pagina")[:60]
        ctx.add_review(
            "jutep_declaraciones",
            str(jid),
            f"{row_str(row, 'nombre')} ({label_org})",
            [],
            "PDF escaneado o sin nombre/apellido digital verificable en página 1",
        )
        return (None, "")

    pdf_ap = set(norm_text(j_ap).split())
    pdf_nm = set(norm_text(j_nm).split())
    pool = (
        ctx.sen_parsed
        if (is_sen and not is_dip)
        else ctx.dip_parsed
        if (is_dip and not is_sen)
        else []
    )
    cands = [
        peid
        for peid, ap_t, nm_t, _all_t in pool
        if ap_t
        and nm_t
        and (ap_t.issubset(pdf_ap) or pdf_ap.issubset(ap_t))
        and (ap_t & pdf_ap)
        and (nm_t & pdf_nm)
    ]
    if len(cands) == 1:
        pers_eid = cands[0]
        ctx.add_link(
            SourceLinkSpec(
                entity_id=pers_eid,
                source_table="jutep_declaraciones",
                source_row_id=str(jid),
                role="declaracion_jurada",
                confidence="verified_rule",
                match_reason=f"Coincidencia única PDF digital ({j_ap}, {j_nm}) + cámara + período",
                source_url=j_url,
                source_updated_at=ctx.sync_dates.get("jutep", ""),
            )
        )
        return (pers_eid, "verified_rule")

    reason = (
        "PDF digital legislativo sin coincidencia única en nómina de la cámara"
        if not cands
        else f"Coincidencia ambigua ({len(cands)} legisladores candidatos)"
    )
    ctx.add_review("jutep_declaraciones", str(jid), f"{j_ap}, {j_nm}", cands, reason)
    return (None, "")


def _resolve_jutep_person(
    ctx: ResolverContext,
    row: sqlite3.Row,
    curated: dict[str, dict[str, str]],
    cleaned: tuple[str, str, str],
) -> tuple[str | None, str]:
    j_cargo, j_org, j_url = cleaned
    jid = row_int(row, "id")
    cur_item = curated.get(j_url)
    if cur_item and cur_item["persona_entity_id"] in ctx.entity_type_map:
        pers_eid = cur_item["persona_entity_id"]
        ctx.add_link(
            SourceLinkSpec(
                entity_id=pers_eid,
                source_table="jutep_declaraciones",
                source_row_id=str(jid),
                role="declaracion_jurada",
                confidence="curated_manual",
                match_reason=cur_item["reason"],
                source_url=j_url,
                source_updated_at=ctx.sync_dates.get("jutep", ""),
            )
        )
        return (pers_eid, "curated_manual")

    leg_blob = norm_text(f"{j_cargo} {j_org} {row_str(row, 'titulo_pagina')}")
    is_sen = "senador" in leg_blob or "senadores" in leg_blob
    is_dip = "diputad" in leg_blob or "representante" in leg_blob
    raw_anio = row_int(row, "anio", 0)
    compatible = raw_anio == 0 or raw_anio >= _MIN_LEG_YEAR
    if not ((is_sen or is_dip) and compatible):
        return (None, "")
    return _match_digital_legislator(ctx, jid, row, j_url, (is_sen, is_dip))


def resolve_jutep_declaraciones(ctx: ResolverContext) -> tuple[int, int]:
    """Repair JUTEP labels and link organisms and legislators with zero false positives."""
    curated = load_curated_person_links()
    rows = ctx.conn.execute(
        """
        SELECT id, nombre, cargo, organismo, anio, tipo_declaracion, titulo_pagina, url_pdf,
               apellidos_pdf, nombres_pdf, metodo_extraccion
        FROM jutep_declaraciones
        """
    ).fetchall()
    updates: list[tuple[str, str, str, str, str | None, str | None, str, int]] = []
    org_matched = 0
    pers_matched = 0
    text_repaired = 0
    for row in rows:
        jid = row_int(row, "id")
        j_org_orig = row_str(row, "organismo").strip()
        j_cargo_orig = row_str(row, "cargo").strip()
        j_tipo_orig = row_str(row, "tipo_declaracion").strip()
        j_nom_orig = row_str(row, "nombre").strip()
        j_url = row_str(row, "url_pdf").strip()
        j_url_low = j_url.lower()

        j_nom = clean_jutep_nombre(j_nom_orig) or j_nom_orig
        j_cargo = (
            "Vicepresidente/a"
            if "vicepresident" in j_url_low and j_cargo_orig == "Presidente/a"
            else j_cargo_orig
        )
        j_tipo = (
            "complementaria"
            if "complementaria" in j_url_low and j_tipo_orig != "complementaria"
            else j_tipo_orig
        )
        extracted_org = extract_organismo_from_jutep_title(row_str(row, "titulo_pagina"))
        j_org = j_org_orig or extracted_org
        if (j_org, j_nom, j_cargo, j_tipo) != (j_org_orig, j_nom_orig, j_cargo_orig, j_tipo_orig):
            text_repaired += 1

        org_eid = _resolve_jutep_org(ctx, j_org, extracted_org)
        pers_eid, match_conf = _resolve_jutep_person(ctx, row, curated, (j_cargo, j_org, j_url))
        if org_eid:
            org_matched += 1
        if pers_eid:
            pers_matched += 1
        if (
            org_eid
            or pers_eid
            or (j_org, j_nom, j_cargo, j_tipo)
            != (
                j_org_orig,
                j_nom_orig,
                j_cargo_orig,
                j_tipo_orig,
            )
        ):
            updates.append((j_nom, j_cargo, j_tipo, j_org, org_eid, pers_eid, match_conf, jid))

    if updates:
        ctx.conn.executemany(
            """
            UPDATE jutep_declaraciones
            SET nombre = ?, cargo = ?, tipo_declaracion = ?, organismo = ?,
                organismo_entity_id = ?, persona_entity_id = ?, match_confidence = ?
            WHERE id = ?
            """,
            updates,
        )
    if text_repaired:
        ctx.conn.commit()
        rebuild_jutep_fts(ctx.conn)
    return (org_matched, pers_matched)
