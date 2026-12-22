"""Persona (Diputados + Senadores Leg. 50) directory and profile query builders."""

from __future__ import annotations

import sqlite3

from uruguay_claro_backend.core.db import row_float, row_int, row_str
from uruguay_claro_backend.core.entity_ids import norm_text
from uruguay_claro_backend.hub.queries.common import (
    NO_RESP_ESTADOS,
    URLS,
    PersonaListFilters,
    meta_str,
    parse_meta,
    scalar_int,
    sync_map,
    sync_ts,
)

_MAX_LIMIT = 200


def list_personas(
    conn: sqlite3.Connection,
    filters: PersonaListFilters | None = None,
) -> dict[str, object]:
    """List sitting legislators (Leg. 50) with pedidos, verified DDJJ, and attendance stats."""
    f = filters or PersonaListFilters()
    lim = max(1, min(f.limit, _MAX_LIMIT))
    off = max(0, f.offset)
    where = ["e.entity_type = 'persona'"]
    params: list[object] = []

    if f.q.strip():
        qn = f"%{norm_text(f.q)}%"
        where.append("(NORM(e.canonical_name) LIKE ? OR NORM(e.subtitle) LIKE ?)")
        params.extend([qn, qn])
    if f.partido.strip():
        where.append("NORM(COALESCE(json_extract(e.metadata_json, '$.partido'), '')) = ?")
        params.append(norm_text(f.partido))
    if f.departamento.strip():
        where.append("NORM(COALESCE(json_extract(e.metadata_json, '$.departamento'), '')) = ?")
        params.append(norm_text(f.departamento))
    cam_n = norm_text(f.camara)
    if "senad" in cam_n:
        where.append("json_extract(e.metadata_json, '$.camara') = 'Cámara de Senadores'")
    elif "diput" in cam_n or "repres" in cam_n:
        where.append("json_extract(e.metadata_json, '$.camara') = 'Cámara de Representantes'")

    where_sql = " AND ".join(where)
    total = scalar_int(conn, f"SELECT COUNT(*) FROM entities e WHERE {where_sql}", tuple(params))
    rows = conn.execute(
        f"""
        SELECT e.slug, e.canonical_name, e.subtitle, e.metadata_json,
               (SELECT COUNT(DISTINCT pa.pedido_id) FROM pedido_autores pa
                WHERE pa.persona_entity_id = e.entity_id) AS pedidos_count,
               (SELECT COUNT(*) FROM jutep_declaraciones d
                WHERE d.persona_entity_id = e.entity_id) AS ddjj_count,
               (SELECT a.porcentaje_asistencias FROM parlamento_asistencias a
                WHERE a.persona_entity_id = e.entity_id
                ORDER BY a.citaciones DESC LIMIT 1) AS asistencia_pct,
               (SELECT a.citaciones FROM parlamento_asistencias a
                WHERE a.persona_entity_id = e.entity_id
                ORDER BY a.citaciones DESC LIMIT 1) AS citaciones
        FROM entities e
        WHERE {where_sql}
        ORDER BY pedidos_count DESC, ddjj_count DESC, e.canonical_name ASC
        LIMIT ? OFFSET ?
        """,
        [*params, lim, off],
    ).fetchall()

    items: list[dict[str, object]] = []
    for row in rows:
        meta = parse_meta(row["metadata_json"])
        cam_val = meta_str(meta, "camara", "Cámara de Representantes")
        default_cargo = "Senador/a" if "Senadores" in cam_val else "Diputado/a"
        items.append(
            {
                "slug": row_str(row, "slug"),
                "canonical_name": row_str(row, "canonical_name"),
                "partido": meta_str(meta, "partido"),
                "departamento": meta_str(meta, "departamento"),
                "hoja_votacion": meta_str(meta, "hoja_votacion"),
                "camara": cam_val,
                "cargo": meta_str(meta, "cargo", default_cargo),
                "pedidos_count": row_int(row, "pedidos_count"),
                "ddjj_count": row_int(row, "ddjj_count"),
                "asistencia_pct": (
                    round(row_float(row, "asistencia_pct"), 1)
                    if row["asistencia_pct"] is not None
                    else None
                ),
                "citaciones": row_int(row, "citaciones") if row["citaciones"] is not None else None,
            }
        )
    return {"total": total, "items": items}


def _persona_escala(
    conn: sqlite3.Connection,
    smap: dict[str, dict[str, object]],
    *,
    is_senado: bool,
    is_vp: bool,
) -> dict[str, object]:
    if is_vp:
        sql = (
            "SELECT camara, escalafon, cargo, total_nominal, url_fuente "
            "FROM parlamento_remuneraciones WHERE camara = 'Cámara de Senadores' "
            "AND (cargo LIKE '%Vicepresident%' OR cargo LIKE '%President%') "
            "ORDER BY total_nominal DESC LIMIT 1"
        )
        label = "Vicepresidente/a de la República (Presidencia del Senado)"
        fuente = "Parlamento del Uruguay - Remuneraciones Cámara de Senadores"
        url_def = URLS["parlamento_remun_senado"]
    elif is_senado:
        sql = (
            "SELECT camara, escalafon, cargo, total_nominal, url_fuente "
            "FROM parlamento_remuneraciones WHERE camara = 'Cámara de Senadores' "
            "AND cargo LIKE '%Senador%' ORDER BY total_nominal DESC LIMIT 1"
        )
        label = "Senador/a de la República"
        fuente = "Parlamento del Uruguay - Remuneraciones Cámara de Senadores"
        url_def = URLS["parlamento_remun_senado"]
    else:
        sql = (
            "SELECT camara, escalafon, cargo, total_nominal, url_fuente "
            "FROM parlamento_remuneraciones WHERE camara = 'Cámara de Representantes' "
            "AND (cargo LIKE '%Representante%' OR cargo LIKE '%Diputad%') "
            "ORDER BY total_nominal DESC LIMIT 1"
        )
        label = "Representante Nacional"
        fuente = "Parlamento del Uruguay - Remuneraciones Cámara de Representantes"
        url_def = URLS["parlamento_remun"]

    rem_row = conn.execute(sql).fetchone()
    block: dict[str, object] = {
        "disponible": rem_row is not None,
        "nota": (
            f"Corresponde a la escala salarial oficial del cargo {label} "
            "(no al recibo individual ni a eventuales descuentos)."
        ),
        "moneda": "UYU",
        "fuente": fuente,
        "url_fuente": row_str(rem_row, "url_fuente") if rem_row else url_def,
        "actualizado_at": sync_ts(smap, "parlamento"),
    }
    if rem_row:
        block.update(
            {
                "cargo": row_str(rem_row, "cargo"),
                "escalafon": row_str(rem_row, "escalafon"),
                "total_nominal": round(row_float(rem_row, "total_nominal"), 2),
            }
        )
    return block


def _persona_asistencias(
    conn: sqlite3.Connection,
    eid: str,
    camara: str,
    smap: dict[str, dict[str, object]],
    *,
    is_senado: bool,
) -> dict[str, object]:
    row = conn.execute(
        """
        SELECT camara, legislatura, citaciones, asistencias, porcentaje_asistencias,
               faltas_con_aviso, porcentaje_faltas_aviso, faltas_sin_aviso,
               porcentaje_faltas_sin_aviso, no_citado_licencia, pasajes_presidente, url_fuente
        FROM parlamento_asistencias WHERE persona_entity_id = ?
        ORDER BY citaciones DESC LIMIT 1
        """,
        (eid,),
    ).fetchone()
    default_url = (
        URLS["parlamento_asistencias_senado"] if is_senado else URLS["parlamento_asistencias"]
    )
    block: dict[str, object] = {
        "disponible": row is not None,
        "motivo_brecha": (
            ""
            if row
            else "No hay registro único verificable de asistencia a sesiones "
            "para este/a legislador/a en la Legislatura 50."
        ),
        "fuente": f"Parlamento del Uruguay - Asistencias a sesiones ({camara})",
        "url_fuente": row_str(row, "url_fuente") if row else default_url,
        "actualizado_at": sync_ts(smap, "parlamento"),
    }
    if row:
        block.update(
            {
                "legislatura": row_str(row, "legislatura", "50"),
                "citaciones": row_int(row, "citaciones"),
                "asistencias": row_int(row, "asistencias"),
                "porcentaje_asistencias": round(row_float(row, "porcentaje_asistencias"), 2),
                "faltas_con_aviso": row_int(row, "faltas_con_aviso"),
                "porcentaje_faltas_aviso": round(row_float(row, "porcentaje_faltas_aviso"), 2),
                "faltas_sin_aviso": row_int(row, "faltas_sin_aviso"),
                "porcentaje_faltas_sin_aviso": round(
                    row_float(row, "porcentaje_faltas_sin_aviso"), 2
                ),
                "no_citado_licencia": row_int(row, "no_citado_licencia"),
                "pasajes_presidente": row_int(row, "pasajes_presidente"),
            }
        )
    return block


def _persona_ddjj_and_pedidos(
    conn: sqlite3.Connection,
    eid: str,
    smap: dict[str, dict[str, object]],
    *,
    is_senado: bool,
) -> tuple[dict[str, object], dict[str, object]]:
    ddjj_rows = conn.execute(
        """
        SELECT id, nombre, cargo, organismo, anio, tipo_declaracion,
               apellidos_pdf, nombres_pdf, metodo_extraccion, match_confidence,
               url_pagina, url_pdf
        FROM jutep_declaraciones WHERE persona_entity_id = ?
        ORDER BY COALESCE(anio, 0) DESC, id DESC
        """,
        (eid,),
    ).fetchall()
    ddjj_block: dict[str, object] = {
        "disponible": len(ddjj_rows) > 0,
        "motivo_brecha": (
            ""
            if ddjj_rows
            else "No hay declaraciones juradas digitales de JUTEP vinculadas unívocamente "
            "a este/a legislador/a (los PDFs escaneados se consultan en /jutep)."
        ),
        "total": len(ddjj_rows),
        "items": [
            {
                "id": row_int(r, "id"),
                "nombre": f"{row_str(r, 'nombres_pdf')} {row_str(r, 'apellidos_pdf')}".strip()
                or row_str(r, "nombre"),
                "cargo": row_str(r, "cargo"),
                "organismo": row_str(r, "organismo"),
                "anio": r["anio"],
                "tipo_declaracion": row_str(r, "tipo_declaracion"),
                "metodo_extraccion": row_str(r, "metodo_extraccion"),
                "match_confidence": row_str(r, "match_confidence"),
                "url_pagina": row_str(r, "url_pagina") or URLS["jutep_ddjj"],
                "url_pdf": row_str(r, "url_pdf"),
            }
            for r in ddjj_rows
        ],
        "fuente": "JUTEP - Declaraciones Juradas de Bienes e Ingresos",
        "url_fuente": URLS["jutep_ddjj"],
        "actualizado_at": sync_ts(smap, "jutep"),
    }

    ped_rows = conn.execute(
        """
        SELECT DISTINCT p.id, p.fecha, p.organismo, p.tema, p.estado,
                        p.autores, p.url_oficio, p.url_contestacion,
                        COALESCE(e.slug, '') AS org_slug
        FROM pedido_autores pa
        JOIN parlamento_pedidos p ON p.id = pa.pedido_id
        LEFT JOIN entity_source_links l
          ON l.source_table = 'parlamento_pedidos'
         AND l.source_row_id = CAST(p.id AS TEXT)
        LEFT JOIN entities e ON e.entity_id = l.entity_id AND e.entity_type = 'organismo'
        WHERE pa.persona_entity_id = ?
        ORDER BY p.fecha DESC
        """,
        (eid,),
    ).fetchall()
    contestados = sum(1 for r in ped_rows if row_str(r, "estado").strip().upper() == "CONTESTADO")
    sin_resp = sum(1 for r in ped_rows if row_str(r, "estado").strip().upper() in NO_RESP_ESTADOS)
    por_org: dict[str, dict[str, object]] = {}
    for row in ped_rows:
        org_name = row_str(row, "organismo", "Otros")
        entry = por_org.setdefault(
            org_name,
            {"organismo": org_name, "slug": row_str(row, "org_slug"), "cantidad": 0},
        )
        prev_cnt = entry["cantidad"]
        entry["cantidad"] = (prev_cnt if isinstance(prev_cnt, int) else 0) + 1

    if is_senado:
        motivo = (
            "El archivo CSV abierto de pedidos de informes del Senado en parlamento.gub.uy "
            "presenta indisponibilidad/timeout en origen; actualmente solo están indexados "
            "los pedidos de Cámara de Representantes."
        )
    else:
        motivo = (
            ""
            if ped_rows
            else "No se registran pedidos de informes firmados por este/a diputado/a "
            "en el corte actual de Cámara de Representantes."
        )

    pedidos_block: dict[str, object] = {
        "disponible": len(ped_rows) > 0,
        "motivo_brecha": motivo,
        "total_pedidos": len(ped_rows),
        "contestados": contestados,
        "sin_respuesta_o_vencidos": sin_resp,
        "por_organismo": sorted(
            por_org.values(),
            key=lambda x: -(int(x["cantidad"]) if isinstance(x["cantidad"], int) else 0),
        ),
        "items": [
            {
                "id": row_int(r, "id"),
                "fecha": row_str(r, "fecha"),
                "organismo_nombre": row_str(r, "organismo"),
                "organismo_slug": row_str(r, "org_slug"),
                "tema": row_str(r, "tema"),
                "estado": row_str(r, "estado", "SIN DATO"),
                "autores_raw": row_str(r, "autores"),
                "url_oficio": row_str(r, "url_oficio"),
                "url_contestacion": row_str(r, "url_contestacion"),
            }
            for r in ped_rows[:30]
        ],
        "fuente": "Parlamento del Uruguay - Pedidos de Informes (Diputados)",
        "url_fuente": URLS["parlamento_pedidos"],
        "actualizado_at": sync_ts(smap, "parlamento"),
    }
    return (ddjj_block, pedidos_block)


def get_persona_profile(conn: sqlite3.Connection, slug: str) -> dict[str, object] | None:
    """Return a sitting legislator's cross-source profile with strict zero-FP provenance."""
    ent = conn.execute(
        "SELECT * FROM entities WHERE slug = ? AND entity_type = 'persona'",
        (slug.strip(),),
    ).fetchone()
    if not ent:
        return None
    eid = row_str(ent, "entity_id")
    meta = parse_meta(ent["metadata_json"])
    smap = sync_map(conn)
    camara = meta_str(meta, "camara", "Cámara de Representantes")
    is_senado = "Senadores" in camara
    cargo_raw = meta_str(meta, "cargo").strip()
    is_vp = is_senado and any(k in norm_text(cargo_raw) for k in ("president", "vicepresident"))
    ddjj_block, pedidos_block = _persona_ddjj_and_pedidos(conn, eid, smap, is_senado=is_senado)

    return {
        "identidad": {
            "entity_id": eid,
            "slug": row_str(ent, "slug"),
            "canonical_name": row_str(ent, "canonical_name"),
            "nombre_oficial": meta_str(meta, "nombre_oficial"),
            "camara": camara,
            "cargo": cargo_raw or ("Senador/a" if is_senado else "Diputado/a"),
            "legislatura": meta_str(meta, "legislatura", "50"),
            "partido": meta_str(meta, "partido"),
            "departamento": meta_str(meta, "departamento"),
            "hoja_votacion": meta_str(meta, "hoja_votacion"),
            "sustituciones": meta_str(meta, "sustituciones"),
            "genero": meta_str(meta, "genero"),
            "edad": meta.get("edad"),
            "url_fuente": meta_str(meta, "url_fuente")
            or (URLS["parlamento_senadores"] if is_senado else URLS["parlamento_diputados"]),
            "actualizado_at": sync_ts(smap, "parlamento"),
        },
        "escala_salarial_cargo": _persona_escala(conn, smap, is_senado=is_senado, is_vp=is_vp),
        "asistencias": _persona_asistencias(conn, eid, camara, smap, is_senado=is_senado),
        "declaraciones_jutep": ddjj_block,
        "pedidos_informes": pedidos_block,
        "brechas_conocidas": [
            "Los PDFs escaneados de JUTEP (sin texto digital) no se vinculan automáticamente "
            "por apellido para evitar falsos positivos; pueden consultarse en /jutep.",
            "Los registros de omisos de JUTEP nunca se vinculan automáticamente por nombre "
            "a legisladores; deben consultarse por separado en /jutep.",
            "El CSV abierto de pedidos de informes del Senado presenta timeout en origen; "
            "los asuntos entrados/proyectos (Leg. 50) no publican columna de autores.",
            "Votaciones nominales parlamentarias no se publican en formato de datos abiertos "
            "estructurados en Uruguay.",
        ],
    }
