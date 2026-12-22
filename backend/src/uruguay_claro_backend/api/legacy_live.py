"""Legacy live-connector and deterministic tool FastAPI routes."""

from __future__ import annotations

import concurrent.futures
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
from datetime import UTC, datetime
from typing import Annotated, cast

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from uruguay_claro_backend.connectors.documentos_oficiales import (
    read_official_document_live,
    read_official_page_view,
)
from uruguay_claro_backend.connectors.economia import fetch_macro_indicators
from uruguay_claro_backend.connectors.fuentes_estado import (
    fetch_diario_oficial_live,
    get_uruguay_concursa_detail,
    read_jutep_pdf_live,
    search_bjn_live,
    search_uruguay_concursa_live,
)
from uruguay_claro_backend.connectors.fuentes_institucionales import (
    ImpoNormRequest,
    fetch_parametros_oficiales_live,
    find_and_read_impo_norm_live,
    search_consejos_salarios_live,
    search_defensa_consumidor_live,
    search_tcr_live,
    search_uaip_live,
)
from uruguay_claro_backend.connectors.fuentes_servicios import (
    RupeSearchParams,
    fetch_inumet_alertas_live,
    fetch_tarifas_publicas_live,
    search_centros_anep_live,
    search_cobertura_salud_live,
    search_rupe_live,
    search_seguridad_mi_live,
)
from uruguay_claro_backend.core.db import get_conn
from uruguay_claro_backend.core.db.legacy import get_recent_compras
from uruguay_claro_backend.core.pdf_reader import fetch_official_pdf_bytes, is_allowed_official_url
from uruguay_claro_backend.domain.calculos import ejecutar_calculo_uruguay
from uruguay_claro_backend.domain.escritos import EscritoParams, redactar_escrito_oficial
from uruguay_claro_backend.domain.rag.live_tools import (
    query_ckan_resource_live,
    search_ckan_live,
    search_parlamento_leyes_promulgadas_live,
    search_parlamento_llamados_live,
    search_parlamento_pedidos_live,
    search_parlamento_proyectos_live,
)

router = APIRouter()

_semana_lock = threading.Lock()
_semana_cache: dict[str, object] = {"ts": 0.0, "data": None}
_SEMANA_TTL_SECONDS = 1800.0
_MAX_PDF_BYTES = 18 * 1024 * 1024


class CalcRequest(BaseModel):
    """Payload for deterministic Uruguayan calculations."""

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


class JutepPdfRequest(BaseModel):
    url_pdf: str = Field(..., min_length=10, max_length=600)


class DocReadRequest(BaseModel):
    url: str = Field(..., min_length=10, max_length=700)
    query: str = Field(default="", max_length=300)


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


class _ServiciosQuery(BaseModel):
    categoria: str = "clima"
    q: str = ""
    departamento: str = ""
    subsistema: str = "todos"
    anio: int | None = None
    tipo: str = "homicidios"
    limit: int = Field(default=15, ge=1, le=25)


@router.get("/api/parametros")
def parametros_oficiales_endpoint(categoria: str = "todos") -> dict[str, object]:
    """Fetch official live Uruguayan parameters (BPS, fuels, BCU rates)."""
    return fetch_parametros_oficiales_live(categoria=categoria)


@router.post("/api/calcular")
def calcular_endpoint(req: CalcRequest) -> dict[str, object]:
    """Run a deterministic Uruguayan calculation."""
    payload = {
        k: v for k, v in req.model_dump(exclude_unset=True).items() if k != "tipo" and v is not None
    }
    res = ejecutar_calculo_uruguay(req.tipo, payload)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@router.get("/api/catalogo/buscar")
def catalogo_buscar(
    q: str = "",
    transparencia: bool = False,
    rows: Annotated[int, Query(ge=1, le=30)] = 12,
) -> dict[str, object]:
    """Search CKAN open-data catalog live merged with local hybrid index."""
    conn = get_conn(readonly=True)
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


@router.get("/api/catalogo/recurso")
def catalogo_recurso(
    resource_id: str = "",
    url: str = "",
    q: str = "",
    limit: Annotated[int, Query(ge=1, le=20)] = 20,
) -> dict[str, object]:
    """Query rows from a CKAN DataStore resource or official CSV/JSON file."""
    rid, u = resource_id.strip(), url.strip()
    if not rid and not u:
        raise HTTPException(
            status_code=400, detail="Indicá el recurso o enlace oficial a consultar."
        )
    res = query_ckan_resource_live(resource_id=rid, url=u, q=q.strip(), limit=limit)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@router.get("/api/parlamento/proyectos")
def parlamento_proyectos(
    q: str = "",
    asunto: str = "",
    camara: str = "All",
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> dict[str, object]:
    """Query live Parlamento proyectos ingresados."""
    items = search_parlamento_proyectos_live(query=q, asunto=asunto, camara=camara, limit=limit)
    return {
        "query": q,
        "asunto": asunto,
        "camara": camara,
        "source": "en_vivo",
        "total": len(items),
        "proyectos": items,
    }


def _safe_list_fetch(fn_call: object) -> list[object]:
    if not callable(fn_call):
        return []
    try:
        out = fn_call()
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return []
    return cast("list[object]", out) if isinstance(out, list) else []


def _fetch_diario_safe() -> dict[str, object] | None:
    try:
        res = fetch_diario_oficial_live(seccion="indice")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None
    if res.get("error"):
        return None
    items_raw = res.get("items")
    return {
        "fecha_edicion": res.get("fecha_edicion"),
        "numero_edicion": res.get("numero_edicion"),
        "url_pdf": res.get("url_pdf"),
        "url_edicion": res.get("url_edicion"),
        "items": (cast("list[object]", items_raw)[:12] if isinstance(items_raw, list) else []),
    }


def _fetch_recent_compras_safe() -> tuple[object, str]:
    try:
        conn = get_conn(readonly=True)
    except sqlite3.Error:
        return [], ""
    try:
        data = get_recent_compras(conn, limit=10)
        return data.get("items") or [], str(data.get("fecha_max") or "")
    except sqlite3.Error:
        return [], ""
    finally:
        conn.close()


def _fetch_concursos_safe() -> list[object]:
    raw = search_uruguay_concursa_live(estado="Abierto", limit=8).get("llamados")
    return list(cast("list[object]", raw)) if isinstance(raw, list) else []


@router.get("/api/semana")
def esta_semana(refresh: bool = False) -> dict[str, object]:
    """Return cached weekly snapshot of official Uruguayan civic activity."""
    now = time.time()
    with _semana_lock:
        cached = _semana_cache["data"]
        cached_ts = cast("float", _semana_cache["ts"])
        if not refresh and isinstance(cached, dict) and (now - cached_ts) < _SEMANA_TTL_SECONDS:
            return cast("dict[str, object]", cached)

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        f_leyes = ex.submit(
            _safe_list_fetch, lambda: search_parlamento_leyes_promulgadas_live(limit=8)
        )
        f_llamados = ex.submit(_safe_list_fetch, lambda: search_parlamento_llamados_live(limit=6))
        f_pedidos = ex.submit(_safe_list_fetch, lambda: search_parlamento_pedidos_live(limit=8))
        f_concursos = ex.submit(_safe_list_fetch, _fetch_concursos_safe)
        f_do = ex.submit(_fetch_diario_safe)
        leyes = f_leyes.result()
        llamados = f_llamados.result()
        pedidos = f_pedidos.result()
        concursos = f_concursos.result()
        diario_oficial = f_do.result()

    compras_items, compras_fecha_max = _fetch_recent_compras_safe()
    payload: dict[str, object] = {
        "actualizado_en": datetime.now(UTC).isoformat(),
        "leyes": leyes,
        "llamados": llamados,
        "pedidos": pedidos,
        "concursos": concursos,
        "compras": compras_items,
        "compras_fecha_max": compras_fecha_max,
        "diario_oficial": diario_oficial,
    }
    with _semana_lock:
        _semana_cache["ts"] = now
        _semana_cache["data"] = payload
    return payload


@router.get("/api/economia")
def economia_snapshot(refresh: bool = False) -> dict[str, object]:
    """Return live macro indicators from BCU and INE."""
    return fetch_macro_indicators(force_refresh=refresh)


@router.get("/api/concursos")
def concursos_abiertos(
    q: str = "",
    limit: Annotated[int, Query(ge=1, le=25)] = 12,
) -> dict[str, object]:
    """Search open public-sector job calls on Uruguay Concursa."""
    return search_uruguay_concursa_live(query=q, estado="Abierto", limit=limit)


@router.get("/api/concursos/{llamado_id}")
def concurso_detalle(llamado_id: str) -> dict[str, object]:
    """Return full details for a Uruguay Concursa call."""
    res = get_uruguay_concursa_detail(llamado_id)
    if res.get("error"):
        raise HTTPException(status_code=404, detail=str(res["error"]))
    return res


@router.get("/api/mtss/consejos")
def mtss_consejos_endpoint(
    q: str = "",
    grupo: int | None = None,
    limit: Annotated[int, Query(ge=1, le=25)] = 24,
) -> dict[str, object]:
    """Search live MTSS Consejos de Salarios groups and documents."""
    return search_consejos_salarios_live(query=q, grupo=grupo, limit=limit)


@router.get("/api/consumidor")
def consumidor_endpoint(
    q: str = "",
    modo: str = "todos",
    limit: Annotated[int, Query(ge=1, le=25)] = 15,
) -> dict[str, object]:
    """Search Defensa del Consumidor (SIPC 2026 + MEF alerts)."""
    return search_defensa_consumidor_live(query=q, modo=modo, limit=limit)


@router.get("/api/consumidor/establecimientos")
def consumidor_establecimientos(
    q: str = "",
    limit: Annotated[int, Query(ge=1, le=20)] = 20,
) -> dict[str, object]:
    """Search SIPC registered retail establishments."""
    res = query_ckan_resource_live(
        resource_id="26a1743a-2a63-4712-a220-a5a19879e748",
        q=q.strip(),
        limit=limit,
    )
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@router.get("/api/uaip")
def uaip_endpoint(
    q: str = "",
    tipo: str = "todos",
    incluir_reservada: bool = False,
    limit: Annotated[int, Query(ge=1, le=20)] = 12,
) -> dict[str, object]:
    """Search UAIP resolutions and reserved information registry."""
    return search_uaip_live(query=q, tipo=tipo, incluir_reservada=incluir_reservada, limit=limit)


@router.get("/api/tcr")
def tcr_endpoint(
    q: str = "",
    organismo: str = "",
    solo_urgente: bool = False,
    limit: Annotated[int, Query(ge=1, le=25)] = 15,
) -> dict[str, object]:
    """Search live Tribunal de Cuentas resolutions."""
    return search_tcr_live(query=q, organismo=organismo, solo_urgente=solo_urgente, limit=limit)


@router.post("/api/jutep/leer")
def jutep_leer_endpoint(req: JutepPdfRequest) -> dict[str, object]:
    """Extract text from an official JUTEP sworn-declaration PDF."""
    res = read_jutep_pdf_live(req.url_pdf)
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


@router.get("/api/jurisprudencia")
def jurisprudencia_endpoint(
    q: str = "despido",
    sede: str = "",
    limit: Annotated[int, Query(ge=1, le=10)] = 8,
) -> dict[str, object]:
    """Search Base de Jurisprudencia Nacional (BJN)."""
    return search_bjn_live(query=q.strip() or "despido", sede=sede, limit=limit)


@router.get("/api/impo/vivo")
def impo_vivo_endpoint(
    q: str = "",
    tipo: str = "",
    nro: str = "",
    anio: str = "",
    articulo: str = "",
) -> dict[str, object]:
    """Fetch a live IMPO norm by reference or colloquial alias."""
    res = find_and_read_impo_norm_live(
        ImpoNormRequest(query=q, tipo=tipo, nro=nro, anio=anio, articulo=articulo)
    )
    if res.get("error"):
        raw_err = str(res["error"])
        if any(
            tok in raw_err for tok in ("mapa_estado", "web_search_fn", "No se pudo identificar")
        ):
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


@router.post("/api/documento/leer")
def documento_leer_endpoint(req: DocReadRequest) -> dict[str, object]:
    """Read text from an official Uruguayan document (HTML or PDF)."""
    res = read_official_document_live(url=req.url, query=req.query, allow_ocr=True, max_chars=9000)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@router.get("/api/documento/vista")
def documento_vista_endpoint(
    url: Annotated[str, Query(min_length=10, max_length=700)],
    page: Annotated[int, Query(ge=0, le=50)] = 0,
) -> dict[str, object]:
    """Return clean structured view of an official web page."""
    res = read_official_page_view(url, page=page)
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@router.get("/api/documento/pdf")
def documento_pdf_endpoint(
    url: Annotated[str, Query(min_length=10, max_length=700)],
) -> StreamingResponse:
    """Proxy an official Uruguayan PDF same-origin with strict SSRF and MIME checks."""
    clean = url.strip()
    if not is_allowed_official_url(clean):
        raise HTTPException(
            status_code=400,
            detail="Solo se pueden abrir documentos de organismos oficiales de Uruguay.",
        )
    try:
        pdf_bytes, fetch_err = fetch_official_pdf_bytes(clean, max_bytes=_MAX_PDF_BYTES)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if fetch_err:
        raise HTTPException(
            status_code=502,
            detail="No se pudo abrir el documento oficial en este momento.",
        )

    if not pdf_bytes.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="El enlace no es un PDF.")

    fname = (
        urllib.parse.unquote(urllib.parse.urlparse(clean).path.rsplit("/", 1)[-1])
        or "documento.pdf"
    )
    fname_ascii = re.sub(r"[^A-Za-z0-9._ -]+", "_", fname)[:120] or "documento.pdf"
    headers = {
        "Content-Disposition": f'inline; filename="{fname_ascii}"',
        "Cache-Control": "public, max-age=3600",
        "X-Content-Type-Options": "nosniff",
        "Content-Length": str(len(pdf_bytes)),
    }
    return StreamingResponse(iter((pdf_bytes,)), media_type="application/pdf", headers=headers)


@router.post("/api/escritos/generar")
def escritos_generar_endpoint(req: EscritoRequest) -> dict[str, object]:
    """Generate a ready-to-copy official citizen filing draft."""
    res = redactar_escrito_oficial(
        req.tipo,
        EscritoParams(
            organismo_o_empresa=req.organismo_o_empresa,
            asunto=req.asunto,
            hechos=req.hechos,
            solicitud=req.solicitud,
            nombre_solicitante=req.nombre_solicitante,
            departamento=req.departamento,
            sector=req.sector,
            sueldo_nominal_uyu=req.sueldo_nominal_uyu,
            anios_antiguedad=req.anios_antiguedad,
            meses_semestre=req.meses_semestre,
        ),
    )
    if res.get("error"):
        raise HTTPException(status_code=400, detail=str(res["error"]))
    return res


@router.get("/api/rupe")
def rupe_endpoint(
    q: str = "",
    rut: str = "",
    departamento: str = "",
    estado: str = "",
    limit: Annotated[int, Query(ge=1, le=25)] = 12,
) -> dict[str, object]:
    """Search RUPE state suppliers with Ley 18.331 C.I. protection."""
    conn = get_conn(readonly=True)
    try:
        return search_rupe_live(
            RupeSearchParams(
                query=q,
                rut=rut,
                departamento=departamento,
                estado=estado,
                limit=limit,
                conn=conn,
            )
        )
    finally:
        conn.close()


@router.get("/api/servicios")
def servicios_endpoint(params: Annotated[_ServiciosQuery, Query()]) -> dict[str, object]:
    """Dispatch live civic utility/service queries by category."""
    cat = params.categoria.strip().lower()
    if cat == "clima":
        return fetch_inumet_alertas_live()
    if cat == "tarifas":
        return fetch_tarifas_publicas_live()
    if cat == "cobertura_salud":
        return search_cobertura_salud_live(query=params.q, limit=params.limit)
    if cat == "educacion":
        return search_centros_anep_live(
            query=params.q,
            departamento=params.departamento,
            subsistema=params.subsistema,
            limit=params.limit,
        )
    if cat == "seguridad":
        return search_seguridad_mi_live(
            departamento=params.departamento,
            anio=params.anio,
            tipo=params.tipo,
            limit=params.limit,
        )
    raise HTTPException(status_code=400, detail=f"Categoría no reconocida: {params.categoria}")
