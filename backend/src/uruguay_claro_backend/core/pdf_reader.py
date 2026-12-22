"""SSRF-safe official Uruguayan HTTPS PDF fetcher and digital text extractor."""

from __future__ import annotations

import io
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, TypedDict, override

from pypdf import PdfReader
from pypdf.errors import PdfReadError

ALLOWED_OFFICIAL_HOSTS: frozenset[str] = frozenset(
    {
        "www.gub.uy",
        "gub.uy",
        "parlamento.gub.uy",
        "documentos.diputados.gub.uy",
        "www.comprasestatales.gub.uy",
        "comprasestatales.gub.uy",
        "www.tcr.gub.uy",
        "tcr.gub.uy",
        "www.impo.com.uy",
        "impo.com.uy",
    }
)

_DISALLOWED_URL_MSG = (
    "URL no permitida: solo se admiten documentos HTTPS de portales oficiales uruguayos "
    "(gub.uy, parlamento.gub.uy, comprasestatales.gub.uy, tcr.gub.uy, impo.com.uy)."
)
_USER_AGENT = "UruguayClaroHub/1.0 (+https://uruguay-claro.local)"
_MIN_DIGITAL_CHARS = 25


class PdfReadResult(TypedDict):
    """Normalized result of downloading and extracting digital text from an official PDF."""

    ok: bool
    paginas: int
    metodo_lectura: str
    sin_texto_extraible: bool
    texto: str
    error: str


def is_allowed_official_url(url: str) -> bool:
    """Return True only for HTTPS URLs hosted on allowlisted official Uruguayan portals."""
    clean = url.strip()
    if not clean:
        return False
    try:
        parsed = urllib.parse.urlparse(clean)
    except ValueError:
        return False
    if parsed.scheme.lower() != "https":
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    return host in ALLOWED_OFFICIAL_HOSTS


class OfficialRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects whose target host leaves the official HTTPS allowlist."""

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
        if not is_allowed_official_url(newurl):
            raise ValueError(_DISALLOWED_URL_MSG)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _extract_pdf_bytes(data: bytes, max_chars: int) -> PdfReadResult:
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = len(reader.pages)
        chunks: list[str] = []
        total = 0
        for page in reader.pages:
            text = (page.extract_text() or "").strip()
            if text:
                chunks.append(text)
                total += len(text)
                if total >= max_chars:
                    break
    except (PdfReadError, ValueError, OSError, KeyError) as exc:
        return {
            "ok": False,
            "paginas": 0,
            "metodo_lectura": "error",
            "sin_texto_extraible": True,
            "texto": "",
            "error": f"No se pudo leer el PDF oficial ({type(exc).__name__}): {exc}",
        }

    joined = "\n\n".join(chunks)[:max_chars].strip()
    sin_texto = len(joined) < _MIN_DIGITAL_CHARS
    return {
        "ok": True,
        "paginas": pages,
        "metodo_lectura": "sin_texto" if sin_texto else "pypdf_digital",
        "sin_texto_extraible": sin_texto,
        "texto": joined,
        "error": "",
    }


def fetch_official_pdf_bytes(
    url: str,
    *,
    timeout: float = 20.0,
    max_bytes: int = 20_000_000,
) -> tuple[bytes, str]:
    """Download raw bytes from an allowlisted official HTTPS PDF URL validating redirects."""
    clean = url.strip()
    if not is_allowed_official_url(clean):
        raise ValueError(_DISALLOWED_URL_MSG)

    req = urllib.request.Request(clean, headers={"User-Agent": _USER_AGENT})
    opener = urllib.request.build_opener(OfficialRedirectHandler)
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes + 1)
    except ValueError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return b"", f"No se pudo descargar el PDF oficial ({type(exc).__name__}): {exc}"

    if len(raw) > max_bytes:
        return b"", "El PDF oficial supera el tamaño máximo permitido."
    return raw, ""


def read_official_pdf(
    url: str,
    *,
    timeout: float = 20.0,
    max_bytes: int = 20_000_000,
    max_chars: int = 9000,
) -> PdfReadResult:
    """Download an official HTTPS PDF safely (validating redirects) and extract digital text."""
    raw, err = fetch_official_pdf_bytes(url, timeout=timeout, max_bytes=max_bytes)
    if err:
        return {
            "ok": False,
            "paginas": 0,
            "metodo_lectura": "error",
            "sin_texto_extraible": True,
            "texto": "",
            "error": err,
        }
    return _extract_pdf_bytes(raw, max_chars=max_chars)
