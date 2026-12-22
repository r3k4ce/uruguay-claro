"""FastAPI router for all 12 deterministic Hub endpoints."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from uruguay_claro_backend.api.deps import (
    get_db_conn,
    jutep_filters,
    organismo_filters,
    persona_filters,
    proveedor_filters,
)
from uruguay_claro_backend.connectors.fuentes_institucionales import search_tcr_live
from uruguay_claro_backend.core.entity_ids import is_ci_query
from uruguay_claro_backend.hub.pdf_summary import summarize_official_pdf
from uruguay_claro_backend.hub.queries import (
    JutepSearchFilters,
    OrganismoListFilters,
    PersonaListFilters,
    ProveedorListFilters,
    get_hub_overview,
    get_organismo_profile,
    get_persona_profile,
    get_proveedor_profile,
    list_organismos,
    list_personas,
    list_proveedores,
    search_hub,
    search_jutep_hub,
)
from uruguay_claro_backend.hub.queries.common import PRIVACY_BLOCK_MSG, URLS
from uruguay_claro_backend.hub.router import route_natural_question

router = APIRouter(prefix="/api/hub", tags=["hub"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db_conn)]


class HubPdfSummaryRequest(BaseModel):
    """Request payload for on-demand official PDF summary."""

    url_pdf: str = Field(..., min_length=10, max_length=700)
    titulo: str = Field(default="", max_length=240)
    contexto: str = Field(default="", max_length=320)


@router.get("/overview")
def hub_overview_endpoint(
    conn: DbConn,
    anio: int | None = Query(default=None),
) -> dict[str, object]:
    """Return Hub national KPIs, spotlights, and source freshness."""
    return get_hub_overview(conn, anio=anio)


@router.get("/route")
def hub_route_endpoint(
    conn: DbConn,
    q: str = Query(default="", max_length=240),
) -> dict[str, object]:
    """Deterministically route a natural-language Spanish question to Hub pages."""
    return route_natural_question(conn, q)


@router.get("/search")
def hub_search_endpoint(
    conn: DbConn,
    q: str = Query(default="", max_length=160),
    type: str = Query(default="all"),
    limit: int = Query(default=12, ge=1, le=25),
) -> dict[str, object]:
    """Unified deterministic Hub search."""
    return search_hub(conn, q=q, entity_type=type, limit=limit)


@router.get("/organismos")
def hub_organismos_endpoint(
    conn: DbConn,
    filters: Annotated[OrganismoListFilters, Depends(organismo_filters)],
) -> dict[str, object]:
    """List canonical organisms and optionally Unidades Ejecutoras."""
    return list_organismos(conn, filters)


@router.get("/organismo/{slug}")
def hub_organismo_detail_endpoint(
    slug: str,
    conn: DbConn,
    anio: int | None = Query(default=None),
) -> dict[str, object]:
    """Return full cross-source profile for an organism or UE."""
    data = get_organismo_profile(conn, slug, anio=anio)
    if data is None:
        raise HTTPException(status_code=404, detail="Organismo o Unidad Ejecutora no encontrada.")
    return data


@router.get("/organismo/{slug}/tcr")
def hub_organismo_tcr_endpoint(slug: str, conn: DbConn) -> dict[str, object]:
    """Return live TCR observations for an organism, degrading gracefully on upstream errors."""
    ent = conn.execute(
        "SELECT canonical_name FROM entities WHERE slug = ? AND entity_type IN ('organismo', 'ue')",
        (slug.strip(),),
    ).fetchone()
    if ent is None:
        raise HTTPException(status_code=404, detail="Organismo no encontrado.")
    org_name = str(ent["canonical_name"])
    try:
        res = search_tcr_live(organismo=org_name, limit=10)
    except (OSError, ValueError, RuntimeError) as exc:
        return {
            "disponible": False,
            "items": [],
            "motivo_brecha": f"No se pudo consultar el Tribunal de Cuentas en vivo ({exc}).",
            "url_fuente": URLS["tcr"],
        }
    items = res.get("items")
    if not isinstance(items, list):
        items = []
    aviso = str(res.get("aviso") or "")
    if aviso and not items:
        return {
            "disponible": False,
            "items": [],
            "motivo_brecha": aviso,
            "url_fuente": str(res.get("url_fuente") or URLS["tcr"]),
        }
    return {
        "disponible": True,
        "items": items,
        "necesita_complemento_web": bool(res.get("necesita_complemento_web")),
        "url_fuente": str(res.get("url_fuente") or URLS["tcr"]),
    }


@router.get("/proveedores")
def hub_proveedores_endpoint(
    conn: DbConn,
    filters: Annotated[ProveedorListFilters, Depends(proveedor_filters)],
) -> dict[str, object]:
    """List ranked state suppliers separated strictly by currency."""
    return list_proveedores(conn, filters)


@router.get("/proveedor/{rut}")
def hub_proveedor_detail_endpoint(
    rut: str,
    conn: DbConn,
    anio: int | None = Query(default=None),
) -> dict[str, object]:
    """Return a supplier's RUPE record and multi-year ARCE history (blocks C.I.)."""
    if is_ci_query(rut):
        raise HTTPException(status_code=400, detail=PRIVACY_BLOCK_MSG)
    data = get_proveedor_profile(conn, rut, anio=anio)
    if data is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")
    return data


@router.get("/personas")
def hub_personas_endpoint(
    conn: DbConn,
    filters: Annotated[PersonaListFilters, Depends(persona_filters)],
) -> dict[str, object]:
    """List sitting legislators (Leg. 50)."""
    return list_personas(conn, filters)


@router.get("/persona/{slug}")
def hub_persona_detail_endpoint(slug: str, conn: DbConn) -> dict[str, object]:
    """Return a sitting legislator's cross-source profile."""
    data = get_persona_profile(conn, slug)
    if data is None:
        raise HTTPException(status_code=404, detail="Legislador no encontrado.")
    return data


@router.get("/jutep")
def hub_jutep_endpoint(
    conn: DbConn,
    filters: Annotated[JutepSearchFilters, Depends(jutep_filters)],
) -> dict[str, object]:
    """Search JUTEP declarations or masked omisos."""
    return search_jutep_hub(conn, filters)


@router.post("/pdf/resumir")
def hub_pdf_resumir_endpoint(req: HubPdfSummaryRequest) -> dict[str, object]:
    """Read an allowlisted official HTTPS PDF and return an AI summary or scrubbed excerpt."""
    try:
        return summarize_official_pdf(
            url=req.url_pdf,
            title=req.titulo,
            context=req.contexto,
        )
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
