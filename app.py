"""FastAPI server for Uruguay Claro."""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from env_loader import load_dotenv

load_dotenv()

from db import (
    IS_READONLY_DB,
    PRESUPUESTO_GASTOS_SOURCE_URL,
    get_conn,
    get_db_file_signature,
    get_recent_compras,
    get_sync_metadata,
    init_db,
    query_budget,
    query_headcount,
    query_parlamento_comisiones,
    query_parlamento_diputados,
    query_parlamento_remuneraciones,
    query_salud_prestadores,
    search_articles,
    search_articles_hybrid,
    search_parlamento_diarios,
    search_parlamento_pedidos,
)
from economia import fetch_bcu_rates, fetch_macro_indicators
from embeddings import DEFAULT_EMBED_MODEL, invalidate_all_vector_indexes
from fuentes_estado import fetch_diario_oficial_live, search_uruguay_concursa_live
from rag import (
    DEFAULT_MODEL,
    run_rag_chat,
    search_ckan_live,
    search_parlamento_leyes_promulgadas_live,
    search_parlamento_llamados_live,
    search_parlamento_pedidos_live,
    search_parlamento_proyectos_live,
    stream_rag_chat,
)
from updater import SYNC_SOURCES, pull_db_from_gcs

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

SYNC_GCS_BUCKET = os.environ.get("SYNC_GCS_BUCKET", "").strip()
SYNC_GCS_PREFIX = os.environ.get("SYNC_GCS_PREFIX", "uruguay-claro").strip("/")
SYNC_DB_URL = os.environ.get("SYNC_DB_URL", "").strip()
AUTO_SYNC_ENABLED = os.environ.get(
    "AUTO_SYNC_ENABLED", "0" if (SYNC_GCS_BUCKET or SYNC_DB_URL) else "1"
).strip().lower() in ("1", "true", "yes")
AUTO_SYNC_CHECK_MINUTES = max(5, int(os.environ.get("AUTO_SYNC_CHECK_MINUTES", "60")))

_SYNC_STOP = threading.Event()
_SYNC_LAST_INFO: dict[str, Any] = {"last_check_at": None, "last_result": None}
_SYNC_INFO_LOCK = threading.Lock()


def _invalidate_runtime_caches() -> None:
    invalidate_all_vector_indexes()
    with _SEMANA_LOCK:
        _SEMANA_CACHE["ts"] = 0.0
        _SEMANA_CACHE["data"] = None


def _run_updater_subprocess(args: list[str]) -> dict[str, Any]:
    """Run updater.py in an isolated subprocess so memory is freed immediately afterward."""
    sig_before = get_db_file_signature()
    cmd = [sys.executable, str(BASE_DIR / "updater.py"), *args]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=1800,
        )
        sig_after = get_db_file_signature()
        swapped = sig_after != sig_before and sig_after != (0, 0)
        if swapped:
            _invalidate_runtime_caches()
        return {
            "returncode": proc.returncode,
            "swapped": swapped,
            "tail": (proc.stdout or proc.stderr or "").strip()[-400:],
        }
    except Exception as exc:
        return {"returncode": -1, "swapped": False, "error": str(exc)}


def _auto_sync_worker() -> None:
    # Delay slightly so the HTTP server binds immediately on startup
    if _SYNC_STOP.wait(5.0):
        return

    seeded_once = False
    while not _SYNC_STOP.is_set():
        res: dict[str, Any] = {}
        try:
            if SYNC_GCS_BUCKET or SYNC_DB_URL:
                res = pull_db_from_gcs(
                    bucket=SYNC_GCS_BUCKET,
                    prefix=SYNC_GCS_PREFIX,
                    sync_db_url=SYNC_DB_URL or None,
                )
                if res.get("updated"):
                    _invalidate_runtime_caches()
            elif AUTO_SYNC_ENABLED:
                if not seeded_once:
                    has_meta = False
                    try:
                        c = get_conn()
                        try:
                            has_meta = len(get_sync_metadata(c)) > 0
                        finally:
                            c.close()
                    except Exception:
                        has_meta = False
                    if not has_meta:
                        _run_updater_subprocess(["--seed-metadata"])
                    seeded_once = True
                res = _run_updater_subprocess(["--auto"])
        except Exception as exc:
            res = {"error": str(exc)}

        with _SYNC_INFO_LOCK:
            _SYNC_LAST_INFO["last_check_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            _SYNC_LAST_INFO["last_result"] = res

        if _SYNC_STOP.wait(AUTO_SYNC_CHECK_MINUTES * 60):
            break


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not IS_READONLY_DB:
        with get_conn() as _boot_conn:
            init_db(_boot_conn)
    _SYNC_STOP.clear()
    sync_thread: threading.Thread | None = None
    if AUTO_SYNC_ENABLED or SYNC_GCS_BUCKET or SYNC_DB_URL:
        sync_thread = threading.Thread(target=_auto_sync_worker, name="uruguay-claro-autosync", daemon=True)
        sync_thread.start()
    try:
        yield
    finally:
        _SYNC_STOP.set()
        if sync_thread is not None and sync_thread.is_alive():
            sync_thread.join(timeout=1.0)


app = FastAPI(
    title="Uruguay Claro",
    description="Hub ciudadano con RAG sobre leyes de IMPO, Presupuesto Nacional 2025-2029, Parlamento y Catálogo de Datos Abiertos.",
    version="3.0.0",
    lifespan=lifespan,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[dict[str, str]] = Field(default_factory=list)
    mode: str = Field(default="simple")
    scope: str = Field(default="all")
    depth: str = Field(default="auto")


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=6000)
    voice: str = Field(default="Charon")


class TopicsWatchRequest(BaseModel):
    topics: list[str] = Field(default_factory=list, max_length=6)


@app.get("/")
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend no encontrado.")
    return FileResponse(str(index_path))


@app.get("/favicon.ico")
def favicon() -> Response:
    logo_path = STATIC_DIR / "logo.png"
    if logo_path.exists():
        return FileResponse(str(logo_path), media_type="image/png")
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 28 28">'
        '<rect width="28" height="28" rx="7" fill="#111318"/>'
        '<circle cx="14" cy="14" r="5" fill="#0E7490"/>'
        '<path d="M14 5.5v2.3M14 20.2v2.3M5.5 14h2.3M20.2 14h2.3M8 8l1.6 1.6M18.4 18.4L20 20M20 8l-1.6 1.6M9.6 18.4L8 20" '
        'stroke="#7DD3FC" stroke-width="1.5" stroke-linecap="round"/></svg>'
    )
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/api/health")
def health() -> dict[str, Any]:
    conn = get_conn()
    try:
        counts = {}
        for tbl in (
            "normas",
            "articulos",
            "articulo_embeddings",
            "presupuesto_gastos",
            "presupuesto_recursos",
            "puestos_trabajo",
            "datasets_catalogo",
            "dataset_embeddings",
            "tramites_estado",
            "tramite_embeddings",
            "parlamento_remuneraciones",
            "parlamento_diputados",
            "parlamento_pedidos",
            "parlamento_diarios",
            "parlamento_comisiones",
            "salud_prestadores",
            "salud_indicadores",
            "compras_estatales",
            "jutep_declaraciones",
            "jutep_omisos",
        ):
            counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        meta_rows = get_sync_metadata(conn)
        ok_count = sum(1 for r in meta_rows if r.get("status") in ("ok", "seeded"))
        return {
            "status": "ok",
            "counts": counts,
            "openrouter_configured": bool(os.environ.get("OPENROUTER_API_KEY", "").strip()),
            "model": DEFAULT_MODEL,
            "embed_model": DEFAULT_EMBED_MODEL,
            "hybrid_search_ready": counts["articulo_embeddings"] > 0,
            "readonly_db": IS_READONLY_DB,
            "auto_sync_enabled": bool(AUTO_SYNC_ENABLED or SYNC_GCS_BUCKET or SYNC_DB_URL),
            "sync_sources_ok": ok_count,
        }
    finally:
        conn.close()


_LIVE_SOURCES_INFO = [
    {"fuente": "Banco Central del Uruguay (Dólar, Euro, UI, UR)", "estado": "En vivo"},
    {"fuente": "Valores oficiales del BPS (BPC, Salario Mínimo, CPE, topes)", "estado": "En vivo"},
    {"fuente": "Combustibles URSEA / ANCAP (precios de paridad y referencia)", "estado": "En vivo"},
    {"fuente": "Tarifas UTE 2026 y calendario SUCIVE", "estado": "En vivo"},
    {"fuente": "INE y MEF (inflación, salarios y resultado fiscal)", "estado": "En vivo"},
    {"fuente": "Diario Oficial y Digesto normativo (IMPO)", "estado": "En vivo"},
    {"fuente": "Consejos de Salarios (MTSS)", "estado": "En vivo"},
    {"fuente": "Tribunal de Cuentas (TCR) y UAIP", "estado": "En vivo"},
    {"fuente": "Defensa del Consumidor y Precios SIPC 2026 (MEF)", "estado": "En vivo"},
    {"fuente": "Proveedores del Estado (RUPE 2026 — ARCE)", "estado": "En vivo"},
    {"fuente": "Cobertura de Salud (MSP PIAS / FTM / FNR)", "estado": "En vivo"},
    {"fuente": "Centros Educativos Públicos (ANEP)", "estado": "En vivo"},
    {"fuente": "Estadísticas de Seguridad (Ministerio del Interior)", "estado": "En vivo"},
    {"fuente": "Alertas Meteorológicas (INUMET)", "estado": "En vivo"},
    {"fuente": "Uruguay Concursa — Empleo público (ONSC)", "estado": "En vivo"},
    {"fuente": "Base de Jurisprudencia Nacional (Poder Judicial)", "estado": "En vivo"},
    {"fuente": "Parlamento (leyes promulgadas, proyectos y llamados a sala)", "estado": "En vivo"},
    {"fuente": "Declaraciones juradas en documento oficial (JUTEP)", "estado": "En vivo"},
]


@app.get("/api/parametros")
def parametros_oficiales_endpoint(categoria: str = Query(default="todos")) -> dict[str, Any]:
    from fuentes_institucionales import fetch_parametros_oficiales_live

    return fetch_parametros_oficiales_live(categoria=categoria)


class CalcRequest(BaseModel):
    tipo: str = Field(..., min_length=1, max_length=60)
    nominal_uyu: float | None = None
    hijos: int = 0
    hijos_discapacidad: int = 0
    conyuge_a_cargo: bool = False
    cuota_hipoteca_mensual_uyu: float = 0.0
    otros_aportes_uyu: float = 0.0
    anios_antiguedad: float | None = None
    meses_semestre: int = 6
    despido_especial: str | None = None
    fecha_inicio: str | None = None
    dias_habiles: int = 20
    tipo_plazo: str = "administrativo"
    monto: float | None = None
    unidad_origen: str | None = None
    unidad_destino: str | None = None
    fecha_desde: str | None = None
    fecha_hasta: str | None = None
    # Nuevos calculadores: UTE, alquileres, jubilación Ley 20.130, independientes, SUCIVE
    consumo_kwh: float | None = None
    potencia_kw: float | None = None
    pct_punta: float | None = None
    alquiler_actual_uyu: float | None = None
    regimen: str | None = None
    porcentaje_variacion: float | None = None
    anio_nacimiento: int | None = None
    anios_servicios: float | None = None
    hijos_computados: int | None = None
    causal: str | None = None
    facturacion_mensual_uyu: float | None = None
    actividad: str | None = None
    unidades_ur: float | None = None
    patente_anual_uyu: float | None = None


@app.post("/api/calcular")
def calcular_endpoint(req: CalcRequest) -> dict[str, Any]:
    from calculos_uy import ejecutar_calculo_uruguay

    payload = {k: v for k, v in req.model_dump(exclude_unset=True).items() if k != "tipo" and v is not None}
    res = ejecutar_calculo_uruguay(req.tipo, **payload)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@app.get("/api/freshness")
def freshness_endpoint() -> dict[str, Any]:
    """Citizen-friendly freshness report for all live and auto-synced sources."""
    modo = (
        "cloud_storage_pull"
        if (SYNC_GCS_BUCKET or SYNC_DB_URL)
        else ("programador_local" if AUTO_SYNC_ENABLED else "manual")
    )
    conn = get_conn()
    try:
        meta_map = {r["source"]: r for r in get_sync_metadata(conn)}
        compras_max_row = conn.execute("SELECT MAX(fecha) AS f_max FROM compras_estatales").fetchone()
        compras_fecha_max = (compras_max_row["f_max"] or "") if compras_max_row else ""
        sincronizadas: list[dict[str, Any]] = []
        for key, spec in SYNC_SOURCES.items():
            row = meta_map.get(key)
            cnt = int(conn.execute(f"SELECT COUNT(*) FROM {spec['table']}").fetchone()[0])
            sincronizadas.append(
                {
                    "id": key,
                    "fuente": spec["label"],
                    "cadencia": spec["cadencia"],
                    "registros": cnt,
                    "ultima_actualizacion": row["last_success_at"] if row else None,
                    "ultimo_intento": row["last_attempt_at"] if row else None,
                    "estado": row["status"] if row else "pendiente",
                    "detalle": row["detail"] if (row and row["status"] == "failed") else "",
                }
            )
    finally:
        conn.close()

    with _SYNC_INFO_LOCK:
        last_check = _SYNC_LAST_INFO["last_check_at"]

    return {
        "auto_sync": {
            "enabled": bool(AUTO_SYNC_ENABLED or SYNC_GCS_BUCKET or SYNC_DB_URL),
            "modo": modo,
            "intervalo_chequeo_min": AUTO_SYNC_CHECK_MINUTES,
            "ultimo_chequeo": last_check,
        },
        "compras_fecha_max": compras_fecha_max,
        "en_vivo": _LIVE_SOURCES_INFO,
        "sincronizadas": sincronizadas,
    }


@app.post("/api/admin/sync")
def admin_sync_endpoint(
    tier: str = Query(default="auto"),
    force: bool = Query(default=False),
    x_sync_token: str | None = Header(default=None),
) -> dict[str, Any]:
    expected = os.environ.get("ADMIN_SYNC_TOKEN", "").strip()
    if not expected or not x_sync_token or x_sync_token != expected:
        raise HTTPException(status_code=403, detail="No autorizado.")

    if SYNC_GCS_BUCKET or SYNC_DB_URL:
        def _pull_job() -> None:
            r = pull_db_from_gcs(
                bucket=SYNC_GCS_BUCKET,
                prefix=SYNC_GCS_PREFIX,
                sync_db_url=SYNC_DB_URL or None,
            )
            if r.get("updated"):
                _invalidate_runtime_caches()

        threading.Thread(target=_pull_job, name="admin-sync-pull", daemon=True).start()
        return {"status": "started", "modo": "pull"}

    args = ["--auto"] if tier == "auto" else ["--tier", tier]
    if force:
        args.append("--force")

    threading.Thread(
        target=_run_updater_subprocess,
        args=(args,),
        name="admin-sync-run",
        daemon=True,
    ).start()
    return {"status": "started", "tier": tier, "force": force}


@app.post("/api/chat")
def chat_endpoint(req: ChatRequest) -> dict[str, Any]:
    try:
        return run_rag_chat(
            message=req.message,
            history=req.history,
            mode=req.mode,
            scope=req.scope,
            depth=req.depth,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error interno en el asistente: {exc}") from exc


@app.post("/api/chat/stream")
def chat_stream_endpoint(req: ChatRequest) -> StreamingResponse:
    def _event_gen():
        for ev in stream_rag_chat(
            message=req.message,
            history=req.history,
            mode=req.mode,
            scope=req.scope,
            depth=req.depth,
        ):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


_CHAT_JOBS: dict[str, dict[str, Any]] = {}
_CHAT_JOBS_LOCK = threading.Lock()
_JOB_TTL_SECONDS = 1800


def _prune_old_jobs() -> None:
    cutoff = time.time() - _JOB_TTL_SECONDS
    stale = [
        jid
        for jid, job in _CHAT_JOBS.items()
        if job.get("done") and float(job.get("created_at") or 0.0) < cutoff
    ]
    for jid in stale:
        _CHAT_JOBS.pop(jid, None)


@app.post("/api/chat/jobs")
def create_chat_job(req: ChatRequest) -> dict[str, Any]:
    job_id = uuid.uuid4().hex[:16]
    cancel_event = threading.Event()
    job: dict[str, Any] = {
        "events": [],
        "done": False,
        "cancelled": False,
        "created_at": time.time(),
        "cancel_event": cancel_event,
    }
    with _CHAT_JOBS_LOCK:
        _prune_old_jobs()
        _CHAT_JOBS[job_id] = job

    def _runner() -> None:
        try:
            for ev in stream_rag_chat(
                message=req.message,
                history=req.history,
                mode=req.mode,
                scope=req.scope,
                depth=req.depth,
                cancel_event=cancel_event,
            ):
                if cancel_event.is_set():
                    break
                with _CHAT_JOBS_LOCK:
                    job["events"].append(ev)
        except Exception as exc:
            with _CHAT_JOBS_LOCK:
                job["events"].append({"type": "error", "detail": str(exc)})
        finally:
            with _CHAT_JOBS_LOCK:
                job["done"] = True

    t = threading.Thread(target=_runner, name=f"chat-job-{job_id}", daemon=True)
    t.start()
    return {"job_id": job_id}


@app.get("/api/chat/jobs/{job_id}")
def poll_chat_job(
    job_id: str,
    cursor: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    with _CHAT_JOBS_LOCK:
        job = _CHAT_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Consulta no encontrada o expirada.")
        events = list(job["events"][cursor:])
        next_cursor = cursor + len(events)
        done = bool(job["done"])
        cancelled = bool(job["cancelled"])
    return {
        "job_id": job_id,
        "events": events,
        "next_cursor": next_cursor,
        "done": done,
        "cancelled": cancelled,
    }


@app.post("/api/chat/jobs/{job_id}/cancel")
def cancel_chat_job(job_id: str) -> dict[str, Any]:
    with _CHAT_JOBS_LOCK:
        job = _CHAT_JOBS.get(job_id)
        if not job:
            return {"status": "missing"}
        job["cancelled"] = True
        job["cancel_event"].set()
    return {"status": "ok"}


@app.get("/api/normas")
def list_normas() -> dict[str, Any]:
    conn = get_conn()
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
        return {"normas": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.get("/api/normas/buscar")
def normas_buscar(
    q: str = Query(..., min_length=2, description="Término o tema a buscar en todas las normas indexadas"),
    limit: int = Query(default=25, ge=1, le=60),
    mode: str = Query(default="hybrid", description="hybrid | lexical | semantic"),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        hits = search_articles_hybrid(conn, q.strip(), limit=limit, mode=mode)
        return {"query": q.strip(), "mode": mode, "total": len(hits), "articulos": hits}
    finally:
        conn.close()


@app.get("/api/normas/detalle")
def norma_detalle(
    id: str = Query(..., description="ID de norma, ej: leyes/18381-2008"),
    q: str = Query(default="", description="Filtro opcional de texto dentro de la norma"),
    limit: int = Query(default=120, ge=1, le=500),
    mode: str = Query(default="hybrid", description="hybrid | lexical | semantic"),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        norma = conn.execute("SELECT * FROM normas WHERE id = ?", (id,)).fetchone()
        if not norma:
            raise HTTPException(status_code=404, detail="Norma no encontrada en la base local.")

        if q.strip():
            hits = search_articles_hybrid(
                conn,
                q.strip(),
                nro_norma=norma["nro_norma"],
                limit=min(limit, 40),
                mode=mode,
            )
            # Filter strictly to this norma_id (in case number overlaps)
            arts = [h for h in hits if h["norma_id"] == id]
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
            arts = [dict(r) for r in rows]

        return {"norma": dict(norma), "articulos": arts, "query": q.strip()}
    finally:
        conn.close()


@app.get("/api/presupuesto/resumen")
def presupuesto_resumen(anio: int = Query(default=2026)) -> dict[str, Any]:
    yr = anio if anio in (2026, 2027, 2028, 2029) else 2026
    conn = get_conn()
    try:
        areas = query_budget(conn, agrupar_por="area", anio=yr, tabla="gastos", limit=20)
        insts = query_budget(conn, agrupar_por="institucion", anio=yr, tabla="gastos", limit=12)
        tipos = query_budget(conn, agrupar_por="tipo_gasto", anio=yr, tabla="gastos", limit=10)
        recursos = query_budget(conn, agrupar_por="clase", anio=yr, tabla="recursos", limit=10)
        puestos = query_headcount(conn, agrupar_por="institucion", limit=10)

        tot_row = conn.execute(
            """
            SELECT
                COALESCE(SUM(monto_2026), 0) AS y2026,
                COALESCE(SUM(monto_2027), 0) AS y2027,
                COALESCE(SUM(monto_2028), 0) AS y2028,
                COALESCE(SUM(monto_2029), 0) AS y2029
            FROM presupuesto_gastos
            """
        ).fetchone()

        return {
            "anio": yr,
            "url_fuente": PRESUPUESTO_GASTOS_SOURCE_URL,
            "totales_gastos": {
                "2026": round(float(tot_row["y2026"]), 2),
                "2027": round(float(tot_row["y2027"]), 2),
                "2028": round(float(tot_row["y2028"]), 2),
                "2029": round(float(tot_row["y2029"]), 2),
            },
            "total_recursos_anio": recursos["total_general_uyu"],
            "areas": areas["items"],
            "instituciones": insts["items"],
            "tipos_gasto": tipos["items"],
            "recursos_clases": recursos["items"],
            "puestos_resumen": puestos["resumen"],
            "puestos_instituciones": puestos["items"],
        }
    finally:
        conn.close()


@app.get("/api/presupuesto/buscar")
def presupuesto_buscar(
    q: str = Query(default=""),
    anio: int = Query(default=2026),
) -> dict[str, Any]:
    yr = anio if anio in (2026, 2027, 2028, 2029) else 2026
    conn = get_conn()
    try:
        gastos = query_budget(conn, filtro=q or None, agrupar_por="programa", anio=yr, tabla="gastos", limit=15)
        puestos = query_headcount(conn, filtro=q or None, agrupar_por="institucion", limit=12)
        return {"query": q, "anio": yr, "gastos": gastos, "puestos": puestos}
    finally:
        conn.close()


@app.get("/api/catalogo/buscar")
def catalogo_buscar(
    q: str = Query(default=""),
    transparencia: bool = Query(default=False),
    rows: int = Query(default=12, ge=1, le=30),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        items, total, source = search_ckan_live(
            conn, query=q, solo_transparencia=transparencia, limit=rows
        )
        return {
            "query": q,
            "solo_transparencia": transparencia,
            "total": total,
            "source": source,
            "datasets": items,
        }
    finally:
        conn.close()


@app.get("/api/catalogo/recurso")
def catalogo_recurso(
    resource_id: str = Query(default=""),
    url: str = Query(default=""),
    q: str = Query(default=""),
    limit: int = Query(default=20, ge=1, le=20),
) -> dict[str, Any]:
    from rag import query_ckan_resource_live

    rid = (resource_id or "").strip()
    u = (url or "").strip()
    if not rid and not u:
        raise HTTPException(status_code=400, detail="Indicá el recurso o enlace oficial a consultar.")
    res = query_ckan_resource_live(resource_id=rid, url=u, q=q.strip(), limit=limit)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@app.get("/api/parlamento/resumen")
def parlamento_resumen() -> dict[str, Any]:
    conn = get_conn()
    try:
        rem = query_parlamento_remuneraciones(conn, limit=12)
        dip = query_parlamento_diputados(conn, limit=12)
        ped = search_parlamento_pedidos(conn, limit=8)
        diarios = search_parlamento_diarios(conn, limit=6)
        coms = query_parlamento_comisiones(conn, solo_vigentes=True, limit=60)
        counts = {}
        for tbl in (
            "parlamento_remuneraciones",
            "parlamento_diputados",
            "parlamento_pedidos",
            "parlamento_diarios",
            "parlamento_comisiones",
        ):
            counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])

        # Highlight key elected political salaries from both chambers
        politicos = [
            it
            for it in rem["items"]
            if "polit" in (it.get("escalafon") or "").lower().replace("í", "i")
            or any(k in (it.get("cargo") or "").lower() for k in ("vicepresidente", "senador", "representante"))
        ][:6]

        return {
            "counts": counts,
            "remuneraciones_politicas": politicos,
            "remuneraciones_top": rem["items"][:10],
            "por_partido": dip["por_partido"],
            "pedidos_total": ped["total_coincidentes"],
            "pedidos_contestados": ped["contestados"],
            "pedidos_recientes": ped["items"],
            "diarios_recientes": diarios["items"],
            "comisiones_vigentes": coms["total"],
        }
    finally:
        conn.close()


@app.get("/api/parlamento/proyectos")
def parlamento_proyectos(
    q: str = Query(default=""),
    asunto: str = Query(default=""),
    camara: str = Query(default="All"),
    limit: int = Query(default=10, ge=1, le=20),
) -> dict[str, Any]:
    items = search_parlamento_proyectos_live(query=q, asunto=asunto, camara=camara, limit=limit)
    return {
        "query": q,
        "asunto": asunto,
        "camara": camara,
        "source": "en_vivo",
        "total": len(items),
        "proyectos": items,
    }


@app.get("/api/parlamento/pedidos")
def parlamento_pedidos(
    q: str = Query(default=""),
    organismo: str = Query(default=""),
    autor: str = Query(default=""),
    limit: int = Query(default=20, ge=1, le=40),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        res = search_parlamento_pedidos(conn, query=q, organismo=organismo or None, autor=autor or None, limit=limit)
        res["query"] = q
        return res
    finally:
        conn.close()


@app.get("/api/parlamento/diputados")
def parlamento_diputados(
    q: str = Query(default=""),
    partido: str = Query(default=""),
    departamento: str = Query(default=""),
    limit: int = Query(default=30, ge=1, le=100),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        res = query_parlamento_diputados(
            conn,
            filtro=q or None,
            partido=partido or None,
            departamento=departamento or None,
            limit=limit,
        )
        res["query"] = q
        return res
    finally:
        conn.close()


_SEMANA_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_SEMANA_LOCK = threading.Lock()
_SEMANA_TTL_SECONDS = 1800


@app.get("/api/semana")
def esta_semana(refresh: bool = Query(default=False)) -> dict[str, Any]:
    now = time.time()
    with _SEMANA_LOCK:
        if not refresh and _SEMANA_CACHE["data"] and (now - float(_SEMANA_CACHE["ts"])) < _SEMANA_TTL_SECONDS:
            return _SEMANA_CACHE["data"]

    def _safe_fetch(fn, **kwargs):
        try:
            return fn(**kwargs)
        except Exception:
            return []

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        f_leyes = ex.submit(_safe_fetch, search_parlamento_leyes_promulgadas_live, limit=8)
        f_llamados = ex.submit(_safe_fetch, search_parlamento_llamados_live, limit=6)
        f_pedidos = ex.submit(_safe_fetch, search_parlamento_pedidos_live, limit=8)
        f_concursos = ex.submit(
            lambda: (search_uruguay_concursa_live(estado="Abierto", limit=8) or {}).get("llamados") or []
        )
        f_do = ex.submit(lambda: fetch_diario_oficial_live(seccion="indice"))
        leyes = f_leyes.result()
        llamados = f_llamados.result()
        pedidos = f_pedidos.result()
        try:
            concursos = f_concursos.result()
        except Exception:
            concursos = []
        try:
            diario_oficial = f_do.result()
            if diario_oficial.get("error"):
                diario_oficial = None
        except Exception:
            diario_oficial = None

    compras_data: dict[str, Any] = {"fecha_max": "", "items": []}
    try:
        conn_c = get_conn()
        try:
            compras_data = get_recent_compras(conn_c, limit=10)
        finally:
            conn_c.close()
    except Exception:
        pass

    payload = {
        "actualizado_en": datetime.now(timezone.utc).isoformat(),
        "leyes": leyes,
        "llamados": llamados,
        "pedidos": pedidos,
        "concursos": concursos,
        "compras": compras_data.get("items") or [],
        "compras_fecha_max": compras_data.get("fecha_max") or "",
        "diario_oficial": {
            "fecha_edicion": diario_oficial.get("fecha_edicion"),
            "numero_edicion": diario_oficial.get("numero_edicion"),
            "url_pdf": diario_oficial.get("url_pdf"),
            "url_edicion": diario_oficial.get("url_edicion"),
            "items": (diario_oficial.get("items") or [])[:12],
        } if diario_oficial else None,
    }
    with _SEMANA_LOCK:
        _SEMANA_CACHE["ts"] = now
        _SEMANA_CACHE["data"] = payload
    return payload


@app.get("/api/economia")
def economia_snapshot(refresh: bool = Query(default=False)) -> dict[str, Any]:
    return fetch_macro_indicators(force_refresh=refresh)


@app.get("/api/salud/prestadores")
def salud_prestadores_endpoint(limit: int = Query(default=45, ge=5, le=80)) -> dict[str, Any]:
    conn = get_conn()
    try:
        data = query_salud_prestadores(conn, categoria="all", limit=limit)
        # Keep payload snappy for the UI comparator (espera + tasas + top metas)
        slim_provs = []
        for p in data.get("prestadores") or []:
            inds = p.get("indicadores") or {}
            slim_provs.append(
                {
                    "id_institucion": p["id_institucion"],
                    "nombre": p["nombre"],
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
        return {
            "total": len(slim_provs),
            "url_fuente": data.get("url_fuente"),
            "prestadores": slim_provs,
        }
    finally:
        conn.close()


@app.get("/api/concursos")
def concursos_abiertos(
    q: str = Query(default=""),
    limit: int = Query(default=12, ge=1, le=25),
) -> dict[str, Any]:
    return search_uruguay_concursa_live(query=q, estado="Abierto", limit=limit)


@app.get("/api/concursos/{llamado_id}")
def concurso_detalle(llamado_id: str) -> dict[str, Any]:
    from fuentes_estado import get_uruguay_concursa_detail

    res = get_uruguay_concursa_detail(llamado_id)
    if res.get("error"):
        raise HTTPException(status_code=404, detail=str(res["error"]))
    return res


@app.get("/api/mtss/consejos")
def mtss_consejos_endpoint(
    q: str = Query(default=""),
    grupo: int | None = Query(default=None),
    limit: int = Query(default=24, ge=1, le=25),
) -> dict[str, Any]:
    from fuentes_institucionales import search_consejos_salarios_live

    return search_consejos_salarios_live(query=q, grupo=grupo, limit=limit)


@app.get("/api/consumidor")
def consumidor_endpoint(
    q: str = Query(default=""),
    modo: str = Query(default="todos"),
    limit: int = Query(default=15, ge=1, le=25),
) -> dict[str, Any]:
    from fuentes_institucionales import search_defensa_consumidor_live

    return search_defensa_consumidor_live(query=q, modo=modo, limit=limit)


@app.get("/api/consumidor/establecimientos")
def consumidor_establecimientos(
    q: str = Query(default=""),
    limit: int = Query(default=20, ge=1, le=20),
) -> dict[str, Any]:
    from rag import query_ckan_resource_live

    res = query_ckan_resource_live(
        resource_id="26a1743a-2a63-4712-a220-a5a19879e748",
        q=q.strip(),
        limit=limit,
    )
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@app.get("/api/uaip")
def uaip_endpoint(
    q: str = Query(default=""),
    tipo: str = Query(default="todos"),
    incluir_reservada: bool = Query(default=False),
    limit: int = Query(default=12, ge=1, le=20),
) -> dict[str, Any]:
    from fuentes_institucionales import search_uaip_live

    return search_uaip_live(
        query=q,
        tipo=tipo,
        incluir_reservada=incluir_reservada,
        limit=limit,
    )


@app.get("/api/tcr")
def tcr_endpoint(
    q: str = Query(default=""),
    organismo: str = Query(default=""),
    solo_urgente: bool = Query(default=False),
    limit: int = Query(default=15, ge=1, le=25),
) -> dict[str, Any]:
    from fuentes_institucionales import search_tcr_live

    return search_tcr_live(
        query=q,
        organismo=organismo,
        solo_urgente=solo_urgente,
        limit=limit,
    )


@app.get("/api/jutep")
def jutep_endpoint(
    q: str = Query(default=""),
    organismo: str = Query(default=""),
    anio: int | None = Query(default=None),
    tipo: str = Query(default="todos"),
    limit: int = Query(default=20, ge=1, le=25),
) -> dict[str, Any]:
    from db import search_jutep

    conn = get_conn()
    try:
        return search_jutep(
            conn,
            query=q,
            organismo=organismo,
            anio=anio,
            tipo=tipo,
            limit=limit,
        )
    finally:
        conn.close()


class JutepPdfRequest(BaseModel):
    url_pdf: str = Field(..., min_length=10, max_length=600)


@app.post("/api/jutep/leer")
def jutep_leer_endpoint(req: JutepPdfRequest) -> dict[str, Any]:
    from fuentes_estado import read_jutep_pdf_live

    res = read_jutep_pdf_live(req.url_pdf, allow_ocr=True)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return {
        "url_pdf": res.get("url_pdf") or req.url_pdf,
        "paginas": res.get("paginas") or 0,
        "sin_texto_extraible": bool(res.get("sin_texto_extraible")),
        "metodo_lectura": res.get("metodo_lectura") or "",
        "texto": res.get("texto") or "",
        "nota": res.get("nota") or "",
        "desde_cache": bool(res.get("desde_cache")),
    }


@app.get("/api/jurisprudencia")
def jurisprudencia_endpoint(
    q: str = Query(default="despido"),
    sede: str = Query(default=""),
    limit: int = Query(default=8, ge=1, le=10),
) -> dict[str, Any]:
    from fuentes_estado import search_bjn_live

    return search_bjn_live(query=q.strip() or "despido", sede=sede, limit=limit)


@app.get("/api/impo/vivo")
def impo_vivo_endpoint(
    q: str = Query(default=""),
    tipo: str = Query(default=""),
    nro: str = Query(default=""),
    anio: str = Query(default=""),
    articulo: str = Query(default=""),
) -> dict[str, Any]:
    from fuentes_institucionales import find_and_read_impo_norm_live

    res = find_and_read_impo_norm_live(
        query=q,
        tipo=tipo,
        nro=nro,
        anio=anio,
        articulo=articulo,
    )
    if res.get("error"):
        raw_err = str(res["error"])
        if any(tok in raw_err for tok in ("mapa_estado", "web_search_fn", "No se pudo identificar")):
            clean_err = (
                "No pudimos ubicar esa norma automáticamente en IMPO. "
                "Indicá tipo, número y año, o consultala directamente con el Asistente."
            )
        else:
            clean_err = raw_err
        return {
            "error": clean_err,
            "query": q.strip(),
            "url_portal": "https://www.impo.com.uy/bases",
        }
    return res


class DocReadRequest(BaseModel):
    url: str = Field(..., min_length=10, max_length=700)
    query: str = Field(default="", max_length=300)


@app.post("/api/documento/leer")
def documento_leer_endpoint(req: DocReadRequest) -> dict[str, Any]:
    from documentos_oficiales import read_official_document_live

    res = read_official_document_live(url=req.url, query=req.query, allow_ocr=True, max_chars=9000)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@app.get("/api/documento/vista")
def documento_vista_endpoint(
    url: str = Query(..., min_length=10, max_length=700),
    page: int = Query(default=0, ge=0, le=50),
) -> dict[str, Any]:
    """Clean structured view of an official page: title, attached documents, short text."""
    from documentos_oficiales import get_official_page_view

    res = get_official_page_view(url, page=page)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@app.get("/api/documento/pdf")
def documento_pdf_endpoint(url: str = Query(..., min_length=10, max_length=700)) -> StreamingResponse:
    """Stream an official PDF same-origin so it can be embedded in the in-app viewer."""
    import urllib.parse as _up

    from documentos_oficiales import _MAX_PDF_PROXY_BYTES, _is_allowed_official_url, _open_official

    clean = url.strip()
    if not _is_allowed_official_url(clean):
        raise HTTPException(status_code=400, detail="Solo se pueden abrir documentos de organismos oficiales de Uruguay.")
    try:
        resp = _open_official(clean, timeout=25)
    except urllib.error.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"El sitio oficial no permitió abrir el documento (HTTP {exc.code}).")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        raise HTTPException(status_code=502, detail="No se pudo abrir el documento oficial en este momento.")

    cl = resp.headers.get("Content-Length")
    if cl and cl.isdigit() and int(cl) > _MAX_PDF_PROXY_BYTES:
        resp.close()
        raise HTTPException(status_code=413, detail="El documento es demasiado grande para verlo acá.")
    first = resp.read(65536)
    ct = (resp.headers.get("Content-Type") or "").lower()
    if not first.startswith(b"%PDF-") and "application/pdf" not in ct:
        resp.close()
        raise HTTPException(status_code=415, detail="El enlace no es un PDF.")

    def _iter():
        sent = len(first)
        try:
            yield first
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                sent += len(chunk)
                if sent > _MAX_PDF_PROXY_BYTES:
                    break
                yield chunk
        finally:
            resp.close()

    fname = _up.unquote(_up.urlparse(resp.geturl()).path.rsplit("/", 1)[-1]) or "documento.pdf"
    fname_ascii = re.sub(r"[^A-Za-z0-9._ -]+", "_", fname)[:120] or "documento.pdf"
    headers = {
        "Content-Disposition": f'inline; filename="{fname_ascii}"',
        "Cache-Control": "public, max-age=3600",
        "X-Content-Type-Options": "nosniff",
    }
    if cl and cl.isdigit():
        headers["Content-Length"] = cl
    return StreamingResponse(_iter(), media_type="application/pdf", headers=headers)


class EscritoRequest(BaseModel):
    tipo: str = Field(..., min_length=3, max_length=40)
    organismo_o_empresa: str = Field(default="", max_length=200)
    asunto: str = Field(default="", max_length=240)
    hechos: str = Field(default="", max_length=2500)
    solicitud: str = Field(default="", max_length=1500)
    nombre_solicitante: str = Field(default="", max_length=160)
    departamento: str = Field(default="Montevideo", max_length=80)
    sector: str = Field(default="", max_length=40)
    sueldo_nominal_uyu: float | None = None
    anios_antiguedad: float | None = None
    meses_semestre: int = 6


@app.post("/api/escritos/generar")
def escritos_generar_endpoint(req: EscritoRequest) -> dict[str, Any]:
    from escritos_uy import redactar_escrito_oficial

    res = redactar_escrito_oficial(**req.model_dump())
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@app.get("/api/rupe")
def rupe_endpoint(
    q: str = Query(default=""),
    rut: str = Query(default=""),
    departamento: str = Query(default=""),
    estado: str = Query(default=""),
    limit: int = Query(default=12, ge=1, le=25),
) -> dict[str, Any]:
    from fuentes_servicios import search_rupe_live

    conn = get_conn()
    try:
        return search_rupe_live(
            query=q,
            rut=rut,
            departamento=departamento,
            estado=estado,
            limit=limit,
            conn=conn,
        )
    finally:
        conn.close()


@app.get("/api/servicios")
def servicios_endpoint(
    categoria: str = Query(default="clima"),
    q: str = Query(default=""),
    departamento: str = Query(default=""),
    subsistema: str = Query(default="todos"),
    anio: int | None = Query(default=None),
    tipo: str = Query(default="homicidios"),
    limit: int = Query(default=15, ge=1, le=25),
) -> dict[str, Any]:
    from fuentes_servicios import (
        fetch_inumet_alertas_live,
        fetch_tarifas_publicas_live,
        search_centros_anep_live,
        search_cobertura_salud_live,
        search_seguridad_mi_live,
    )

    cat = (categoria or "clima").strip().lower()
    if cat == "clima":
        return fetch_inumet_alertas_live()
    if cat == "tarifas":
        return fetch_tarifas_publicas_live()
    if cat == "cobertura_salud":
        return search_cobertura_salud_live(query=q, limit=limit)
    if cat == "educacion":
        return search_centros_anep_live(query=q, departamento=departamento, subsistema=subsistema, limit=limit)
    if cat == "seguridad":
        return search_seguridad_mi_live(departamento=departamento, anio=anio, tipo=tipo, limit=limit)
    raise HTTPException(status_code=400, detail=f"Categoría no reconocida: {categoria}")


# ==================== VOICE SYNTHESIS (OpenRouter Google TTS) ====================
OPENROUTER_TTS_URL = "https://openrouter.ai/api/v1/audio/speech"
DEFAULT_TTS_MODEL = os.environ.get("OPENROUTER_TTS_MODEL", "google/gemini-3.8-flash-lite-tts").strip()
ALLOWED_TTS_VOICES = {"Charon", "Kore", "Orus", "Aoede", "Puck", "Zephyr"}
TTS_UY_INSTRUCTIONS = (
    "Hablá en español rioplatense con acento uruguayo natural, profesional y claro, "
    "como un locutor informativo de Uruguay. Tono sereno, confiable y cercano, con "
    "ritmo fluido y buena dicción."
)
_TTS_CACHE: OrderedDict[str, bytes] = OrderedDict()
_TTS_CACHE_MAX = 24
_TTS_CACHE_LOCK = threading.Lock()


def _clean_text_for_tts(raw: str, max_chars: int = 2400) -> str:
    txt = str(raw or "").replace("\r\n", "\n")
    # Remove fenced chart/code blocks
    txt = re.sub(r"```[\s\S]*?```", " ", txt)
    # Remove markdown table separator lines and linearize table cells
    cleaned_lines: list[str] = []
    for line in txt.splitlines():
        st = line.strip()
        if not st:
            continue
        if re.match(r"^\|?[\s:-]+\|[\s|:-]+$", st):
            continue
        if "|" in st:
            cells = [c.strip() for c in st.strip("|").split("|") if c.strip()]
            if cells:
                cleaned_lines.append(", ".join(cells) + ".")
            continue
        cleaned_lines.append(st)
    txt = "\n".join(cleaned_lines)
    # Convert markdown links to anchor text and drop raw URLs
    txt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", txt)
    txt = re.sub(r"https?://\S+", "", txt)
    # Drop inline citation brackets like [1], [2]
    txt = re.sub(r"\[\d+\]", "", txt)
    # Strip markdown formatting tokens
    txt = re.sub(r"^#{1,6}\s+", "", txt, flags=re.M)
    txt = re.sub(r"^\s*[-*•]\s+", "", txt, flags=re.M)
    txt = re.sub(r"[*_`~]+", "", txt)
    # Normalize Uruguayan legal/currency abbreviations for natural speech
    txt = re.sub(r"\$U\s*", "pesos uruguayos ", txt)
    txt = re.sub(r"\bArts?\.\s*", "Artículo ", txt)
    txt = re.sub(r"\bN[°º]\s*", "número ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    if len(txt) > max_chars:
        cut = txt[:max_chars]
        last_dot = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        txt = (cut[: last_dot + 1] if last_dot > 600 else cut).strip()
    return txt


@app.post("/api/tts")
def tts_endpoint(req: TTSRequest) -> Response:
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="El audio no está disponible en este momento.",
        )
    cleaned = _clean_text_for_tts(req.text)
    if not cleaned:
        raise HTTPException(status_code=400, detail="No hay texto legible para reproducir.")
    voice = (req.voice or "Charon").strip()
    if voice not in ALLOWED_TTS_VOICES:
        voice = "Charon"

    cache_key = hashlib.sha256(f"{DEFAULT_TTS_MODEL}|{voice}|{cleaned}".encode("utf-8")).hexdigest()
    with _TTS_CACHE_LOCK:
        cached = _TTS_CACHE.get(cache_key)
        if cached:
            _TTS_CACHE.move_to_end(cache_key)
            return Response(
                content=cached,
                media_type="audio/wav",
                headers={"Cache-Control": "private, max-age=3600", "X-Audio-Cache": "hit"},
            )

    payload = {
        "model": DEFAULT_TTS_MODEL,
        "input": cleaned,
        "voice": voice,
        "instructions": TTS_UY_INSTRUCTIONS,
        "response_format": "wav",
    }
    request = urllib.request.Request(
        OPENROUTER_TTS_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Uruguay Claro",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as resp:
            audio_bytes = resp.read()
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
        raise HTTPException(
            status_code=502,
            detail="No se pudo generar el audio en este momento. Probá nuevamente en unos segundos.",
        ) from exc

    if not audio_bytes or len(audio_bytes) <= 44 or audio_bytes[:4] != b"RIFF":
        raise HTTPException(
            status_code=502,
            detail="No se pudo generar el audio en este momento. Probá nuevamente en unos segundos.",
        )

    with _TTS_CACHE_LOCK:
        _TTS_CACHE[cache_key] = audio_bytes
        _TTS_CACHE.move_to_end(cache_key)
        while len(_TTS_CACHE) > _TTS_CACHE_MAX:
            _TTS_CACHE.popitem(last=False)

    return Response(
        content=audio_bytes,
        media_type="audio/wav",
        headers={"Cache-Control": "private, max-age=3600", "X-Audio-Cache": "miss"},
    )


# ==================== TOPIC WATCH (CLIENT-SIDE FOLLOWED TOPICS) ====================
def _norm_topic_text(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(value or "").lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


@app.post("/api/temas/novedades")
def temas_novedades_endpoint(req: TopicsWatchRequest) -> dict[str, Any]:
    clean_topics: list[str] = []
    seen_t: set[str] = set()
    for raw_t in (req.topics or [])[:6]:
        t = str(raw_t or "").strip()[:80]
        tn = _norm_topic_text(t)
        if len(t) >= 2 and tn not in seen_t:
            seen_t.add(tn)
            clean_topics.append(t)

    if not clean_topics:
        return {"actualizado_en": datetime.now(timezone.utc).isoformat(), "temas": []}

    semana = esta_semana(refresh=False)
    pool: list[dict[str, str]] = []
    for it in semana.get("leyes") or []:
        pool.append({
            "tipo": "Ley promulgada",
            "titulo": str(it.get("titulo") or it.get("nombre") or "").strip(),
            "fecha": str(it.get("fecha") or "").strip(),
            "url": str(it.get("url") or it.get("url_oficial") or "").strip(),
            "blob": _norm_topic_text(f"{it.get('titulo','')} {it.get('nombre','')} {it.get('resumen','')}"),
        })
    for it in semana.get("llamados") or []:
        pool.append({
            "tipo": "Parlamento",
            "titulo": str(it.get("titulo") or it.get("tema") or "").strip(),
            "fecha": str(it.get("fecha") or "").strip(),
            "url": str(it.get("url") or it.get("url_fuente") or "").strip(),
            "blob": _norm_topic_text(f"{it.get('titulo','')} {it.get('tema','')} {it.get('organismo','')}"),
        })
    for it in semana.get("pedidos") or []:
        pool.append({
            "tipo": "Pedido de informes",
            "titulo": str(it.get("tema") or it.get("titulo") or "").strip(),
            "fecha": str(it.get("fecha") or "").strip(),
            "url": str(it.get("url_oficio") or it.get("url_fuente") or "").strip(),
            "blob": _norm_topic_text(f"{it.get('tema','')} {it.get('organismo','')} {it.get('autores','')}"),
        })
    for it in semana.get("concursos") or []:
        pool.append({
            "tipo": "Concurso público",
            "titulo": str(it.get("titulo") or it.get("puesto") or "").strip(),
            "fecha": str(it.get("fecha_cierre") or it.get("fecha") or "").strip(),
            "url": str(it.get("url") or "").strip(),
            "blob": _norm_topic_text(f"{it.get('titulo','')} {it.get('organismo','')} {it.get('puesto','')}"),
        })
    for it in semana.get("compras") or []:
        pool.append({
            "tipo": "Compra estatal",
            "titulo": str(it.get("titulo") or it.get("organismo") or "").strip(),
            "fecha": str(it.get("fecha") or "").strip(),
            "url": str(it.get("url_oficial") or "").strip(),
            "blob": _norm_topic_text(f"{it.get('titulo','')} {it.get('organismo','')} {it.get('proveedor','')}"),
        })
    diario = semana.get("diario_oficial") or {}
    for it in diario.get("items") or []:
        pool.append({
            "tipo": "Diario Oficial",
            "titulo": str(it.get("titulo") or it.get("texto") or "").strip(),
            "fecha": str(diario.get("fecha_edicion") or "").strip(),
            "url": str(it.get("url") or diario.get("url_pdf") or "").strip(),
            "blob": _norm_topic_text(f"{it.get('titulo','')} {it.get('texto','')} {it.get('seccion','')}"),
        })

    out_temas: list[dict[str, Any]] = []
    conn = get_conn()
    try:
        for topic in clean_topics:
            terms = [w for w in re.split(r"\s+", _norm_topic_text(topic)) if len(w) >= 3]
            if not terms:
                terms = [_norm_topic_text(topic)]
            matches: list[dict[str, str]] = []
            seen_titles: set[str] = set()

            for row in pool:
                if not row["titulo"]:
                    continue
                if all(term in row["blob"] for term in terms):
                    tk = row["titulo"].lower()[:90]
                    if tk not in seen_titles:
                        seen_titles.add(tk)
                        matches.append({
                            "tipo": row["tipo"],
                            "titulo": row["titulo"][:140],
                            "fecha": row["fecha"],
                            "url": row["url"],
                        })

            # Light secondary lookup in recent official DB records when live feed has fewer than 3 hits
            if len(matches) < 3:
                like_term = f"%{terms[0]}%"
                try:
                    c_rows = conn.execute(
                        "SELECT fecha, organismo, titulo, url_oficial FROM compras_estatales "
                        "WHERE lower(titulo) LIKE ? OR lower(organismo) LIKE ? "
                        "ORDER BY fecha DESC LIMIT 4",
                        (like_term, like_term),
                    ).fetchall()
                    for r in c_rows:
                        tit = str(r["titulo"] or r["organismo"] or "").strip()
                        tk = tit.lower()[:90]
                        if tit and tk not in seen_titles and all(t in _norm_topic_text(f"{r['titulo']} {r['organismo']}") for t in terms):
                            seen_titles.add(tk)
                            matches.append({
                                "tipo": "Compra estatal",
                                "titulo": tit[:140],
                                "fecha": str(r["fecha"] or ""),
                                "url": str(r["url_oficial"] or ""),
                            })
                except Exception:
                    pass
                try:
                    p_rows = conn.execute(
                        "SELECT fecha, organismo, tema, url_oficio, url_fuente FROM parlamento_pedidos "
                        "WHERE lower(tema) LIKE ? OR lower(organismo) LIKE ? "
                        "ORDER BY fecha DESC LIMIT 4",
                        (like_term, like_term),
                    ).fetchall()
                    for r in p_rows:
                        tit = str(r["tema"] or "").strip()
                        tk = tit.lower()[:90]
                        if tit and tk not in seen_titles and all(t in _norm_topic_text(f"{r['tema']} {r['organismo']}") for t in terms):
                            seen_titles.add(tk)
                            matches.append({
                                "tipo": "Pedido de informes",
                                "titulo": tit[:140],
                                "fecha": str(r["fecha"] or ""),
                                "url": str(r["url_oficio"] or r["url_fuente"] or ""),
                            })
                except Exception:
                    pass

            out_temas.append({
                "tema": topic,
                "total": len(matches),
                "novedades": matches[:4],
            })
    finally:
        conn.close()

    return {
        "actualizado_en": semana.get("actualizado_en") or datetime.now(timezone.utc).isoformat(),
        "temas": out_temas,
    }


# ==============================================================================
# Hub Determinista de Datos Públicos (Fase 1) — API & SPA deep-links
# ==============================================================================

import hub_queries  # noqa: E402


@app.get("/api/hub/overview")
def hub_overview_endpoint(anio: int | None = Query(default=None)) -> dict[str, Any]:
    conn = get_conn()
    try:
        return hub_queries.get_hub_overview(conn, anio=anio)
    finally:
        conn.close()


@app.get("/api/hub/route")
def hub_route_endpoint(q: str = Query(default="", max_length=240)) -> dict[str, Any]:
    import hub_router

    conn = get_conn()
    try:
        return hub_router.route_natural_question(conn, q)
    finally:
        conn.close()


@app.get("/api/hub/search")
def hub_search_endpoint(
    q: str = Query(default="", max_length=160),
    type: str = Query(default="all"),
    limit: int = Query(default=12, ge=1, le=25),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        return hub_queries.search_hub(conn, q=q, entity_type=type, limit=limit)
    finally:
        conn.close()


@app.get("/api/hub/organismos")
def hub_organismos_endpoint(
    clasificacion: str = Query(default=""),
    q: str = Query(default=""),
    include_ues: bool = Query(default=False),
    sort: str = Query(default="compras"),
    limit: int = Query(default=50, ge=1, le=150),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        return hub_queries.list_organismos(
            conn,
            clasificacion=clasificacion,
            q=q,
            include_ues=include_ues,
            sort=sort,
            limit=limit,
            offset=offset,
        )
    finally:
        conn.close()


@app.get("/api/hub/organismo/{slug}")
def hub_organismo_detail_endpoint(slug: str, anio: int | None = Query(default=None)) -> dict[str, Any]:
    conn = get_conn()
    try:
        data = hub_queries.get_organismo_profile(conn, slug, anio=anio)
        if not data:
            raise HTTPException(status_code=404, detail="Organismo o Unidad Ejecutora no encontrada.")
        return data
    finally:
        conn.close()


@app.get("/api/hub/organismo/{slug}/tcr")
def hub_organismo_tcr_endpoint(slug: str) -> dict[str, Any]:
    conn = get_conn()
    try:
        ent = conn.execute(
            "SELECT canonical_name, short_name FROM entities WHERE slug = ? AND entity_type IN ('organismo', 'ue')",
            (slug,),
        ).fetchone()
        if not ent:
            raise HTTPException(status_code=404, detail="Organismo no encontrado.")
        org_name = str(ent["canonical_name"])
    finally:
        conn.close()

    try:
        from fuentes_institucionales import search_tcr_live

        res = search_tcr_live(organismo=org_name, limit=6)
        items = res.get("items") or []
        return {
            "disponible": True,
            "items": items[:6],
            "fuente": "Tribunal de Cuentas de la República (en vivo, últimos 90 días)",
            "url_fuente": "https://www.gub.uy/tribunal-cuentas/",
        }
    except Exception as exc:
        return {
            "disponible": False,
            "items": [],
            "motivo_brecha": f"No se pudo consultar el portal del TCR en vivo: {exc}",
            "url_fuente": "https://www.gub.uy/tribunal-cuentas/",
        }


@app.get("/api/hub/proveedores")
def hub_proveedores_endpoint(
    q: str = Query(default=""),
    departamento: str = Query(default=""),
    estado: str = Query(default=""),
    moneda: str = Query(default="UYU"),
    anio: int | None = Query(default=None),
    sort: str = Query(default="monto"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        return hub_queries.list_proveedores(
            conn,
            q=q,
            departamento=departamento,
            estado=estado,
            moneda=moneda,
            anio=anio,
            sort=sort,
            limit=limit,
            offset=offset,
        )
    finally:
        conn.close()


@app.get("/api/hub/proveedor/{rut}")
def hub_proveedor_detail_endpoint(rut: str, anio: int | None = Query(default=None)) -> dict[str, Any]:
    from entity_ids import is_ci_query

    if is_ci_query(rut):
        raise HTTPException(
            status_code=400,
            detail="Por protección de datos personales (Ley 18.331) no se permiten fichas ni búsquedas por Cédula de Identidad.",
        )
    conn = get_conn()
    try:
        data = hub_queries.get_proveedor_profile(conn, rut, anio=anio)
        if not data:
            raise HTTPException(status_code=404, detail="Proveedor no encontrado.")
        return data
    finally:
        conn.close()


@app.get("/api/hub/personas")
def hub_personas_endpoint(
    partido: str = Query(default=""),
    departamento: str = Query(default=""),
    camara: str = Query(default=""),
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        return hub_queries.list_personas(
            conn,
            partido=partido,
            departamento=departamento,
            camara=camara,
            q=q,
            limit=limit,
            offset=offset,
        )
    finally:
        conn.close()


@app.get("/api/hub/jutep")
def hub_jutep_endpoint(
    tab: str = Query(default="declaraciones"),
    q: str = Query(default="", max_length=160),
    anio: str = Query(default=""),
    tipo: str = Query(default=""),
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    conn = get_conn()
    try:
        return hub_queries.search_jutep_hub(
            conn,
            tab=tab,
            q=q,
            anio=anio,
            tipo=tipo,
            limit=limit,
            offset=offset,
        )
    finally:
        conn.close()


@app.get("/api/hub/persona/{slug}")
def hub_persona_detail_endpoint(slug: str) -> dict[str, Any]:
    conn = get_conn()
    try:
        data = hub_queries.get_persona_profile(conn, slug)
        if not data:
            raise HTTPException(status_code=404, detail="Legislador no encontrado.")
        return data
    finally:
        conn.close()


class HubPdfSummaryRequest(BaseModel):
    url_pdf: str = Field(..., min_length=10, max_length=700)
    titulo: str = Field(default="", max_length=240)
    contexto: str = Field(default="", max_length=320)


@app.post("/api/hub/pdf/resumir")
def hub_pdf_resumir_endpoint(req: HubPdfSummaryRequest) -> dict[str, Any]:
    import hub_pdf

    try:
        return hub_pdf.summarize_official_pdf(
            url=req.url_pdf,
            title=req.titulo,
            context=req.contexto,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo leer el PDF oficial: {exc}")


# SPA HTML deep-link routes
@app.get("/organismos")
@app.get("/organismo/{slug}")
@app.get("/proveedores")
@app.get("/proveedor/{rut}")
@app.get("/personas")
@app.get("/persona/{slug}")
@app.get("/jutep")
def serve_hub_spa(slug: str = "", rut: str = "") -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend no encontrado.")
    return FileResponse(str(index_path))



