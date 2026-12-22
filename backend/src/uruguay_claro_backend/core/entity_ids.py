"""Deterministic entity identifiers, privacy guards, and OCDS anomaly detection."""

from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from typing import TypedDict

_NON_ALNUM_SPACE_RE = re.compile(r"[^a-z0-9\s]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_PROVIDER_PREFIX_RE = re.compile(r"^(?:UY-RUT-|RU/|RUT[:\s-]*|R(?=\d{12}$))", re.IGNORECASE)
_RUT_WEIGHTS: tuple[int, ...] = (4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)

_CI_PREFIX_RE = re.compile(r"(?<![A-Za-z0-9])[Cc]\d{6,8}(?![A-Za-z0-9])")
_CI_FORMATTED_RE = re.compile(r"(?<!\d)\d{1}\.\d{3}\.\d{3}-\d(?!\d)|(?<!\d)\d{6,7}-\d(?!\d)")
_CI_BARE_RE = re.compile(r"(?<![A-Za-z0-9-])\d{7,8}(?![A-Za-z0-9-])")

_DEFAULT_CI_SALT = "uc-ci-v1:"
_RUT_LENGTH = 12
_RUT_MAX_DEP = 22
_RUT_MOD = 11
_RUT_INVALID_CHECK = 10
_MIN_CI_MASK_DIGITS = 5
_MIN_FOREIGN_ID_LEN = 5
_CI_LENGTHS = (7, 8)
_ANOMALY_RATIO_LIMIT = 100.0

_CURRENCY_THRESHOLDS: dict[str, tuple[float | None, float, float, str]] = {
    "UYU": (50_000_000_000, 25_000_000, 500_000_000, "$U"),
    "USD": (1_200_000_000, 600_000, 12_000_000, "USD"),
    "UI": (None, 4_000_000, 75_000_000, "UI"),
    "UYI": (None, 4_000_000, 75_000_000, "UI"),
}


class ProviderClassification(TypedDict):
    """Normalized classification result for an ARCE/RUPE supplier identifier."""

    id_clean: str
    id_tipo: str
    rut_12: str
    id_masked: str
    ci_hash: str


def norm_text(val: object) -> str:
    """Normalize text to lowercase ASCII alphanumeric words separated by single spaces."""
    if val is None:
        return ""
    s = unicodedata.normalize("NFKD", str(val))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return _MULTI_SPACE_RE.sub(" ", _NON_ALNUM_SPACE_RE.sub(" ", s)).strip()


def slugify_uy(text: str, max_len: int = 80) -> str:
    """Create a stable URL slug from Spanish/Uruguayan display text."""
    slug = re.sub(r"\s+", "-", norm_text(text)).strip("-")
    if len(slug) > max_len:
        slug = slug[:max_len].rstrip("-")
    return slug or "entidad"


def is_valid_uy_rut(rut: str) -> bool:
    """Validate a 12-digit Uruguayan RUT using DGI modulo-11 rules."""
    s = re.sub(r"[\s.-]", "", rut.strip())
    if len(s) != _RUT_LENGTH or not s.isdigit():
        return False
    dep = int(s[:2])
    if dep < 1 or dep > _RUT_MAX_DEP or s[2:8] == "000000":
        return False
    total = sum(int(d) * w for d, w in zip(s[:11], _RUT_WEIGHTS, strict=True))
    dc = _RUT_MOD - (total % _RUT_MOD)
    if dc == _RUT_MOD:
        dc = 0
    elif dc == _RUT_INVALID_CHECK:
        return False
    return dc == int(s[11])


def _extract_ci_digits(raw_ci: str) -> str:
    s = raw_ci.strip()
    if s.upper().startswith("C") and s[1:].replace(".", "").replace("-", "").isdigit():
        s = s[1:]
    return re.sub(r"\D+", "", s)


def mask_ci(raw_ci: str) -> str:
    """Mask a Uruguayan C.I. as ``***NNNN-D`` (never exposing the full number)."""
    digits = _extract_ci_digits(raw_ci)
    if len(digits) < _MIN_CI_MASK_DIGITS:
        return "***"
    return f"***{digits[-5:-1]}-{digits[-1]}"


def hash_ci(raw_ci: str) -> str:
    """Return a deterministic salted SHA-256 hex digest for internal disambiguation only."""
    digits = _extract_ci_digits(raw_ci)
    if not digits:
        return ""
    salt = os.environ.get("URUGUAY_CLARO_CI_SALT", "").strip() or _DEFAULT_CI_SALT
    return hashlib.sha256(f"{salt}{digits}".encode()).hexdigest()


def is_ci_query(query: str) -> bool:
    """Return True if a search string looks like a Uruguayan Cedula de Identidad."""
    s = query.strip()
    if not s:
        return False
    if _CI_PREFIX_RE.search(s) or _CI_FORMATTED_RE.search(s):
        return True
    return any(len(m.group(0)) in _CI_LENGTHS for m in _CI_BARE_RE.finditer(s))


def _make_ci_classification(raw_value: str) -> ProviderClassification:
    masked = mask_ci(raw_value)
    return {
        "id_clean": masked,
        "id_tipo": "CI_UY",
        "rut_12": "",
        "id_masked": masked,
        "ci_hash": hash_ci(raw_value),
    }


def _empty_classification() -> ProviderClassification:
    return {"id_clean": "", "id_tipo": "SIN_ID", "rut_12": "", "id_masked": "", "ci_hash": ""}


def classify_provider_id(raw_id: str) -> ProviderClassification:
    """Classify an ARCE/RUPE supplier identifier without ever exposing plaintext C.I.

    Uses explicit regex prefix removal (never ``lstrip('RU/')`` which corrupts IDs
    such as ``URU12345``).
    """
    orig = raw_id.strip()
    if not orig:
        return _empty_classification()
    cleaned_compact = re.sub(r"\s+", "", _PROVIDER_PREFIX_RE.sub("", orig).strip()).upper()
    if not cleaned_compact:
        return _empty_classification()

    if cleaned_compact.startswith("***") and "-" in cleaned_compact:
        return {
            "id_clean": cleaned_compact,
            "id_tipo": "CI_UY",
            "rut_12": "",
            "id_masked": cleaned_compact,
            "ci_hash": "",
        }
    if _CI_PREFIX_RE.fullmatch(cleaned_compact) or _CI_FORMATTED_RE.fullmatch(cleaned_compact):
        return _make_ci_classification(cleaned_compact)

    digits_only = re.sub(r"[\s.-]", "", cleaned_compact)
    if len(digits_only) == _RUT_LENGTH and digits_only.isdigit() and is_valid_uy_rut(digits_only):
        return {
            "id_clean": digits_only,
            "id_tipo": "RUT_UY",
            "rut_12": digits_only,
            "id_masked": digits_only,
            "ci_hash": "",
        }
    if cleaned_compact.startswith("X") and len(cleaned_compact) >= _MIN_FOREIGN_ID_LEN:
        return {
            "id_clean": cleaned_compact,
            "id_tipo": "EXTRANJERO",
            "rut_12": "",
            "id_masked": cleaned_compact,
            "ci_hash": "",
        }
    if len(digits_only) in _CI_LENGTHS and digits_only.isdigit():
        return _make_ci_classification(digits_only)

    return {
        "id_clean": cleaned_compact,
        "id_tipo": "OTRO",
        "rut_12": "",
        "id_masked": cleaned_compact,
        "ci_hash": "",
    }


def _check_currency_threshold(tipo_n: str, cur: str, amt: float) -> tuple[bool, str]:
    bounds = _CURRENCY_THRESHOLDS.get(cur)
    if bounds is None:
        return (False, "")
    global_cap, cd_cap, la_cap, label = bounds
    if global_cap is not None and amt > global_cap:
        return (
            True,
            f"Monto individual superior a {label} {global_cap:,.0f} "
            "(probable error de unidad en origen ARCE)",
        )
    if "compra directa" in tipo_n and amt > cd_cap:
        return (
            True,
            f"Compra Directa superior a {label} {cd_cap:,.0f} "
            "(excede ampliamente el tope legal TOCAF)",
        )
    if "licitacion abreviada" in tipo_n and amt > la_cap:
        return (
            True,
            f"Licitación Abreviada superior a {label} {la_cap:,.0f} "
            "(excede ampliamente el tope legal TOCAF)",
        )
    return (False, "")


def detect_amount_anomaly(
    tipo_compra: str,
    moneda: str,
    monto: float,
    award_value: float | None = None,
    items_sum: float | None = None,
) -> tuple[bool, str]:
    """Detect extreme ARCE OCDS encoding anomalies for transparent quarantine."""
    if monto <= 0:
        return (False, "")
    if award_value is not None and items_sum is not None and award_value > 0 and items_sum > 0:
        ratio = max(award_value / items_sum, items_sum / award_value)
        if ratio > _ANOMALY_RATIO_LIMIT:
            return (
                True,
                f"Discrepancia extrema ({ratio:.0f}x) entre valor de adjudicación "
                "e ítems en origen OCDS",
            )
    return _check_currency_threshold(norm_text(tipo_compra), moneda.strip().upper(), monto)
