"""Shared HTTP, CSV decoding, and numeric normalization helpers for ingestors."""

from __future__ import annotations

import csv
import io
import urllib.request

USER_AGENT = "Mozilla/5.0 (compatible; UruguayClaro/7.0; +civic-open-data)"
BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def http_get_bytes(
    url: str,
    *,
    timeout: float = 25.0,
    browser_ua: bool = False,
    max_bytes: int = 0,
) -> bytes:
    """Download raw bytes over HTTP(S) with bounded timeout."""
    headers = {"User-Agent": BROWSER_UA if browser_ua else USER_AGENT}
    if browser_ua:
        headers["Accept"] = "text/csv,application/xhtml+xml,application/pdf,*/*;q=0.9"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(max_bytes) if max_bytes > 0 else resp.read()


def decode_csv_text(raw: bytes) -> str:
    """Decode UTF-8 CSV bytes with Latin-1 fallback."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace")


def decode_csv_rows(raw: bytes, *, delimiter: str | None = None) -> list[dict[str, str]]:
    """Decode CSV bytes and parse rows into dictionaries."""
    text = decode_csv_text(raw)
    if delimiter is None:
        first_line = text.splitlines()[0] if text else ""
        delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    return [
        {k.strip(): (v or "").strip() for k, v in row.items() if k is not None} for row in reader
    ]


def norm_key(row: dict[str | None, str | None]) -> dict[str, str]:
    """Uppercase and strip keys/values of a CSV row dict."""
    return {k.strip().upper(): (v or "").strip() for k, v in row.items() if k is not None}


def clean_int(raw: object, default: int = 0) -> int:
    """Parse integer stripping thousands separators."""
    s = str(raw or "").strip().replace(".", "").replace(",", "").replace(" ", "")
    if not s:
        return default
    try:
        return int(s)
    except ValueError:
        return default


def clean_float(raw: object) -> float:
    """Parse float tolerating percentages and decimal commas."""
    s = str(raw or "").strip().replace("%", "").replace(" ", "")
    if not s:
        return 0.0
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0
