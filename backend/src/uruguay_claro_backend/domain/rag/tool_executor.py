"""Registry-based tool dispatcher for Uruguay Claro RAG orchestrator."""

from __future__ import annotations

import json
import sqlite3
import threading
import urllib.error
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from uruguay_claro_backend.connectors.documentos_oficiales import read_official_document_live
from uruguay_claro_backend.connectors.economia import (
    BcuRatesRequest,
    fetch_bcu_rates,
    fetch_macro_indicators,
)
from uruguay_claro_backend.connectors.fuentes_estado import (
    fetch_arce_rss_live,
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
from uruguay_claro_backend.core.db.legacy import (
    BudgetQuery,
    ComprasQuery,
    HeadcountQuery,
    JutepSearchFilter,
    PedidosSearchFilter,
    SaludQuery,
    query_budget,
    query_compras_estatales,
    query_headcount,
    query_parlamento_comisiones,
    query_parlamento_diputados,
    query_parlamento_remuneraciones,
    query_salud_prestadores,
    search_articles_hybrid,
    search_jutep,
    search_parlamento_diarios,
    search_parlamento_pedidos,
    search_tramites_hybrid,
)
from uruguay_claro_backend.domain.calculos import ejecutar_calculo_uruguay
from uruguay_claro_backend.domain.escritos import EscritoParams, redactar_escrito_oficial
from uruguay_claro_backend.domain.mapa_estado import lookup_mapa_estado, lookup_mecanismo_politico
from uruguay_claro_backend.domain.radiografia import analizar_incentivos_publicos
from uruguay_claro_backend.domain.rag.citations import CitationItem, add_citation
from uruguay_claro_backend.domain.rag.live_tools import (
    fetch_impo_norma_live,
    query_ckan_resource_live,
    search_ckan_live,
    search_parlamento_leyes_promulgadas_live,
    search_parlamento_llamados_live,
    search_parlamento_pedidos_live,
    search_parlamento_proyectos_live,
    search_web_perplexity,
)


@dataclass
class ToolContext:
    """Shared mutable execution context for a RAG chat session."""

    citations: list[dict[str, object]]
    seen_citations: dict[str, int]
    cit_lock: threading.Lock
    web_budget: dict[str, int]
    ocr_budget: dict[str, int]

    def cite(self, title: str, url: str, tipo: str, extra: dict[str, object] | None = None) -> int:
        with self.cit_lock:
            return add_citation(
                self.citations,
                self.seen_citations,
                CitationItem(title=title, url=url, tipo=tipo, extra=extra),
            )


_Handler = Callable[[dict[str, object], ToolContext], dict[str, object]]


def _s(args: dict[str, object], key: str, default: str = "") -> str:
    val = args.get(key)
    return str(val).strip() if val is not None else default


def _i(args: dict[str, object], key: str, default: int) -> int:
    val = args.get(key)
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str):
        try:
            return int(val)
        except ValueError:
            return default
    return default


def _f(args: dict[str, object], key: str) -> float | None:
    val = args.get(key)
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        try:
            return float(val)
        except ValueError:
            return None
    return None


def _handle_explorar(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    q = _s(args, "query")
    mapa = lookup_mapa_estado(q, limit=3)
    mecs = lookup_mecanismo_politico(q, limit=2)
    conn = get_conn(readonly=True)
    try:
        normas = search_articles_hybrid(conn, query=q, limit=3)
        tramites = search_tramites_hybrid(conn, query=q, limit=3)
    finally:
        conn.close()
    for n in normas:
        url = str(n.get("url_oficial") or "")
        if url:
            ctx.cite(str(n.get("nombre_norma") or "Norma IMPO"), url, "norma")
    for t in tramites:
        url = str(t.get("url") or "")
        if url:
            ctx.cite(str(t.get("nombre") or "Trámite gub.uy"), url, "tramite")
    return {"mapa_estado": mapa, "mecanismos": mecs, "normas": normas, "tramites": tramites}


def _handle_buscar_normativa(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    conn = get_conn(readonly=True)
    try:
        items = search_articles_hybrid(
            conn,
            query=_s(args, "query"),
            nro_norma=_s(args, "norma") or None,
            limit=max(1, min(_i(args, "limit", 6), 12)),
        )
    finally:
        conn.close()
    for it in items:
        url = str(it.get("url_oficial") or "")
        if url:
            ctx.cite(
                f"{it.get('nombre_norma', 'IMPO')} Art. {it.get('nro_articulo', '')}", url, "norma"
            )
    return {"total": len(items), "items": items}


def _handle_norma_impo(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    nro = _s(args, "nro")
    anio = _i(args, "anio", 0)
    if nro and anio >= 1900:
        res = fetch_impo_norma_live(
            tipo=_s(args, "tipo", "leyes"),
            nro=nro,
            anio=anio,
            articulo=_s(args, "articulo"),
            query=_s(args, "query"),
        )
    else:
        res = find_and_read_impo_norm_live(
            ImpoNormRequest(
                query=_s(args, "query"),
                tipo=_s(args, "tipo"),
                nro=nro,
                anio=str(anio) if anio else "",
                articulo=_s(args, "articulo"),
            )
        )
    url = str(res.get("url_oficial") or "")
    if url:
        ctx.cite(str(res.get("nombre_norma") or f"IMPO {nro}/{anio}"), url, "norma")
    return res


def _handle_tramites(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    conn = get_conn(readonly=True)
    try:
        items = search_tramites_hybrid(
            conn, query=_s(args, "query"), limit=max(1, min(_i(args, "limit", 6), 12))
        )
    finally:
        conn.close()
    for it in items:
        url = str(it.get("url") or "")
        if url:
            ctx.cite(str(it.get("nombre") or "Trámite gub.uy"), url, "tramite")
    return {"total": len(items), "items": items}


def _handle_presupuesto(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    conn = get_conn(readonly=True)
    try:
        res = query_budget(
            conn,
            BudgetQuery(
                anio=_i(args, "anio", 2026),
                tabla=_s(args, "tabla", "gastos"),
                agrupar_por=_s(args, "agrupar_por", "area"),
                filtro=_s(args, "filtro"),
            ),
        )
    finally:
        conn.close()
    ctx.cite(
        "Presupuesto Nacional 2025-2029",
        "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029",
        "presupuesto",
    )
    return res


def _handle_puestos(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    conn = get_conn(readonly=True)
    try:
        res = query_headcount(
            conn,
            HeadcountQuery(
                filtro=_s(args, "institucion") or _s(args, "filtro") or None,
                escalafon=_s(args, "escalafon") or None,
                agrupar_por=_s(args, "agrupar_por", "institucion"),
            ),
        )
    finally:
        conn.close()
    ctx.cite(
        "Puestos de trabajo públicos (ONSC / Presupuesto)",
        "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029",
        "presupuesto",
    )
    return res


def _handle_compras(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    conn = get_conn(readonly=True)
    try:
        res = query_compras_estatales(
            conn,
            ComprasQuery(
                query=_s(args, "query") or None,
                organismo=_s(args, "organismo") or None,
                proveedor=_s(args, "proveedor") or None,
                tipo_compra=_s(args, "tipo_compra") or None,
                agrupar_por=_s(args, "agrupar_por") or None,
                limit=max(1, min(_i(args, "limit", 10), 25)),
            ),
        )
    finally:
        conn.close()
    if not res.get("blocked_privacy"):
        ctx.cite("ARCE - Compras Estatales", "https://www.comprasestatales.gub.uy/", "arce")
    return res


def _handle_salud(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    conn = get_conn(readonly=True)
    try:
        prest_raw = args.get("prestadores")
        prestadores = (
            [str(p) for p in cast("list[object]", prest_raw)]
            if isinstance(prest_raw, list)
            else None
        )
        res = query_salud_prestadores(
            conn,
            SaludQuery(
                prestadores=prestadores,
                categoria=_s(args, "categoria", "all"),
                indicador=_s(args, "indicador") or None,
                ordenar_por=_s(args, "ordenar_por") or None,
                limit=max(1, min(_i(args, "limit", 10), 40)),
            ),
        )
    finally:
        conn.close()
    ctx.cite(
        "MSP - Indicadores SNIS / Metas Asistenciales",
        "https://www.gub.uy/ministerio-salud-publica/",
        "salud",
    )
    return res


def _handle_jutep(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    url_pdf = _s(args, "url_pdf")
    if url_pdf:
        res = read_jutep_pdf_live(url_pdf)
        ctx.cite("Declaración Jurada JUTEP (PDF)", url_pdf, "jutep")
        return res
    conn = get_conn(readonly=True)
    try:
        res = search_jutep(
            conn,
            JutepSearchFilter(
                query=_s(args, "query"),
                organismo=_s(args, "organismo"),
                tipo=_s(args, "tipo", "todos"),
                limit=max(1, min(_i(args, "limit", 8), 25)),
            ),
        )
    finally:
        conn.close()
    ctx.cite(
        "JUTEP - Declaraciones Juradas",
        "https://www.gub.uy/junta-transparencia-etica-publica/",
        "jutep",
    )
    return res


def _handle_parlamento(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    tipo = _s(args, "tipo", "proyectos").lower()
    q = _s(args, "query")
    lim = max(1, min(_i(args, "limit", 8), 20))
    if tipo == "leyes_promulgadas":
        items = search_parlamento_leyes_promulgadas_live(query=q, limit=lim)
        return {"tipo": tipo, "total": len(items), "items": items}
    if tipo == "llamados_sala":
        items = search_parlamento_llamados_live(
            query=q, camara=_s(args, "camara", "All"), limit=lim
        )
        return {"tipo": tipo, "total": len(items), "items": items}
    if tipo == "pedidos_vivo":
        items = search_parlamento_pedidos_live(query=q, camara=_s(args, "camara", "All"), limit=lim)
        return {"tipo": tipo, "total": len(items), "items": items}
    if tipo == "proyectos":
        items = search_parlamento_proyectos_live(
            query=q, camara=_s(args, "camara", "All"), limit=lim
        )
        return {"tipo": tipo, "total": len(items), "items": items}

    conn = get_conn(readonly=True)
    try:
        if tipo == "pedidos_informes":
            res = search_parlamento_pedidos(
                conn,
                PedidosSearchFilter(
                    query=q,
                    organismo=_s(args, "organismo"),
                    autor=_s(args, "autor"),
                    estado=_s(args, "estado"),
                    limit=lim,
                ),
            )
        elif tipo == "diputados":
            res = query_parlamento_diputados(conn, filtro=q or None, limit=lim)
        elif tipo == "remuneraciones":
            res = query_parlamento_remuneraciones(conn)
        elif tipo == "comisiones":
            res = query_parlamento_comisiones(conn, filtro=q or None, limit=lim)
        else:
            res = search_parlamento_diarios(conn, query=q, limit=lim)
    finally:
        conn.close()
    ctx.cite("Parlamento del Uruguay", "https://parlamento.gub.uy/", "parlamento")
    return res


def _handle_bcu(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    monedas_raw = args.get("monedas")
    monedas = (
        [str(m) for m in cast("list[object]", monedas_raw)]
        if isinstance(monedas_raw, list) and monedas_raw
        else ["USD", "UI", "UR", "EUR"]
    )
    res = fetch_bcu_rates(
        BcuRatesRequest(
            monedas=monedas,
            fecha_desde=_s(args, "fecha_desde") or None,
            fecha_hasta=_s(args, "fecha_hasta") or None,
        )
    )
    ctx.cite(
        "BCU - Cotizaciones oficiales",
        str(res.get("url_fuente") or "https://www.bcu.gub.uy/"),
        "economia",
    )
    return res


def _handle_economia(_args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    res = fetch_macro_indicators()
    ctx.cite(
        "INE / BCU - Indicadores económicos",
        "https://www.gub.uy/instituto-nacional-estadistica/",
        "economia",
    )
    return res


def _handle_parametros(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    res = fetch_parametros_oficiales_live(_s(args, "categoria", "todos"))
    ctx.cite(
        "Parámetros oficiales vigentes",
        "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478",
        "economia",
    )
    return res


def _handle_calcular(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    tipo = _s(args, "tipo")
    params = {k: v for k, v in args.items() if k != "tipo" and v is not None}
    res = ejecutar_calculo_uruguay(tipo, params)
    url = str(res.get("url_fuente") or "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478")
    ctx.cite(f"Cálculo oficial ({tipo})", url, "calculo")
    return res


def _handle_mapa(args: dict[str, object], _ctx: ToolContext) -> dict[str, object]:
    q = _s(args, "query")
    return {
        **lookup_mapa_estado(q, limit=max(1, min(_i(args, "limit", 3), 5))),
        "mecanismos": lookup_mecanismo_politico(q, limit=3),
    }


def _handle_incentivos(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    res = analizar_incentivos_publicos(
        enfoque=_s(args, "enfoque", "panoramica"),
        organismo=_s(args, "organismo"),
        limit=max(1, min(_i(args, "limit", 8), 20)),
    )
    ctx.cite(
        "Radiografía de incentivos y control", "https://www.comprasestatales.gub.uy/", "control"
    )
    return res


def _handle_escrito(args: dict[str, object], _ctx: ToolContext) -> dict[str, object]:
    return redactar_escrito_oficial(
        _s(args, "tipo"),
        EscritoParams(
            organismo_o_empresa=_s(args, "organismo_o_empresa"),
            asunto=_s(args, "asunto"),
            hechos=_s(args, "hechos"),
            solicitud=_s(args, "solicitud"),
            nombre_solicitante=_s(args, "nombre_solicitante"),
            departamento=_s(args, "departamento", "Montevideo"),
            sector=_s(args, "sector"),
            sueldo_nominal_uyu=_f(args, "sueldo_nominal_uyu"),
            anios_antiguedad=_f(args, "anios_antiguedad"),
            meses_semestre=_i(args, "meses_semestre", 6),
        ),
    )


def _handle_catalogo(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    conn = get_conn(readonly=True)
    try:
        items, total, src = search_ckan_live(
            conn,
            query=_s(args, "query"),
            solo_transparencia=bool(args.get("solo_transparencia")),
            limit=max(1, min(_i(args, "limit", 8), 20)),
        )
    finally:
        conn.close()
    for it in items[:5]:
        url = str(it.get("url") or "")
        if url:
            ctx.cite(str(it.get("title") or "Dataset CKAN"), url, "catalogo")
    return {"fuente": src, "total": total, "items": items}


def _handle_recurso(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    raw_filters = args.get("filters")
    filters = cast("dict[str, object]", raw_filters) if isinstance(raw_filters, dict) else None
    res = query_ckan_resource_live(
        resource_id=_s(args, "resource_id"),
        url=_s(args, "url"),
        q=_s(args, "q"),
        filters=filters,
        limit=max(1, min(_i(args, "limit", 8), 20)),
    )
    url = str(res.get("url_oficial") or "")
    if url:
        ctx.cite("Recurso abierto CKAN", url, "catalogo")
    return res


def _handle_web(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    with ctx.cit_lock:
        if ctx.web_budget["used"] >= ctx.web_budget["max"]:
            return {"error": "Se alcanzó el límite de búsquedas web para esta consulta."}
        ctx.web_budget["used"] += 1
    res = search_web_perplexity(
        query=_s(args, "query"),
        enfoque=_s(args, "enfoque", "mixto"),
        max_results=max(3, min(_i(args, "max_results", 5), 6)),
    )
    for it_obj in cast("list[object]", res.get("resultados") or []):
        if isinstance(it_obj, dict):
            it = cast("dict[str, object]", it_obj)
            ctx.cite(
                str(it.get("titulo") or "Web"),
                str(it.get("url") or ""),
                str(it.get("tipo") or "web"),
            )
    return res


def _handle_documento(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    allow_ocr = bool(args.get("allow_ocr"))
    if allow_ocr:
        with ctx.cit_lock:
            if ctx.ocr_budget["used"] >= ctx.ocr_budget["max"]:
                allow_ocr = False
            else:
                ctx.ocr_budget["used"] += 1
    url = _s(args, "url")
    res = read_official_document_live(url, query=_s(args, "query"), allow_ocr=allow_ocr)
    if not res.get("error") and url:
        ctx.cite(str(res.get("titulo") or "Documento oficial"), url, "documento")
    return res


def _handle_servicios(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    serv = _s(args, "servicio", "todos").lower()
    if serv == "salud":
        res = search_cobertura_salud_live(_s(args, "query"), limit=_i(args, "limit", 12))
    elif serv == "anep":
        res = search_centros_anep_live(
            _s(args, "query"),
            departamento=_s(args, "departamento"),
            subsistema=_s(args, "subsistema", "todos"),
            limit=_i(args, "limit", 15),
        )
    elif serv == "seguridad":
        res = search_seguridad_mi_live(
            departamento=_s(args, "departamento"),
            tipo=_s(args, "tipo", "homicidios"),
        )
    elif serv == "inumet":
        res = fetch_inumet_alertas_live()
    else:
        res_all: dict[str, object] = {
            "salud": search_cobertura_salud_live(_s(args, "query"), limit=5),
            "inumet": fetch_inumet_alertas_live(),
        }
        res = res_all
    ctx.cite("Servicios ciudadanos oficiales (gub.uy)", "https://www.gub.uy/", "servicio")
    return res


def _handle_proveedores_tarifas(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    if _s(args, "modo", "rupe").lower() == "tarifas":
        res = fetch_tarifas_publicas_live()
        ctx.cite(
            "Tarifas públicas oficiales",
            "https://portal.ute.com.uy/clientes/mi-factura/precios-actuales",
            "tarifas",
        )
        return res
    res = search_rupe_live(
        RupeSearchParams(
            query=_s(args, "query"),
            rut=_s(args, "rut"),
            departamento=_s(args, "departamento"),
            estado=_s(args, "estado"),
            limit=_i(args, "limit", 12),
        )
    )
    if not res.get("blocked_privacy"):
        ctx.cite(
            "ARCE - RUPE", str(res.get("url_fuente") or "https://catalogodatos.gub.uy/"), "arce"
        )
    return res


def _handle_control(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    org = _s(args, "organismo") or _s(args, "query")
    lim = max(1, min(_i(args, "limit", 8), 15))
    uaip = search_uaip_live(query=org, incluir_reservada=True, limit=lim)
    tcr = search_tcr_live(organismo=org, limit=min(lim, 8))
    arce = fetch_arce_rss_live(org, limit=min(lim, 8))
    ctx.cite(
        "UAIP - Acceso a la Información Pública",
        "https://www.gub.uy/unidad-acceso-informacion-publica/",
        "control",
    )
    ctx.cite("TCR - Tribunal de Cuentas", "https://www.gub.uy/tribunal-cuentas/", "control")
    return {"uaip": uaip, "tcr": tcr, "arce_rss": arce}


def _handle_consumidor(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    res = search_defensa_consumidor_live(
        _s(args, "query"), modo=_s(args, "modo", "todos"), limit=_i(args, "limit", 8)
    )
    ctx.cite("Defensa del Consumidor (MEF / SIPC)", "https://www.precios.uy/", "consumidor")
    return res


def _handle_concursos(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    llamado_id = _s(args, "llamado_id")
    if llamado_id:
        res = get_uruguay_concursa_detail(llamado_id)
    else:
        res = search_uruguay_concursa_live(
            query=_s(args, "query"),
            estado=_s(args, "estado", "Abierto"),
            limit=_i(args, "limit", 10),
        )
    ctx.cite("Uruguay Concursa", "https://www.uruguayconcursa.gub.uy/", "empleo")
    return res


def _handle_bjn(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    res = search_bjn_live(_s(args, "query"), limit=_i(args, "limit", 6))
    ctx.cite(
        "Base de Jurisprudencia Nacional (BJN)",
        "https://bjn.poderjudicial.gub.uy/",
        "jurisprudencia",
    )
    return res


def _handle_diario(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    res = fetch_diario_oficial_live(seccion=_s(args, "seccion", "indice"), query=_s(args, "query"))
    ctx.cite(
        "IMPO - Diario Oficial",
        str(res.get("url_fuente") or "https://www.impo.com.uy/diariooficial/"),
        "norma",
    )
    return res


def _handle_consejos(args: dict[str, object], ctx: ToolContext) -> dict[str, object]:
    raw_g = args.get("grupo")
    grupo = int(raw_g) if isinstance(raw_g, (int, float)) else None
    res = search_consejos_salarios_live(_s(args, "query"), grupo=grupo, limit=_i(args, "limit", 8))
    ctx.cite(
        "MTSS - Consejos de Salarios",
        str(res.get("url_fuente") or "https://www.gub.uy/ministerio-trabajo-seguridad-social/"),
        "empleo",
    )
    return res


TOOL_REGISTRY: dict[str, _Handler] = {
    "explorar_fuentes_oficiales": _handle_explorar,
    "buscar_normativa": _handle_buscar_normativa,
    "consultar_norma_impo": _handle_norma_impo,
    "buscar_tramites_estado": _handle_tramites,
    "consultar_presupuesto": _handle_presupuesto,
    "consultar_puestos_publicos": _handle_puestos,
    "consultar_compras_estatales": _handle_compras,
    "comparar_salud_msp": _handle_salud,
    "consultar_jutep": _handle_jutep,
    "consultar_parlamento": _handle_parlamento,
    "consultar_bcu": _handle_bcu,
    "consultar_indicadores_economia": _handle_economia,
    "consultar_parametros_oficiales": _handle_parametros,
    "calcular_uruguay": _handle_calcular,
    "consultar_mapa_estado": _handle_mapa,
    "analizar_incentivos_publicos": _handle_incentivos,
    "redactar_escrito_oficial": _handle_escrito,
    "buscar_catalogo_datos": _handle_catalogo,
    "consultar_recurso_datos": _handle_recurso,
    "buscar_web": _handle_web,
    "leer_documento_oficial": _handle_documento,
    "consultar_servicios_ciudadanos": _handle_servicios,
    "consultar_proveedores_y_tarifas": _handle_proveedores_tarifas,
    "consultar_control_publico": _handle_control,
    "consultar_defensa_consumidor": _handle_consumidor,
    "buscar_concursos_publicos": _handle_concursos,
    "buscar_jurisprudencia": _handle_bjn,
    "consultar_diario_oficial_y_departamental": _handle_diario,
    "consultar_consejos_salarios": _handle_consejos,
}


def execute_tool(
    fn_name: str,
    args: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    """Execute a registered RAG tool by name with typed error handling."""
    handler = TOOL_REGISTRY.get(fn_name)
    if handler is None:
        return {"error": f"Herramienta no reconocida: '{fn_name}'."}
    try:
        return handler(args, ctx)
    except (
        sqlite3.Error,
        urllib.error.URLError,
        TimeoutError,
        OSError,
        ValueError,
        json.JSONDecodeError,
    ) as exc:
        return {"error": f"Error al ejecutar '{fn_name}': {exc}"}
