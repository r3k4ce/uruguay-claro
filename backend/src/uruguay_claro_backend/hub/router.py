"""Deterministic Spanish natural-language router for Uruguay Claro's Hub (zero LLM calls)."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from uruguay_claro_backend.core.db.connection import row_str
from uruguay_claro_backend.core.entity_ids import is_ci_query, norm_text

_YEAR_RE = re.compile(r"\b(202[3-9])\b")
_RUT_RE = re.compile(r"(?<!\d)(21\d{10}|1\d{11}|0\d{11})(?!\d)")
_SUPPORTED_YEARS: frozenset[int] = frozenset({2024, 2025, 2026})
_MIN_ALIAS_LEN = 3
_MAX_ROUTES = 5
_MAX_ORG_MATCHES = 2

_STOPWORDS: frozenset[str] = frozenset(
    {
        "de",
        "del",
        "la",
        "el",
        "los",
        "las",
        "en",
        "por",
        "para",
        "con",
        "sin",
        "que",
        "cuanto",
        "cuanta",
        "cuantos",
        "como",
        "cual",
        "cuales",
        "donde",
        "quien",
        "quienes",
        "ejecuto",
        "ejecucion",
        "presupuesto",
        "gasto",
        "gastos",
        "compras",
        "compra",
        "directas",
        "directa",
        "licitacion",
        "licitaciones",
        "adjudicaciones",
        "adjudicacion",
        "proveedores",
        "proveedor",
        "declaracion",
        "declaraciones",
        "jurada",
        "juradas",
        "ddjj",
        "omisos",
        "omiso",
        "incumplimiento",
        "jutep",
        "asistencia",
        "asistencias",
        "pedidos",
        "informes",
        "informe",
        "senador",
        "senadores",
        "diputado",
        "diputados",
        "legislador",
        "legisladores",
        "proyectos",
        "proyecto",
        "ley",
        "leyes",
        "tramite",
        "tramites",
        "total",
        "resumen",
        "ver",
        "buscar",
        "sobre",
        "tiene",
        "tienen",
        "fue",
    }
)


@dataclass(frozen=True)
class _RouteIntents:
    qn: str
    toks: list[str]
    anio: int | None
    want_compras: bool
    want_ejec: bool
    want_ddjj: bool
    want_omisos: bool
    want_sen: bool
    want_dip: bool
    want_asist: bool


def _detect_intents(qn: str, anio: int | None) -> _RouteIntents:
    return _RouteIntents(
        qn=qn,
        toks=qn.split(),
        anio=anio,
        want_compras=any(
            k in qn for k in ("compra", "directa", "licitacion", "adjudic", "proveedor")
        ),
        want_ejec=any(k in qn for k in ("ejecut", "presupuesto", "rendicion", "gasto")),
        want_ddjj=any(k in qn for k in ("ddjj", "declaracion", "jutep", "patrimonio")),
        want_omisos=any(k in qn for k in ("omiso", "incumplimiento")),
        want_sen=any(k in qn for k in ("senador", "senado")),
        want_dip=any(k in qn for k in ("diputad", "representante")),
        want_asist="asist" in qn,
    )


def _add_route(
    routes: list[dict[str, str]], seen: set[str], item: tuple[str, str, str, str]
) -> None:
    url, title, subtitle, kind = item
    if url in seen:
        return
    seen.add(url)
    routes.append({"url": url, "title": title, "subtitle": subtitle, "kind": kind})


def _score_org(row: sqlite3.Row, intents: _RouteIntents) -> int:
    sname_n = norm_text(row_str(row, "short_name"))
    cname_n = norm_text(row_str(row, "canonical_name"))
    if sname_n and sname_n in intents.toks:
        return 100
    if cname_n and cname_n in intents.qn:
        return 95
    aliases = {a for a in row_str(row, "aliases_norm").split("|") if a}
    best = 0
    padded = f" {intents.qn} "
    for alias in aliases:
        if len(alias) >= _MIN_ALIAS_LEN and f" {alias} " in padded:
            best = max(best, 80 + min(15, len(alias)))
    return best


def _match_organisms(
    conn: sqlite3.Connection, intents: _RouteIntents
) -> list[tuple[int, str, str, str]]:
    content_toks = [
        t for t in intents.toks if len(t) >= 2 and t not in _STOPWORDS and not t.isdigit()
    ]
    if not content_toks:
        return []
    rows = conn.execute(
        """
        SELECT e.entity_id, e.slug, e.canonical_name, e.short_name,
               GROUP_CONCAT(a.alias_norm, '|') AS aliases_norm
        FROM entities e
        LEFT JOIN entity_aliases a ON a.entity_id = e.entity_id
        WHERE e.entity_type = 'organismo'
        GROUP BY e.entity_id
        """
    ).fetchall()
    matched: list[tuple[int, str, str, str]] = []
    for row in rows:
        score = _score_org(row, intents)
        if score > 0:
            matched.append(
                (
                    score,
                    row_str(row, "slug"),
                    row_str(row, "canonical_name"),
                    row_str(row, "short_name"),
                )
            )
    matched.sort(key=lambda item: (-item[0], item[2]))
    return matched[:_MAX_ORG_MATCHES]


def _org_subtitle(intents: _RouteIntents) -> str:
    if intents.want_ejec:
        return "Ver presupuesto ejecutado 2025 (RC2025) y proyectado 2026-2029"
    if intents.want_compras and intents.anio is not None:
        return f"Ver compras estatales ARCE {intents.anio} y proveedores"
    if intents.want_ddjj:
        return "Ver declaraciones juradas de autoridades (JUTEP)"
    return "Abrir ficha completa del organismo"


def route_natural_question(conn: sqlite3.Connection, q: str) -> dict[str, object]:
    """Translate a natural Spanish query into deterministic Hub URLs and cards."""
    raw = q.strip()
    if not raw:
        return {"query": "", "blocked_privacy": False, "routes": [], "anio_detectado": None}
    if is_ci_query(raw):
        return {
            "query": raw,
            "blocked_privacy": True,
            "aviso": (
                "Por protección de datos personales (Ley 18.331) no se permiten "
                "búsquedas por Cédula de Identidad."
            ),
            "routes": [],
            "anio_detectado": None,
        }

    qn = norm_text(raw)
    m_yr = _YEAR_RE.search(qn)
    anio = int(m_yr.group(1)) if m_yr else None
    intents = _detect_intents(qn, anio)
    routes: list[dict[str, str]] = []
    seen: set[str] = set()

    m_rut = _RUT_RE.search(re.sub(r"[.\-\s]+", "", raw))
    if m_rut:
        rut = m_rut.group(1)
        yr_qs = f"?anio={anio}" if anio in _SUPPORTED_YEARS else ""
        _add_route(
            routes,
            seen,
            (
                f"/proveedor/{rut}{yr_qs}",
                f"Ficha del proveedor RUT {rut}",
                "Historial ARCE y datos RUPE",
                "proveedor",
            ),
        )

    matched_orgs = _match_organisms(conn, intents)
    for _score, slug, cname, sname in matched_orgs:
        use_year = anio in _SUPPORTED_YEARS and intents.want_compras and not intents.want_ejec
        url = f"/organismo/{slug}" + (f"?anio={anio}" if use_year else "")
        label = f"{cname} ({sname})" if sname else cname
        _add_route(routes, seen, (url, label, _org_subtitle(intents), "organismo"))

    if intents.want_omisos:
        _add_route(
            routes,
            seen,
            (
                "/jutep?tab=omisos",
                "JUTEP — Omisos e incumplimientos",
                "Funcionarios omisos y candidatos (C.I. enmascarada)",
                "jutep",
            ),
        )
    elif intents.want_ddjj and not matched_orgs:
        _add_route(
            routes,
            seen,
            (
                "/jutep",
                "JUTEP — Declaraciones Juradas",
                "Registro público de DDJJ indexadas",
                "jutep",
            ),
        )

    if intents.want_sen or (intents.want_asist and not intents.want_dip):
        _add_route(
            routes,
            seen,
            (
                "/personas?camara=senadores",
                "Cámara de Senadores (Leg. 50)",
                "Nómina, asistencias a sesiones y DDJJ verificadas",
                "personas",
            ),
        )
    elif intents.want_dip:
        _add_route(
            routes,
            seen,
            (
                "/personas?camara=diputados",
                "Cámara de Representantes (Leg. 50)",
                "Diputados, asistencias, pedidos de informes y DDJJ",
                "personas",
            ),
        )

    if intents.want_compras and not matched_orgs:
        yr_qs = f"?anio={anio}" if anio in _SUPPORTED_YEARS else ""
        suffix = f" {anio}" if yr_qs else ""
        _add_route(
            routes,
            seen,
            (
                f"/proveedores{yr_qs}",
                "Proveedores del Estado (ARCE / RUPE)",
                f"Ranking y concentración{suffix}",
                "proveedores",
            ),
        )

    return {
        "query": raw,
        "blocked_privacy": False,
        "anio_detectado": anio,
        "routes": routes[:_MAX_ROUTES],
    }
