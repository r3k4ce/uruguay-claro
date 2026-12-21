"""Live official state source connectors for Uruguay Claro v7.0.

Covers:
1. Uruguay Concursa (ONSC) — open public-sector job calls & call details (REST JSON).
2. Poder Judicial — Base de Jurisprudencia Nacional (BJN — JSON search API).
3. IMPO — Diario Oficial del día (latest edition PDF parsed via pypdf).
4. JUTEP — On-demand official sworn declaration PDF reader (strict URL whitelist).
5. ARCE Compras Estatales — Live RSS feed for open calls (graceful geo-block cache).

All connectors use bounded timeouts, thread-safe LRU TTL caches, and strict
error/rate-limit handling (never bypassing CAPTCHAs or access controls).
"""

from __future__ import annotations

import base64
import html
import io
import json
import os
import re
import ssl
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any

from pypdf import PdfReader

from env_loader import load_dotenv

load_dotenv()

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

_CACHE_LOCK = threading.Lock()
_CACHE: OrderedDict[tuple[Any, ...], tuple[float, Any]] = OrderedDict()
_CACHE_MAX_ENTRIES = 160


def _cache_get(key: tuple[Any, ...], ttl_seconds: int) -> Any | None:
    now = time.time()
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if entry and (now - entry[0]) < ttl_seconds:
            _CACHE.move_to_end(key)
            return entry[1]
    return None


def _cache_set(key: tuple[Any, ...], value: Any) -> None:
    now = time.time()
    with _CACHE_LOCK:
        _CACHE[key] = (now, value)
        _CACHE.move_to_end(key)
        while len(_CACHE) > _CACHE_MAX_ENTRIES:
            _CACHE.popitem(last=False)


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def _clean_html_text(raw: str) -> str:
    if not raw:
        return ""
    s = re.sub(r"<(br|p|div|li|tr)\b[^>]*>", "\n", raw, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _http_json(
    url: str,
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 12,
) -> tuple[int, Any]:
    hdrs = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    if headers:
        hdrs.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(body)
        except Exception:
            parsed = {"raw": body[:400]}
        return exc.code, parsed


# ==============================================================================
# 1. Uruguay Concursa (ONSC) — Empleo público
# ==============================================================================

def _map_concursa_item(raw: dict[str, Any]) -> dict[str, Any]:
    lla_id = str(raw.get("LlaId") or "").strip()
    titulo_parts = [
        str(raw.get("CarNom") or "").strip(),
        str(raw.get("LlaTit") or raw.get("LlaDesc") or raw.get("TipTarDsc") or "").strip(),
    ]
    titulo = " — ".join(dict.fromkeys(p for p in titulo_parts if p)) or f"Llamado {raw.get('LlaNum') or lla_id}"
    req_exc = _clean_html_text(str(raw.get("LlaReqExc") or ""))
    return {
        "id": lla_id,
        "numero": str(raw.get("LlaNum") or "").strip(),
        "titulo": titulo[:240],
        "organismo": str(raw.get("Inciso") or raw.get("LlaInc") or "").strip(),
        "unidad_ejecutora": str(raw.get("UnidadEjecutora") or raw.get("LlaUE") or "").strip(),
        "estado": str(raw.get("LlaEstWeb") or raw.get("LlaEst") or "").strip(),
        "fecha_apertura": str(raw.get("LlaFchApeIns") or "")[:10],
        "fecha_cierre": str(raw.get("LlaFchCieIns") or "")[:10],
        "salario": _clean_html_text(str(raw.get("LlaRet") or ""))[:180],
        "carga_horaria": _clean_html_text(str(raw.get("LlaCarHor") or ""))[:140],
        "lugar": _clean_html_text(str(raw.get("LlaLugDes") or ""))[:220],
        "requisitos": req_exc[:500] if req_exc else "",
        "cuota_afro": bool(raw.get("LlaAfro")),
        "cuota_discapacidad": bool(raw.get("LlaDisc")),
        "cuota_trans": bool(raw.get("LlaTrans")),
        "url": f"https://www.uruguayconcursa.gub.uy/llamado/{lla_id}" if lla_id else "https://www.uruguayconcursa.gub.uy/search",
    }


def search_uruguay_concursa_live(
    query: str = "",
    estado: str = "Abierto",
    anio: int | None = None,
    categoria_especial: str = "",
    limit: int = 10,
) -> dict[str, Any]:
    """Search live public-sector job calls from Uruguay Concursa (ONSC)."""
    lim = max(1, min(int(limit or 10), 25))
    q_clean = (query or "").strip()
    est_clean = (estado or "Abierto").strip()
    cat_clean = (categoria_especial or "").strip().lower()

    cache_key = ("concursa_search", _strip_accents(q_clean.lower()), est_clean.lower(), anio, cat_clean, lim)
    cached = _cache_get(cache_key, ttl_seconds=600)
    if cached is not None:
        return dict(cached, desde_cache=True)

    filtros: dict[str, Any] = {
        "PaginaActual": 1,
        "CntPorPagina": lim,
    }
    if q_clean:
        filtros["Descripcion"] = q_clean
    if est_clean and est_clean.lower() not in ("todos", "all", "*"):
        filtros["ListaLlaEstWeb"] = [_strip_accents(est_clean)]
    if anio:
        try:
            filtros["Anio"] = int(anio)
        except (TypeError, ValueError):
            pass
    if cat_clean:
        if "afro" in cat_clean:
            filtros["Afro"] = True
        if "trans" in cat_clean:
            filtros["Trans"] = True
        if "discap" in cat_clean:
            filtros["Discapacidad"] = True
        if "vic" in cat_clean or "vio" in cat_clean:
            filtros["VicDelVio"] = True

    try:
        status, data = _http_json(
            "https://www.uruguayconcursa.gub.uy/api-backend/llamados/find",
            payload={"llamadosFiltros": filtros},
            headers={
                "Origin": "https://www.uruguayconcursa.gub.uy",
                "Referer": "https://www.uruguayconcursa.gub.uy/search",
            },
            timeout=12,
        )
        if status != 200 or not isinstance(data, dict):
            return {"error": f"Uruguay Concursa no respondió correctamente (HTTP {status}).", "llamados": [], "total": 0}
        raw_list = data.get("ListaLlamados") or []
        items = [_map_concursa_item(it) for it in raw_list if isinstance(it, dict)]
        total = data.get("cntTotal")
        if total is None:
            m = re.search(r"\((\d+)\)", str(data.get("Resultado") or ""))
            total = int(m.group(1)) if m else len(items)
        else:
            try:
                total = int(total)
            except (TypeError, ValueError):
                total = len(items)

        out = {
            "fuente": "Uruguay Concursa (ONSC)",
            "url_portal": "https://www.uruguayconcursa.gub.uy/search",
            "estado_filtrado": est_clean,
            "total": total,
            "llamados": items,
        }
        _cache_set(cache_key, out)
        return out
    except Exception as exc:
        return {"error": f"No se pudo consultar Uruguay Concursa: {exc}", "llamados": [], "total": 0}


def get_uruguay_concursa_detail(llamado_id: str) -> dict[str, Any]:
    """Fetch detailed requirements, salary, and dates for a single Uruguay Concursa call."""
    lid = "".join(ch for ch in str(llamado_id or "") if ch.isdigit())
    if not lid:
        return {"error": "Se requiere un identificador numérico de llamado."}

    cache_key = ("concursa_detail", lid)
    cached = _cache_get(cache_key, ttl_seconds=900)
    if cached is not None:
        return dict(cached, desde_cache=True)

    url = f"https://www.uruguayconcursa.gub.uy/api-backend/llamados/get/?Llaid={urllib.parse.quote(lid)}"
    try:
        status, data = _http_json(
            url,
            payload=None,
            headers={"Referer": f"https://www.uruguayconcursa.gub.uy/llamado/{lid}"},
            timeout=12,
        )
        if status != 200 or not isinstance(data, dict):
            return {"error": f"No se pudo obtener el detalle del llamado {lid} (HTTP {status})."}
        raw_list = data.get("ListaLlamados") or []
        if not raw_list:
            return {"error": f"No se encontró el llamado N° {lid} en Uruguay Concursa."}
        raw = raw_list[0]
        item = _map_concursa_item(raw)
        item["requisitos"] = _clean_html_text(str(raw.get("LlaReqExc") or ""))[:2200]
        item["descripcion_tareas"] = _clean_html_text(str(raw.get("LlaConTra") or raw.get("LlaDesc") or ""))[:1500]
        item["medio_postulacion"] = _clean_html_text(str(raw.get("LlaMedPos") or ""))[:400]
        item["regimen_incorporacion"] = _clean_html_text(str(raw.get("LlaRegInc") or ""))[:300]
        out = {"fuente": "Uruguay Concursa (ONSC)", "llamado": item}
        _cache_set(cache_key, out)
        return out
    except Exception as exc:
        return {"error": f"Error al consultar el llamado {lid}: {exc}"}


# ==============================================================================
# 2. Poder Judicial — Base de Jurisprudencia Nacional (BJN)
# ==============================================================================

def _format_bjn_date(raw_fecha: Any) -> str:
    if raw_fecha is None:
        return ""
    s = str(raw_fecha).strip()
    if s.isdigit():
        try:
            ms = int(s)
            dt = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
            return dt.strftime("%Y-%m-%d")
        except Exception:
            return s
    return s[:10]


def _extract_focused_excerpt(text: str, query: str, max_len: int = 1600) -> str:
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    q_norm = _strip_accents((query or "").lower())
    tokens = [t for t in re.findall(r"[a-z0-9]{4,}", q_norm)]
    t_norm = _strip_accents(text.lower())
    best_pos = 0
    for tok in tokens:
        idx = t_norm.find(tok)
        if idx > 80:
            best_pos = max(0, idx - 260)
            break
    if best_pos == 0:
        return text[:max_len].rstrip() + "…"
    snippet = text[best_pos : best_pos + max_len].strip()
    return ("…" if best_pos > 0 else "") + snippet + ("…" if best_pos + max_len < len(text) else "")


def search_bjn_live(
    query: str,
    sede: str = "",
    limit: int = 6,
) -> dict[str, Any]:
    """Search public rulings in Uruguay's Base de Jurisprudencia Nacional (BJN)."""
    q_clean = (query or "").strip()
    if not q_clean:
        return {"error": "Se requiere un término jurídico o tema para buscar jurisprudencia.", "sentencias": []}
    lim = max(1, min(int(limit or 6), 10))
    sede_clean = (sede or "").strip()

    cache_key = ("bjn", _strip_accents(q_clean.lower()), _strip_accents(sede_clean.lower()), lim)
    cached = _cache_get(cache_key, ttl_seconds=900)
    if cached is not None:
        return dict(cached, desde_cache=True)

    payload: dict[str, Any] = {
        "searchQuery": q_clean,
        "page": 1,
        "size": lim,
    }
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
            timeout=15,
        )
        if status == 429 or (isinstance(data, dict) and data.get("requiresCaptcha")):
            return {
                "error": (
                    "La Base de Jurisprudencia Nacional limitó temporalmente las consultas automáticas. "
                    "Podés consultarla directamente en https://bjn.poderjudicial.gub.uy/"
                ),
                "rate_limited": True,
                "url_portal": "https://bjn.poderjudicial.gub.uy/",
                "sentencias": [],
            }
        if status != 200 or not isinstance(data, dict):
            return {
                "error": f"La Base de Jurisprudencia Nacional no respondió correctamente (HTTP {status}).",
                "sentencias": [],
            }

        hits_obj = data.get("hits") or {}
        total_obj = hits_obj.get("total") or {}
        total_val = int(total_obj.get("value") or 0) if isinstance(total_obj, dict) else int(total_obj or 0)
        relation = total_obj.get("relation", "eq") if isinstance(total_obj, dict) else "eq"
        sentencias: list[dict[str, Any]] = []
        for h in (hits_obj.get("hits") or [])[:lim]:
            src = h.get("_source") or {}
            clean_txt = _clean_html_text(str(src.get("textoSensible") or src.get("texto") or ""))
            excerpt = _extract_focused_excerpt(clean_txt, q_clean, max_len=1600)
            materias = src.get("materias") or []
            if isinstance(materias, str):
                materias = [materias]
            firmantes = src.get("firmantes") or []
            if isinstance(firmantes, str):
                firmantes = [firmantes]
            temas_raw = src.get("tematizaciones") or []
            if isinstance(temas_raw, (str, dict)):
                temas_raw = [temas_raw]
            temas_clean: list[str] = []
            for t in temas_raw:
                if isinstance(t, dict):
                    val = str(t.get("ruta") or t.get("abstract") or "").strip()
                else:
                    val = str(t or "").strip()
                if val:
                    temas_clean.append(val[:140])
                if len(temas_clean) >= 4:
                    break
            sentencias.append(
                {
                    "numero": str(src.get("numero") or "").strip(),
                    "fecha": _format_bjn_date(src.get("fecha")),
                    "sede": str(src.get("sede") or "").strip(),
                    "tipo": str(src.get("tipo") or "").strip(),
                    "importancia": str(src.get("importancia") or "").strip(),
                    "ficha": str(src.get("ficha") or "").strip(),
                    "procedimiento": str(src.get("procedimiento") or "").strip(),
                    "materias": [str(m) for m in materias[:6]],
                    "firmantes": [str(f) for f in firmantes[:4]],
                    "tematizaciones": temas_clean,
                    "extracto": excerpt,
                    "texto_completo": clean_txt[:14000],
                    "truncado": len(clean_txt) > 14000,
                    "url": "https://bjn.poderjudicial.gub.uy/",
                }
            )
        out = {
            "fuente": "Base de Jurisprudencia Nacional (Poder Judicial)",
            "url_portal": "https://bjn.poderjudicial.gub.uy/",
            "query": q_clean,
            "total": total_val,
            "total_aproximado": relation == "gte",
            "sentencias": sentencias,
        }
        _cache_set(cache_key, out)
        return out
    except Exception as exc:
        return {"error": f"No se pudo consultar la Base de Jurisprudencia Nacional: {exc}", "sentencias": []}


# ==============================================================================
# 3. IMPO — Diario Oficial del día (PDF via pypdf)
# ==============================================================================

def _parse_diario_oficial_index_items(text: str) -> list[dict[str, str]]:
    """Parse structured entries from IMPO Diario Oficial indice.pdf text."""
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (text or "").splitlines()]
    items: list[dict[str, str]] = []
    cur_section = ""
    cur_org = ""
    cur_entry = ""

    def _flush() -> None:
        nonlocal cur_entry
        if not cur_entry:
            return
        cleaned = re.sub(r"\.{3,}\s*P[áa]g\.?\s*\d+", "", cur_entry).strip()
        m_pag = re.search(r"P[áa]g\.?\s*(\d+)", cur_entry)
        pag = m_pag.group(1) if m_pag else ""
        if len(cleaned) >= 12:
            items.append(
                {
                    "seccion": cur_section,
                    "organismo": cur_org,
                    "resumen": cleaned[:320],
                    "pagina": pag,
                }
            )
        cur_entry = ""

    for ln in lines:
        if not ln:
            continue
        if any(skip in ln for skip in ("Versión en línea: ISSN", "AVISOS DOCUMENTOS", "DIARIO OFICIAL", "AÑO CXX")):
            continue
        if re.match(r"^\d{1,3}\s*[-–]\s*", ln):
            _flush()
            cur_entry = ln
        elif cur_entry:
            cur_entry += " " + ln
            if re.search(r"P[áa]g\.?\s*\d+\s*$", ln):
                _flush()
        elif ln.isupper() and 4 <= len(ln) <= 80:
            if any(sec in ln for sec in ("PODER EJECUTIVO", "PODER LEGISLATIVO", "PODER JUDICIAL", "ENTES AUTÓNOMOS", "SERVICIOS DESCENTRALIZADOS", "GOBIERNOS DEPARTAMENTALES", "ORGANISMOS PRIVADOS", "TRIBUNAL", "CORTE ELECTORAL", "VARIOS", "AVISOS", "MINISTERIO")):
                if "MINISTERIO" in ln or "PRESIDENCIA" in ln or "ADMINISTRACIÓN" in ln or "CONGRESO" in ln or "INTENDENCIA" in ln or "BANCO" in ln:
                    cur_org = ln.title()
                else:
                    cur_section = ln.title()
            else:
                cur_org = ln.title()
    _flush()
    return items


def fetch_diario_oficial_live(
    fecha: str = "",
    seccion: str = "indice",
    query: str = "",
) -> dict[str, Any]:
    """Fetch and parse IMPO Diario Oficial PDF (indice.pdf, documentos.pdf, or um.pdf)."""
    sec_map = {
        "indice": "indice.pdf",
        "índice": "indice.pdf",
        "documentos": "documentos.pdf",
        "um": "um.pdf",
        "ultimo_momento": "um.pdf",
        "último momento": "um.pdf",
    }
    pdf_name = sec_map.get((seccion or "indice").strip().lower(), "indice.pdf")
    f_clean = (fecha or "").strip()
    q_clean = (query or "").strip()

    # Resolve edition URL/date
    if re.match(r"^\d{4}-\d{2}-\d{2}$", f_clean):
        yyyy, mm, dd = f_clean.split("-")
        ed_url = f"https://www.impo.com.uy/diariooficial/{yyyy}/{mm}/{dd}"
        fecha_ed = f_clean
    else:
        cached_latest = _cache_get(("impo_do_latest_url",), ttl_seconds=1800)
        if cached_latest:
            ed_url, fecha_ed = cached_latest
        else:
            try:
                req = urllib.request.Request("https://www.impo.com.uy/diariooficial", headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=12, context=_SSL_CTX) as resp:
                    final_url = resp.geturl().rstrip("/")
                m = re.search(r"/diariooficial/(\d{4})/(\d{2})/(\d{2})", final_url)
                if not m:
                    return {"error": "No se pudo determinar la última edición del Diario Oficial."}
                yyyy, mm, dd = m.groups()
                ed_url = f"https://www.impo.com.uy/diariooficial/{yyyy}/{mm}/{dd}"
                fecha_ed = f"{yyyy}-{mm}-{dd}"
                _cache_set(("impo_do_latest_url",), (ed_url, fecha_ed))
            except Exception as exc:
                return {"error": f"No se pudo acceder al Diario Oficial de IMPO: {exc}"}

    pdf_url = f"{ed_url}/{pdf_name}"
    cache_key = ("impo_do_pdf", fecha_ed, pdf_name)
    parsed = _cache_get(cache_key, ttl_seconds=1800)
    if parsed is None:
        max_bytes = 8 * 1024 * 1024
        try:
            req = urllib.request.Request(pdf_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20, context=_SSL_CTX) as resp:
                raw = resp.read(max_bytes + 1)
            if len(raw) < 200 or not raw[:8].startswith(b"%PDF"):
                return {
                    "error": f"No hay edición publicada de {pdf_name} para la fecha {fecha_ed}.",
                    "fecha_edicion": fecha_ed,
                    "url_edicion": ed_url,
                }
            reader = PdfReader(io.BytesIO(raw[:max_bytes]))
            max_pages = 8 if pdf_name == "indice.pdf" else 12
            text = "\n".join((p.extract_text() or "") for p in reader.pages[:max_pages])
            metodo_lectura = "texto_digital"
            if len(text.strip()) < 40:
                ocr_res = _ocr_pdf_openrouter(raw[:max_bytes], filename=f"DO_{fecha_ed}_{pdf_name}")
                ocr_txt = (ocr_res.get("texto") or "").strip()
                if len(ocr_txt) >= 40:
                    text = ocr_txt
                    metodo_lectura = "ocr_visual"
            items = _parse_diario_oficial_index_items(text) if pdf_name == "indice.pdf" else []
            m_nro = re.search(r"N[º°]\s*([\d.]+)", text)
            parsed = {
                "fecha_edicion": fecha_ed,
                "numero_edicion": m_nro.group(1) if m_nro else "",
                "seccion": pdf_name.replace(".pdf", ""),
                "total_paginas": len(reader.pages),
                "url_edicion": ed_url,
                "url_pdf": pdf_url,
                "metodo_lectura": metodo_lectura,
                "items": items,
                "full_text": text[:16000],
            }
            _cache_set(cache_key, parsed)
        except Exception as exc:
            return {"error": f"No se pudo descargar o leer el Diario Oficial ({fecha_ed}): {exc}"}

    items_out = list(parsed["items"])
    extracto = parsed["full_text"][:5000]
    if q_clean:
        q_norm = _strip_accents(q_clean.lower())
        q_tokens = [t for t in re.findall(r"[a-z0-9]{3,}", q_norm)]
        if items_out:
            matched_items = [
                it for it in items_out
                if any(t in _strip_accents(f"{it['seccion']} {it['organismo']} {it['resumen']}".lower()) for t in q_tokens)
            ]
            items_out = matched_items[:20]
        extracto = _extract_focused_excerpt(parsed["full_text"], q_clean, max_len=4500)
    else:
        items_out = items_out[:25]

    return {
        "fuente": "IMPO — Diario Oficial",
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


# ==============================================================================
# 4. OCR visual ligero (OpenRouter Mistral-OCR) + JUTEP PDF reader
# ==============================================================================

_OCR_CACHE_TTL = 86400  # 24 horas


def _clean_ocr_markdown(text: str) -> str:
    """Strip <file> wrappers, empty Markdown table rows, and excess blank lines."""
    if not text:
        return ""
    s = re.sub(r"</?file\b[^>]*>", "", text, flags=re.I)
    cleaned_lines: list[str] = []
    for raw_ln in s.splitlines():
        ln = raw_ln.strip()
        if ln.startswith("|") and ln.endswith("|"):
            cells = [c.strip() for c in ln.strip("|").split("|")]
            # Preserve markdown table separator rows only if not redundant; drop completely empty rows
            non_empty = [c for c in cells if c and c not in ('"', "'", "''", '""', "—", "-")]
            if not non_empty:
                continue
            if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
                # Keep table divider only right after a header line
                if cleaned_lines and cleaned_lines[-1].startswith("|"):
                    cleaned_lines.append(ln)
                continue
            cleaned_lines.append(ln)
        else:
            cleaned_lines.append(raw_ln.rstrip())
    out = "\n".join(cleaned_lines)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out


def _ocr_pdf_openrouter(pdf_bytes: bytes, filename: str = "documento.pdf") -> dict[str, Any]:
    """Extract Markdown verbatim from scanned/rotated PDFs via OpenRouter Mistral-OCR file-parser."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        return {"error": "No está configurada la lectura visual de documentos."}
    if not pdf_bytes or len(pdf_bytes) < 200:
        return {"error": "El archivo PDF está vacío o incompleto."}

    b64_pdf = base64.b64encode(pdf_bytes).decode("ascii")
    payload = {
        "model": "qwen/qwen3.5-9b",
        "temperature": 0.0,
        "max_tokens": 16,
        "reasoning": {"enabled": False},
        "plugins": [{"id": "file-parser", "pdf": {"engine": "mistral-ocr"}}],
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "OK"},
                    {
                        "type": "file",
                        "file": {
                            "filename": filename[:80] or "documento.pdf",
                            "file_data": f"data:application/pdf;base64,{b64_pdf}",
                        },
                    },
                ],
            }
        ],
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://uruguay-claro.local",
            "X-Title": "Uruguay Claro",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=45, context=_SSL_CTX) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        choices = data.get("choices") or []
        if not choices:
            return {"error": "El servicio de lectura visual no devolvió contenido."}
        msg = choices[0].get("message") or {}
        anns = msg.get("annotations") or []
        texts: list[str] = []
        for ann in anns:
            file_obj = (ann or {}).get("file") or {}
            content_items = file_obj.get("content") or []
            if isinstance(content_items, list):
                for item in content_items:
                    if isinstance(item, dict) and item.get("type") == "text" and item.get("text"):
                        texts.append(str(item["text"]))
        if not texts:
            return {"error": "No se encontró texto legible en las páginas escaneadas."}
        joined = "\n\n--- Página siguiente ---\n\n".join(texts)
        cleaned = _clean_ocr_markdown(joined)
        if len(cleaned) < 40:
            return {"error": "No se pudo extraer suficiente texto legible del documento escaneado."}
        return {
            "texto": cleaned,
            "metodo_lectura": "ocr_visual",
        }
    except urllib.error.HTTPError as exc:
        return {"error": f"El servicio de lectura visual devolvió HTTP {exc.code}."}
    except Exception as exc:
        return {"error": f"No se pudo completar la lectura visual del PDF: {exc}"}


def _is_allowed_jutep_pdf_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    if host not in ("www.gub.uy", "gub.uy"):
        return False
    path_l = (parsed.path or "").lower()
    return path_l.startswith("/junta-transparencia-etica-publica/") and path_l.endswith(".pdf")


def read_jutep_pdf_live(url_pdf: str, allow_ocr: bool = True) -> dict[str, Any]:
    """Safely download and extract text from an official JUTEP declaration PDF (with OCR fallback)."""
    url = (url_pdf or "").strip()
    if not _is_allowed_jutep_pdf_url(url):
        return {"error": "Solo se permiten PDFs oficiales publicados en gub.uy/junta-transparencia-etica-publica."}

    cache_key = ("jutep_pdf", url)
    cached = _cache_get(cache_key, ttl_seconds=_OCR_CACHE_TTL)
    if cached is not None:
        return dict(cached, desde_cache=True)

    max_bytes = 5 * 1024 * 1024
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20, context=_SSL_CTX) as resp:
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > max_bytes:
                return {
                    "error": "El PDF supera el tamaño máximo para lectura automática. Podés abrirlo directamente en el enlace oficial.",
                    "url_pdf": url,
                }
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                return {
                    "error": "El PDF supera el tamaño máximo para lectura automática.",
                    "url_pdf": url,
                }
        reader = PdfReader(io.BytesIO(raw))
        pages_text = []
        for p in reader.pages[:12]:
            t = p.extract_text() or ""
            if t.strip():
                pages_text.append(t)
        full = re.sub(r"[ \t]+", " ", "\n\n".join(pages_text))
        full = re.sub(r"\n{3,}", "\n\n", full).strip()

        if len(full) >= 40:
            out = {
                "url_pdf": url,
                "paginas": len(reader.pages),
                "sin_texto_extraible": False,
                "metodo_lectura": "texto_digital",
                "texto": full[:7500],
            }
            _cache_set(cache_key, out)
            return out

        if allow_ocr:
            fname = urllib.parse.unquote(url.rsplit("/", 1)[-1]) or "declaracion_jutep.pdf"
            ocr_res = _ocr_pdf_openrouter(raw, filename=fname)
            ocr_txt = (ocr_res.get("texto") or "").strip()
            if len(ocr_txt) >= 40:
                out = {
                    "url_pdf": url,
                    "paginas": len(reader.pages),
                    "sin_texto_extraible": False,
                    "metodo_lectura": "ocr_visual",
                    "texto": ocr_txt[:8500],
                }
                _cache_set(cache_key, out)
                return out
            # Do not cache OCR failure permanently
            return {
                "url_pdf": url,
                "paginas": len(reader.pages),
                "sin_texto_extraible": True,
                "metodo_lectura": "sin_texto",
                "texto": "",
                "nota": "Este PDF oficial es una imagen escaneada y no se pudo leer automáticamente en este momento. Podés abrirlo directamente en el enlace oficial.",
                "ocr_error": ocr_res.get("error", ""),
            }

        # allow_ocr=False (e.g. turn OCR budget reached) — do not cache
        return {
            "url_pdf": url,
            "paginas": len(reader.pages),
            "sin_texto_extraible": True,
            "metodo_lectura": "sin_texto",
            "texto": "",
            "nota": "Este PDF oficial está escaneado como imagen. Se alcanzó el límite de lectura visual para esta consulta; podés abrirlo directamente en el enlace oficial o pedir leer este documento en particular.",
        }
    except Exception as exc:
        return {"error": f"No se pudo leer el PDF oficial de JUTEP: {exc}", "url_pdf": url}


_ARCE_RSS_URL = "https://www.comprasestatales.gub.uy/consultas/rss"
_ARCE_RSS_CACHE_TTL = 900       # 15 min when reachable
_ARCE_RSS_GEOBLOCK_TTL = 1800   # 30 min when unreachable/geo-blocked


def fetch_arce_rss_live(query: str = "", limit: int = 10) -> dict[str, Any]:
    """Fetch live open calls from ARCE Compras Estatales RSS feed.

    Caches unreachable/geo-blocked responses for 30 min so repeat queries return
    instantly on US-hosted VMs while automatically activating when deployed in South America.
    """
    lim = max(1, min(int(limit or 10), 25))
    q_norm = _strip_accents((query or "").strip().lower())
    cache_key = ("arce_rss_live",)

    raw_feed = _cache_get(cache_key, _ARCE_RSS_GEOBLOCK_TTL)
    if raw_feed is not None:
        if raw_feed.get("geo_blocked"):
            return dict(raw_feed)
        # Re-check 15 min TTL for healthy cached payloads
        fresh_feed = _cache_get(cache_key, _ARCE_RSS_CACHE_TTL)
        if fresh_feed is not None:
            items = list(fresh_feed.get("llamados") or [])
            if q_norm:
                toks = [t for t in re.split(r"\s+", q_norm) if len(t) >= 2]
                items = [
                    it for it in items
                    if all(t in _strip_accents(f"{it.get('titulo','')} {it.get('descripcion','')}".lower()) for t in toks)
                ]
            return {
                "geo_blocked": False,
                "url_fuente": _ARCE_RSS_URL,
                "total": len(items),
                "llamados": items[:lim],
                "desde_cache": True,
            }

    req = urllib.request.Request(
        _ARCE_RSS_URL,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=4, context=_SSL_CTX) as resp:
            raw_bytes = resp.read()
        xml_text = raw_bytes.decode("utf-8", errors="replace")
        root = ET.fromstring(xml_text)
        parsed: list[dict[str, Any]] = []
        for elem in root.iter():
            tag = elem.tag.split("}", 1)[-1].lower()
            if tag != "item":
                continue
            item_map: dict[str, str] = {}
            for child in elem:
                ctag = child.tag.split("}", 1)[-1].lower()
                item_map[ctag] = (child.text or "").strip()
            titulo = _clean_html_text(item_map.get("title", ""))
            link = item_map.get("link", "").strip()
            desc = _clean_html_text(item_map.get("description", ""))
            pub = item_map.get("pubdate", "").strip()
            if titulo or link:
                parsed.append({
                    "titulo": titulo[:260],
                    "descripcion": desc[:400],
                    "fecha_publicacion": pub,
                    "url": link or "https://www.comprasestatales.gub.uy",
                })
        cached_ok = {
            "geo_blocked": False,
            "url_fuente": _ARCE_RSS_URL,
            "llamados": parsed,
        }
        _cache_set(cache_key, cached_ok)
        items = list(parsed)
        if q_norm:
            toks = [t for t in re.split(r"\s+", q_norm) if len(t) >= 2]
            items = [
                it for it in items
                if all(t in _strip_accents(f"{it.get('titulo','')} {it.get('descripcion','')}".lower()) for t in toks)
            ]
        return {
            "geo_blocked": False,
            "url_fuente": _ARCE_RSS_URL,
            "total": len(items),
            "llamados": items[:lim],
            "desde_cache": False,
        }
    except Exception as exc:
        blocked_res = {
            "geo_blocked": True,
            "url_fuente": _ARCE_RSS_URL,
            "llamados": [],
            "error": f"Portal directo de Compras Estatales no accesible desde esta ubicación ({exc.__class__.__name__}).",
        }
        _cache_set(cache_key, blocked_res)
        return dict(blocked_res)

