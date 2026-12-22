"""SSRF-safe live official document reader (HTML & PDF with optional OCR fallback)."""

from __future__ import annotations

import io
import ipaddress
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, override

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from uruguay_claro_backend.connectors.http_client import (
    DEFAULT_USER_AGENT,
    TtlCache,
    clean_html_text,
    clean_inline_html,
    decode_bytes,
    maybe_decompress_gzip,
    norm_plain,
)
from uruguay_claro_backend.core.pdf_ocr import extract_pdf_text_via_ocr
from uruguay_claro_backend.core.pdf_reader import is_allowed_official_url

_ALLOWED_SUFFIXES = (
    "gub.uy",
    "impo.com.uy",
    "ute.com.uy",
    "ose.com.uy",
    "antel.com.uy",
    "ancap.com.uy",
    "precios.uy",
)
_TTL_PDF = 12 * 3600.0
_TTL_HTML = 3600.0
_MAX_BYTES = 6 * 1024 * 1024
_MIN_PDF_TEXT_CHARS = 80
_MAX_PDF_OCR_BYTES = 4 * 1024 * 1024
_CACHE: TtlCache[dict[str, object]] = TtlCache(max_entries=150)

_PDF_ANCHOR_RE = re.compile(
    r'<a[^>]+href=["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\'][^>]*>(.*?)</a>',
    flags=re.IGNORECASE | re.DOTALL,
)
_MAIN_RE = re.compile(r"<main\b[^>]*>(.*)</main>", flags=re.IGNORECASE | re.DOTALL)
_ARTICLE_RE = re.compile(r"<article\b[^>]*>(.*)</article>", flags=re.IGNORECASE | re.DOTALL)
_CHROME_RE = re.compile(
    r"<(nav|header|footer|aside)\b[^>]*>.*?</\1>",
    flags=re.IGNORECASE | re.DOTALL,
)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", flags=re.IGNORECASE | re.DOTALL)
_PAGE_TITLE_RES = (
    re.compile(
        r'<h[12][^>]*class="[^"]*Page-title[^"]*"[^>]*>(.*?)</h[12]>',
        flags=re.IGNORECASE | re.DOTALL,
    ),
    re.compile(r"<h1[^>]*>(.*?)</h1>", flags=re.IGNORECASE | re.DOTALL),
)
_PAGE_DATE_RE = re.compile(r'class="Page-date"[^>]*>(.*?)</div>', flags=re.IGNORECASE | re.DOTALL)
_SIZE_RE = re.compile(r"\(\s*\.?(pdf|docx?|xlsx?|odt|zip)\s+([\d.,]+\s*[KMG]?B)\s*\)", re.I)
_DL_MEDIA_RE = re.compile(r'<div class="Download--media"[^>]*>(.*?)</li>', re.I | re.S)
_BOX_INFO_RE = re.compile(r'class="Box-info"[^>]*>(.*?)</span>', re.I | re.S)
_BOX_TITLE_RE = re.compile(r'class="Box-title"[^>]*>(.*?)</h3>', re.I | re.S)
_DL_TEXT_RE = re.compile(r'class="Download-text"[^>]*>(.*?)</p>', re.I | re.S)
_DL_TITLE_RE = re.compile(r'class="Download-title[^"]*"[^>]*>(.*?)</div>', re.I | re.S)
_DL_CLASS_RE = re.compile(r'<a[^>]+class="Download"[^>]*href="([^"]+)"', re.I)
_DL_PDF_RE = re.compile(r'<a[^>]+href="([^"]+\.pdf[^"]*)"', re.I)
_TOKEN_3_RE = re.compile(r"[a-z0-9]{3,}")
_NOISE_LINES: frozenset[str] = frozenset(
    {
        "facebook",
        "x",
        "whatsapp",
        "linkedin",
        "copiar enlace",
        "imprimir",
        "compartir",
        "descargar",
        "descargas",
        "etiquetas",
        "archivos",
        "volver",
    }
)
_PAGER_LINE_RE = re.compile(
    r"^(p[aá]gina( actual)?\s+\d+|siguiente p[aá]gina.*|"
    r"p[aá]gina anterior.*|primera p[aá]gina.*|[uú]ltima p[aá]gina.*)$",
    flags=re.IGNORECASE,
)


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def is_allowed_document_url(url: str) -> bool:
    """Allow HTTPS URLs on official Uruguayan domains, rejecting IP literals and credentials."""
    clean = url.strip()
    if is_allowed_official_url(clean):
        return True
    try:
        parsed = urllib.parse.urlparse(clean)
    except ValueError:
        return False
    if parsed.scheme.lower() != "https" or parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or host == "localhost" or _is_ip_literal(host):
        return False
    return any(host == suffix or host.endswith(f".{suffix}") for suffix in _ALLOWED_SUFFIXES)


class _OfficialDocRedirectHandler(urllib.request.HTTPRedirectHandler):
    @override
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        if not is_allowed_document_url(newurl):
            raise ValueError("La redirección apunta fuera de los dominios oficiales permitidos.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _extract_focused_excerpt(text: str, query: str, max_chars: int = 8000) -> str:
    if not text or len(text) <= max_chars:
        return text
    q_tokens = _TOKEN_3_RE.findall(norm_plain(query))
    if not q_tokens:
        return text[:max_chars].rstrip() + "..."

    text_norm = norm_plain(text)
    best_pos = 0
    best_score = -1
    step = max(250, max_chars // 4)
    n_len = max(1, len(text_norm))
    for start in range(0, max(1, n_len - max_chars + 1), step):
        seg = text_norm[start : start + max_chars]
        score = sum(min(4, seg.count(tok)) for tok in q_tokens)
        if score > best_score:
            best_score = score
            best_pos = int((start / n_len) * len(text))

    if best_score <= 0:
        return text[:max_chars].rstrip() + "..."
    snippet = text[best_pos : best_pos + max_chars].strip()
    prefix = "..." if best_pos > 0 else ""
    suffix = "..." if (best_pos + max_chars) < len(text) else ""
    return f"{prefix}{snippet}{suffix}"


def _extract_pdf_links(page_html: str, base_url: str, limit: int = 8) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for href, raw_txt in _PDF_ANCHOR_RE.findall(page_html):
        full = urllib.parse.urljoin(base_url, urllib.parse.unquote(href.strip()))
        if not is_allowed_document_url(full) or full in seen:
            continue
        seen.add(full)
        titulo = clean_inline_html(raw_txt) or urllib.parse.unquote(
            full.rsplit("/", 1)[-1].split("?", 1)[0]
        )
        out.append({"titulo": titulo[:180], "url": full})
        if len(out) >= limit:
            break
    return out


def _fetch_official_bytes(url: str, timeout: float = 20.0) -> tuple[bytes, str, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "application/pdf,text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "es-UY,es;q=0.9",
            "Accept-Encoding": "gzip",
        },
    )
    opener = urllib.request.build_opener(_OfficialDocRedirectHandler)
    with opener.open(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        if not is_allowed_document_url(final_url):
            raise ValueError("La redirección apunta fuera de los dominios oficiales permitidos.")
        cl = str(resp.headers.get("Content-Length") or "")
        if cl.isdigit() and int(cl) > _MAX_BYTES:
            raise ValueError(
                "El documento supera el tamaño máximo permitido (6 MB) para lectura automática."
            )
        raw = resp.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise ValueError(
                "El documento supera el tamaño máximo permitido (6 MB) para lectura automática."
            )
        ce = str(resp.headers.get("Content-Encoding") or "")
        ct = str(resp.headers.get("Content-Type") or "").lower()
    return maybe_decompress_gzip(raw, ce), ct, final_url


def _read_pdf_document(
    raw: bytes,
    final_url: str,
    *,
    allow_ocr: bool,
) -> dict[str, object]:
    try:
        reader = PdfReader(io.BytesIO(raw))
        total_pages = len(reader.pages)
        chunks = [p.extract_text() or "" for p in reader.pages[:25]]
        full_text = "\n\n".join(c.strip() for c in chunks if c.strip())
    except (PdfReadError, ValueError, OSError, KeyError) as exc:
        return {"error": f"No se pudo leer el PDF oficial ({type(exc).__name__}): {exc}"}

    metodo = "pypdf_digital"
    nota = ""
    if len(full_text) < _MIN_PDF_TEXT_CHARS and allow_ocr and len(raw) <= _MAX_PDF_OCR_BYTES:
        fname = urllib.parse.unquote(final_url.rsplit("/", 1)[-1].split("?", 1)[0])
        ocr_res = extract_pdf_text_via_ocr(raw, filename=fname or "documento.pdf")
        if ocr_res.get("texto"):
            full_text = ocr_res["texto"]
            metodo = ocr_res.get("metodo_lectura", "ocr_visual")
        else:
            nota = ocr_res.get("error", "")

    return {
        "url": final_url,
        "tipo_documento": "pdf",
        "titulo": urllib.parse.unquote(final_url.rsplit("/", 1)[-1].split("?", 1)[0])[:180],
        "paginas": total_pages,
        "metodo_lectura": metodo,
        "_full_text": full_text[:28000],
        "pdfs_enlazados": [],
        "nota": nota or ("" if full_text else "El PDF no contiene texto legible directo."),
        "desde_cache": False,
    }


def _read_html_document(raw: bytes, ct: str, final_url: str) -> dict[str, object]:
    page_html = decode_bytes(raw, ct)
    m_title = _TITLE_RE.search(page_html)
    titulo = clean_inline_html(m_title.group(1)).split("|")[0].strip()[:200] if m_title else ""
    pdf_links = _extract_pdf_links(page_html, final_url)
    m_main = _MAIN_RE.search(page_html) or _ARTICLE_RE.search(page_html)
    content_html = _CHROME_RE.sub(" ", m_main.group(1) if m_main else page_html)
    full_text = clean_html_text(content_html)
    return {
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


def read_official_document_live(
    url: str,
    *,
    query: str = "",
    allow_ocr: bool = True,
    max_chars: int = 8000,
) -> dict[str, object]:
    """Safely download and read an official Uruguayan PDF or HTML page."""
    clean_url = url.strip()
    if not is_allowed_document_url(clean_url):
        return {
            "error": (
                "Solo se permite leer documentos HTTPS de organismos oficiales de Uruguay "
                "(gub.uy, impo.com.uy, ute.com.uy, ose.com.uy, antel.com.uy, ancap.com.uy)."
            ),
            "url": clean_url,
        }

    cap = max(800, min(int(max_chars or 8000), 16000))
    cache_key = ("doc_raw", clean_url)
    cached = _CACHE.get(cache_key, _TTL_PDF)
    if cached is not None:
        ttl = _TTL_PDF if cached.get("tipo_documento") == "pdf" else _TTL_HTML
        fresh = _CACHE.get(cache_key, ttl)
        if fresh is not None:
            out = dict(fresh)
            raw_full = str(out.pop("_full_text", out.get("texto", "")))
            out["texto"] = _extract_focused_excerpt(raw_full, query, cap)
            out["desde_cache"] = True
            return out

    try:
        raw, ct, final_url = _fetch_official_bytes(clean_url, timeout=20.0)
    except urllib.error.HTTPError as exc:
        return {
            "error": f"El sitio oficial no permitió abrir el documento (HTTP {exc.code}).",
            "url": clean_url,
        }
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {"error": f"No se pudo descargar el documento oficial: {exc}", "url": clean_url}

    path_lower = urllib.parse.urlparse(final_url).path.lower()
    is_pdf = ("application/pdf" in ct) or path_lower.endswith(".pdf") or raw[:5] == b"%PDF-"
    stored = (
        _read_pdf_document(raw, final_url, allow_ocr=allow_ocr)
        if is_pdf
        else _read_html_document(raw, ct, final_url)
    )
    if "error" in stored:
        return {**stored, "url": clean_url}
    if stored.get("_full_text"):
        _CACHE.set(cache_key, stored)
    out = dict(stored)
    out["texto"] = _extract_focused_excerpt(str(out.pop("_full_text", "")), query, cap)
    return out


def _split_title_size(label: str) -> tuple[str, str]:
    m = _SIZE_RE.search(label)
    size = m.group(2).strip() if m else ""
    title = _SIZE_RE.sub("", label).strip(" -\u00b7")
    return title, size


def _parse_page_items(body_html: str, base_url: str, limit: int = 40) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for block in _DL_MEDIA_RE.findall(body_html):
        m_pdf = _DL_CLASS_RE.search(block) or _DL_PDF_RE.search(block)
        if not m_pdf:
            continue
        full = urllib.parse.urljoin(base_url, m_pdf.group(1).strip())
        if not is_allowed_document_url(full) or full in seen:
            continue
        seen.add(full)
        m_date = _BOX_INFO_RE.search(block)
        m_title = _BOX_TITLE_RE.search(block)
        m_desc = _DL_TEXT_RE.search(block)
        m_dl = _DL_TITLE_RE.search(block)
        dl_title, size = _split_title_size(clean_inline_html(m_dl.group(1)) if m_dl else "")
        titulo = clean_inline_html(m_title.group(1)) if m_title else dl_title
        items.append(
            {
                "titulo": (titulo or dl_title or "Documento")[:180],
                "detalle": (clean_inline_html(m_desc.group(1)) if m_desc else "")[:160],
                "fecha": (clean_inline_html(m_date.group(1)) if m_date else "")[:20],
                "tamano": size,
                "url": full,
                "tipo": "pdf" if ".pdf" in full.lower() else "archivo",
            }
        )
        if len(items) >= limit:
            break
    return items


def _extract_page_title(body: str, page_html: str) -> str:
    for pat in _PAGE_TITLE_RES:
        m = pat.search(body) or pat.search(page_html)
        if m:
            title = clean_inline_html(m.group(1))
            if title:
                return title[:200]
    m_t = _TITLE_RE.search(page_html)
    return clean_inline_html(m_t.group(1)).split("|")[0].strip()[:200] if m_t else ""


def read_official_page_view(url: str, *, page: int = 0) -> dict[str, object]:
    """Structured HTML viewer payload for official Uruguayan portal pages."""
    clean_url = url.strip()
    if not is_allowed_document_url(clean_url):
        return {
            "error": "Solo se pueden abrir páginas de organismos oficiales de Uruguay.",
            "url": clean_url,
        }
    target = f"{clean_url}{'&' if '?' in clean_url else '?'}page={page}" if page > 0 else clean_url
    cache_key = ("page_view", target)
    cached = _CACHE.get(cache_key, _TTL_HTML)
    if cached is not None:
        return dict(cached)

    try:
        raw, ct, final_url = _fetch_official_bytes(target, timeout=20.0)
    except urllib.error.HTTPError as exc:
        return {
            "error": f"El sitio oficial no permitió abrir la página (HTTP {exc.code}).",
            "url": clean_url,
        }
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {"error": f"No se pudo abrir la página oficial: {exc}", "url": clean_url}

    if "application/pdf" in ct or final_url.lower().endswith(".pdf") or raw[:5] == b"%PDF-":
        out_pdf: dict[str, object] = {
            "tipo": "pdf",
            "url": final_url,
            "titulo": urllib.parse.unquote(final_url.rsplit("/", 1)[-1]),
        }
        _CACHE.set(cache_key, out_pdf)
        return out_pdf

    page_html = decode_bytes(raw, ct)
    m_body = _MAIN_RE.search(page_html) or _ARTICLE_RE.search(page_html)
    body = m_body.group(1) if m_body else page_html
    m_date = _PAGE_DATE_RE.search(body)
    cleaned_body = _CHROME_RE.sub(" ", body)
    lines = [
        ln
        for ln in clean_html_text(cleaned_body).split("\n")
        if ln.strip()
        and norm_plain(ln) not in _NOISE_LINES
        and not _PAGER_LINE_RE.match(ln.strip())
    ]
    texto = "\n".join(lines).strip()
    out: dict[str, object] = {
        "tipo": "pagina",
        "url": final_url,
        "titulo": _extract_page_title(body, page_html),
        "fecha": clean_inline_html(m_date.group(1))[:40] if m_date else "",
        "documentos": _parse_page_items(body, final_url),
        "pagina": page,
        "pagina_siguiente": page + 1 if f'href="?page={page + 1}"' in body else None,
        "texto": texto[:7000] + ("..." if len(texto) > 7000 else ""),
    }
    _CACHE.set(cache_key, out)
    return out
