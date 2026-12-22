"""Shared context, parsers, and slug/name normalization helpers for the entity resolver."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime

from uruguay_claro_backend.core.entity_ids import norm_text, slugify_uy

ACCOUNTING_INCISOS: frozenset[str] = frozenset({"20", "21", "22", "23", "24"})

_BUYER_PAIR_RE = re.compile(
    r"(?:UY-)?(?:INC|ARCE)[-/ ]*(\d{1,2})[-/ ]*(?:UE[-/ ]*)?(\d{1,3})", re.IGNORECASE
)
_BUYER_NUM_RE = re.compile(r"^(\d{1,2})[-/](\d{1,3})$")
_BUYER_INC_RE = re.compile(r"(?:INC|INCISO)[_\s:-]*(\d{1,2})\b", re.IGNORECASE)
_MAX_INCISO = 40
_MIN_ALIAS_LEN = 2

_PARTY_MAP: dict[str, str] = {
    "nacional": "Partido Nacional",
    "partido nacional": "Partido Nacional",
    "frente amplio": "Frente Amplio",
    "partido frente amplio": "Frente Amplio",
    "colorado": "Partido Colorado",
    "partido colorado": "Partido Colorado",
    "cabildo abierto": "Cabildo Abierto",
    "partido cabildo abierto": "Cabildo Abierto",
    "identidad soberana": "Identidad Soberana",
    "partido identidad soberana": "Identidad Soberana",
    "independiente": "Partido Independiente",
    "partido independiente": "Partido Independiente",
    "partido ecologista radical intransigente": "PERI",
    "peri": "PERI",
}


def utc_iso() -> str:
    """Return the current UTC timestamp formatted as ISO-8601 with trailing ``Z``."""
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def pad_inciso(raw: str) -> str:
    """Zero-pad a numeric inciso code to 2 digits."""
    s = raw.strip()
    return str(int(s)).zfill(2) if s.isdigit() else s


def pad_ue(raw: str) -> str:
    """Zero-pad a numeric unidad ejecutora code to 3 digits."""
    s = raw.strip()
    return str(int(s)).zfill(3) if s.isdigit() else s


def parse_buyer_inciso_ue(buyer_id_raw: str) -> tuple[str, str]:
    """Extract ``(inciso_2d, ue_3d)`` from ARCE OCDS buyer/procuringEntity IDs when present."""
    s = buyer_id_raw.strip()
    if not s:
        return ("", "")
    match = _BUYER_PAIR_RE.search(s) or _BUYER_NUM_RE.match(s)
    if match:
        inc_int = int(match.group(1))
        if 1 <= inc_int <= _MAX_INCISO:
            return (str(inc_int).zfill(2), str(int(match.group(2))).zfill(3))
    match_inc = _BUYER_INC_RE.search(s)
    if match_inc:
        inc_int = int(match_inc.group(1))
        if 1 <= inc_int <= _MAX_INCISO:
            return (str(inc_int).zfill(2), "")
    return ("", "")


def split_pedido_autores(autores_raw: str) -> list[str]:
    """Split Camara de Representantes co-author strings (separated by ``+``)."""
    raw = autores_raw.strip()
    if not raw:
        return []
    return [
        p for p in (re.sub(r"\s+", " ", part).strip() for part in re.split(r"\s*\+\s*", raw)) if p
    ]


def normalize_partido(raw: str) -> str:
    """Normalize Uruguayan political party names into canonical display labels."""
    s = re.sub(r"\s+", " ", raw.strip())
    n = norm_text(s)
    if not n:
        return ""
    return _PARTY_MAP.get(n, s.title())


def format_person_display(raw_name: str) -> str:
    """Convert ``'APELLIDOS, NOMBRES'`` into readable ``'Nombres Apellidos'``."""
    s = raw_name.strip()
    if "," in s:
        ap, nm = s.split(",", 1)
        return f"{nm.strip().title()} {ap.strip().title()}".strip()
    return s.title()


def split_name_tokens(raw_name: str) -> tuple[set[str], set[str], set[str]]:
    """Split a person name into ``(surname_tokens, given_tokens, all_tokens)``."""
    if "," in raw_name:
        ap_str, nm_str = raw_name.split(",", 1)
        ap_toks = set(norm_text(ap_str).split())
        nm_toks = set(norm_text(nm_str).split())
    else:
        toks = norm_text(raw_name).split()
        ap_toks = set(toks[-1:])
        nm_toks = set(toks[:-1])
    return (ap_toks, nm_toks, ap_toks | nm_toks)


def unique_slug(base: str, used: set[str]) -> str:
    """Generate a unique URL slug tracking collisions in ``used``."""
    cand = slugify_uy(base)
    if cand not in used:
        used.add(cand)
        return cand
    i = 2
    while f"{cand}-{i}" in used:
        i += 1
    final = f"{cand}-{i}"
    used.add(final)
    return final


def sync_date_map(conn: sqlite3.Connection) -> dict[str, str]:
    """Read last_success_at timestamps keyed by sync source name."""
    try:
        rows = conn.execute("SELECT source, last_success_at FROM sync_metadata").fetchall()
    except sqlite3.OperationalError:
        return {}
    return {str(r[0]): str(r[1] or "") for r in rows}


def _empty_obj_dict() -> dict[str, object]:
    return {}


def _empty_str_set() -> set[str]:
    return set()


def _empty_obj_tuple_list() -> list[tuple[object, ...]]:
    return []


def _empty_alias_key_set() -> set[tuple[str, str, str]]:
    return set()


def _empty_alias_batch() -> list[tuple[str, str, str, str, str]]:
    return []


def _empty_links_batch() -> list[tuple[str, str, str, str, str, str, str, str]]:
    return []


def _empty_reviews_batch() -> list[tuple[str, str, str, str, str, str]]:
    return []


def _empty_str_dict() -> dict[str, str]:
    return {}


def _empty_opt_str_dict() -> dict[str, str | None]:
    return {}


def _empty_alias_index() -> dict[str, set[str]]:
    return defaultdict(set)


def _empty_ue_map() -> dict[tuple[str, str], str]:
    return {}


def _empty_person_pool() -> list[tuple[str, set[str], set[str], set[str]]]:
    return []


@dataclass(frozen=True)
class EntitySpec:
    """Data bundle describing one canonical entity row to persist."""

    entity_id: str
    entity_type: str
    canonical_name: str
    short_name: str
    canonical_key: str
    parent_entity_id: str | None = None
    subtitle: str = ""
    metadata: dict[str, object] = field(default_factory=_empty_obj_dict)
    preferred_slug: str = ""


@dataclass(frozen=True)
class SourceLinkSpec:
    """Data bundle describing one provenance link row."""

    entity_id: str
    source_table: str
    source_row_id: str
    role: str
    confidence: str
    match_reason: str = ""
    source_url: str = ""
    source_updated_at: str = ""


@dataclass
class ResolverContext:
    """Mutable state shared across entity resolution phases."""

    conn: sqlite3.Connection
    now_iso: str
    sync_dates: dict[str, str]
    used_slugs: set[str] = field(default_factory=_empty_str_set)
    entities_batch: list[tuple[object, ...]] = field(default_factory=_empty_obj_tuple_list)
    aliases_seen: set[tuple[str, str, str]] = field(default_factory=_empty_alias_key_set)
    aliases_batch: list[tuple[str, str, str, str, str]] = field(default_factory=_empty_alias_batch)
    links_batch: list[tuple[str, str, str, str, str, str, str, str]] = field(
        default_factory=_empty_links_batch
    )
    reviews_batch: list[tuple[str, str, str, str, str, str]] = field(
        default_factory=_empty_reviews_batch
    )
    entity_type_map: dict[str, str] = field(default_factory=_empty_str_dict)
    entity_parent: dict[str, str | None] = field(default_factory=_empty_opt_str_dict)
    alias_index: dict[str, set[str]] = field(default_factory=_empty_alias_index)
    inciso_to_entity: dict[str, str] = field(default_factory=_empty_str_dict)
    ue_key_to_entity: dict[tuple[str, str], str] = field(default_factory=_empty_ue_map)
    dip_parsed: list[tuple[str, set[str], set[str], set[str]]] = field(
        default_factory=_empty_person_pool
    )
    sen_parsed: list[tuple[str, set[str], set[str], set[str]]] = field(
        default_factory=_empty_person_pool
    )

    def add_entity(self, spec: EntitySpec) -> str:
        """Register an entity row and return its unique assigned slug."""
        slug = unique_slug(spec.preferred_slug or spec.canonical_name, self.used_slugs)
        self.entities_batch.append(
            (
                spec.entity_id,
                spec.entity_type,
                slug,
                spec.canonical_name,
                spec.short_name,
                spec.canonical_key,
                spec.parent_entity_id,
                spec.subtitle,
                json.dumps(spec.metadata, ensure_ascii=False),
                self.now_iso,
            )
        )
        self.entity_type_map[spec.entity_id] = spec.entity_type
        self.entity_parent[spec.entity_id] = spec.parent_entity_id
        return slug

    def add_alias(
        self,
        entity_id: str,
        alias_raw: str,
        source: str,
        match_rule: str,
        *,
        index_for_match: bool = True,
    ) -> None:
        """Register a normalized alias and optionally add it to the strict match index."""
        raw = alias_raw.strip()
        na = norm_text(raw)
        if not raw or not na:
            return
        key = (entity_id, na, source)
        if key not in self.aliases_seen:
            self.aliases_seen.add(key)
            self.aliases_batch.append((entity_id, raw, na, source, match_rule))
        if index_for_match and len(na) >= _MIN_ALIAS_LEN:
            self.alias_index[na].add(entity_id)

    def add_link(self, spec: SourceLinkSpec) -> None:
        """Append one provenance record to ``links_batch``."""
        self.links_batch.append(
            (
                spec.entity_id,
                spec.source_table,
                spec.source_row_id,
                spec.role,
                spec.confidence,
                spec.match_reason,
                spec.source_url,
                spec.source_updated_at,
            )
        )

    def add_review(
        self,
        source_table: str,
        source_row_id: str,
        raw_label: str,
        candidates: list[str],
        reason: str,
    ) -> None:
        """Append an unresolved or ambiguous match to ``entity_match_review``."""
        self.reviews_batch.append(
            (
                source_table,
                source_row_id,
                raw_label[:240],
                json.dumps(candidates[:10]),
                reason[:300],
                self.now_iso,
            )
        )

    def resolve_org_label(self, label: str) -> tuple[str | None, str | None, list[str]]:
        """Resolve an organism/UE label strictly by unique exact alias."""
        na = norm_text(label)
        if not na:
            return (None, None, [])
        hits = sorted(self.alias_index.get(na, set()))
        if not hits:
            return (None, None, [])
        if len(hits) == 1:
            eid = hits[0]
            if self.entity_type_map.get(eid) == "ue":
                return (self.entity_parent.get(eid), eid, [])
            return (eid, None, [])
        top_hits = [h for h in hits if self.entity_type_map.get(h) == "organismo"]
        if len(top_hits) == 1:
            return (top_hits[0], None, [])
        parents = {self.entity_parent.get(h) or h for h in hits}
        if len(parents) == 1:
            return (next(iter(parents)), None, hits)
        return (None, None, hits)
