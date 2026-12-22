"""Citizen-friendly RAG step formatting, result summaries, and depth resolution."""

from __future__ import annotations

import re
from typing import cast

_DEEP_DEPTH_RE = re.compile(
    r"\b(?:compar[aáe]|cruz[aáe]|analiz[aáe]|profund|exhaustiv|en detalle|detallad|"
    r"informe|auditor|investig|varias fuentes|todas las|radiograf|cronolog|evoluci[oó]n|"
    r"escrito|reclamo formal|petici[oó]n|borrador|redact[aá])\b",
    re.IGNORECASE,
)

_STEP_CATEGORY_MAP: dict[str, str] = {
    "buscar_normativa": "leyes",
    "consultar_norma_impo": "leyes",
    "buscar_jurisprudencia": "leyes",
    "consultar_diario_oficial_y_departamental": "leyes",
    "consultar_presupuesto": "datos",
    "consultar_puestos_publicos": "datos",
    "consultar_bcu": "datos",
    "consultar_indicadores_economia": "datos",
    "consultar_parametros_oficiales": "datos",
    "calcular_uruguay": "datos",
    "analizar_incentivos_publicos": "datos",
    "consultar_compras_estatales": "datos",
    "consultar_proveedores_y_tarifas": "datos",
    "consultar_parlamento": "parlamento",
    "consultar_mapa_estado": "parlamento",
    "consultar_control_publico": "control",
    "consultar_jutep": "control",
    "consultar_defensa_consumidor": "control",
    "comparar_salud_msp": "control",
    "leer_documento_oficial": "documento",
    "redactar_escrito_oficial": "documento",
    "buscar_tramites_estado": "documento",
    "buscar_concursos_publicos": "documento",
    "consultar_consejos_salarios": "documento",
    "buscar_web": "web",
    "explorar_fuentes_oficiales": "web",
    "buscar_catalogo_datos": "web",
    "consultar_recurso_datos": "web",
    "consultar_servicios_ciudadanos": "web",
}

_ROUND_INTENT_LABELS: dict[str, str] = {
    "buscar_normativa": "leyes vigentes",
    "consultar_norma_impo": "el Digesto IMPO",
    "buscar_jurisprudencia": "jurisprudencia",
    "consultar_diario_oficial_y_departamental": "el Diario Oficial",
    "consultar_presupuesto": "el Presupuesto Nacional",
    "consultar_puestos_publicos": "puestos públicos",
    "consultar_bcu": "cotizaciones del BCU",
    "consultar_indicadores_economia": "indicadores económicos",
    "consultar_parametros_oficiales": "parámetros oficiales",
    "calcular_uruguay": "cálculos oficiales",
    "analizar_incentivos_publicos": "incentivos institucionales",
    "consultar_compras_estatales": "compras estatales",
    "consultar_proveedores_y_tarifas": "proveedores estatales",
    "consultar_parlamento": "el Parlamento",
    "consultar_mapa_estado": "el mapa del Estado",
    "consultar_control_publico": "órganos de control",
    "consultar_jutep": "declaraciones juradas",
    "consultar_defensa_consumidor": "Defensa del Consumidor",
    "comparar_salud_msp": "indicadores de salud",
    "leer_documento_oficial": "documentos oficiales",
    "redactar_escrito_oficial": "modelos de escritos",
    "buscar_tramites_estado": "trámites del Estado",
    "buscar_concursos_publicos": "concursos públicos",
    "consultar_consejos_salarios": "Consejos de Salarios",
    "buscar_web": "prensa local",
    "explorar_fuentes_oficiales": "fuentes oficiales",
    "buscar_catalogo_datos": "el catálogo público",
    "consultar_recurso_datos": "registros públicos",
    "consultar_servicios_ciudadanos": "servicios ciudadanos",
}

_STEP_TITLES: dict[str, tuple[str, str]] = {
    "explorar_fuentes_oficiales": ("Explorando fuentes oficiales", "query"),
    "buscar_normativa": ("Buscando en normativa nacional (IMPO)", "query"),
    "consultar_norma_impo": ("Leyendo norma en IMPO en vivo", "query"),
    "buscar_jurisprudencia": ("Consultando jurisprudencia (BJN)", "query"),
    "consultar_diario_oficial_y_departamental": ("Revisando Diario Oficial / normativa", "query"),
    "consultar_presupuesto": ("Consultando Presupuesto Nacional", "institucion"),
    "consultar_puestos_publicos": ("Consultando puestos públicos", "institucion"),
    "consultar_bcu": ("Consultando cotizaciones del BCU", "monedas"),
    "consultar_indicadores_economia": ("Consultando indicadores económicos (INE/BCU)", "query"),
    "consultar_parametros_oficiales": ("Consultando parámetros oficiales", "categoria"),
    "calcular_uruguay": ("Ejecutando cálculo oficial", "tipo"),
    "analizar_incentivos_publicos": ("Analizando incentivos y control público", "enfoque"),
    "consultar_compras_estatales": ("Consultando compras estatales (ARCE)", "query"),
    "consultar_proveedores_y_tarifas": ("Consultando RUPE y tarifas públicas", "query"),
    "consultar_parlamento": ("Consultando Parlamento del Uruguay", "query"),
    "consultar_mapa_estado": ("Consultando mapa de competencias", "query"),
    "consultar_control_publico": ("Consultando UAIP / TCR", "query"),
    "consultar_jutep": ("Consultando JUTEP", "query"),
    "consultar_defensa_consumidor": ("Consultando Defensa del Consumidor", "query"),
    "comparar_salud_msp": ("Comparando indicadores MSP / ASSE", "query"),
    "leer_documento_oficial": ("Leyendo documento oficial", "url"),
    "redactar_escrito_oficial": ("Redactando borrador oficial", "tipo"),
    "buscar_tramites_estado": ("Buscando trámites en gub.uy", "query"),
    "buscar_concursos_publicos": ("Buscando en Uruguay Concursa", "query"),
    "consultar_consejos_salarios": ("Consultando Consejos de Salarios (MTSS)", "query"),
    "buscar_web": ("Buscando fuentes web oficiales", "query"),
    "buscar_catalogo_datos": ("Buscando en Catálogo de Datos Abiertos", "query"),
    "consultar_recurso_datos": ("Consultando recurso abierto CKAN", "resource_id"),
    "consultar_servicios_ciudadanos": ("Consultando servicios ciudadanos", "servicio"),
}


def fmt_uyu(val: float) -> str:
    """Format a Uruguayan peso amount in citizen-friendly Spanish notation."""
    if abs(val) >= 1_000_000_000:
        return (
            f"$U {val / 1_000_000_000:,.2f} mil millones".replace(",", "X")
            .replace(".", ",")
            .replace("X", ".")
        )
    if abs(val) >= 1_000_000:
        return (
            f"$U {val / 1_000_000:,.1f} millones".replace(",", "X")
            .replace(".", ",")
            .replace("X", ".")
        )
    return f"$U {val:,.0f}".replace(",", ".")


def fmt_num_es(val: object, decimals: int = 2) -> str:
    """Format a numeric value using Spanish thousands/decimal separators."""
    try:
        num = float(val) if isinstance(val, (int, float, str)) else 0.0
    except ValueError:
        return str(val or "")
    if decimals == 0:
        return f"{num:,.0f}".replace(",", ".")
    return f"{num:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def step_category(fn_name: str) -> str:
    """Return UI category badge for a RAG tool name."""
    return _STEP_CATEGORY_MAP.get(fn_name.strip(), "web")


def describe_round_intent(round_num: int, tool_names: list[str], cits_so_far: int) -> str:
    """Build a concise Spanish sentence describing the current tool-calling round."""
    phrases: list[str] = []
    for name in tool_names:
        lbl = _ROUND_INTENT_LABELS.get(name.strip(), "fuentes oficiales")
        if lbl not in phrases:
            phrases.append(lbl)
    if not phrases:
        return "Consultando fuentes oficiales."
    joined = phrases[0] if len(phrases) == 1 else (", ".join(phrases[:-1]) + f" y {phrases[-1]}")
    if round_num <= 1 or cits_so_far == 0:
        return f"Consultando {joined}."
    return f"Contrastando información en {joined}."


def describe_step(fn_name: str, args: dict[str, object]) -> tuple[str, str]:
    """Return ``(title, detail)`` tuple describing a single tool invocation."""
    title, key = _STEP_TITLES.get(fn_name.strip(), (f"Consultando {fn_name}", "query"))
    raw_detail = args.get(key) or args.get("query") or args.get("url") or args.get("tipo") or ""
    if isinstance(raw_detail, list):
        detail = ", ".join(str(x) for x in cast("list[object]", raw_detail)[:5])
    else:
        detail = str(raw_detail).strip()
    return (title, detail[:120])


def summarize_tool_result(fn_name: str, result: dict[str, object]) -> str:
    """Summarize a tool result dict in one concise Spanish line."""
    if result.get("error"):
        return f"Aviso: {str(result['error'])[:120]}"
    if result.get("blocked_privacy"):
        return "Consulta bloqueada por protección de datos (Ley 18.331)."
    for count_key in ("total", "total_coincidentes", "total_registros", "total_pedidos"):
        raw = result.get(count_key)
        if isinstance(raw, int) and raw > 0:
            return f"{fmt_num_es(raw, 0)} registros encontrados ({fn_name})."
    for list_key in ("items", "resultados", "articulos", "proveedores", "prestaciones"):
        raw_list = result.get(list_key)
        if isinstance(raw_list, list):
            cnt = len(cast("list[object]", raw_list))
            if cnt > 0:
                return f"{cnt} resultado(s) obtenidos."
    return "Consulta completada."


def _clean_finding(text: object, max_len: int = 48) -> str:
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def extract_step_findings(fn_name: str, result: dict[str, object]) -> list[str]:
    """Extract up to 3 short pill findings from a tool output dict."""
    _ = fn_name
    if result.get("error"):
        return []
    findings: list[str] = []
    for list_key in ("items", "resultados", "articulos", "proveedores", "grupos_encontrados"):
        raw_list = result.get(list_key)
        if not isinstance(raw_list, list):
            continue
        for item_obj in cast("list[object]", raw_list)[:3]:
            if not isinstance(item_obj, dict):
                continue
            item = cast("dict[str, object]", item_obj)
            label = (
                item.get("norma")
                or item.get("titulo")
                or item.get("nombre")
                or item.get("nro_articulo")
                or item.get("organismo")
            )
            if label:
                findings.append(_clean_finding(label))
            if len(findings) >= 3:
                return findings
    return findings


def resolve_depth(message: str, depth: str, mode: str) -> str:
    """Resolve chat investigation depth ('rapido' or 'fondo')."""
    d = (depth or "auto").strip().lower()
    if d in ("rapido", "fast"):
        return "rapido"
    if d in ("fondo", "deep", "profundo") or (mode or "").strip().lower() == "detallado":
        return "fondo"
    msg = message.strip()
    if len(msg) > 125 or _DEEP_DEPTH_RE.search(msg):
        return "fondo"
    return "rapido"
