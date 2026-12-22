"""Live official state connectors (Concursa, BJN, Diario Oficial, JUTEP, ARCE RSS)."""

from __future__ import annotations

import io
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import cast

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from uruguay_claro_backend.connectors.http_client import (
    DEFAULT_USER_AGENT,
    TtlCache,
    clean_html_text,
    strip_accents,
)
from uruguay_claro_backend.core.pdf_ocr import extract_pdf_text_via_ocr

_CACHE: TtlCache[dict[str, object]] = TtlCache(max_entries=160)
_OCR_CACHE_TTL = 86400.0
_ARCE_RSS_URL = "https://www.comprasestatales.gub.uy/consultas/rss"
_ARCE_RSS_CACHE_TTL = 900.0
_ARCE_RSS_GEOBLOCK_TTL = 1800.0
_JUTEP_MAX_BYTES = 5 * 1024 * 1024
_DO_MAX_BYTES = 8 * 1024 * 1024
_MIN_TEXT_CHARS = 40

_TOKEN_4_RE = re.compile(r"[a-z0-9]{4,}")
_TOKEN_3_RE = re.compile(r"[a-z0-9]{3,}")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DO_URL_DATE_RE = re.compile(r"/diariooficial/(\d{4})/(\d{2})/(\d{2})")
_DO_NRO_RE = re.compile(r"N[º°]\s*([\d.]+)")
_DO_ITEM_RE = re.compile(r"^\d{1,3}\s*[-\u2013]\s*")
_DO_PAG_RE = re.compile(r"P[áa]g\.?\s*(\d+)")
_DO_STRIP_PAG_RE = re.compile(r"\.{3,}\s*P[áa]g\.?\s*\d+")
_PAREN_NUM_RE = re.compile(r"\((\d+)\)")
_DO_SKIP = ("Versión en línea: ISSN", "AVISOS DOCUMENTOS", "DIARIO OFICIAL", "AÑO CXX")
_DO_SECS = (
    "PODER EJECUTIVO",
    "PODER LEGISLATIVO",
    "PODER JUDICIAL",
    "ENTES AUTÓNOMOS",
    "SERVICIOS DESCENTRALIZADOS",
    "GOBIERNOS DEPARTAMENTALES",
    "ORGANISMOS PRIVADOS",
    "TRIBUNAL",
    "CORTE ELECTORAL",
    "VARIOS",
    "AVISOS",
    "MINISTERIO",
)
_DO_ORGS = ("MINISTERIO", "PRESIDENCIA", "ADMINISTRACIÓN", "CONGRESO", "INTENDENCIA", "BANCO")
_DO_SEC_MAP = {
    "indice": "indice.pdf",
    "índice": "indice.pdf",
    "documentos": "documentos.pdf",
    "um": "um.pdf",
    "ultimo_momento": "um.pdf",
    "último momento": "um.pdf",
}


def _http_json(
    url: str,
    *,
    payload: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 12.0,
) -> tuple[int, object]:
    hdrs = {"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json", **(headers or {})}
    data: bytes | None = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return int(resp.status), cast("object", json.loads(raw))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = cast("object", json.loads(body))
        except json.JSONDecodeError:
            parsed = {"raw": body[:400]}
        return exc.code, parsed


def _map_concursa_item(raw: dict[str, object]) -> dict[str, object]:
    lla_id = str(raw.get("LlaId") or "").strip()
    parts = [
        str(raw.get("CarNom") or "").strip(),
        str(raw.get("LlaTit") or raw.get("LlaDesc") or raw.get("TipTarDsc") or "").strip(),
    ]
    titulo = " - ".join(dict.fromkeys(p for p in parts if p)) or (
        f"Llamado {raw.get('LlaNum') or lla_id}"
    )
    req_exc = clean_html_text(str(raw.get("LlaReqExc") or ""))
    return {
        "id": lla_id,
        "numero": str(raw.get("LlaNum") or "").strip(),
        "titulo": titulo[:240],
        "organismo": str(raw.get("Inciso") or raw.get("LlaInc") or "").strip(),
        "unidad_ejecutora": str(raw.get("UnidadEjecutora") or raw.get("LlaUE") or "").strip(),
        "estado": str(raw.get("LlaEstWeb") or raw.get("LlaEst") or "").strip(),
        "fecha_apertura": str(raw.get("LlaFchApeIns") or "")[:10],
        "fecha_cierre": str(raw.get("LlaFchCieIns") or "")[:10],
        "salario": clean_html_text(str(raw.get("LlaRet") or ""))[:180],
        "carga_horaria": clean_html_text(str(raw.get("LlaCarHor") or ""))[:120],
        "requisitos_resumen": req_exc[:320],
        "url": f"https://www.uruguayconcursa.gub.uy/llamado/{lla_id}" if lla_id else "",
    }


def _concursa_filters(
    q_clean: str,
    est_clean: str,
    anio: int | None,
    cat_clean: str,
    limit: int,
) -> dict[str, object]:
    filtros: dict[str, object] = {"PaginaActual": 1, "CntPorPagina": limit}
    if q_clean:
        filtros["Descripcion"] = q_clean
    if est_clean and est_clean.lower() not in ("todos", "all", "*"):
        filtros["ListaLlaEstWeb"] = [strip_accents(est_clean)]
    if anio:
        filtros["Anio"] = int(anio)
    for key, token in (
        ("Afro", "afro"),
        ("Trans", "trans"),
        ("Discapacidad", "discap"),
        ("VicDelVio", "vio"),
    ):
        if token in cat_clean:
            filtros[key] = True
    return filtros


def search_uruguay_concursa_live(
    query: str = "",
    *,
    estado: str = "Abierto",
    anio: int | None = None,
    categoria_especial: str = "",
    limit: int = 10,
) -> dict[str, object]:
    """Search live public-sector job calls from Uruguay Concursa (ONSC)."""
    lim = max(1, min(int(limit or 10), 25))
    q_clean = query.strip()
    est_clean = (estado or "Abierto").strip()
    cat_clean = categoria_especial.strip().lower()
    ck = (
        "concursa_search",
        strip_accents(q_clean.lower()),
        est_clean.lower(),
        anio,
        cat_clean,
        lim,
    )
    cached = _CACHE.get(ck, 600.0)
    if cached is not None:
        return {**cached, "desde_cache": True}

    filtros = _concursa_filters(q_clean, est_clean, anio, cat_clean, lim)
    try:
        status, data = _http_json(
            "https://www.uruguayconcursa.gub.uy/api-backend/llamados/find",
            payload={"llamadosFiltros": filtros},
            headers={
                "Origin": "https://www.uruguayconcursa.gub.uy",
                "Referer": "https://www.uruguayconcursa.gub.uy/search",
            },
        )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {
            "error": f"No se pudo consultar Uruguay Concursa: {exc}",
            "llamados": [],
            "total": 0,
        }

    if status != 200 or not isinstance(data, dict):
        return {
            "error": f"Uruguay Concursa no respondió correctamente (HTTP {status}).",
            "llamados": [],
            "total": 0,
        }
    body = cast("dict[str, object]", data)
    raw_list = body.get("ListaLlamados")
    items = (
        [
            _map_concursa_item(cast("dict[str, object]", it))
            for it in cast("list[object]", raw_list)
            if isinstance(it, dict)
        ]
        if isinstance(raw_list, list)
        else []
    )
    raw_total = body.get("cntTotal")
    if isinstance(raw_total, (int, float)):
        total = int(raw_total)
    else:
        m = _PAREN_NUM_RE.search(str(body.get("Resultado") or ""))
        total = int(m.group(1)) if m else len(items)
    out: dict[str, object] = {
        "fuente": "Uruguay Concursa (ONSC)",
        "url_portal": "https://www.uruguayconcursa.gub.uy/search",
        "estado_filtrado": est_clean,
        "total": total,
        "llamados": items,
    }
    _CACHE.set(ck, out)
    return out


def get_uruguay_concursa_detail(llamado_id: str) -> dict[str, object]:
    """Fetch detailed requirements and salary for a single Uruguay Concursa call."""
    lid = "".join(ch for ch in llamado_id if ch.isdigit())
    if not lid:
        return {"error": "Se requiere un identificador numérico de llamado."}
    ck = ("concursa_detail", lid)
    cached = _CACHE.get(ck, 900.0)
    if cached is not None:
        return {**cached, "desde_cache": True}

    url = f"https://www.uruguayconcursa.gub.uy/api-backend/llamados/get/?Llaid={urllib.parse.quote(lid)}"
    try:
        status, data = _http_json(
            url,
            headers={"Referer": f"https://www.uruguayconcursa.gub.uy/llamado/{lid}"},
        )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {"error": f"Error al consultar el llamado {lid}: {exc}"}

    if status != 200 or not isinstance(data, dict):
        return {"error": f"No se pudo obtener el detalle del llamado {lid} (HTTP {status})."}
    raw_list = cast("dict[str, object]", data).get("ListaLlamados")
    if not isinstance(raw_list, list) or not raw_list or not isinstance(raw_list[0], dict):
        return {"error": f"No se encontró el llamado N° {lid} en Uruguay Concursa."}
    raw = cast("dict[str, object]", raw_list[0])
    item = _map_concursa_item(raw)
    item["requisitos"] = clean_html_text(str(raw.get("LlaReqExc") or ""))[:2200]
    item["descripcion_tareas"] = clean_html_text(
        str(raw.get("LlaConTra") or raw.get("LlaDesc") or "")
    )[:1500]
    item["medio_postulacion"] = clean_html_text(str(raw.get("LlaMedPos") or ""))[:400]
    item["regimen_incorporacion"] = clean_html_text(str(raw.get("LlaRegInc") or ""))[:300]
    out: dict[str, object] = {"fuente": "Uruguay Concursa (ONSC)", "llamado": item}
    _CACHE.set(ck, out)
    return out


def _format_bjn_date(raw_fecha: object) -> str:
    if raw_fecha is None:
        return ""
    s = str(raw_fecha).strip()
    if s.isdigit():
        try:
            return datetime.fromtimestamp(int(s) / 1000.0, tz=UTC).strftime("%Y-%m-%d")
        except (ValueError, OSError, OverflowError):
            return s
    return s[:10]


def _extract_focused_excerpt(text: str, query: str, max_len: int = 1600) -> str:
    if not text or len(text) <= max_len:
        return text
    tokens = _TOKEN_4_RE.findall(strip_accents(query.lower()))
    t_norm = strip_accents(text.lower())
    best_pos = 0
    for tok in tokens:
        idx = t_norm.find(tok)
        if idx > 80:
            best_pos = max(0, idx - 260)
            break
    if best_pos == 0:
        return text[:max_len].rstrip() + "..."
    snippet = text[best_pos : best_pos + max_len].strip()
    return f"...{snippet}{'...' if best_pos + max_len < len(text) else ''}"


def _map_bjn_hit(hit_obj: object, q_clean: str) -> dict[str, object]:
    hit = cast("dict[str, object]", hit_obj) if isinstance(hit_obj, dict) else {}
    src_raw = hit.get("_source")
    src = cast("dict[str, object]", src_raw) if isinstance(src_raw, dict) else {}
    clean_txt = clean_html_text(str(src.get("textoSensible") or src.get("texto") or ""))
    materias = src.get("materias")
    firmantes = src.get("firmantes")
    mat_list = (
        [str(m) for m in cast("list[object]", materias)[:6]] if isinstance(materias, list) else []
    )
    firm_list = (
        [str(f) for f in cast("list[object]", firmantes)[:4]] if isinstance(firmantes, list) else []
    )
    return {
        "numero": str(src.get("numero") or "").strip(),
        "fecha": _format_bjn_date(src.get("fecha")),
        "sede": str(src.get("sede") or "").strip(),
        "tipo": str(src.get("tipo") or "").strip(),
        "importancia": str(src.get("importancia") or "").strip(),
        "ficha": str(src.get("ficha") or "").strip(),
        "procedimiento": str(src.get("procedimiento") or "").strip(),
        "materias": mat_list,
        "firmantes": firm_list,
        "extracto": _extract_focused_excerpt(clean_txt, q_clean, max_len=1600),
        "texto_completo": clean_txt[:14000],
        "truncado": len(clean_txt) > 14000,
        "url": "https://bjn.poderjudicial.gub.uy/",
    }


def search_bjn_live(query: str, *, sede: str = "", limit: int = 6) -> dict[str, object]:
    """Search public rulings in Uruguay's Base de Jurisprudencia Nacional (BJN)."""
    q_clean = query.strip()
    if not q_clean:
        return {
            "error": "Se requiere un término jurídico o tema para buscar jurisprudencia.",
            "sentencias": [],
        }
    lim = max(1, min(int(limit or 6), 10))
    sede_clean = sede.strip()
    ck = ("bjn", strip_accents(q_clean.lower()), strip_accents(sede_clean.lower()), lim)
    cached = _CACHE.get(ck, 900.0)
    if cached is not None:
        return {**cached, "desde_cache": True}

    payload: dict[str, object] = {"searchQuery": q_clean, "page": 1, "size": lim}
    if sede_clean:
        payload["sedes"] = [sede_clean]
    try:
        status, data = _http_json(
            "https://bjn.poderjudicial.gub.uy/api/search",
            payload=payload,
            headers={
                "Origin": "https://bjn.poderjudicial.gub.uy",
                "Referer": "https://bjn.poderjudicial.gub.uy/",
            },
            timeout=15.0,
        )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {
            "error": f"No se pudo consultar la Base de Jurisprudencia Nacional: {exc}",
            "sentencias": [],
        }

    is_captcha = isinstance(data, dict) and bool(
        cast("dict[str, object]", data).get("requiresCaptcha")
    )
    if status == 429 or is_captcha:
        return {
            "error": (
                "La Base de Jurisprudencia Nacional limitó temporalmente las consultas "
                "automáticas. Podés consultarla directamente en https://bjn.poderjudicial.gub.uy/"
            ),
            "rate_limited": True,
            "url_portal": "https://bjn.poderjudicial.gub.uy/",
            "sentencias": [],
        }
    if status != 200 or not isinstance(data, dict):
        return {
            "error": (
                f"La Base de Jurisprudencia Nacional no respondió correctamente (HTTP {status})."
            ),
            "sentencias": [],
        }

    hits_raw = cast("dict[str, object]", data).get("hits")
    hits_obj = cast("dict[str, object]", hits_raw) if isinstance(hits_raw, dict) else {}
    total_raw = hits_obj.get("total")
    if isinstance(total_raw, dict):
        t_dict = cast("dict[str, object]", total_raw)
        total_val = int(cast("int", t_dict.get("value") or 0))
        relation = str(t_dict.get("relation") or "eq")
    else:
        total_val = int(total_raw) if isinstance(total_raw, (int, float)) else 0
        relation = "eq"
    hit_list = hits_obj.get("hits")
    sentencias = (
        [_map_bjn_hit(h, q_clean) for h in cast("list[object]", hit_list)[:lim]]
        if isinstance(hit_list, list)
        else []
    )
    out: dict[str, object] = {
        "fuente": "Base de Jurisprudencia Nacional (Poder Judicial)",
        "url_portal": "https://bjn.poderjudicial.gub.uy/",
        "query": q_clean,
        "total": total_val,
        "total_aproximado": relation == "gte",
        "sentencias": sentencias,
    }
    _CACHE.set(ck, out)
    return out


def _flush_diario_entry(
    items: list[dict[str, str]],
    cur_section: str,
    cur_org: str,
    cur_entry: str,
) -> None:
    if not cur_entry:
        return
    cleaned = _DO_STRIP_PAG_RE.sub("", cur_entry).strip()
    m_pag = _DO_PAG_RE.search(cur_entry)
    if len(cleaned) >= 12:
        items.append(
            {
                "seccion": cur_section,
                "organismo": cur_org,
                "resumen": cleaned[:320],
                "pagina": m_pag.group(1) if m_pag else "",
            }
        )


def _classify_diario_heading(ln: str, cur_section: str, cur_org: str) -> tuple[str, str]:
    if not (ln.isupper() and 4 <= len(ln) <= 80):
        return cur_section, cur_org
    if any(sec in ln for sec in _DO_SECS) and not any(org in ln for org in _DO_ORGS):
        return ln.title(), cur_org
    return cur_section, ln.title()


def _parse_diario_oficial_index_items(text: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    cur_section = ""
    cur_org = ""
    cur_entry = ""
    for raw_ln in text.splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip()
        if not ln or any(skip in ln for skip in _DO_SKIP):
            continue
        if _DO_ITEM_RE.match(ln):
            _flush_diario_entry(items, cur_section, cur_org, cur_entry)
            cur_entry = ln
        elif cur_entry:
            cur_entry = f"{cur_entry} {ln}"
            if _DO_PAG_RE.search(ln):
                _flush_diario_entry(items, cur_section, cur_org, cur_entry)
                cur_entry = ""
        else:
            cur_section, cur_org = _classify_diario_heading(ln, cur_section, cur_org)
    _flush_diario_entry(items, cur_section, cur_org, cur_entry)
    return items


def _resolve_diario_edition(fecha: str) -> tuple[str, str] | dict[str, object]:
    f_clean = fecha.strip()
    if _ISO_DATE_RE.match(f_clean):
        yyyy, mm, dd = f_clean.split("-")
        return f"https://www.impo.com.uy/diariooficial/{yyyy}/{mm}/{dd}", f_clean
    cached = _CACHE.get(("impo_do_latest_url",), 1800.0)
    if cached is not None:
        return str(cached["ed_url"]), str(cached["fecha_ed"])
    try:
        req = urllib.request.Request(
            "https://www.impo.com.uy/diariooficial",
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        with urllib.request.urlopen(req, timeout=12.0) as resp:
            final_url = resp.geturl().rstrip("/")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"error": f"No se pudo acceder al Diario Oficial de IMPO: {exc}"}
    m = _DO_URL_DATE_RE.search(final_url)
    if not m:
        return {"error": "No se pudo determinar la última edición del Diario Oficial."}
    yyyy, mm, dd = m.groups()
    ed_url = f"https://www.impo.com.uy/diariooficial/{yyyy}/{mm}/{dd}"
    fecha_ed = f"{yyyy}-{mm}-{dd}"
    _CACHE.set(("impo_do_latest_url",), {"ed_url": ed_url, "fecha_ed": fecha_ed})
    return ed_url, fecha_ed


def _load_diario_pdf(ed_url: str, fecha_ed: str, pdf_name: str) -> dict[str, object]:
    pdf_url = f"{ed_url}/{pdf_name}"
    ck = ("impo_do_pdf", fecha_ed, pdf_name)
    cached = _CACHE.get(ck, 1800.0)
    if cached is not None:
        return cached
    try:
        req = urllib.request.Request(pdf_url, headers={"User-Agent": DEFAULT_USER_AGENT})
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            raw = resp.read(_DO_MAX_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"error": f"No se pudo descargar el Diario Oficial ({fecha_ed}): {exc}"}
    if len(raw) < 200 or not raw[:8].startswith(b"%PDF"):
        return {
            "error": f"No hay edición publicada de {pdf_name} para la fecha {fecha_ed}.",
            "fecha_edicion": fecha_ed,
            "url_edicion": ed_url,
        }
    try:
        reader = PdfReader(io.BytesIO(raw[:_DO_MAX_BYTES]))
        max_pages = 8 if pdf_name == "indice.pdf" else 12
        text = "\n".join((p.extract_text() or "") for p in reader.pages[:max_pages])
        total_pages = len(reader.pages)
    except (PdfReadError, ValueError, OSError, KeyError) as exc:
        return {"error": f"No se pudo leer el PDF del Diario Oficial: {exc}"}

    metodo = "texto_digital"
    if len(text.strip()) < _MIN_TEXT_CHARS:
        ocr_txt = (
            extract_pdf_text_via_ocr(raw[:_DO_MAX_BYTES], filename=f"DO_{fecha_ed}_{pdf_name}")
            .get("texto", "")
            .strip()
        )
        if len(ocr_txt) >= _MIN_TEXT_CHARS:
            text = ocr_txt
            metodo = "ocr_visual"
    items = _parse_diario_oficial_index_items(text) if pdf_name == "indice.pdf" else []
    m_nro = _DO_NRO_RE.search(text)
    parsed: dict[str, object] = {
        "fecha_edicion": fecha_ed,
        "numero_edicion": m_nro.group(1) if m_nro else "",
        "seccion": pdf_name.replace(".pdf", ""),
        "total_paginas": total_pages,
        "url_edicion": ed_url,
        "url_pdf": pdf_url,
        "metodo_lectura": metodo,
        "items": items,
        "full_text": text[:16000],
    }
    _CACHE.set(ck, parsed)
    return parsed


def fetch_diario_oficial_live(
    *,
    fecha: str = "",
    seccion: str = "indice",
    query: str = "",
) -> dict[str, object]:
    """Fetch and parse IMPO Diario Oficial PDF (indice, documentos, or um)."""
    pdf_name = _DO_SEC_MAP.get((seccion or "indice").strip().lower(), "indice.pdf")
    resolved = _resolve_diario_edition(fecha)
    if isinstance(resolved, dict):
        return resolved
    ed_url, fecha_ed = resolved
    parsed = _load_diario_pdf(ed_url, fecha_ed, pdf_name)
    if "error" in parsed:
        return parsed

    raw_items = cast("list[dict[str, str]]", parsed["items"])
    full_text = str(parsed["full_text"])
    q_clean = query.strip()
    if q_clean:
        q_tokens = _TOKEN_3_RE.findall(strip_accents(q_clean.lower()))
        items_out = [
            it
            for it in raw_items
            if any(
                t in strip_accents(f"{it['seccion']} {it['organismo']} {it['resumen']}".lower())
                for t in q_tokens
            )
        ][:20]
        extracto = _extract_focused_excerpt(full_text, q_clean, max_len=4500)
    else:
        items_out = raw_items[:25]
        extracto = full_text[:5000]
    return {
        "fuente": "IMPO - Diario Oficial",
        "fecha_edicion": parsed["fecha_edicion"],
        "numero_edicion": parsed["numero_edicion"],
        "seccion": parsed["seccion"],
        "total_paginas": parsed["total_paginas"],
        "url_edicion": parsed["url_edicion"],
        "url_pdf": parsed["url_pdf"],
        "metodo_lectura": parsed.get("metodo_lectura", "texto_digital"),
        "items": items_out,
        "extracto": extracto,
    }


def _is_allowed_jutep_pdf_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url.strip())
    except ValueError:
        return False
    if parsed.scheme.lower() != "https":
        return False
    host = (parsed.hostname or "").lower()
    if host not in ("www.gub.uy", "gub.uy"):
        return False
    path_l = parsed.path.lower()
    return path_l.startswith("/junta-transparencia-etica-publica/") and path_l.endswith(".pdf")


def read_jutep_pdf_live(url_pdf: str, *, allow_ocr: bool = True) -> dict[str, object]:
    """Safely download and extract text from an official JUTEP declaration PDF."""
    url = url_pdf.strip()
    if not _is_allowed_jutep_pdf_url(url):
        return {
            "error": (
                "Solo se permiten PDFs oficiales publicados en "
                "gub.uy/junta-transparencia-etica-publica."
            )
        }
    ck = ("jutep_pdf", url)
    cached = _CACHE.get(ck, _OCR_CACHE_TTL)
    if cached is not None:
        return {**cached, "desde_cache": True}

    try:
        req = urllib.request.Request(url, headers={"User-Agent": DEFAULT_USER_AGENT})
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            cl = str(resp.headers.get("Content-Length") or "")
            if cl.isdigit() and int(cl) > _JUTEP_MAX_BYTES:
                return {
                    "error": "El PDF supera el tamaño máximo para lectura automática.",
                    "url_pdf": url,
                }
            raw = resp.read(_JUTEP_MAX_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"error": f"No se pudo leer el PDF oficial de JUTEP: {exc}", "url_pdf": url}

    if len(raw) > _JUTEP_MAX_BYTES:
        return {"error": "El PDF supera el tamaño máximo para lectura automática.", "url_pdf": url}
    try:
        reader = PdfReader(io.BytesIO(raw))
        pages_text = [t for p in reader.pages[:12] if (t := (p.extract_text() or "")).strip()]
        total_pages = len(reader.pages)
    except (PdfReadError, ValueError, OSError, KeyError) as exc:
        return {"error": f"No se pudo leer el PDF oficial de JUTEP: {exc}", "url_pdf": url}

    full = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", "\n\n".join(pages_text))).strip()
    if len(full) >= _MIN_TEXT_CHARS:
        out: dict[str, object] = {
            "url_pdf": url,
            "paginas": total_pages,
            "sin_texto_extraible": False,
            "metodo_lectura": "texto_digital",
            "texto": full[:7500],
        }
        _CACHE.set(ck, out)
        return out

    if allow_ocr:
        fname = urllib.parse.unquote(url.rsplit("/", 1)[-1]) or "declaracion_jutep.pdf"
        ocr_res = extract_pdf_text_via_ocr(raw, filename=fname)
        ocr_txt = ocr_res.get("texto", "").strip()
        if len(ocr_txt) >= _MIN_TEXT_CHARS:
            out_ocr: dict[str, object] = {
                "url_pdf": url,
                "paginas": total_pages,
                "sin_texto_extraible": False,
                "metodo_lectura": "ocr_visual",
                "texto": ocr_txt[:8500],
            }
            _CACHE.set(ck, out_ocr)
            return out_ocr
        return {
            "url_pdf": url,
            "paginas": total_pages,
            "sin_texto_extraible": True,
            "metodo_lectura": "sin_texto",
            "texto": "",
            "nota": "Este PDF oficial es una imagen escaneada y no se pudo leer automáticamente.",
            "ocr_error": ocr_res.get("error", ""),
        }
    return {
        "url_pdf": url,
        "paginas": total_pages,
        "sin_texto_extraible": True,
        "metodo_lectura": "sin_texto",
        "texto": "",
        "nota": "Este PDF oficial está escaneado como imagen.",
    }


def _filter_rss_items(items: list[dict[str, str]], q_norm: str, limit: int) -> list[dict[str, str]]:
    if not q_norm:
        return items[:limit]
    toks = [t for t in q_norm.split() if len(t) >= 2]
    return [
        it
        for it in items
        if all(
            t in strip_accents(f"{it.get('titulo', '')} {it.get('descripcion', '')}".lower())
            for t in toks
        )
    ][:limit]


def _parse_rss_xml(xml_text: str) -> list[dict[str, str]]:
    root = ET.fromstring(xml_text)
    parsed: list[dict[str, str]] = []
    for elem in root.iter():
        if elem.tag.split("}", 1)[-1].lower() != "item":
            continue
        item_map = {
            child.tag.split("}", 1)[-1].lower(): (child.text or "").strip() for child in elem
        }
        titulo = clean_html_text(item_map.get("title", ""))
        link = item_map.get("link", "").strip()
        if titulo or link:
            parsed.append(
                {
                    "titulo": titulo[:260],
                    "descripcion": clean_html_text(item_map.get("description", ""))[:400],
                    "fecha_publicacion": item_map.get("pubdate", "").strip(),
                    "url": link or "https://www.comprasestatales.gub.uy",
                }
            )
    return parsed


def fetch_arce_rss_live(query: str = "", limit: int = 10) -> dict[str, object]:
    """Fetch live open calls from ARCE Compras Estatales RSS feed with geo-block caching."""
    lim = max(1, min(int(limit or 10), 25))
    q_norm = strip_accents(query.strip().lower())
    ck = ("arce_rss_live",)

    raw_feed = _CACHE.get(ck, _ARCE_RSS_GEOBLOCK_TTL)
    if raw_feed is not None:
        if raw_feed.get("geo_blocked"):
            return dict(raw_feed)
        fresh = _CACHE.get(ck, _ARCE_RSS_CACHE_TTL)
        if fresh is not None:
            filtered = _filter_rss_items(
                cast("list[dict[str, str]]", fresh["llamados"]), q_norm, lim
            )
            return {
                "geo_blocked": False,
                "url_fuente": _ARCE_RSS_URL,
                "total": len(filtered),
                "llamados": filtered,
                "desde_cache": True,
            }

    req = urllib.request.Request(
        _ARCE_RSS_URL,
        headers={
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            xml_text = resp.read().decode("utf-8", errors="replace")
        parsed = _parse_rss_xml(xml_text)
    except (urllib.error.URLError, TimeoutError, OSError, ET.ParseError) as exc:
        blocked: dict[str, object] = {
            "geo_blocked": True,
            "url_fuente": _ARCE_RSS_URL,
            "llamados": [],
            "error": (
                "Portal directo de Compras Estatales no accesible desde esta ubicación "
                f"({type(exc).__name__})."
            ),
        }
        _CACHE.set(ck, blocked)
        return dict(blocked)

    _CACHE.set(ck, {"geo_blocked": False, "url_fuente": _ARCE_RSS_URL, "llamados": parsed})
    filtered = _filter_rss_items(parsed, q_norm, lim)
    return {
        "geo_blocked": False,
        "url_fuente": _ARCE_RSS_URL,
        "total": len(filtered),
        "llamados": filtered,
        "desde_cache": False,
    }
