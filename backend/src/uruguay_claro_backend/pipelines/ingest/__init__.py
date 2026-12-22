"""Modular official Uruguayan open-data ingestion pipelines."""

from uruguay_claro_backend.pipelines.ingest.arce import (
    ingest_compras_estatales,
    parse_arce_ocds_release,
)
from uruguay_claro_backend.pipelines.ingest.bcu_fx import ingest_fx_oficial_bcu
from uruguay_claro_backend.pipelines.ingest.ckan_tramites import (
    ingest_ckan_transparencia,
    ingest_rupe,
    ingest_salud_msp,
    ingest_tramites_estado,
    ingest_uaip_reservas,
)
from uruguay_claro_backend.pipelines.ingest.impo import (
    CURATED_IMPO_NORMS,
    fetch_and_index_impo_norma,
    ingest_curated_impo,
)
from uruguay_claro_backend.pipelines.ingest.jutep import (
    extract_jutep_page_title,
    ingest_jutep,
    parse_jutep_omisos_rows,
    parse_jutep_pdf_header_text,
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

__all__ = [
    "CURATED_IMPO_NORMS",
    "extract_jutep_page_title",
    "fetch_and_index_impo_norma",
    "ingest_budget_gastos",
    "ingest_budget_recursos",
    "ingest_ckan_transparencia",
    "ingest_compras_estatales",
    "ingest_curated_impo",
    "ingest_fx_oficial_bcu",
    "ingest_jutep",
    "ingest_parlamento",
    "ingest_presupuesto_ejecucion",
    "ingest_puestos_trabajo",
    "ingest_rupe",
    "ingest_salud_msp",
    "ingest_tramites_estado",
    "ingest_uaip_reservas",
    "parse_arce_ocds_release",
    "parse_jutep_omisos_rows",
    "parse_jutep_pdf_header_text",
    "parse_parlamento_asistencias_csv",
    "parse_parlamento_proyectos_csv",
    "parse_parlamento_senadores_csv",
    "parse_rc2025_bal_gastos_rows",
]
