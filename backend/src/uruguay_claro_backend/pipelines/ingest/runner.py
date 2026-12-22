"""CLI runner for Uruguay Claro modular ingestion pipelines."""

from __future__ import annotations

import argparse
import sqlite3
from collections.abc import Callable, Sequence

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.pipelines.ingest.arce import ingest_compras_estatales
from uruguay_claro_backend.pipelines.ingest.bcu_fx import ingest_fx_oficial_bcu
from uruguay_claro_backend.pipelines.ingest.ckan_tramites import (
    ingest_ckan_transparencia,
    ingest_rupe,
    ingest_salud_msp,
    ingest_tramites_estado,
    ingest_uaip_reservas,
)
from uruguay_claro_backend.pipelines.ingest.impo import ingest_curated_impo
from uruguay_claro_backend.pipelines.ingest.jutep import ingest_jutep
from uruguay_claro_backend.pipelines.ingest.parlamento import ingest_parlamento
from uruguay_claro_backend.pipelines.ingest.presupuesto import (
    ingest_budget_gastos,
    ingest_budget_recursos,
    ingest_presupuesto_ejecucion,
    ingest_puestos_trabajo,
)

ALL_SOURCES = (
    "impo",
    "budget",
    "ckan",
    "parlamento",
    "tramites",
    "salud",
    "compras",
    "rupe",
    "uaip",
    "jutep",
    "fx_bcu",
    "ejecucion",
)


def _run_budget(conn: sqlite3.Connection) -> int:
    return ingest_budget_gastos(conn) + ingest_budget_recursos(conn) + ingest_puestos_trabajo(conn)


def _build_dispatch(only_missing: bool) -> dict[str, Callable[[sqlite3.Connection], object]]:
    return {
        "impo": lambda conn: ingest_curated_impo(conn, only_missing=only_missing),
        "budget": _run_budget,
        "ckan": ingest_ckan_transparencia,
        "parlamento": ingest_parlamento,
        "tramites": ingest_tramites_estado,
        "salud": ingest_salud_msp,
        "compras": ingest_compras_estatales,
        "rupe": ingest_rupe,
        "uaip": ingest_uaip_reservas,
        "jutep": ingest_jutep,
        "fx_bcu": ingest_fx_oficial_bcu,
        "ejecucion": ingest_presupuesto_ejecucion,
    }


def main(argv: Sequence[str] | None = None) -> None:
    """Parse CLI arguments and run selected official data ingestors."""
    parser = argparse.ArgumentParser(
        prog="uruguay-claro-ingest",
        description="Ingesta modular de datos públicos oficiales de Uruguay Claro.",
    )
    parser.add_argument(
        "--sources",
        help=f"Lista separada por comas ({', '.join(ALL_SOURCES)}).",
    )
    parser.add_argument(
        "--only-missing",
        action="store_true",
        help="Para IMPO, descarga solo normas faltantes.",
    )
    args = parser.parse_args(argv)

    selected = (
        [s.strip().lower() for s in str(args.sources).split(",") if s.strip()]
        if args.sources
        else list(ALL_SOURCES)
    )
    dispatch = _build_dispatch(bool(args.only_missing))
    unknown = [s for s in selected if s not in dispatch]
    if unknown:
        parser.error(f"Fuentes desconocidas: {', '.join(unknown)}")

    conn = get_conn(readonly=False)
    try:
        init_db(conn)
        for name in selected:
            dispatch[name](conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
