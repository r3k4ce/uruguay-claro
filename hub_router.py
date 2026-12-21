"""Deterministic Spanish natural-language router for Uruguay Claro's Hub (zero LLM calls).

Translates natural questions (e.g. 'cuánto ejecutó el MSP en 2025', 'compras directas de UTE en 2024',
'declaraciones juradas de omisos', 'senadores asistencia') into direct Hub URLs and cards.
Enforces Ley 18.331 privacy (blocks C.I. queries).
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from entity_ids import is_ci_query, norm_text

_YEAR_RE = re.compile(r"\b(202[3-9])\b")
_RUT_RE = re.compile(r"\b(21\d{10}|1\d{11}|0\d{11})\b")

_STOPWORDS = {
    "de", "del", "la", "el", "los", "las", "en", "por", "para", "con", "sin", "que",
    "cuanto", "cuanta", "cuantos", "como", "cual", "cuales", "donde", "quien", "quienes",
    "ejecuto", "ejecucion", "presupuesto", "gasto", "gastos", "compras", "compra",
    "directas", "directa", "licitacion", "licitaciones", "adjudicaciones", "adjudicacion",
    "proveedores", "proveedor", "declaracion", "declaraciones", "jurada", "juradas",
    "ddjj", "omisos", "omiso", "incumplimiento", "jutep", "asistencia", "asistencias",
    "pedidos", "informes", "informe", "senador", "senadores", "diputado", "diputados",
    "legislador", "legisladores", "proyectos", "proyecto", "ley", "leyes", "tramite",
    "tramites", "total", "resumen", "ver", "buscar", "sobre", "tiene", "tienen", "fue",
}


def route_natural_question(conn: sqlite3.Connection, q: str) -> dict[str, Any]:
    raw = str(q or "").strip()
    if not raw:
        return {"query": "", "blocked_privacy": False, "routes": [], "anio_detectado": None}

    if is_ci_query(raw):
        return {
            "query": raw,
            "blocked_privacy": True,
            "aviso": "Por protección de datos personales (Ley 18.331) no se permiten búsquedas por Cédula de Identidad.",
            "routes": [],
            "anio_detectado": None,
        }

    qn = norm_text(raw)
    toks = qn.split()
    m_yr = _YEAR_RE.search(qn)
    anio = int(m_yr.group(1)) if m_yr else None
    routes: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    def _add(url: str, title: str, subtitle: str, kind: str) -> None:
        if url in seen_urls:
            return
        seen_urls.add(url)
        routes.append({"url": url, "title": title, "subtitle": subtitle, "kind": kind})

    # 1. Exact 12-digit RUT supplier
    m_rut = _RUT_RE.search(re.sub(r"[.\-\s]+", "", raw))
    if m_rut:
        rut = m_rut.group(1)
        url = f"/proveedor/{rut}" + (f"?anio={anio}" if anio in (2024, 2025, 2026) else "")
        _add(url, f"Ficha del proveedor RUT {rut}", "Historial ARCE y datos RUPE", "proveedor")

    # 2. Match organisms by exact alias / short_name token
    content_toks = [t for t in toks if len(t) >= 2 and t not in _STOPWORDS and not t.isdigit()]
    want_compras = any(k in qn for k in ("compra", "directa", "licitacion", "adjudic", "proveedor"))
    want_ejec = any(k in qn for k in ("ejecut", "presupuesto", "rendicion", "gasto"))
    want_ddjj = any(k in qn for k in ("ddjj", "declaracion", "jutep", "patrimonio"))
    want_omisos = any(k in qn for k in ("omiso", "incumplimiento"))
    want_sen = any(k in qn for k in ("senador", "senado"))
    want_dip = any(k in qn for k in ("diputad", "representante"))
    want_asist = "asist" in qn

    matched_orgs: list[tuple[int, str, str, str]] = []
    if content_toks:
        org_rows = conn.execute(
            """
            SELECT e.entity_id, e.slug, e.canonical_name, e.short_name, e.entity_type,
                   GROUP_CONCAT(a.alias_norm, '|') AS aliases_norm
            FROM entities e
            LEFT JOIN entity_aliases a ON a.entity_id = e.entity_id
            WHERE e.entity_type = 'organismo'
            GROUP BY e.entity_id
            """
        ).fetchall()
        for r in org_rows:
            sname_n = norm_text(r["short_name"] or "")
            cname_n = norm_text(r["canonical_name"] or "")
            aliases = set(filter(None, str(r["aliases_norm"] or "").split("|")))
            score = 0
            if sname_n and sname_n in toks:
                score = 100
            elif cname_n and cname_n in qn:
                score = 95
            else:
                for al in aliases:
                    if len(al) >= 3 and f" {al} " in f" {qn} ":
                        score = max(score, 80 + min(15, len(al)))
            if score > 0:
                matched_orgs.append((score, str(r["slug"]), str(r["canonical_name"]), str(r["short_name"] or "")))

    matched_orgs.sort(key=lambda x: (-x[0], x[2]))
    for _sc, slug, cname, sname in matched_orgs[:2]:
        use_year = anio in (2024, 2025, 2026) and want_compras and not want_ejec
        url = f"/organismo/{slug}" + (f"?anio={anio}" if use_year else "")
        lbl = f"{cname} ({sname})" if sname else cname
        if want_ejec:
            sub = "Ver presupuesto ejecutado 2025 (RC2025) y proyectado 2026–2029"
        elif want_compras and anio:
            sub = f"Ver compras estatales ARCE {anio} y proveedores"
        elif want_ddjj:
            sub = "Ver declaraciones juradas de autoridades (JUTEP)"
        else:
            sub = "Abrir ficha completa del organismo"
        _add(url, lbl, sub, "organismo")

    # 3. Direct JUTEP / Omisos routes
    if want_omisos:
        _add("/jutep?tab=omisos", "JUTEP — Omisos e incumplimientos", "Funcionarios omisos y candidatos (C.I. enmascarada)", "jutep")
    elif want_ddjj and not matched_orgs:
        _add("/jutep", "JUTEP — Declaraciones Juradas", "Registro público de DDJJ indexadas", "jutep")

    # 4. Direct Parlamento / Legisladores routes
    if want_sen or (want_asist and not want_dip):
        _add(
            "/personas?camara=senadores",
            "Cámara de Senadores (Leg. 50)",
            "Nómina, asistencias a sesiones y DDJJ verificadas",
            "personas",
        )
    elif want_dip:
        _add(
            "/personas?camara=diputados",
            "Cámara de Representantes (Leg. 50)",
            "Diputados, asistencias, pedidos de informes y DDJJ",
            "personas",
        )

    # 5. General compras / proveedores route when no specific org matched
    if want_compras and not matched_orgs:
        yr_qs = f"?anio={anio}" if anio in (2024, 2025, 2026) else ""
        _add(f"/proveedores{yr_qs}", "Proveedores del Estado (ARCE / RUPE)", f"Ranking y concentración{f' {anio}' if yr_qs else ''}", "proveedores")

    return {
        "query": raw,
        "blocked_privacy": False,
        "anio_detectado": anio,
        "routes": routes[:5],
    }
