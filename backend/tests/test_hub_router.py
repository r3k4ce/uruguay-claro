"""Tests for hub.router deterministic Spanish natural-language routing."""

from __future__ import annotations

from pathlib import Path
from typing import cast

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.hub.router import route_natural_question


def _seed_orgs(db_path: Path) -> None:
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.executemany(
            """
            INSERT INTO entities(
                entity_id, entity_type, slug, canonical_name, short_name,
                canonical_key, subtitle, updated_at
            ) VALUES (?, 'organismo', ?, ?, ?, ?, '', '2026-12-21T00:00:00Z')
            """,
            [
                (
                    "org:msp",
                    "ministerio-de-salud-publica",
                    "Ministerio de Salud Pública",
                    "MSP",
                    "UY-INC-12",
                ),
                (
                    "org:ute",
                    "ute",
                    "Administración Nacional de Usinas y Trasmisiones Eléctricas",
                    "UTE",
                    "UY-ENT-UTE",
                ),
            ],
        )
        conn.execute(
            """
            INSERT INTO entity_aliases(entity_id, alias_raw, alias_norm, source, match_rule)
            VALUES ('org:msp', 'Salud Publica', 'salud publica', 'catalog', 'exact')
            """
        )
        conn.commit()
    finally:
        conn.close()


def test_empty_and_privacy_blocked_queries(tmp_path: Path) -> None:
    db_path = tmp_path / "router.db"
    _seed_orgs(db_path)
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        empty = route_natural_question(conn, "   ")
        assert empty["blocked_privacy"] is False
        assert empty["routes"] == []

        blocked = route_natural_question(conn, "buscar 4.162.485-3")
        assert blocked["blocked_privacy"] is True
        assert blocked["routes"] == []
        assert "18.331" in str(blocked["aviso"])
    finally:
        conn.close()


def test_routes_rut_organisms_jutep_parlamento_and_proveedores(tmp_path: Path) -> None:
    db_path = tmp_path / "router2.db"
    _seed_orgs(db_path)
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        r_rut = route_natural_question(conn, "proveedor 211337530015 en 2025")
        routes_rut = cast("list[dict[str, str]]", r_rut["routes"])
        assert routes_rut[0]["url"] == "/proveedor/211337530015?anio=2025"

        r_msp = route_natural_question(conn, "cuánto ejecutó el MSP en 2025")
        routes_msp = cast("list[dict[str, str]]", r_msp["routes"])
        assert r_msp["anio_detectado"] == 2025
        assert routes_msp[0]["url"] == "/organismo/ministerio-de-salud-publica"
        assert "RC2025" in routes_msp[0]["subtitle"]

        r_ute = route_natural_question(conn, "compras directas de UTE en 2024")
        routes_ute = cast("list[dict[str, str]]", r_ute["routes"])
        assert routes_ute[0]["url"] == "/organismo/ute?anio=2024"

        r_omisos = route_natural_question(conn, "declaraciones juradas de omisos")
        routes_omisos = cast("list[dict[str, str]]", r_omisos["routes"])
        assert routes_omisos[0]["url"] == "/jutep?tab=omisos"

        r_ddjj = route_natural_question(conn, "ver ddjj jutep")
        routes_ddjj = cast("list[dict[str, str]]", r_ddjj["routes"])
        assert routes_ddjj[0]["url"] == "/jutep"

        r_sen = route_natural_question(conn, "senadores asistencia")
        routes_sen = cast("list[dict[str, str]]", r_sen["routes"])
        assert routes_sen[0]["url"] == "/personas?camara=senadores"

        r_dip = route_natural_question(conn, "diputados pedidos")
        routes_dip = cast("list[dict[str, str]]", r_dip["routes"])
        assert routes_dip[0]["url"] == "/personas?camara=diputados"

        r_prov = route_natural_question(conn, "compras estatales 2026")
        routes_prov = cast("list[dict[str, str]]", r_prov["routes"])
        assert routes_prov[0]["url"] == "/proveedores?anio=2026"
    finally:
        conn.close()
