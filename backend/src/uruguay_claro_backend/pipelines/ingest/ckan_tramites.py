"""CKAN catalog, tramites, RUPE, UAIP reservas, and MSP Salud ingestion pipelines."""

from __future__ import annotations

import contextlib
import csv
import json
import os
import re
import sqlite3
import time
import urllib.error
from typing import cast

from uruguay_claro_backend.core.db import (
    clean_html,
    rebuild_datasets_fts,
    rebuild_rupe_fts,
    rebuild_tramites_fts,
)
from uruguay_claro_backend.core.embeddings import (
    embed_missing_datasets,
    embed_missing_tramites,
)
from uruguay_claro_backend.core.entity_ids import classify_provider_id
from uruguay_claro_backend.pipelines.ingest.http_utils import decode_csv_rows, http_get_bytes

TRAMITES_CSV_URL = (
    "https://catalogodatos.gub.uy/dataset/4249fa91-4e43-4428-be26-3e8c1400ed30"
    "/resource/41b02575-5cd6-461c-ab45-a54e93d751be/download/tramites.csv"
)
_RUPE_CKAN_PKG = "arce-registro-unico-de-proveedores-del-estado-rupe-2026"
_UAIP_RESERVADA_RID = "d2f97ce8-6023-4f2a-92a0-7744a7075e15"
_MSP_YEAR_RE = re.compile(r"(20\d{2})")
_SLUG_RE = re.compile(r"[^a-z0-9]+")
_ALPHA_RE = re.compile(r"[^a-z0-9]")

_MSP_ESPERA_LABELS: dict[str, str] = {
    "TE-MG - SinDisc pres-telem": "Espera Medicina General (días)",
    "TE-PED - SinDisc pres-telem": "Espera Pediatría (días)",
    "TE-CG - SinDisc pres-telem": "Espera Cirugía General (días)",
    "TE-GINE - SinDisc pres-telem": "Espera Ginecología (días)",
    "TE-CARDIO - SinDisc pres-telem": "Espera Cardiología (días)",
}
_MSP_TASAS_LABELS: dict[str, tuple[str, str]] = {
    "TICKET DE MEDICAMENTOS - GENERAL. FONASA": (
        "med_general_fonasa",
        "Ticket medicamentos general (FONASA)",
    ),
    "CONSULTA NO URGENTE CONSULTORIO: MEDICINA GENERAL. FONASA": (
        "cons_mg_fonasa",
        "Consulta Medicina General (FONASA)",
    ),
    "CONSULTA NO URGENTE CONSULTORIO: PEDIATRIA. FONASA": (
        "cons_ped_fonasa",
        "Consulta Pediatría (FONASA)",
    ),
}


def _as_dict(val: object) -> dict[str, object]:
    return cast("dict[str, object]", val) if isinstance(val, dict) else {}


def _as_list(val: object) -> list[object]:
    return cast("list[object]", val) if isinstance(val, list) else []


def _parse_ckan_package(pkg: dict[str, object]) -> tuple[str, tuple[object, ...]] | None:
    name = str(pkg.get("name") or "")
    if not name:
        return None
    pid = str(pkg.get("id") or name)
    org = str(_as_dict(pkg.get("organization")).get("title") or "")
    resources = [
        cast("dict[str, object]", r) for r in _as_list(pkg.get("resources")) if isinstance(r, dict)
    ]
    groups_raw = [
        cast("dict[str, object]", g) for g in _as_list(pkg.get("groups")) if isinstance(g, dict)
    ]
    fmts = sorted({str(r.get("format") or "").upper() for r in resources if r.get("format")})
    groups = sorted({str(g.get("name") or "") for g in groups_raw if g.get("name")})
    res_summary = [
        {
            "id": str(r.get("id") or ""),
            "name": str(r.get("name") or r.get("description") or "Recurso"),
            "format": str(r.get("format") or "").upper(),
            "url": str(r.get("url") or ""),
            "datastore_active": bool(r.get("datastore_active")),
        }
        for r in resources[:8]
        if r.get("url") or r.get("datastore_active")
    ]
    return pid, (
        pid,
        name,
        str(pkg.get("title") or name),
        org,
        clean_html(str(pkg.get("notes") or "")),
        str(pkg.get("metadata_modified") or "")[:10],
        ",".join(fmts),
        ",".join(groups),
        f"https://catalogodatos.gub.uy/dataset/{name}",
        json.dumps(res_summary, ensure_ascii=False),
    )


def _fetch_ckan_pages(max_packages: int) -> list[tuple[object, ...]]:
    page_size = 100
    offset = 0
    total_reported: int | None = None
    seen_ids: set[str] = set()
    rows: list[tuple[object, ...]] = []
    while offset < max_packages:
        url = (
            "https://catalogodatos.gub.uy/api/3/action/package_search"
            f"?rows={page_size}&start={offset}&sort=metadata_modified+desc"
        )
        try:
            raw = http_get_bytes(url, timeout=30.0).decode("utf-8", "replace")
            data = _as_dict(json.loads(raw))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            break
        res_obj = _as_dict(data.get("result"))
        if total_reported is None:
            raw_cnt = res_obj.get("count")
            total_reported = int(raw_cnt) if isinstance(raw_cnt, (int, float)) else 0
        packages = _as_list(res_obj.get("results"))
        if not packages:
            break
        for p_obj in packages:
            if isinstance(p_obj, dict):
                parsed = _parse_ckan_package(cast("dict[str, object]", p_obj))
                if parsed is not None and parsed[0] not in seen_ids:
                    seen_ids.add(parsed[0])
                    rows.append(parsed[1])
        offset += page_size
        if offset >= total_reported:
            break
        time.sleep(0.15)
    return rows


def ingest_ckan_transparencia(
    conn: sqlite3.Connection,
    *,
    max_packages: int = 3500,
    embed: bool = True,
) -> int:
    """Paginate ``catalogodatos.gub.uy`` CKAN metadata catalog and rebuild FTS."""
    rows = _fetch_ckan_pages(max_packages)
    if not rows:
        raise RuntimeError("Catálogo de datos abiertos devolvió 0 conjuntos.")
    conn.execute("DELETE FROM datasets_catalogo;")
    conn.executemany(
        """
        INSERT OR REPLACE INTO datasets_catalogo(
            id, name, title, organization, notes, metadata_modified,
            formats, groups, url, resources_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.execute(
        "DELETE FROM dataset_embeddings WHERE dataset_id NOT IN (SELECT id FROM datasets_catalogo);"
    )
    conn.commit()
    rebuild_datasets_fts(conn)
    if embed and os.environ.get("OPENROUTER_API_KEY", "").strip():
        with contextlib.suppress(urllib.error.URLError, TimeoutError, OSError, ValueError):
            embed_missing_datasets(conn)
    return len(rows)


def _map_tramite_row(r: dict[str, str]) -> tuple[object, ...] | None:
    tid = r.get("id", "").strip()
    nombre = clean_html(r.get("nombre_tramite", "")).strip()
    if not tid or not nombre:
        return None
    req_parts = list(
        dict.fromkeys(
            p
            for p in (
                clean_html(r.get("requisitos_generales", "")).strip(),
                clean_html(r.get("internet_requisitos", "")).strip(),
                clean_html(r.get("persona_requisitos", "")).strip(),
            )
            if p
        )
    )
    valor = clean_html(r.get("valor", "")).strip()
    unidad = clean_html(r.get("unidad", "")).strip()
    otros = clean_html(r.get("otros_costos", "")).strip()
    costo_parts = [p for p in (f"{valor} {unidad}".strip(), otros) if p]
    como_parts = [
        p
        for p in (
            clean_html(r.get("internet_como_se_hace", "")).strip(),
            clean_html(r.get("persona_como_se_hace", "")).strip(),
        )
        if p
    ]
    dir_parts = [
        p
        for p in (
            clean_html(r.get("persona_direcciones_listado_de_direcciones", "")).strip(),
            clean_html(r.get("persona_direcciones_otras_direcciones", "")).strip(),
        )
        if p
    ]
    return (
        tid,
        nombre[:300],
        clean_html(r.get("institucion_nombre", "")).strip()[:240],
        clean_html(r.get("institucion_padre_organizacional_nombre", "")).strip()[:240],
        clean_html(r.get("ques_es", "")).strip()[:1200],
        " | ".join(req_parts)[:1400],
        clean_html(r.get("tiene_costo", "")).strip()[:60],
        " - ".join(costo_parts)[:500],
        clean_html(r.get("canales_de_atencion", "")).strip()[:200],
        " | ".join(como_parts)[:1400],
        " | ".join(dir_parts)[:600],
        r.get("url", "").strip(),
        r.get("internet_url_del_tramite", "").strip(),
        r.get("email_de_consulta", "").strip()[:160],
        r.get("actualizado", "").strip()[:40],
    )


def ingest_tramites_estado(conn: sqlite3.Connection, *, embed: bool = True) -> int:
    """Download, index (FTS5), and optionally embed AGESIC ``tramites.csv``."""
    csv.field_size_limit(10 * 1024 * 1024)
    raw = http_get_bytes(TRAMITES_CSV_URL, timeout=60.0)
    seen_ids: set[str] = set()
    rows: list[tuple[object, ...]] = []
    for r in decode_csv_rows(raw):
        mapped = _map_tramite_row(r)
        if mapped is not None and str(mapped[0]) not in seen_ids:
            seen_ids.add(str(mapped[0]))
            rows.append(mapped)
    if not rows:
        raise RuntimeError("Catálogo de trámites devolvió 0 trámites.")
    conn.execute("DELETE FROM tramites_estado;")
    conn.executemany(
        """
        INSERT OR REPLACE INTO tramites_estado(
            id, nombre, institucion, institucion_padre, que_es, requisitos,
            tiene_costo, costo_detalle, canales, como_se_hace, direcciones,
            url_tramite, url_online, email, actualizado
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.execute(
        "DELETE FROM tramite_embeddings WHERE tramite_id NOT IN (SELECT id FROM tramites_estado);"
    )
    conn.commit()
    rebuild_tramites_fts(conn)
    if embed and os.environ.get("OPENROUTER_API_KEY", "").strip():
        with contextlib.suppress(urllib.error.URLError, TimeoutError, OSError, ValueError):
            embed_missing_tramites(conn)
    return len(rows)


def ingest_rupe(conn: sqlite3.Connection) -> int:
    """Download latest RUPE suppliers dataset into SQLite (masking & hashing C.I.)."""
    pkg_url = f"https://catalogodatos.gub.uy/api/3/action/package_show?id={_RUPE_CKAN_PKG}"
    pkg_data = _as_dict(
        json.loads(http_get_bytes(pkg_url, timeout=25.0).decode("utf-8", "replace"))
    )
    resources = [_as_dict(r) for r in _as_list(_as_dict(pkg_data.get("result")).get("resources"))]
    candidates = [
        r
        for r in resources
        if "proveedor" in str(r.get("name") or "").lower()
        and (r.get("url") or r.get("datastore_active"))
    ]
    if not candidates:
        raise RuntimeError("No se encontró recurso activo de RUPE en CKAN.")
    chosen = candidates[-1]
    period_label = str(chosen.get("name") or "RUPE 2026").strip()
    csv_url = str(chosen.get("url") or "").strip()
    src_url = f"https://catalogodatos.gub.uy/dataset/{_RUPE_CKAN_PKG}"
    records = decode_csv_rows(http_get_bytes(csv_url, timeout=60.0)) if csv_url else []

    rows_by_id: dict[str, tuple[object, ...]] = {}
    for rec in records:
        ident_raw = (rec.get("identificacion_prov") or rec.get("IDENTIFICACION_PROV") or "").strip()
        denom = (
            rec.get("denominacion_social_prov") or rec.get("DENOMINACION_SOCIAL_PROV") or ""
        ).strip()
        if not ident_raw or not denom:
            continue
        info = classify_provider_id(ident_raw)
        if info["id_tipo"] == "CI_UY":
            pk_id, rut_12, ci_hash = f"cihash:{info['ci_hash']}", "", info["ci_hash"]
        else:
            pk_id, rut_12, ci_hash = info["rut_12"] or info["id_clean"], info["rut_12"], ""
        rows_by_id[pk_id] = (
            pk_id,
            info["id_tipo"],
            rut_12,
            info["id_masked"],
            ci_hash,
            denom[:200],
            (rec.get("pais_prov") or rec.get("PAIS_PROV") or "").strip()[:80],
            (rec.get("domicilio_fiscal") or rec.get("DOMICILIO_FISCAL") or "").strip()[:200],
            (rec.get("localidad_prov") or rec.get("LOCALIDAD_PROV") or "").strip()[:100],
            (rec.get("departamento_prov") or rec.get("DEPARTAMENTO_PROV") or "").strip()[:80],
            (rec.get("estado_prov") or rec.get("ESTADO_PROV") or "").strip()[:60],
            period_label[:120],
            src_url,
        )
    if not rows_by_id:
        raise RuntimeError("RUPE devolvió 0 proveedores válidos.")
    conn.execute("DELETE FROM rupe_proveedores;")
    conn.executemany(
        """
        INSERT OR REPLACE INTO rupe_proveedores(
            id_raw, id_tipo, rut_12, id_masked, ci_hash, denominacion,
            pais, domicilio, localidad, departamento, estado, corte_periodo, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        list(rows_by_id.values()),
    )
    conn.commit()
    rebuild_rupe_fts(conn)
    return len(rows_by_id)


def ingest_uaip_reservas(conn: sqlite3.Connection) -> int:
    """Download UAIP classified/reserved information registry from CKAN."""
    src_url = (
        "https://catalogodatos.gub.uy/api/3/action/datastore_search?resource_id="
        f"{_UAIP_RESERVADA_RID}"
    )
    csv_url = f"https://catalogodatos.gub.uy/datastore/dump/{_UAIP_RESERVADA_RID}?bom=True"
    records = decode_csv_rows(http_get_bytes(csv_url, timeout=45.0))
    rows: list[tuple[object, ...]] = []
    for idx, rec in enumerate(records):
        org = (
            rec.get("Nombre Unidad Ejecutora o dependencia u organismo")
            or rec.get("Nombre Inciso")
            or ""
        ).strip()
        inciso = (rec.get("Nombre Inciso") or rec.get("Inciso") or "").strip()
        tema = (rec.get("Contenido tematico") or "").strip()[:500]
        if not org and not inciso and not tema:
            continue
        rows.append(
            (
                str(rec.get("_id") or f"uaip-{idx}"),
                (rec.get("Año Informe") or "").strip()[:10],
                (rec.get("Mes informe") or "").strip()[:20],
                inciso[:180],
                org[:200],
                (rec.get("Nombre corto") or "").strip()[:80],
                (rec.get("Grupo de organismos") or "").strip()[:120],
                (rec.get("Reserva") or "").strip()[:80],
                tema,
                (rec.get("Resolucion") or "").strip()[:120],
                (rec.get("Fecha Resolucion") or "").strip()[:40],
                (rec.get("Comentarios") or "").strip()[:300],
                src_url,
            )
        )
    if not rows:
        raise RuntimeError("UAIP reservas devolvió 0 registros válidos.")
    conn.execute("DELETE FROM uaip_reservas;")
    conn.executemany(
        """
        INSERT OR IGNORE INTO uaip_reservas(
            ckan_id, anio_informe, mes_informe, inciso_raw, organismo_raw,
            nombre_corto, grupo_organismos, reserva, contenido_tematico,
            resolucion, fecha_resolucion, comentarios, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def _clean_msp_year(raw: object) -> int | None:
    m = _MSP_YEAR_RE.search(str(raw or ""))
    return int(m.group(1)) if m else None


def _parse_msp_float(raw: object) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip().lower()
    if not s or s in ("-1", "s/d", "n/c", "n/a", "-", "null", "sd", "nc"):
        return None
    s = s.replace(" ", "").replace("$", "").replace("%", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        v = float(s)
    except ValueError:
        return None
    return round(v, 2) if v >= 0 else None


def _load_msp_prestadores(basica_url: str, src_url: str) -> dict[str, dict[str, object]]:
    latest: dict[str, dict[str, object]] = {}
    for r in decode_csv_rows(http_get_bytes(basica_url, timeout=45.0)):
        pid = (r.get("Id_Institucion") or r.get("id_institucion") or "").strip()
        nombre = (r.get("Nombre") or r.get("nombre") or pid).strip()
        if not pid or not nombre:
            continue
        yr = _clean_msp_year(r.get("Periodo") or r.get("Anio") or "") or 0
        prev = latest.get(pid)
        if prev is not None and yr < cast("int", prev["anio_datos"]):
            continue
        total_u = int(_parse_msp_float(r.get("Total usuarios") or r.get("total_usuarios")) or 0)
        fonasa = int(_parse_msp_float(r.get("Usuarios FONASA") or r.get("usuarios_fonasa")) or 0)
        no_fonasa = int(
            _parse_msp_float(r.get("Usuarios No FONASA") or r.get("usuarios_no_fonasa")) or 0
        )
        latest[pid] = {
            "id_institucion": pid,
            "nombre": nombre,
            "nombre_completo": (r.get("Nombre completo") or nombre).strip(),
            "tipo": (r.get("Tipo") or "").strip(),
            "web": (r.get("Web") or "").strip(),
            "usuarios_fonasa": fonasa,
            "usuarios_no_fonasa": no_fonasa,
            "total_usuarios": total_u or (fonasa + no_fonasa),
            "anio_datos": yr,
            "periodo_datos": (r.get("Periodo") or str(yr)).strip(),
            "vias_asignacion": "",
            "recordatorio_cita": "",
            "url_fuente": src_url,
        }
    return latest


def _collect_msp_indicators(
    url: str,
    latest: dict[str, dict[str, object]],
    categoria: str,
    col_map: dict[str, tuple[str, str, str]],
) -> list[tuple[object, ...]]:
    best: dict[tuple[str, str], tuple[int, str, tuple[object, ...]]] = {}
    for r in decode_csv_rows(http_get_bytes(url, timeout=45.0)):
        pid = (
            r.get("Id_Institucion") or r.get("id_institucion") or r.get("Id_institucion") or ""
        ).strip()
        if pid not in latest:
            continue
        yr = _clean_msp_year(r.get("Periodo") or "") or 0
        per = (r.get("Periodo") or str(yr)).strip()
        pname = str(latest[pid]["nombre"])
        for col, (code, label, unit) in col_map.items():
            val = _parse_msp_float(r.get(col))
            if val is None:
                continue
            prev = best.get((pid, code))
            if prev is None or (yr, per) >= (prev[0], prev[1]):
                best[(pid, code)] = (
                    yr,
                    per,
                    (pid, pname, categoria, code, label, val, str(val), unit, yr, per),
                )
    return [entry[2] for entry in best.values()]


def _resolve_msp_csv_urls() -> dict[str, str]:
    pkg_raw = http_get_bytes(
        "https://catalogodatos.gub.uy/api/3/action/package_show?id=msp-a-tu-servicio",
        timeout=30.0,
    )
    pkg = _as_dict(_as_dict(json.loads(pkg_raw.decode("utf-8"))).get("result"))
    res_by_key: dict[str, str] = {}
    for r_obj in _as_list(pkg.get("resources")):
        r = _as_dict(r_obj)
        if str(r.get("format") or "").upper() != "CSV":
            continue
        nm = str(r.get("name") or "").lower()
        u = str(r.get("url") or "")
        if "estructura básica" in nm or "estructura basica" in nm:
            res_by_key["basica"] = u
        elif "tiempos de espera" in nm:
            res_by_key["espera"] = u
        elif "tasas moderadoras" in nm:
            res_by_key["tasas"] = u
    return res_by_key


def ingest_salud_msp(conn: sqlite3.Connection) -> dict[str, int]:
    """Download and index MSP 'A tu Servicio' providers and indicators."""
    src_url = "https://catalogodatos.gub.uy/dataset/msp-a-tu-servicio"
    res_by_key = _resolve_msp_csv_urls()
    if "basica" not in res_by_key:
        raise RuntimeError("MSP A tu Servicio no expone estructura básica CSV.")

    latest = _load_msp_prestadores(res_by_key["basica"], src_url)
    if not latest:
        raise RuntimeError("MSP A tu Servicio devolvió 0 prestadores.")

    ind_rows: list[tuple[object, ...]] = []
    if "espera" in res_by_key:
        espera_map = {
            col: (_SLUG_RE.sub("_", col.lower()).strip("_"), lbl, "días")
            for col, lbl in _MSP_ESPERA_LABELS.items()
        }
        ind_rows.extend(_collect_msp_indicators(res_by_key["espera"], latest, "espera", espera_map))
    if "tasas" in res_by_key:
        tasas_map = {col: (code, lbl, "$U") for col, (code, lbl) in _MSP_TASAS_LABELS.items()}
        ind_rows.extend(_collect_msp_indicators(res_by_key["tasas"], latest, "tasas", tasas_map))

    conn.execute("DELETE FROM salud_indicadores;")
    conn.execute("DELETE FROM salud_prestadores;")
    conn.executemany(
        """
        INSERT INTO salud_prestadores(
            id_institucion, nombre, nombre_completo, tipo, web,
            usuarios_fonasa, usuarios_no_fonasa, total_usuarios,
            anio_datos, periodo_datos, vias_asignacion, recordatorio_cita, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        [tuple(v.values()) for v in latest.values()],
    )
    if ind_rows:
        conn.executemany(
            """
            INSERT INTO salud_indicadores(
                id_institucion, nombre_prestador, categoria, indicador,
                etiqueta, valor, valor_texto, unidad, anio, periodo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            ind_rows,
        )
    conn.commit()
    return {"salud_prestadores": len(latest), "salud_indicadores": len(ind_rows)}
