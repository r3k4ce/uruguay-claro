"""Live BPS reference values scraper with thread-safe TTL cache and text helpers."""

from __future__ import annotations

import gzip
import html
import re
import ssl
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from typing import cast

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

BPS_VALORES_URL = "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478"
BPS_CACHE_TTL_SECONDS = 12 * 3600

# Many Uruguayan gov sites serve incomplete TLS chains; mirror legacy behavior.
SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE

_BPS_CACHE_LOCK = threading.Lock()
_bps_cache_state: dict[str, object] = {
    "ts": 0.0,
    "valores": None,
    "fecha": "",
}

BPS_FALLBACK_VALORES: dict[str, float] = {
    "bpc": 6864.0,
    "smn": 25383.0,
    "bfc": 1847.96,
    "cuota_mutual": 1880.0,
    "cpe": 6858.0,
    "tope_16713_a": 96279.0,
    "tope_16713_b": 144418.0,
    "tope_16713_c": 288836.0,
    "nivel_20130_a": 144418.0,
    "nivel_20130_b": 288836.0,
    "ur_bps": 1951.01,
    "ui_bps": 6.7382,
    "timbre_profesional": 270.0,
    "recargo_mora_pct": 0.80,
}

_BPS_ROW_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("bpc", re.compile(r"base de prestaciones y contribuciones|\(bpc\)")),
    ("smn", re.compile(r"salario minimo nacional")),
    ("bfc", re.compile(r"base ficta de contribucion|\(bfc\)")),
    ("cuota_mutual", re.compile(r"^cuota mutual\b(?!.*construccion)")),
    ("cpe", re.compile(r"costo promedio equivalente|\(cpe\)")),
    ("tope_16713_a", re.compile(r"topes?\s+art\.\s*7.*16\.?713.*-\s*a\b")),
    ("tope_16713_b", re.compile(r"topes?\s+art\.\s*7.*16\.?713.*-\s*b\b")),
    ("tope_16713_c", re.compile(r"topes?\s+art\.\s*7.*16\.?713.*-\s*c\b")),
    ("nivel_20130_a", re.compile(r"niveles?\s+art\.\s*22.*20\.?130.*-\s*a\b")),
    ("nivel_20130_b", re.compile(r"niveles?\s+art\.\s*22.*20\.?130.*-\s*b\b")),
    ("ur_bps", re.compile(r"unidad reajustable|\(ur\)")),
    ("ui_bps", re.compile(r"^unidad indexada\b")),
    ("timbre_profesional", re.compile(r"timbre profesional\s+atyr\b")),
    ("recargo_mora_pct", re.compile(r"recargo por mora\b")),
)


def strip_accents(text: str) -> str:
    """Remove combining accent marks from text."""
    nfd = unicodedata.normalize("NFD", text or "")
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def clean_cell(raw_html: str) -> str:
    """Strip HTML tags and normalize whitespace for a table cell."""
    txt = re.sub(r"<[^>]+>", " ", raw_html or "")
    txt = html.unescape(txt).replace("\xa0", " ")
    return re.sub(r"\s+", " ", txt).strip()


def parse_uy_number(text: str) -> float | None:
    """Parse Uruguayan-formatted numbers like '$ 6.864,00', '$ 6,7382', '0,80 %'."""
    if not text:
        return None
    match = re.search(r"-?\d{1,3}(?:\.\d{3})*(?:,\d+)?|-?\d+(?:,\d+)?", text)
    if not match:
        return None
    num_str = match.group(0).replace(".", "").replace(",", ".")
    try:
        return float(num_str)
    except ValueError:
        return None


def clear_bps_cache() -> None:
    """Clear the in-memory BPS reference values cache (primarily for tests)."""
    with _BPS_CACHE_LOCK:
        _bps_cache_state["ts"] = 0.0
        _bps_cache_state["valores"] = None
        _bps_cache_state["fecha"] = ""


def _match_bps_row_key(label_norm: str) -> str | None:
    for key, pattern in _BPS_ROW_PATTERNS:
        if pattern.search(label_norm):
            return key
    return None


def _parse_bps_html(html_text: str) -> tuple[dict[str, float], str]:
    parsed: dict[str, float] = {}
    fecha_act = ""

    m_fecha = re.search(r"Última modificación:\s*([^<\n]+)", html_text, re.IGNORECASE)
    if m_fecha:
        fecha_act = re.sub(r"\s+", " ", html.unescape(m_fecha.group(1))).strip()

    for tr_body in re.findall(r"<tr[^>]*>(.*?)</tr>", html_text, re.DOTALL | re.IGNORECASE):
        raw_cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr_body, re.DOTALL | re.IGNORECASE)
        cells = [clean_cell(c) for c in raw_cells]
        if len(cells) < 2 or not cells[0]:
            continue
        target_key = _match_bps_row_key(strip_accents(cells[0]).lower())
        if not target_key or target_key in parsed:
            continue
        for val_cell in reversed(cells[1:]):
            val = parse_uy_number(val_cell)
            if val is not None:
                parsed[target_key] = val
                break

    return parsed, fecha_act


def _fetch_bps_html() -> str:
    req = urllib.request.Request(
        BPS_VALORES_URL,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Encoding": "gzip",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urllib.request.urlopen(req, timeout=12, context=SSL_CTX) as resp:
        raw = cast("bytes", resp.read())
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace")


def fetch_bps_valores_live(*, force_refresh: bool = False) -> dict[str, object]:
    """Fetch official BPS reference values with a thread-safe 12h TTL cache."""
    now = time.time()
    if not force_refresh:
        with _BPS_CACHE_LOCK:
            cached_vals = _bps_cache_state["valores"]
            cached_ts = cast("float", _bps_cache_state["ts"])
            if isinstance(cached_vals, dict) and (now - cached_ts) < BPS_CACHE_TTL_SECONDS:
                return {
                    "valores": dict(cast("dict[str, float]", cached_vals)),
                    "fecha_actualizacion": str(_bps_cache_state["fecha"]),
                    "desde_vivo": True,
                    "url_fuente": BPS_VALORES_URL,
                }

    try:
        html_text = _fetch_bps_html()
        parsed, fecha_act = _parse_bps_html(html_text)
        if parsed:
            valores = dict(BPS_FALLBACK_VALORES)
            valores.update(parsed)
            with _BPS_CACHE_LOCK:
                _bps_cache_state["ts"] = now
                _bps_cache_state["valores"] = dict(valores)
                _bps_cache_state["fecha"] = fecha_act
            return {
                "valores": valores,
                "fecha_actualizacion": fecha_act,
                "desde_vivo": True,
                "url_fuente": BPS_VALORES_URL,
            }
    except (urllib.error.URLError, TimeoutError, OSError, gzip.BadGzipFile):
        pass

    with _BPS_CACHE_LOCK:
        raw_stale = _bps_cache_state["valores"]
        stale_vals = (
            dict(cast("dict[str, float]", raw_stale)) if isinstance(raw_stale, dict) else None
        )
        stale_fecha = str(_bps_cache_state["fecha"])
    return {
        "valores": stale_vals if stale_vals is not None else dict(BPS_FALLBACK_VALORES),
        "fecha_actualizacion": stale_fecha,
        "desde_vivo": False,
        "url_fuente": BPS_VALORES_URL,
    }
