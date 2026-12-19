"""Universal SSRF-safe live official document reader for Uruguay Claro.

Reads official Uruguayan PDFs (including scanned PDFs via visual fallback when
available) and HTML pages from an explicit HTTPS allowlist of public entities.
Uses only Python stdlib + pypdf + lazy import of fuentes_estado._ocr_pdf_openrouter.
"""

from __future__ import annotations

import gzip
import html
import io
import ipaddress
import re
import ssl
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from typing import Any

from pypdf import PdfReader

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

_ALLOWED_DOMAIN_SUFFIXES = (
    "gub.uy",
    "impo.com.uy",
    "ute.com.uy",
    "ose.com.uy",
    "antel.com.uy",
    "ancap.com.uy",
    "precios.uy",
)

_CACHE_LOCK = threading.Lock()
_CACHE: OrderedDict[tuple[str, ...], tuple[float, dict[str, Any]]] = OrderedDict()
_CACHE_MAX_ENTRIES = 150
_TTL_PDF_SECONDS = 12 * 3600
_TTL_HTML_SECONDS = 3600
_MAX_BYTES = 6 * 1024 * 1024


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", _strip_accents((text or "").lower())).strip()


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _is_allowed_official_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or host in ("localhost",) or _is_ip_literal(host):
        return False
    if parsed.username or parsed.password:
        return False
    for suffix in _ALLOWED_DOMAIN_SUFFIXES:
        if host == suffix or host.endswith("." + suffix):
            return True
    return False


def _cache_get(key: tuple[str, ...], ttl_seconds: int) -> dict[str, Any] | None:
    now = time.time()
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if entry and (now - entry[0]) < ttl_seconds:
            _CACHE.move_to_end(key)
            return dict(entry[1])
    return None


def _cache_set(key: tuple[str, ...], value: dict[str, Any]) -> None:
    now = time.time()
    with _CACHE_LOCK:
        _CACHE[key] = (now, dict(value))
        _CACHE.move_to_end(key)
        while len(_CACHE) > _CACHE_MAX_ENTRIES:
            _CACHE.popitem(last=False)


def _clean_html_text(raw: str) -> str:
    if not raw:
        return ""
    s = raw.replace("\ufeff", "")
    s = re.sub(r"<(script|style|noscript|svg)\b[^>]*>.*?</\1>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<(br|p|div|li|tr|h[1-6]|section|article)\b[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"</(p|div|li|tr|h[1-6]|section|article)>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ").replace("\ufeff", "")
    s = re.sub(r"[ \t\r]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _extract_focused_excerpt(text: str, query: str, max_chars: int = 8000) -> str:
    if not text:
        return ""
    if len(text) <= max_chars:
        return text
    q_tokens = [t for t in re.findall(r"[a-z0-9]{3,}", _norm(query))]
    if not q_tokens:
        return text[:max_chars].rstrip() + "…"

    text_norm = _norm(text)
    best_pos = 0
    best_score = -1
    step = max(250, max_chars // 4)
    window = max_chars
    # Score overlapping windows along normalized text (map proportionally back)
    n_len = max(1, len(text_norm))
    for start in range(0, max(1, n_len - window + 1), step):
        seg = text_norm[start : start + window]
        score = sum(min(4, seg.count(tok)) for tok in q_tokens)
        if score > best_score:
            best_score = score
            best_pos = int((start / n_len) * len(text))

    if best_score <= 0:
        return text[:max_chars].rstrip() + "…"

    snippet = text[best_pos : best_pos + max_chars].strip()
    prefix = "…" if best_pos > 0 else ""
    suffix = "…" if (best_pos + max_chars) < len(text) else ""
    return f"{prefix}{snippet}{suffix}"


def _extract_pdf_links(page_html: str, base_url: str, limit: int = 8) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for href, raw_txt in re.findall(
        r'<a[^>]+href=["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\'][^>]*>(.*?)</a>',
        page_html or "",
        flags=re.I | re.S,
    ):
        full = urllib.parse.urljoin(base_url, html.unescape(href.strip()))
        if not _is_allowed_official_url(full) or full in seen:
            continue
        seen.add(full)
        titulo = re.sub(r"\s+", " ", _clean_html_text(raw_txt)).strip()
        if not titulo:
            titulo = urllib.parse.unquote(full.rsplit("/", 1)[-1].split("?", 1)[0])
        out.append({"titulo": titulo[:180], "url": full})
        if len(out) >= limit:
            break
    return out


def _detect_encoding(raw: bytes, content_type: str) -> str:
    m_hdr = re.search(r"charset=([a-zA-Z0-9._-]+)", content_type or "", flags=re.I)
    if m_hdr:
        return m_hdr.group(1).strip()
    head = raw[:2048].decode("ascii", errors="ignore")
    m_meta = re.search(r'<meta[^>]+charset=["\']?([a-zA-Z0-9._-]+)', head, flags=re.I)
    if m_meta:
        return m_meta.group(1).strip()
    return "utf-8"


def _fetch_official_bytes(url: str, timeout: int = 20) -> tuple[bytes, str, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/pdf,text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "es-UY,es;q=0.9",
            "Accept-Encoding": "gzip",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
        final_url = resp.geturl()
        if not _is_allowed_official_url(final_url):
            raise ValueError("La redirección apunta fuera de los dominios oficiales permitidos.")
        cl = resp.headers.get("Content-Length")
        if cl and cl.isdigit() and int(cl) > _MAX_BYTES:
            raise ValueError("El documento supera el tamaño máximo permitido (6 MB) para lectura automática.")
        raw = resp.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise ValueError("El documento supera el tamaño máximo permitido (6 MB) para lectura automática.")
        ce = (resp.headers.get("Content-Encoding") or "").lower()
        if "gzip" in ce or raw[:2] == b"\x1f\x8b":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        ct = (resp.headers.get("Content-Type") or "").lower()
        return raw, ct, final_url


def read_official_document_live(
    url: str,
    query: str = "",
    allow_ocr: bool = True,
    max_chars: int = 8000,
) -> dict[str, Any]:
    """Safely download and read an official Uruguayan PDF or HTML page."""
    clean_url = (url or "").strip()
    if not _is_allowed_official_url(clean_url):
        return {
            "error": (
                "Solo se permite leer documentos HTTPS de organismos oficiales de Uruguay "
                "(gub.uy, impo.com.uy, ute.com.uy, ose.com.uy, antel.com.uy, ancap.com.uy, precios.uy)."
            ),
            "url": clean_url,
        }

    cap = max(800, min(int(max_chars or 8000), 16000))
    cache_key = ("doc_raw", clean_url)
    cached_pdf = _cache_get(cache_key, _TTL_PDF_SECONDS)
    if cached_pdf is not None:
        ttl = _TTL_PDF_SECONDS if cached_pdf.get("tipo_documento") == "pdf" else _TTL_HTML_SECONDS
        fresh = _cache_get(cache_key, ttl)
        if fresh is not None:
            fresh["texto"] = _extract_focused_excerpt(fresh.get("_full_text", fresh.get("texto", "")), query, cap)
            fresh.pop("_full_text", None)
            fresh["desde_cache"] = True
            return fresh

    try:
        raw, ct, final_url = _fetch_official_bytes(clean_url, timeout=20)
    except urllib.error.HTTPError as exc:
        return {"error": f"El sitio oficial no permitió abrir el documento (HTTP {exc.code}).", "url": clean_url}
    except ValueError as exc:
        return {"error": str(exc), "url": clean_url}
    except Exception as exc:
        return {"error": f"No se pudo descargar el documento oficial: {exc}", "url": clean_url}

    path_lower = urllib.parse.urlparse(final_url).path.lower()
    is_pdf = ("application/pdf" in ct) or path_lower.endswith(".pdf") or raw[:5] == b"%PDF-"

    if is_pdf:
        try:
            reader = PdfReader(io.BytesIO(raw))
            total_pages = len(reader.pages)
            pages_txt: list[str] = []
            for page in reader.pages[:15]:
                t = (page.extract_text() or "").strip()
                if t:
                    pages_txt.append(t)
            full_text = re.sub(r"[ \t]+", " ", "\n\n".join(pages_txt))
            full_text = re.sub(r"\n{3,}", "\n\n", full_text).strip()
            titulo = urllib.parse.unquote(path_lower.rsplit("/", 1)[-1]) or "Documento oficial PDF"
            try:
                if reader.metadata and reader.metadata.title:
                    meta_t = str(reader.metadata.title).strip()
                    if len(meta_t) >= 4:
                        titulo = meta_t[:180]
            except Exception:
                pass

            metodo = "texto_digital"
            nota = ""
            should_cache = True
            if len(full_text) < 40:
                if allow_ocr:
                    try:
                        from fuentes_estado import _ocr_pdf_openrouter

                        fname = urllib.parse.unquote(final_url.rsplit("/", 1)[-1].split("?", 1)[0]) or "documento.pdf"
                        ocr_res = _ocr_pdf_openrouter(raw, filename=fname)
                        ocr_txt = (ocr_res.get("texto") or "").strip()
                        if len(ocr_txt) >= 40:
                            full_text = ocr_txt
                            metodo = "lectura_visual"
                        else:
                            metodo = "sin_texto"
                            should_cache = False
                            nota = "Este documento es una imagen escaneada y no se pudo leer automáticamente en este momento."
                    except Exception:
                        metodo = "sin_texto"
                        should_cache = False
                        nota = "Este documento es una imagen escaneada y no se pudo procesar automáticamente."
                else:
                    metodo = "sin_texto"
                    should_cache = False
                    nota = "Este documento está escaneado como imagen. Podés abrirlo directamente en el enlace oficial."

            stored = {
                "url": final_url,
                "tipo_documento": "pdf",
                "titulo": titulo,
                "paginas": total_pages,
                "metodo_lectura": metodo,
                "_full_text": full_text[:28000],
                "pdfs_enlazados": [],
                "nota": nota,
                "desde_cache": False,
            }
            if should_cache:
                _cache_set(cache_key, stored)
            out = dict(stored)
            out["texto"] = _extract_focused_excerpt(out.pop("_full_text", ""), query, cap)
            return out
        except Exception as exc:
            return {"error": f"No se pudo interpretar el PDF oficial: {exc}", "url": final_url}

    # HTML branch
    enc = _detect_encoding(raw, ct)
    try:
        page_html = raw.decode(enc, errors="replace")
    except LookupError:
        page_html = raw.decode("utf-8", errors="replace")

    m_title = re.search(r"<title[^>]*>(.*?)</title>", page_html, flags=re.I | re.S)
    titulo = re.sub(r"\s+", " ", _clean_html_text(m_title.group(1))).strip()[:180] if m_title else final_url
    pdf_links = _extract_pdf_links(page_html, final_url, limit=8)

    m_main = re.search(r"<main\b[^>]*>(.*)</main>", page_html, flags=re.I | re.S)
    if not m_main:
        m_main = re.search(r"<article\b[^>]*>(.*)</article>", page_html, flags=re.I | re.S)
    content_html = m_main.group(1) if m_main else page_html
    content_html = re.sub(r"<(nav|header|footer|aside)\b[^>]*>.*?</\1>", " ", content_html, flags=re.I | re.S)
    full_text = _clean_html_text(content_html)

    stored = {
        "url": final_url,
        "tipo_documento": "pagina_web",
        "titulo": titulo,
        "paginas": None,
        "metodo_lectura": "pagina_web",
        "_full_text": full_text[:28000],
        "pdfs_enlazados": pdf_links,
        "nota": "" if full_text else "La página oficial no contiene texto legible directo.",
        "desde_cache": False,
    }
    if full_text:
        _cache_set(cache_key, stored)
    out = dict(stored)
    out["texto"] = _extract_focused_excerpt(out.pop("_full_text", ""), query, cap)
    return out
