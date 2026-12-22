"""Shared thread-safe TTL cache and HTTP/text utilities for official connectors."""

from __future__ import annotations

import gzip
import html
import re
import threading
import time
import unicodedata
import urllib.request
from collections import OrderedDict
from collections.abc import Callable

DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; UruguayClaro/7.0; +https://uruguay-claro.local)"

_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|noscript|svg)\b[^>]*>.*?</\1>",
    flags=re.IGNORECASE | re.DOTALL,
)
_BLOCK_OPEN_RE = re.compile(
    r"<(br|p|div|li|tr|h[1-6]|section|article)\b[^>]*>",
    flags=re.IGNORECASE,
)
_BLOCK_CLOSE_RE = re.compile(
    r"</(p|div|li|tr|h[1-6]|section|article)>",
    flags=re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")
_SPACES_RE = re.compile(r"[ \t\r]+")
_NL_SPACES_RE = re.compile(r" *\n *")
_MULTI_NL_RE = re.compile(r"\n{3,}")
_CHARSET_HDR_RE = re.compile(r"charset=([a-zA-Z0-9._-]+)", flags=re.IGNORECASE)
_CHARSET_META_RE = re.compile(
    r'<meta[^>]+charset=["\']?([a-zA-Z0-9._-]+)',
    flags=re.IGNORECASE,
)


class TtlCache[T]:
    """Thread-safe bounded LRU cache with per-lookup TTL expiration."""

    def __init__(
        self,
        *,
        max_entries: int = 128,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._max_entries = max(1, max_entries)
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: OrderedDict[object, tuple[float, T]] = OrderedDict()

    def get(self, key: object, ttl_seconds: float) -> T | None:
        now = self._clock()
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and (now - entry[0]) < ttl_seconds:
                self._entries.move_to_end(key)
                return entry[1]
        return None

    def set(self, key: object, value: T) -> None:
        now = self._clock()
        with self._lock:
            self._entries[key] = (now, value)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        """Remove all cached entries."""
        with self._lock:
            self._entries.clear()


def strip_accents(text: str) -> str:
    """Remove combining diacritical marks from Unicode text."""
    nfd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def norm_plain(text: str) -> str:
    """Lowercase, accent-strip, and collapse whitespace."""
    return re.sub(r"\s+", " ", strip_accents(text.lower())).strip()


def clean_html_text(raw: str) -> str:
    """Convert raw HTML into readable plain text with paragraph breaks."""
    if not raw:
        return ""
    s = raw.replace("\ufeff", "")
    s = _SCRIPT_STYLE_RE.sub(" ", s)
    s = _BLOCK_OPEN_RE.sub("\n", s)
    s = _BLOCK_CLOSE_RE.sub("\n", s)
    s = _TAG_RE.sub(" ", s)
    s = html.unescape(s).replace("\xa0", " ").replace("\ufeff", "")
    s = _SPACES_RE.sub(" ", s)
    s = _NL_SPACES_RE.sub("\n", s)
    return _MULTI_NL_RE.sub("\n\n", s).strip()


def clean_inline_html(raw: str) -> str:
    """Strip HTML tags and collapse text into a single line."""
    return re.sub(r"\s+", " ", clean_html_text(raw)).strip()


def detect_encoding(raw: bytes, content_type: str = "") -> str:
    """Infer text encoding from Content-Type header or HTML meta charset."""
    m_hdr = _CHARSET_HDR_RE.search(content_type)
    if m_hdr:
        return m_hdr.group(1).strip()
    head = raw[:2048].decode("ascii", errors="ignore")
    m_meta = _CHARSET_META_RE.search(head)
    if m_meta:
        return m_meta.group(1).strip()
    return "utf-8"


def maybe_decompress_gzip(raw: bytes, content_encoding: str = "") -> bytes:
    """Decompress gzipped payload if header or magic bytes indicate gzip."""
    if "gzip" in content_encoding.lower() or raw[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(raw)
        except OSError:
            return raw
    return raw


def decode_bytes(raw: bytes, content_type: str = "") -> str:
    """Decode HTTP bytes using detected charset with safe UTF-8 fallback."""
    enc = detect_encoding(raw, content_type)
    try:
        return raw.decode(enc, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def fetch_text(
    url: str,
    *,
    timeout: float = 15.0,
    headers: dict[str, str] | None = None,
    max_bytes: int = 4_000_000,
) -> str:
    """Perform a GET request and return decoded text."""
    hdrs = {"User-Agent": DEFAULT_USER_AGENT, **(headers or {})}
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = maybe_decompress_gzip(
            resp.read(max_bytes),
            str(resp.headers.get("Content-Encoding") or ""),
        )
        ct = str(resp.headers.get("Content-Type") or "")
    return decode_bytes(raw, ct)


def post_text(
    url: str,
    body: str,
    *,
    timeout: float = 15.0,
    headers: dict[str, str] | None = None,
    max_bytes: int = 4_000_000,
) -> str:
    """Perform a POST request with UTF-8 body and return decoded text."""
    hdrs = {"User-Agent": DEFAULT_USER_AGENT, **(headers or {})}
    req = urllib.request.Request(
        url,
        data=body.encode("utf-8"),
        headers=hdrs,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = maybe_decompress_gzip(
            resp.read(max_bytes),
            str(resp.headers.get("Content-Encoding") or ""),
        )
        ct = str(resp.headers.get("Content-Type") or "")
    return decode_bytes(raw, ct)
