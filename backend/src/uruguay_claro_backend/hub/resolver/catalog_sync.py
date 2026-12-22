"""Sync canonical organisms and Unidades Ejecutoras from catalog and presupuesto_gastos."""

from __future__ import annotations

from typing import cast

from uruguay_claro_backend.catalog.loader import load_organismos_catalog
from uruguay_claro_backend.core.db.connection import row_str
from uruguay_claro_backend.core.entity_ids import norm_text
from uruguay_claro_backend.hub.resolver.helpers import (
    ACCOUNTING_INCISOS,
    EntitySpec,
    ResolverContext,
    SourceLinkSpec,
    pad_inciso,
    pad_ue,
)

_PREFERRED_SLUGS: dict[str, str] = {
    "org:inciso-29": "asse",
    "org:inciso-25": "anep",
    "org:inciso-26": "udelar",
    "org:ute": "ute",
    "org:ose": "ose",
    "org:antel": "antel",
    "org:ancap": "ancap",
    "org:bps": "bps",
    "org:brou": "brou",
    "org:bcu": "bcu",
    "org:bhu": "bhu",
    "org:bse": "bse",
    "org:anp": "anp",
    "org:correo": "correo-uruguayo",
}
_MIN_SHORT_SLUG_LEN = 3
_PRESUPUESTO_URL = "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029"


def _str_list(val: object) -> list[str]:
    if not isinstance(val, list):
        return []
    return [str(x) for x in cast("list[object]", val) if x]


def _register_catalog_organism(ctx: ResolverContext, item: dict[str, object]) -> None:
    eid = str(item.get("entity_id") or "")
    inc_raw = str(item.get("inciso_cod") or "").strip()
    inc_2d = pad_inciso(inc_raw) if inc_raw else ""
    cname = str(item.get("canonical_name") or "")
    sname = str(item.get("short_name") or "")
    clasif = str(item.get("clasificacion") or "")
    sub = f"{clasif} · Inciso {inc_2d}" if inc_2d else clasif
    ckey = f"inciso:{inc_2d}" if inc_2d else eid
    ctx.add_entity(
        EntitySpec(
            entity_id=eid,
            entity_type="organismo",
            canonical_name=cname,
            short_name=sname,
            canonical_key=ckey,
            subtitle=sub,
            metadata={"clasificacion": clasif, "inciso_cod": inc_2d, "is_accounting_inciso": False},
            preferred_slug=_PREFERRED_SLUGS.get(eid, cname),
        )
    )
    if inc_2d:
        ctx.inciso_to_entity[inc_2d] = eid
    ctx.add_alias(eid, cname, "catalog", "canonical_name")
    if sname and len(norm_text(sname)) >= 2:
        ctx.add_alias(eid, sname, "catalog", "short_name")
    for alias in _str_list(item.get("aliases")):
        ctx.add_alias(eid, alias, "catalog", "curated_alias")


def _index_curated_ues(
    entries: list[dict[str, object]],
) -> dict[tuple[str, str], dict[str, object]]:
    out: dict[tuple[str, str], dict[str, object]] = {}
    for entry in entries:
        pid = str(entry.get("parent_entity_id") or "")
        labels = [
            str(entry.get("canonical_name") or ""),
            str(entry.get("short_name") or ""),
            *_str_list(entry.get("ue_aliases")),
        ]
        for label in labels:
            na = norm_text(label)
            if na:
                out[(pid, na)] = entry
    return out


def _sync_budget_ues(
    ctx: ResolverContext,
    curated_ue_entries: list[dict[str, object]],
) -> set[str]:
    by_parent_norm = _index_curated_ues(curated_ue_entries)
    matched_curated: set[str] = set()
    rows = ctx.conn.execute(
        """
        SELECT DISTINCT institucion_cod, inst_desc, clasificacion_inciso, unidad_ejecutora, ue_desc
        FROM presupuesto_gastos
        WHERE institucion_cod IS NOT NULL AND TRIM(institucion_cod) != ''
        ORDER BY CAST(institucion_cod AS INT), CAST(unidad_ejecutora AS INT)
        """
    ).fetchall()

    for row in rows:
        inc_raw = row_str(row, "institucion_cod").strip()
        if not inc_raw.isdigit():
            continue
        inc_2d = str(int(inc_raw)).zfill(2)
        parent_eid = ctx.inciso_to_entity.get(inc_2d)
        ue_raw = row_str(row, "unidad_ejecutora").strip()
        ue_desc = row_str(row, "ue_desc").strip()
        if inc_2d in ACCOUNTING_INCISOS or not parent_eid or not ue_raw or not ue_desc:
            continue
        ue_3d = pad_ue(ue_raw)
        ue_eid = f"ue:{inc_2d}-{ue_3d}"
        if ue_eid in ctx.entity_type_map:
            continue

        cur_match = by_parent_norm.get((parent_eid, norm_text(ue_desc)))
        short_name = str(cur_match.get("short_name") or "") if cur_match else ""
        if cur_match:
            matched_curated.add(str(cur_match.get("entity_id") or ""))

        parent_name = row_str(row, "inst_desc")
        pref_slug = (
            short_name.lower()
            if len(short_name) >= _MIN_SHORT_SLUG_LEN
            else f"{ue_desc}-{inc_2d}-{ue_3d}"
        )
        ctx.add_entity(
            EntitySpec(
                entity_id=ue_eid,
                entity_type="ue",
                canonical_name=ue_desc,
                short_name=short_name,
                canonical_key=f"ue:{inc_2d}-{ue_3d}",
                parent_entity_id=parent_eid,
                subtitle=f"Unidad Ejecutora {inc_2d}-{ue_3d} · {parent_name}",
                metadata={
                    "clasificacion": row_str(row, "clasificacion_inciso", "Unidad Ejecutora"),
                    "inciso_cod": inc_2d,
                    "ue_cod": ue_3d,
                    "parent_name": parent_name,
                },
                preferred_slug=pref_slug,
            )
        )
        ctx.ue_key_to_entity[(inc_2d, ue_3d)] = ue_eid
        ctx.add_alias(ue_eid, ue_desc, "presupuesto", "ue_official_name")
        if cur_match:
            for alias in _str_list(cur_match.get("ue_aliases")):
                ctx.add_alias(ue_eid, alias, "catalog", "curated_ue_alias")
        ctx.add_link(
            SourceLinkSpec(
                entity_id=ue_eid,
                source_table="presupuesto_gastos",
                source_row_id=f"{inc_2d}-{ue_3d}",
                role="unidad_ejecutora",
                confidence="exact_key",
                match_reason=f"Inciso {inc_2d} / UE {ue_3d}",
                source_url=_PRESUPUESTO_URL,
                source_updated_at=ctx.sync_dates.get("presupuesto", ""),
            )
        )
    return matched_curated


def sync_catalog_and_ues(ctx: ResolverContext) -> None:
    """Populate canonical organisms and Unidades Ejecutoras into ``ctx``."""
    curated_ue_entries: list[dict[str, object]] = []
    for item in load_organismos_catalog():
        if item.get("parent_entity_id"):
            curated_ue_entries.append(item)
        else:
            _register_catalog_organism(ctx, item)

    matched_curated = _sync_budget_ues(ctx, curated_ue_entries)
    for entry in curated_ue_entries:
        eid = str(entry.get("entity_id") or "")
        pid = str(entry.get("parent_entity_id") or "")
        if eid in matched_curated or pid not in ctx.entity_type_map:
            continue
        cname = str(entry.get("canonical_name") or "")
        sname = str(entry.get("short_name") or "")
        ctx.add_entity(
            EntitySpec(
                entity_id=eid,
                entity_type="ue",
                canonical_name=cname,
                short_name=sname,
                canonical_key=eid,
                parent_entity_id=pid,
                subtitle="Unidad Ejecutora / Dependencia",
                metadata={
                    "clasificacion": "Unidad Ejecutora",
                    "inciso_cod": pid.replace("org:inciso-", ""),
                    "ue_cod": "",
                },
                preferred_slug=sname or cname,
            )
        )
        ctx.add_alias(eid, cname, "catalog", "curated_ue_name")
        if sname:
            ctx.add_alias(eid, sname, "catalog", "short_name")
        for alias in _str_list(entry.get("ue_aliases")):
            ctx.add_alias(eid, alias, "catalog", "curated_ue_alias")
