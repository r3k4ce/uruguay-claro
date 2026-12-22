"""Shared cache, HTTP, and parsing helpers for institutional connectors."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta, timezone
from typing import cast

from uruguay_claro_backend.connectors.http_client import (
    DEFAULT_USER_AGENT,
    TtlCache,
    clean_html_text,
    decode_bytes,
    maybe_decompress_gzip,
    norm_plain,
)

TTL_30M = 1800.0
TTL_6H = 21600.0
UY_TZ = timezone(timedelta(hours=-3))

CKAN_DATASTORE_URL = "https://catalogodatos.gub.uy/api/3/action/datastore_search"
URSEA_PPI_RESOURCE_ID = "7fb4c8d9-8db4-41bf-aac0-254368269d24"
ANCAP_PE_RESOURCE_ID = "c486544e-0fca-4f6f-8403-3ee379a868f4"
UAIP_RESERVADA_RESOURCE_ID = "d2f97ce8-6023-4f2a-92a0-7744a7075e15"
SIPC_PRODUCTOS_RESOURCE_ID = "03e4e104-5a4a-4597-988f-7ba6df749ff8"
SIPC_ESTABLECIMIENTOS_RESOURCE_ID = "26a1743a-2a63-4712-a220-a5a19879e748"
GUB_UY_BASE = "https://www.gub.uy"
IMPO_BASE = "https://www.impo.com.uy"
TCR_BASE = "https://www.tcr.gub.uy"

CACHE: TtlCache[object] = TtlCache(max_entries=200)

_MAIN_RE = re.compile(r"<main\b[^>]*>(.*?)</main>", flags=re.IGNORECASE | re.DOTALL)
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str, min_len: int = 3) -> list[str]:
    """Return unique lowercase ASCII tokens of length >= ``min_len``."""
    return list(dict.fromkeys(t for t in _TOKEN_RE.findall(norm_plain(text)) if len(t) >= min_len))


def extract_main_html(page_html: str) -> str:
    """Return inner ``<main>`` HTML when present, otherwise the whole page."""
    m = _MAIN_RE.search(page_html)
    return m.group(1) if m else page_html


def http_get(
    url: str,
    *,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    encoding: str | None = "utf-8",
    timeout: float = 12.0,
) -> tuple[int, str, str]:
    """Perform GET/POST and return ``(status, text, final_url)``."""
    hdrs = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "text/html,application/json,*/*;q=0.8",
        "Accept-Encoding": "gzip",
        **(headers or {}),
    }
    req = urllib.request.Request(url, data=data, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = maybe_decompress_gzip(
                resp.read(4_000_000),
                str(resp.headers.get("Content-Encoding") or ""),
            )
            ct = str(resp.headers.get("Content-Type") or "")
            text = raw.decode(encoding, errors="replace") if encoding else decode_bytes(raw, ct)
            return int(resp.status), text, str(resp.geturl())
    except urllib.error.HTTPError as exc:
        raw_err = exc.read(1_000_000)
        return exc.code, raw_err.decode(encoding or "utf-8", errors="replace"), url


def http_json(
    url: str,
    *,
    encoding: str = "utf-8",
    timeout: float = 12.0,
    strict: bool = True,
) -> tuple[int, object]:
    """Fetch JSON document over HTTP and return ``(status, parsed)``."""
    st, text, _ = http_get(url, encoding=encoding, timeout=timeout)
    if not text.strip():
        return st, {}
    try:
        return st, cast("object", json.loads(text, strict=strict))
    except json.JSONDecodeError:
        return st, {}


def ckan_search(
    resource_id: str,
    *,
    query: str = "",
    sort: str = "",
    limit: int = 10,
    timeout: float = 12.0,
) -> tuple[int, dict[str, object]]:
    """Query CKAN ``datastore_search`` API safely."""
    params: dict[str, str | int] = {"resource_id": resource_id, "limit": limit}
    if query:
        params["q"] = query
    if sort:
        params["sort"] = sort
    url = f"{CKAN_DATASTORE_URL}?{urllib.parse.urlencode(params)}"
    st, data = http_json(url, timeout=timeout)
    return st, cast("dict[str, object]", data) if isinstance(data, dict) else {}


def parse_float_any(raw: object) -> float | None:
    """Parse float formatted with either comma or dot decimal separators."""
    if raw is None:
        return None
    s = str(raw).strip().replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def parse_positive_float(raw: object) -> float | None:
    """Parse float and return ``None`` if non-positive or unparseable."""
    val = parse_float_any(raw)
    return val if (val is not None and val > 0) else None


def parse_int_safe(raw: object, default: int = 0) -> int:
    """Parse integer safely with fallback."""
    if isinstance(raw, bool) or raw is None:
        return default
    if isinstance(raw, (int, float)):
        return int(raw)
    try:
        return int(str(raw).strip())
    except ValueError:
        return default


__all__ = [
    "ANCAP_PE_RESOURCE_ID",
    "CACHE",
    "GUB_UY_BASE",
    "IMPO_BASE",
    "SIPC_ESTABLECIMIENTOS_RESOURCE_ID",
    "SIPC_PRODUCTOS_RESOURCE_ID",
    "TCR_BASE",
    "TTL_6H",
    "TTL_30M",
    "UAIP_RESERVADA_RESOURCE_ID",
    "URSEA_PPI_RESOURCE_ID",
    "UY_TZ",
    "ckan_search",
    "clean_html_text",
    "extract_main_html",
    "http_get",
    "http_json",
    "norm_plain",
    "parse_float_any",
    "parse_int_safe",
    "parse_positive_float",
    "tokenize",
]
