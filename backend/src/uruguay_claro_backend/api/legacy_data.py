"""Legacy SQLite-backed FastAPI data routes (normas, presupuesto, parlamento, salud, jutep)."""

from __future__ import annotations

import os
from typing import Annotated, cast

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from uruguay_claro_backend.core.db import (
    get_conn,
    get_sync_metadata,
    row_float,
    row_int,
    row_str,
    row_to_dict,
)
from uruguay_claro_backend.core.db.legacy import (
    BudgetQuery,
    HeadcountQuery,
    JutepSearchFilter,
    PedidosSearchFilter,
    SaludQuery,
    query_budget,
    query_headcount,
    query_parlamento_comisiones,
    query_parlamento_diputados,
    query_parlamento_remuneraciones,
    query_salud_prestadores,
    search_articles_hybrid,
    search_jutep,
    search_parlamento_diarios,
    search_parlamento_pedidos,
)
from uruguay_claro_backend.pipelines.updater import SYNC_SOURCES

router = APIRouter()

_PRESUPUESTO_URL = "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029"
_LIVE_SOURCES_INFO: tuple[dict[str, str], ...] = (
    {"fuente": "Cotizaciones e indicadores (BCU / INE)", "estado": "En vivo"},
    {"fuente": "Parámetros BPS, URSEA y ANCAP", "estado": "En vivo"},
    {"fuente": "Diario Oficial (IMPO)", "estado": "En vivo"},
    {"fuente": "Defensa del Consumidor (MEF / SIPC)", "estado": "En vivo"},
    {"fuente": "UAIP y Tribunal de Cuentas (TCR)", "estado": "En vivo"},
    {"fuente": "RUPE y tarifas públicas (UTE / SUCIVE)", "estado": "En vivo"},
    {"fuente": "Uruguay Concursa (ONSC)", "estado": "En vivo"},
    {"fuente": "Base de Jurisprudencia Nacional (BJN)", "estado": "En vivo"},
    {"fuente": "Parlamento (leyes, proyectos y llamados a sala)", "estado": "En vivo"},
    {"fuente": "Declaraciones juradas PDF (JUTEP)", "estado": "En vivo"},
)


class _JutepQueryParams(BaseModel):
    q: str = ""
    organismo: str = ""
    anio: int | None = None
    tipo: str = "todos"
    limit: int = Field(default=20, ge=1, le=25)


@router.get("/api/normas")
def list_normas() -> dict[str, object]:
    """List all indexed IMPO norms ordered with Constitution first."""
    conn = get_conn(readonly=True)
    try:
        rows = conn.execute(
            """
            SELECT id, tipo, slug, tipo_norma, nro_norma, anio_norma,
                   nombre_norma, leyenda, fecha_promulgacion, fecha_publicacion,
                   url_oficial, articulos_count, fetched_at
            FROM normas
            ORDER BY CASE WHEN tipo = 'constitucion' THEN 0 ELSE 1 END,
                     anio_norma DESC, CAST(nro_norma AS INTEGER) DESC
            """
        ).fetchall()
        return {"normas": [row_to_dict(r) for r in rows]}
    finally:
        conn.close()


@router.get("/api/normas/buscar")
def normas_buscar(
    q: Annotated[str, Query(min_length=2)],
    limit: Annotated[int, Query(ge=1, le=60)] = 25,
    mode: str = "hybrid",
) -> dict[str, object]:
    """Search across all indexed norm articles (hybrid | lexical | semantic)."""
    conn = get_conn(readonly=True)
    try:
        hits = search_articles_hybrid(conn, q.strip(), limit=limit, mode=mode)
        return {"query": q.strip(), "mode": mode, "total": len(hits), "articulos": hits}
    finally:
        conn.close()


@router.get("/api/normas/detalle")
def norma_detalle(
    id: str,
    q: str = "",
    limit: Annotated[int, Query(ge=1, le=500)] = 120,
    mode: str = "hybrid",
) -> dict[str, object]:
    """Return metadata and articles for a single indexed norm."""
    conn = get_conn(readonly=True)
    try:
        norma = conn.execute("SELECT * FROM normas WHERE id = ?", (id,)).fetchone()
        if norma is None:
            raise HTTPException(status_code=404, detail="Norma no encontrada en la base local.")
        if q.strip():
            hits = search_articles_hybrid(
                conn,
                q.strip(),
                nro_norma=row_str(norma, "nro_norma"),
                limit=min(limit, 40),
                mode=mode,
            )
            arts = [h for h in hits if h.get("norma_id") == id]
        else:
            rows = conn.execute(
                """
                SELECT id, norma_id, nro_articulo, sec_articulo,
                       titulos_articulo, titulo_articulo, texto_articulo,
                       url_articulo, notas_articulo
                FROM articulos
                WHERE norma_id = ?
                ORDER BY CAST(nro_articulo AS INTEGER), id
                LIMIT ?
                """,
                (id, limit),
            ).fetchall()
            arts = [row_to_dict(r) for r in rows]
        return {"norma": row_to_dict(norma), "articulos": arts, "query": q.strip()}
    finally:
        conn.close()


@router.get("/api/presupuesto/resumen")
def presupuesto_resumen(anio: int = 2026) -> dict[str, object]:
    """Return multi-year budget totals, area/institution breakdowns, and headcount summary."""
    yr = anio if anio in (2026, 2027, 2028, 2029) else 2026
    conn = get_conn(readonly=True)
    try:
        areas = query_budget(
            conn, BudgetQuery(agrupar_por="area", anio=yr, tabla="gastos", limit=20)
        )
        insts = query_budget(
            conn, BudgetQuery(agrupar_por="institucion", anio=yr, tabla="gastos", limit=12)
        )
        tipos = query_budget(
            conn, BudgetQuery(agrupar_por="tipo_gasto", anio=yr, tabla="gastos", limit=10)
        )
        recursos = query_budget(
            conn, BudgetQuery(agrupar_por="clase", anio=yr, tabla="recursos", limit=10)
        )
        puestos = query_headcount(conn, HeadcountQuery(agrupar_por="institucion", limit=10))
        tot_row = conn.execute(
            """
            SELECT COALESCE(SUM(monto_2026), 0) AS y2026,
                   COALESCE(SUM(monto_2027), 0) AS y2027,
                   COALESCE(SUM(monto_2028), 0) AS y2028,
                   COALESCE(SUM(monto_2029), 0) AS y2029
            FROM presupuesto_gastos
            """
        ).fetchone()
        return {
            "anio": yr,
            "url_fuente": _PRESUPUESTO_URL,
            "totales_gastos": {
                "2026": round(row_float(tot_row, "y2026"), 2) if tot_row else 0.0,
                "2027": round(row_float(tot_row, "y2027"), 2) if tot_row else 0.0,
                "2028": round(row_float(tot_row, "y2028"), 2) if tot_row else 0.0,
                "2029": round(row_float(tot_row, "y2029"), 2) if tot_row else 0.0,
            },
            "total_recursos_anio": recursos.get("total_general_uyu"),
            "areas": areas.get("items"),
            "instituciones": insts.get("items"),
            "tipos_gasto": tipos.get("items"),
            "recursos_clases": recursos.get("items"),
            "puestos_resumen": puestos.get("resumen"),
            "puestos_instituciones": puestos.get("items"),
        }
    finally:
        conn.close()


@router.get("/api/presupuesto/buscar")
def presupuesto_buscar(q: str = "", anio: int = 2026) -> dict[str, object]:
    """Search budget programs and public headcount by keyword."""
    yr = anio if anio in (2026, 2027, 2028, 2029) else 2026
    conn = get_conn(readonly=True)
    try:
        gastos = query_budget(
            conn,
            BudgetQuery(
                filtro=q or None, agrupar_por="programa", anio=yr, tabla="gastos", limit=15
            ),
        )
        puestos = query_headcount(
            conn, HeadcountQuery(filtro=q or None, agrupar_por="institucion", limit=12)
        )
        return {"query": q, "anio": yr, "gastos": gastos, "puestos": puestos}
    finally:
        conn.close()


@router.get("/api/parlamento/resumen")
def parlamento_resumen() -> dict[str, object]:
    """Return parliamentary table counts, top salaries, parties, and recent records."""
    conn = get_conn(readonly=True)
    try:
        rem = query_parlamento_remuneraciones(conn, limit=12)
        dip = query_parlamento_diputados(conn, limit=12)
        ped = search_parlamento_pedidos(conn, PedidosSearchFilter(limit=8))
        diarios = search_parlamento_diarios(conn, limit=6)
        coms = query_parlamento_comisiones(conn, solo_vigentes=True, limit=60)
        tables = (
            "parlamento_remuneraciones",
            "parlamento_diputados",
            "parlamento_pedidos",
            "parlamento_diarios",
            "parlamento_comisiones",
        )
        counts = {
            tbl: int(cast("int", conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]))
            for tbl in tables
        }
        rem_items_raw = rem.get("items")
        rem_items = (
            [cast("dict[str, object]", it) for it in cast("list[object]", rem_items_raw)]
            if isinstance(rem_items_raw, list)
            else []
        )
        politicos = [
            it
            for it in rem_items
            if "polit" in str(it.get("escalafon") or "").lower().replace("í", "i")
            or any(
                k in str(it.get("cargo") or "").lower()
                for k in ("vicepresidente", "senador", "representante")
            )
        ][:6]
        return {
            "counts": counts,
            "remuneraciones_politicas": politicos,
            "remuneraciones_top": rem_items[:10],
            "por_partido": dip.get("por_partido"),
            "pedidos_total": ped.get("total_coincidentes"),
            "pedidos_contestados": ped.get("contestados"),
            "pedidos_recientes": ped.get("items"),
            "diarios_recientes": diarios.get("items"),
            "comisiones_vigentes": coms.get("total"),
        }
    finally:
        conn.close()


@router.get("/api/parlamento/pedidos")
def parlamento_pedidos(
    q: str = "",
    organismo: str = "",
    autor: str = "",
    limit: Annotated[int, Query(ge=1, le=40)] = 20,
) -> dict[str, object]:
    """Search parliamentary information requests (pedidos de informes)."""
    conn = get_conn(readonly=True)
    try:
        res = search_parlamento_pedidos(
            conn,
            PedidosSearchFilter(
                query=q,
                organismo=organismo or "",
                autor=autor or "",
                limit=limit,
            ),
        )
        return {**res, "query": q}
    finally:
        conn.close()


@router.get("/api/parlamento/diputados")
def parlamento_diputados(
    q: str = "",
    partido: str = "",
    departamento: str = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> dict[str, object]:
    """Search Legislatura 50 Deputies directory."""
    conn = get_conn(readonly=True)
    try:
        res = query_parlamento_diputados(
            conn,
            filtro=q or None,
            partido=partido or None,
            departamento=departamento or None,
            limit=limit,
        )
        return {**res, "query": q}
    finally:
        conn.close()


@router.get("/api/salud/prestadores")
def salud_prestadores_endpoint(
    limit: Annotated[int, Query(ge=5, le=80)] = 45,
) -> dict[str, object]:
    """Return slimmed MSP/SNIS health provider metrics for UI comparison."""
    conn = get_conn(readonly=True)
    try:
        data = query_salud_prestadores(conn, SaludQuery(categoria="all", limit=limit))
        provs_raw = data.get("prestadores")
        slim: list[dict[str, object]] = []
        for p_obj in cast("list[object]", provs_raw) if isinstance(provs_raw, list) else []:
            if not isinstance(p_obj, dict):
                continue
            p = cast("dict[str, object]", p_obj)
            inds_raw = p.get("indicadores")
            inds = cast("dict[str, object]", inds_raw) if isinstance(inds_raw, dict) else {}
            slim.append(
                {
                    "id_institucion": p.get("id_institucion"),
                    "nombre": p.get("nombre"),
                    "nombre_completo": p.get("nombre_completo"),
                    "tipo": p.get("tipo"),
                    "web": p.get("web"),
                    "usuarios_fonasa": p.get("usuarios_fonasa", 0),
                    "total_usuarios": p.get("total_usuarios", 0),
                    "anio_datos": p.get("anio_datos"),
                    "vias_asignacion": p.get("vias_asignacion"),
                    "espera": inds.get("espera") or [],
                    "tasas": inds.get("tasas") or [],
                    "metas": inds.get("metas") or [],
                }
            )
        return {"total": len(slim), "url_fuente": data.get("url_fuente"), "prestadores": slim}
    finally:
        conn.close()


@router.get("/api/jutep")
def jutep_endpoint(params: Annotated[_JutepQueryParams, Query()]) -> dict[str, object]:
    """Search local JUTEP sworn declarations and omisos lists."""
    conn = get_conn(readonly=True)
    try:
        return search_jutep(
            conn,
            JutepSearchFilter(
                query=params.q,
                organismo=params.organismo,
                anio=params.anio,
                tipo=params.tipo,
                limit=params.limit,
            ),
        )
    finally:
        conn.close()


@router.get("/api/freshness")
def freshness_endpoint() -> dict[str, object]:
    """Return freshness report for all synced and live official data sources."""
    gcs_bucket = os.environ.get("SYNC_GCS_BUCKET", "").strip()
    sync_db_url = os.environ.get("SYNC_DB_URL", "").strip()
    auto_enabled = os.environ.get("AUTO_SYNC_ENABLED", "").strip().lower() in ("1", "true", "yes")
    check_min = int(os.environ.get("AUTO_SYNC_CHECK_MINUTES", "360") or 360)
    modo = (
        "cloud_storage_pull"
        if (gcs_bucket or sync_db_url)
        else ("programador_local" if auto_enabled else "manual")
    )

    conn = get_conn(readonly=True)
    try:
        meta_map = {str(r["source"]): r for r in get_sync_metadata(conn)}
        compras_row = conn.execute("SELECT MAX(fecha) AS f_max FROM compras_estatales").fetchone()
        compras_fecha_max = row_str(compras_row, "f_max") if compras_row else ""
        sincronizadas: list[dict[str, object]] = []
        for key, spec in SYNC_SOURCES.items():
            row = meta_map.get(key)
            cnt_row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {spec.table}").fetchone()
            cnt = row_int(cnt_row, "cnt") if cnt_row else 0
            sincronizadas.append(
                {
                    "id": key,
                    "fuente": spec.label,
                    "cadencia": spec.cadencia,
                    "registros": cnt,
                    "ultima_actualizacion": row.get("last_success_at") if row else None,
                    "ultimo_intento": row.get("last_attempt_at") if row else None,
                    "estado": row.get("status") if row else "pendiente",
                    "detalle": (
                        row.get("detail") if (row and row.get("status") == "failed") else ""
                    ),
                }
            )
    finally:
        conn.close()

    return {
        "auto_sync": {
            "enabled": bool(auto_enabled or gcs_bucket or sync_db_url),
            "modo": modo,
            "intervalo_chequeo_min": check_min,
            "ultimo_chequeo": None,
        },
        "compras_fecha_max": compras_fecha_max,
        "en_vivo": list(_LIVE_SOURCES_INFO),
        "sincronizadas": sincronizadas,
    }
