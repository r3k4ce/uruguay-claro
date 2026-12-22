"""Load bundled JSON entity catalogs packaged inside uruguay_claro_backend."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

CATALOG_DIR = Path(__file__).resolve().parent
ORGANISMOS_CATALOG_PATH = CATALOG_DIR / "organismos_uy.json"
PERSON_LINKS_CURATED_PATH = CATALOG_DIR / "person_links_curated.json"


def load_organismos_catalog() -> list[dict[str, object]]:
    """Load canonical Uruguayan public organisms from ``organismos_uy.json``."""
    raw: object = json.loads(ORGANISMOS_CATALOG_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        return []
    raw_list = cast("list[object]", raw)
    return [cast("dict[str, object]", item) for item in raw_list if isinstance(item, dict)]


def load_curated_person_links() -> dict[str, dict[str, str]]:
    """Load manually verified cross-source person links keyed by normalized name/key."""
    if not PERSON_LINKS_CURATED_PATH.is_file():
        return {}
    raw: object = json.loads(PERSON_LINKS_CURATED_PATH.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return {}
    raw_dict = cast("dict[object, object]", raw)
    result: dict[str, dict[str, str]] = {}
    for key, val in raw_dict.items():
        if isinstance(key, str) and not key.startswith("_") and isinstance(val, dict):
            val_dict = cast("dict[object, object]", val)
            result[key] = {str(k): str(v) for k, v in val_dict.items()}
    return result
