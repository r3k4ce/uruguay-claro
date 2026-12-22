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
    """Load manually verified cross-source person links keyed by ``url_pdf``."""
    if not PERSON_LINKS_CURATED_PATH.is_file():
        return {}
    raw: object = json.loads(PERSON_LINKS_CURATED_PATH.read_text(encoding="utf-8"))
    result: dict[str, dict[str, str]] = {}
    if isinstance(raw, list):
        for item in cast("list[object]", raw):
            if not isinstance(item, dict):
                continue
            item_dict = cast("dict[object, object]", item)
            url_pdf = str(item_dict.get("url_pdf") or "").strip()
            persona_id = str(item_dict.get("persona_entity_id") or "").strip()
            if url_pdf and persona_id:
                result[url_pdf] = {
                    "persona_entity_id": persona_id,
                    "reason": str(item_dict.get("reason") or "Vínculo curado manualmente").strip(),
                }
        return result
    return result
