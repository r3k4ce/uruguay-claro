"""Resolve Diputados, Senadores, pedido_autores, and cross-chamber isolated asistencias."""

from __future__ import annotations

from uruguay_claro_backend.core.db.connection import row_int, row_str
from uruguay_claro_backend.core.entity_ids import norm_text, slugify_uy
from uruguay_claro_backend.hub.resolver.helpers import (
    EntitySpec,
    ResolverContext,
    SourceLinkSpec,
    format_person_display,
    normalize_partido,
    split_name_tokens,
    split_pedido_autores,
)


def _resolve_diputados(ctx: ResolverContext) -> None:
    rows = ctx.conn.execute(
        """
        SELECT id, nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente
        FROM parlamento_diputados ORDER BY id
        """
    ).fetchall()
    for row in rows:
        raw_name = row_str(row, "nombre").strip()
        if not raw_name:
            continue
        rid = row_int(row, "id")
        display = format_person_display(raw_name)
        partido = normalize_partido(row_str(row, "partido"))
        depto = row_str(row, "departamento").strip()
        slug_base = slugify_uy(raw_name, max_len=70)
        eid = f"pers:dip-{slug_base}"
        if eid in ctx.entity_type_map:
            eid = f"{eid}-{rid}"
        sub = " · ".join(["Diputado/a · Leg. 50", *(p for p in (partido, depto) if p)])
        edad_val = row_int(row, "edad")
        ctx.add_entity(
            EntitySpec(
                entity_id=eid,
                entity_type="persona",
                canonical_name=display,
                short_name="",
                canonical_key=f"dip50:{slug_base}-{rid}",
                subtitle=sub,
                metadata={
                    "camara": "Cámara de Representantes",
                    "legislatura": "50",
                    "diputado_id": rid,
                    "nombre_oficial": raw_name,
                    "genero": row_str(row, "genero"),
                    "edad": edad_val if edad_val else None,
                    "partido": partido,
                    "departamento": depto,
                    "hoja_votacion": row_str(row, "hoja_votacion"),
                    "url_fuente": row_str(row, "url_fuente"),
                },
                preferred_slug=display,
            )
        )
        ctx.add_alias(eid, raw_name, "parlamento_diputados", "official_name", index_for_match=False)
        ctx.add_link(
            SourceLinkSpec(
                entity_id=eid,
                source_table="parlamento_diputados",
                source_row_id=str(rid),
                role="diputado",
                confidence="exact_key",
                match_reason="Nómina oficial Cámara de Representantes Leg. 50",
                source_url=row_str(row, "url_fuente"),
                source_updated_at=ctx.sync_dates.get("parlamento", ""),
            )
        )
        ap_t, nm_t, all_t = split_name_tokens(raw_name)
        ctx.dip_parsed.append((eid, ap_t, nm_t, all_t))


def _resolve_senadores(ctx: ResolverContext) -> None:
    rows = ctx.conn.execute(
        """
        SELECT id, cuerpo, cargo, nombre, lema, sustituciones, url_fuente
        FROM parlamento_senadores ORDER BY id
        """
    ).fetchall()
    for row in rows:
        raw_name = row_str(row, "nombre").strip()
        if not raw_name:
            continue
        rid = row_int(row, "id")
        display = format_person_display(raw_name)
        partido = normalize_partido(row_str(row, "lema"))
        cargo_raw = row_str(row, "cargo").strip()
        cargo_label = cargo_raw or "Senador/a"
        slug_base = slugify_uy(raw_name, max_len=70)
        eid = f"pers:sen-{slug_base}"
        if eid in ctx.entity_type_map:
            eid = f"{eid}-{rid}"
        head = f"{cargo_label} · Senado · Leg. 50" if cargo_raw else f"{cargo_label} · Leg. 50"
        sub = " · ".join([head, partido] if partido else [head])
        pref_slug = slugify_uy(display)
        if pref_slug in ctx.used_slugs:
            pref_slug = f"{pref_slug}-senado"
        ctx.add_entity(
            EntitySpec(
                entity_id=eid,
                entity_type="persona",
                canonical_name=display,
                short_name="",
                canonical_key=f"sen50:{slug_base}-{rid}",
                subtitle=sub,
                metadata={
                    "camara": "Cámara de Senadores",
                    "legislatura": "50",
                    "senador_id": rid,
                    "cargo": cargo_raw,
                    "nombre_oficial": raw_name,
                    "partido": partido,
                    "departamento": "Nacional",
                    "sustituciones": row_str(row, "sustituciones"),
                    "url_fuente": row_str(row, "url_fuente"),
                },
                preferred_slug=pref_slug,
            )
        )
        ctx.add_alias(eid, raw_name, "parlamento_senadores", "official_name", index_for_match=False)
        ctx.add_link(
            SourceLinkSpec(
                entity_id=eid,
                source_table="parlamento_senadores",
                source_row_id=str(rid),
                role=cargo_raw.lower() or "senador",
                confidence="exact_key",
                match_reason="Nómina oficial Cámara de Senadores Leg. 50",
                source_url=row_str(row, "url_fuente"),
                source_updated_at=ctx.sync_dates.get("parlamento", ""),
            )
        )
        ap_t, nm_t, all_t = split_name_tokens(raw_name)
        ctx.sen_parsed.append((eid, ap_t, nm_t, all_t))


def _resolve_pedidos(
    ctx: ResolverContext,
) -> tuple[list[tuple[int, str, str | None, str]], int, int]:
    rows = ctx.conn.execute(
        "SELECT id, organismo, autores, url_fuente FROM parlamento_pedidos"
    ).fetchall()
    pa_batch: list[tuple[int, str, str | None, str]] = []
    seen_review: set[str] = set()
    total = 0
    matched = 0
    for row in rows:
        pid = row_int(row, "id")
        org_eid, _, _ = ctx.resolve_org_label(row_str(row, "organismo"))
        if org_eid:
            ctx.add_link(
                SourceLinkSpec(
                    entity_id=org_eid,
                    source_table="parlamento_pedidos",
                    source_row_id=str(pid),
                    role="organismo_destinatario",
                    confidence="verified_rule",
                    match_reason="Nombre ministerial exacto",
                    source_url=row_str(row, "url_fuente"),
                    source_updated_at=ctx.sync_dates.get("parlamento", ""),
                )
            )
        for aut in split_pedido_autores(row_str(row, "autores")):
            total += 1
            atoks = set(norm_text(aut).split())
            cands = [
                deid
                for deid, ap_t, nm_t, all_t in ctx.dip_parsed
                if len(atoks) >= 2 and atoks.issubset(all_t) and (atoks & ap_t) and (atoks & nm_t)
            ]
            if len(cands) == 1:
                pa_batch.append((pid, aut, cands[0], "verified_rule"))
                matched += 1
                continue
            pa_batch.append((pid, aut, None, ""))
            if aut not in seen_review:
                seen_review.add(aut)
                reason = (
                    f"Coincidencia ambigua ({len(cands)} diputados candidatos)"
                    if len(cands) > 1
                    else "Autor de pedido de informes sin coincidencia única en Diputados Leg. 50"
                )
                ctx.add_review("parlamento_pedidos", str(pid), aut, cands, reason)
    return (pa_batch, total, matched)


def _match_attendance_pool(
    raw_an: str, pool: list[tuple[str, set[str], set[str], set[str]]]
) -> str:
    a_ap_t, a_nm_t, a_all = split_name_tokens(raw_an)
    if not a_ap_t or not a_nm_t:
        return ""
    exact = [peid for peid, _ap, _nm, all_t in pool if a_all == all_t]
    if len(exact) == 1:
        return exact[0]
    subset = [
        peid
        for peid, ap_t, nm_t, all_t in pool
        if a_all.issubset(all_t) and (a_ap_t & ap_t) and (a_nm_t & nm_t)
    ]
    if len(subset) == 1:
        return subset[0]
    reverse = [
        peid
        for peid, ap_t, nm_t, all_t in pool
        if all_t.issubset(a_all) and (ap_t & a_ap_t) and (nm_t & a_nm_t)
    ]
    return reverse[0] if len(reverse) == 1 else ""


def _resolve_asistencias(ctx: ResolverContext) -> tuple[int, int]:
    rows = ctx.conn.execute("SELECT id, camara, nombre FROM parlamento_asistencias").fetchall()
    updates: list[tuple[str, str, int]] = []
    for row in rows:
        raw_an = row_str(row, "nombre").strip()
        if not raw_an:
            continue
        pool = ctx.sen_parsed if "Senadores" in row_str(row, "camara") else ctx.dip_parsed
        chosen = _match_attendance_pool(raw_an, pool)
        if chosen:
            updates.append((chosen, "verified_rule", row_int(row, "id")))
    if updates:
        ctx.conn.executemany(
            "UPDATE parlamento_asistencias "
            "SET persona_entity_id = ?, match_confidence = ? WHERE id = ?",
            updates,
        )
    return (len(rows), len(updates))


def resolve_persons_and_parlamento(
    ctx: ResolverContext,
) -> tuple[list[tuple[int, str, str | None, str]], int, int, int, int]:
    """Resolve Diputados, Senadores, pedidos co-authors, and cross-chamber asistencias."""
    _resolve_diputados(ctx)
    pa_batch, pa_total, pa_matched = _resolve_pedidos(ctx)
    _resolve_senadores(ctx)
    asist_total, asist_matched = _resolve_asistencias(ctx)
    return (pa_batch, pa_total, pa_matched, asist_total, asist_matched)
