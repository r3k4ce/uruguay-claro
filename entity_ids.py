"""Deterministic entity identifiers, privacy guards, and OCDS anomaly detection.

Pure stdlib module shared by ingest.py, db.py, resolver.py, fuentes_servicios.py,
and hub_queries.py.
"""

from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from typing import Any

_NON_ALNUM_SPACE_RE = re.compile(r"[^a-z0-9\s]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_PROVIDER_PREFIX_RE = re.compile(r"^(?:UY-RUT-|RU/|RUT[:\s-]*|R(?=\d{12}$))", re.IGNORECASE)
_RUT_WEIGHTS = (4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)

# Detect explicit C.I. patterns without matching 12-digit RUTs, years, or law numbers.
_CI_PREFIX_RE = re.compile(r"(?<![A-Za-z0-9])[Cc]\d{6,8}(?![A-Za-z0-9])")
_CI_FORMATTED_RE = re.compile(r"(?<!\d)\d{1}\.\d{3}\.\d{3}-\d(?!\d)|(?<!\d)\d{6,7}-\d(?!\d)")
_CI_BARE_RE = re.compile(r"(?<![A-Za-z0-9-])\d{7,8}(?![A-Za-z0-9-])")

_DEFAULT_CI_SALT = "uc-ci-v1:"


def norm_text(val: Any) -> str:
    """Normalize text to lowercase ASCII alphanumeric words separated by single spaces."""
    if val is None:
        return ""
    s = unicodedata.normalize("NFKD", str(val))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    s = _NON_ALNUM_SPACE_RE.sub(" ", s)
    return _MULTI_SPACE_RE.sub(" ", s).strip()


def slugify_uy(text: str, max_len: int = 80) -> str:
    """Create a stable URL slug from Spanish/Uruguayan display text."""
    base = norm_text(text)
    slug = re.sub(r"\s+", "-", base).strip("-")
    if len(slug) > max_len:
        slug = slug[:max_len].rstrip("-")
    return slug or "entidad"


def is_valid_uy_rut(rut: str) -> bool:
    """Validate a 12-digit Uruguayan RUT using DGI modulo-11 rules."""
    s = re.sub(r"[\s.-]", "", str(rut or "").strip())
    if len(s) != 12 or not s.isdigit():
        return False
    dep = int(s[:2])
    if dep < 1 or dep > 22:
        return False
    if s[2:8] == "000000":
        return False
    if s[8:11] != "001":
        # Most active RUPE/ARCE RUTs use 001; non-001 branches are rare but still check-digit valid
        pass
    total = sum(int(d) * w for d, w in zip(s[:11], _RUT_WEIGHTS))
    rem = total % 11
    dc = 11 - rem
    if dc == 11:
        dc = 0
    elif dc == 10:
        return False
    return dc == int(s[11])


def _extract_ci_digits(raw_ci: str) -> str:
    s = str(raw_ci or "").strip()
    if s.upper().startswith("C") and s[1:].replace(".", "").replace("-", "").isdigit():
        s = s[1:]
    digits = re.sub(r"\D+", "", s)
    return digits


def mask_ci(raw_ci: str) -> str:
    """Mask a Uruguayan C.I. as ***NNNN-D (never exposing the full number)."""
    digits = _extract_ci_digits(raw_ci)
    if len(digits) < 5:
        return "***"
    check = digits[-1]
    body_tail = digits[-5:-1]
    return f"***{body_tail}-{check}"


def hash_ci(raw_ci: str) -> str:
    """Return a deterministic salted SHA-256 hex digest for internal disambiguation only."""
    digits = _extract_ci_digits(raw_ci)
    if not digits:
        return ""
    salt = os.environ.get("URUGUAY_CLARO_CI_SALT", "").strip() or _DEFAULT_CI_SALT
    return hashlib.sha256(f"{salt}{digits}".encode("utf-8")).hexdigest()


def is_ci_query(query: str) -> bool:
    """Return True if a search string looks like a Uruguayan Cédula de Identidad."""
    s = str(query or "").strip()
    if not s:
        return False
    # Never block valid 12-digit RUT queries
    if _CI_PREFIX_RE.search(s):
        return True
    if _CI_FORMATTED_RE.search(s):
        return True
    for m in _CI_BARE_RE.finditer(s):
        tok = m.group(0)
        if len(tok) in (7, 8):
            return True
    return False


def classify_provider_id(raw_id: str) -> dict[str, str]:
    """Classify an ARCE/RUPE supplier identifier without ever exposing plaintext C.I.

    Uses explicit regex prefix removal (never lstrip('RU/') which corrupts IDs like 'URU12345').
    """
    orig = str(raw_id or "").strip()
    if not orig:
        return {"id_clean": "", "id_tipo": "SIN_ID", "rut_12": "", "id_masked": "", "ci_hash": ""}

    # Remove only exact known prefixes
    cleaned = _PROVIDER_PREFIX_RE.sub("", orig).strip()
    cleaned_compact = re.sub(r"[\s]+", "", cleaned).upper()

    if not cleaned_compact:
        return {"id_clean": "", "id_tipo": "SIN_ID", "rut_12": "", "id_masked": "", "ci_hash": ""}

    # Uruguayan C.I. (e.g. C10670261 or already-masked ***7026-1)
    if cleaned_compact.startswith("***") and "-" in cleaned_compact:
        return {
            "id_clean": cleaned_compact,
            "id_tipo": "CI_UY",
            "rut_12": "",
            "id_masked": cleaned_compact,
            "ci_hash": "",
        }
    if _CI_PREFIX_RE.fullmatch(cleaned_compact) or _CI_FORMATTED_RE.fullmatch(cleaned_compact):
        masked = mask_ci(cleaned_compact)
        return {
            "id_clean": masked,
            "id_tipo": "CI_UY",
            "rut_12": "",
            "id_masked": masked,
            "ci_hash": hash_ci(cleaned_compact),
        }

    # Valid 12-digit RUT
    digits_only = re.sub(r"[\s.-]", "", cleaned_compact)
    if len(digits_only) == 12 and digits_only.isdigit() and is_valid_uy_rut(digits_only):
        return {
            "id_clean": digits_only,
            "id_tipo": "RUT_UY",
            "rut_12": digits_only,
            "id_masked": digits_only,
            "ci_hash": "",
        }

    # Foreign supplier IDs in ARCE OCDS use leading X + ISO3 country prefix (e.g. XCHN..., XDEUDE...)
    if cleaned_compact.startswith("X") and len(cleaned_compact) >= 5:
        return {
            "id_clean": cleaned_compact,
            "id_tipo": "EXTRANJERO",
            "rut_12": "",
            "id_masked": cleaned_compact,
            "ci_hash": "",
        }

    # Bare 7-8 digit numeric string in a provider ID column is treated conservatively as CI_UY
    if len(digits_only) in (7, 8) and digits_only.isdigit():
        masked = mask_ci(digits_only)
        return {
            "id_clean": masked,
            "id_tipo": "CI_UY",
            "rut_12": "",
            "id_masked": masked,
            "ci_hash": hash_ci(digits_only),
        }

    return {
        "id_clean": cleaned_compact,
        "id_tipo": "OTRO",
        "rut_12": "",
        "id_masked": cleaned_compact,
        "ci_hash": "",
    }


def detect_amount_anomaly(
    tipo_compra: str,
    moneda: str,
    monto: float,
    award_value: float | None = None,
    items_sum: float | None = None,
) -> tuple[bool, str]:
    """Detect extreme ARCE OCDS encoding anomalies for transparent quarantine."""
    try:
        amt = float(monto or 0.0)
    except (TypeError, ValueError):
        return (False, "")
    if amt <= 0:
        return (False, "")

    if award_value is not None and items_sum is not None and award_value > 0 and items_sum > 0:
        ratio = max(award_value / items_sum, items_sum / award_value)
        if ratio > 100.0:
            return (
                True,
                f"Discrepancia extrema ({ratio:.0f}x) entre valor de adjudicación e ítems en origen OCDS",
            )

    cur = str(moneda or "").strip().upper()
    tipo_n = norm_text(tipo_compra)

    if cur == "UYU":
        if amt > 50_000_000_000:
            return (True, "Monto individual superior a $U 50.000 millones (probable error de unidad en origen ARCE)")
        if "compra directa" in tipo_n and amt > 25_000_000:
            return (True, "Compra Directa superior a $U 25 millones (excede ampliamente el tope legal TOCAF)")
        if "licitacion abreviada" in tipo_n and amt > 500_000_000:
            return (True, "Licitación Abreviada superior a $U 500 millones (excede ampliamente el tope legal TOCAF)")
    elif cur == "USD":
        if amt > 1_200_000_000:
            return (True, "Monto individual superior a USD 1.200 millones (probable error de unidad en origen ARCE)")
        if "compra directa" in tipo_n and amt > 600_000:
            return (True, "Compra Directa superior a USD 600.000 (excede ampliamente el tope legal TOCAF)")
        if "licitacion abreviada" in tipo_n and amt > 12_000_000:
            return (True, "Licitación Abreviada superior a USD 12 millones (excede ampliamente el tope legal TOCAF)")
    elif cur in ("UI", "UYI"):
        if "compra directa" in tipo_n and amt > 4_000_000:
            return (True, "Compra Directa superior a 4 millones UI (probable error de unidad en origen ARCE)")
        if "licitacion abreviada" in tipo_n and amt > 75_000_000:
            return (True, "Licitación Abreviada superior a 75 millones UI (probable error de unidad en origen ARCE)")

    return (False, "")
