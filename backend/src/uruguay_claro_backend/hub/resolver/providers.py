"""Resolve ARCE/RUPE providers (strictly RUT_UY and EXTRANJERO; never C.I.)."""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict

from uruguay_claro_backend.core.db.connection import row_int, row_str
from uruguay_claro_backend.core.entity_ids import norm_text
from uruguay_claro_backend.hub.resolver.helpers import EntitySpec, ResolverContext


def _register_rut_provider(
    ctx: ResolverContext,
    pid_raw: str,
    variants: list[tuple[str, str, int]],
    rupe_rec: sqlite3.Row | None,
) -> str:
    eid = f"prov:rut-{pid_raw}"
    rupe_name = row_str(rupe_rec, "denominacion").strip() if rupe_rec else ""
    if rupe_rec and rupe_name:
        depto = row_str(rupe_rec, "departamento").strip()
        estado = row_str(rupe_rec, "estado").strip()
        parts = [f"RUT {pid_raw}", *(p for p in (depto, estado) if p)]
        cname = rupe_name
        sub = " · ".join(parts)
        meta: dict[str, object] = {
            "id_tipo": "RUT_UY",
            "rut_12": pid_raw,
            "en_rupe": True,
            "departamento": depto,
            "estado_rupe": estado,
        }
        source = "rupe"
    else:
        cname = next((n for _, n, _ in variants if n), f"RUT {pid_raw}")
        sub = f"RUT {pid_raw} · Proveedor ARCE"
        meta = {"id_tipo": "RUT_UY", "rut_12": pid_raw, "en_rupe": False}
        source = "arce"

    ctx.add_entity(
        EntitySpec(
            entity_id=eid,
            entity_type="proveedor",
            canonical_name=cname,
            short_name="",
            canonical_key=f"rut:{pid_raw}",
            subtitle=sub,
            metadata=meta,
            preferred_slug=pid_raw,
        )
    )
    ctx.add_alias(eid, pid_raw, "arce", "rut_12", index_for_match=False)
    ctx.add_alias(eid, cname, source, "canonical_name", index_for_match=False)
    for _, vname, _ in variants:
        if vname and norm_text(vname) != norm_text(cname):
            ctx.add_alias(eid, vname, "arce", "arce_razon_social", index_for_match=False)
    return eid


def _register_foreign_provider(
    ctx: ResolverContext, pid_raw: str, variants: list[tuple[str, str, int]]
) -> str | None:
    safe_key = re.sub(r"[^A-Za-z0-9]", "", pid_raw).upper()
    if not safe_key:
        return None
    eid = f"prov:ext-{safe_key}"
    cname = next((n for _, n, _ in variants if n), pid_raw)
    if eid not in ctx.entity_type_map:
        ctx.add_entity(
            EntitySpec(
                entity_id=eid,
                entity_type="proveedor",
                canonical_name=cname,
                short_name="",
                canonical_key=f"ext:{safe_key}",
                subtitle=f"Proveedor extranjero · {safe_key}",
                metadata={"id_tipo": "EXTRANJERO", "ext_id": safe_key, "en_rupe": False},
                preferred_slug=f"ext-{safe_key.lower()}",
            )
        )
    ctx.add_alias(eid, cname, "arce", "canonical_name", index_for_match=False)
    return eid


def resolve_providers(ctx: ResolverContext) -> dict[str, str]:
    """Build canonical provider entities and return ``proveedor_id_raw -> entity_id``."""
    rupe_by_rut = {
        row_str(row, "rut_12"): row
        for row in ctx.conn.execute(
            "SELECT * FROM rupe_proveedores WHERE id_tipo = 'RUT_UY' AND rut_12 != ''"
        ).fetchall()
    }
    prov_rows = ctx.conn.execute(
        """
        SELECT proveedor_id_raw, proveedor_id_tipo, proveedor_nombre_raw, COUNT(*) AS cnt
        FROM compras_adjudicaciones
        WHERE proveedor_id_tipo IN ('RUT_UY', 'EXTRANJERO')
          AND proveedor_id_raw IS NOT NULL AND TRIM(proveedor_id_raw) != ''
        GROUP BY proveedor_id_raw, proveedor_id_tipo, proveedor_nombre_raw
        ORDER BY cnt DESC
        """
    ).fetchall()

    grouped: dict[str, list[tuple[str, str, int]]] = defaultdict(list)
    for row in prov_rows:
        grouped[row_str(row, "proveedor_id_raw")].append(
            (
                row_str(row, "proveedor_id_tipo"),
                row_str(row, "proveedor_nombre_raw").strip(),
                row_int(row, "cnt"),
            )
        )

    prov_map: dict[str, str] = {}
    for pid_raw, variants in grouped.items():
        id_tipo = variants[0][0]
        if id_tipo == "RUT_UY":
            prov_map[pid_raw] = _register_rut_provider(
                ctx, pid_raw, variants, rupe_by_rut.get(pid_raw)
            )
        elif id_tipo == "EXTRANJERO":
            eid = _register_foreign_provider(ctx, pid_raw, variants)
            if eid is not None:
                prov_map[pid_raw] = eid
    return prov_map
