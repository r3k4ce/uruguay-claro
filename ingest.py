"""Data ingestion pipeline for Uruguay Claro.

Downloads and indexes:
1. Core Uruguayan Constitution & Laws from IMPO (?json=true, ISO-8859-1) sequentially.
2. Official National Budget 2025-2029 CSVs (MEF / CGN, semicolon-delimited, latin-1).
3. Top 100 recently updated Transparency datasets from catalogodatos.gub.uy (CKAN API).
"""

from __future__ import annotations

import concurrent.futures
import csv
import gzip
import io
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any

from db import (
    clean_html,
    get_conn,
    index_single_norma_fts,
    init_db,
    parse_uy_num,
    rebuild_articulos_fts,
    rebuild_compras_fts,
    rebuild_datasets_fts,
    rebuild_jutep_fts,
    rebuild_pedidos_fts,
    rebuild_tramites_fts,
)

TRAMITES_CSV_URL = (
    "https://catalogodatos.gub.uy/dataset/4249fa91-4e43-4428-be26-3e8c1400ed30"
    "/resource/41b02575-5cd6-461c-ab45-a54e93d751be/download/tramites.csv"
)

USER_AGENT = "Mozilla/5.0 (compatible; UruguayClaro/3.0; +civic-open-data)"

CURATED_IMPO_NORMS: list[tuple[str, str, str, str]] = [
    ("constitucion", "1967", "1967", "Constitución de la República"),
    ("leyes", "18381", "2008", "Acceso a la Información Pública"),
    ("leyes", "18331", "2008", "Protección de Datos Personales"),
    ("leyes", "17250", "2000", "Defensa del Consumidor"),
    ("leyes", "19823", "2019", "Código de Ética en la Función Pública"),
    ("leyes", "17060", "1998", "Uso Indebido del Poder Público (JUTEP)"),
    ("leyes", "19580", "2017", "Violencia Hacia las Mujeres Basada en Género"),
    ("leyes", "18191", "2007", "Tránsito y Seguridad Vial"),
    ("decretos-ley", "14219", "1974", "Arrendamientos Urbanos (Alquileres)"),
    ("leyes", "19210", "2014", "Inclusión Financiera"),
    ("leyes", "18566", "2009", "Negociación Colectiva"),
    ("leyes", "20130", "2023", "Reforma del Sistema Previsional"),
    ("leyes", "19889", "2020", "Ley de Urgente Consideración (LUC)"),
    ("leyes", "20446", "2025", "Presupuesto Nacional 2025–2029"),
    ("codigo-civil", "16603", "1994", "Código Civil"),
    ("codigo-penal", "9155", "1933", "Código Penal"),
    ("codigo-proceso-penal-2017", "19293", "2014", "Código del Proceso Penal"),
    ("codigo-ninez-adolescencia", "17823", "2004", "Código de la Niñez y Adolescencia"),
    ("codigo-tributario", "14306", "1974", "Código Tributario"),
    ("leyes", "18211", "2007", "Sistema Nacional Integrado de Salud (SNIS / FONASA)"),
    ("leyes", "19161", "2013", "Subsidio por Maternidad y Paternidad"),
    ("leyes", "19172", "2013", "Regulación y Control del Cannabis"),
    ("leyes", "19120", "2013", "Ley de Faltas"),
    ("leyes", "19574", "2017", "Ley Integral contra el Lavado de Activos"),
    ("leyes", "19978", "2021", "Promoción y Regulación del Teletrabajo"),
    ("leyes", "12590", "1958", "Licencia Anual Remunerada"),
    ("leyes", "12840", "1960", "Aguinaldo (Sueldo Anual Complementario)"),
    ("leyes", "10489", "1944", "Indemnización por Despido (Comercio)"),
    ("leyes", "10570", "1944", "Indemnización por Despido (General)"),
    ("leyes", "15996", "1988", "Horas Extras"),
    ("leyes", "16101", "1989", "Salario Vacacional"),
    ("leyes", "18345", "2008", "Licencias Especiales (Estudio, Paternidad, Matrimonio, Duelo)"),
    ("leyes", "18561", "2009", "Prevención y Sanción del Acoso Sexual Laboral"),
    ("leyes", "18065", "2006", "Trabajo Doméstico"),
    ("leyes", "18091", "2007", "Prescripción de Créditos Laborales"),
    ("leyes", "5350", "1915", "Jornada Laboral de 8 Horas"),
]

BUDGET_CSVS = {
    "gastos": "https://presupuestonacional.gub.uy/sites/default/files/2026-03/3.%20Presupuesto_2026-2029_VF.csv",
    "recursos": "https://presupuestonacional.gub.uy/sites/default/files/2026-03/1.%20Recursos_2025-2029_VF.csv",
    "puestos": "https://presupuestonacional.gub.uy/sites/default/files/2026-03/4.%20Puestos_de_trabajo_2025.csv",
}

PARLAMENTO_CSVS = {
    "remun_senado": "https://catalogodatos.gub.uy/dataset/b3c8e0f4-288a-448f-96d8-5a230b0f069c/resource/055ed2a2-55b5-446f-8be5-93b90a2e71c7/download/remuneraciones.csv",
    "remun_diputados": "https://documentos.diputados.gub.uy/docs/DAremuneraciones.csv",
    "nomina_diputados": "https://documentos.diputados.gub.uy/docs/DAdiputadosNomina2.csv",
    "pedidos_diputados": "https://documentos.diputados.gub.uy/docs/DApedidosInformes.csv",
    "diario_diputados": "https://documentos.diputados.gub.uy/docs/DAdiarioSesiones.csv",
    "comisiones_senado": "https://parlamento.gub.uy/camarasycomisiones/comisiones/general/csv?Cms_Cpo_Codigo=S",
    "comisiones_diputados": "https://parlamento.gub.uy/camarasycomisiones/comisiones/general/csv?Cms_Cpo_Codigo=D",
}

CKAN_TRANSPARENCIA_URL = (
    "https://catalogodatos.gub.uy/api/3/action/package_search"
    "?fq=groups:transparencia&sort=metadata_modified+desc&rows=100"
)


def _http_get_bytes(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_and_index_impo_norma(
    conn,
    tipo: str,
    nro: str,
    anio: str | int,
    rebuild_fts: bool = True,
    embed_articles: bool = True,
) -> dict[str, Any]:
    """Fetch any Uruguayan norm from IMPO ?json=true and index it into SQLite."""
    tipo_clean = (tipo or "leyes").strip().lower().strip("/")
    nro_clean = "".join(ch for ch in str(nro) if ch.isdigit())
    anio_clean = "".join(ch for ch in str(anio) if ch.isdigit())
    if not nro_clean or not anio_clean:
        raise ValueError("Número y año de la norma son obligatorios.")

    slug = f"{nro_clean}-{anio_clean}"
    norma_id = f"{tipo_clean}/{slug}"
    url_oficial = f"https://www.impo.com.uy/bases/{tipo_clean}/{slug}"
    url_json = f"{url_oficial}?json=true"

    raw = _http_get_bytes(url_json, timeout=150).decode("latin-1", "replace")
    data = json.loads(raw, strict=False)

    tipo_norma = (data.get("tipoNorma") or tipo_clean.title()).strip()
    nro_norma = str(data.get("nroNorma") or nro_clean).strip()
    anio_norma = int(data.get("anioNorma") or anio_clean)
    nombre_norma = clean_html(data.get("nombreNorma") or f"{tipo_norma} {nro_norma}/{anio_norma}")
    leyenda = clean_html(data.get("leyenda") or "")
    fecha_prom = (data.get("fechaPromulgacion") or "").strip()
    fecha_pub = (data.get("fechaPublicacion") or "").strip()
    referencias_norma = clean_html(data.get("referenciasNorma") or "")[:1500]

    articulos = data.get("articulos") or []
    if not articulos:
        raise RuntimeError(f"IMPO devolvió 0 artículos para {norma_id}")

    inserted = 0
    seen_keys: set[tuple[str, str]] = set()
    batch = []
    for idx, art in enumerate(articulos, start=1):
        nro_art = str(art.get("nroArticulo") or idx).strip()
        sec_art = str(art.get("secArticulo") or "").strip()
        key = (nro_art, sec_art)
        if key in seen_keys:
            sec_art = f"{sec_art}_{idx}"
        seen_keys.add((nro_art, sec_art))

        titulos_art = clean_html(art.get("titulosArticulo") or "")
        titulo_art = clean_html(art.get("tituloArticulo") or f"Artículo {nro_art}")
        texto_art = clean_html(art.get("textoArticulo") or "")
        notas_art = clean_html(art.get("notasArticulo") or "")[:900]
        if not texto_art:
            continue
        raw_url = (art.get("urlArticulo") or "").strip()
        if raw_url.startswith("http"):
            url_art = raw_url
        elif raw_url.startswith("/"):
            url_art = f"https://www.impo.com.uy{raw_url}"
        else:
            url_art = f"{url_oficial}/{nro_art}"

        batch.append((norma_id, nro_art, sec_art, titulos_art, titulo_art, texto_art, url_art, notas_art))
        inserted += 1

    if not batch:
        raise RuntimeError(f"IMPO devolvió 0 artículos con texto para {norma_id}")

    active_keys = {(b[1], b[2]) for b in batch}

    # Non-cascading upsert preserves existing articulo_id and articulo_embeddings rows
    conn.execute(
        """
        INSERT INTO normas(
            id, tipo, slug, tipo_norma, nro_norma, anio_norma,
            nombre_norma, leyenda, fecha_promulgacion, fecha_publicacion,
            url_oficial, url_json, articulos_count, referencias_norma, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(id) DO UPDATE SET
            tipo=excluded.tipo,
            slug=excluded.slug,
            tipo_norma=excluded.tipo_norma,
            nro_norma=excluded.nro_norma,
            anio_norma=excluded.anio_norma,
            nombre_norma=excluded.nombre_norma,
            leyenda=excluded.leyenda,
            fecha_promulgacion=excluded.fecha_promulgacion,
            fecha_publicacion=excluded.fecha_publicacion,
            url_oficial=excluded.url_oficial,
            url_json=excluded.url_json,
            articulos_count=excluded.articulos_count,
            referencias_norma=excluded.referencias_norma,
            fetched_at=datetime('now');
        """,
        (
            norma_id,
            tipo_clean,
            slug,
            tipo_norma,
            nro_norma,
            anio_norma,
            nombre_norma,
            leyenda,
            fecha_prom,
            fecha_pub,
            url_oficial,
            url_json,
            inserted,
            referencias_norma,
        ),
    )

    conn.executemany(
        """
        INSERT INTO articulos(
            norma_id, nro_articulo, sec_articulo, titulos_articulo,
            titulo_articulo, texto_articulo, url_articulo, notas_articulo
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(norma_id, nro_articulo, sec_articulo) DO UPDATE SET
            titulos_articulo=excluded.titulos_articulo,
            titulo_articulo=excluded.titulo_articulo,
            texto_articulo=excluded.texto_articulo,
            url_articulo=excluded.url_articulo,
            notas_articulo=excluded.notas_articulo;
        """,
        batch,
    )

    existing_rows = conn.execute(
        "SELECT id, nro_articulo, sec_articulo FROM articulos WHERE norma_id = ?;",
        (norma_id,),
    ).fetchall()
    stale_ids = [
        (int(r[0]),)
        for r in existing_rows
        if (str(r[1] or ""), str(r[2] or "")) not in active_keys
    ]
    if stale_ids:
        conn.executemany("DELETE FROM articulos WHERE id = ?;", stale_ids)

    conn.execute("UPDATE normas SET articulos_count = ? WHERE id = ?;", (inserted, norma_id))
    conn.commit()

    if rebuild_fts:
        index_single_norma_fts(conn, norma_id)

    if embed_articles and os.environ.get("OPENROUTER_API_KEY", "").strip():
        try:
            from embeddings import embed_missing_articles

            embed_missing_articles(conn, norma_id=norma_id, verbose=False)
        except Exception:
            pass

    return {
        "id": norma_id,
        "tipo": tipo_clean,
        "tipo_norma": tipo_norma,
        "nro_norma": nro_norma,
        "anio_norma": anio_norma,
        "nombre_norma": nombre_norma,
        "leyenda": leyenda,
        "fecha_promulgacion": fecha_prom,
        "fecha_publicacion": fecha_pub,
        "url_oficial": url_oficial,
        "articulos_count": inserted,
    }


def ingest_curated_impo(conn, only_missing: bool = False) -> None:
    print("==> Downloading curated IMPO laws sequentially...", flush=True)
    existing: set[str] = set()
    if only_missing:
        existing = {str(r[0]) for r in conn.execute("SELECT id FROM normas;").fetchall()}
    ok = 0
    for tipo, nro, anio, label in CURATED_IMPO_NORMS:
        norma_id = f"{tipo.strip().lower().strip('/')}/{nro}-{anio}"
        if only_missing and norma_id in existing:
            print(f"  [SKIP] {label} ({norma_id}) already indexed", flush=True)
            continue
        t0 = time.time()
        try:
            meta = fetch_and_index_impo_norma(
                conn, tipo, nro, anio, rebuild_fts=False, embed_articles=False
            )
            ok += 1
            print(
                f"  [OK] {meta['id']} ({meta['articulos_count']} arts, {time.time()-t0:.1f}s) - {label}",
                flush=True,
            )
        except Exception as exc:
            print(f"  [SKIP] {tipo}/{nro}-{anio} ({label}): {exc}", flush=True)
        time.sleep(0.35)
    print(f"==> Rebuilding articulos_fts ({ok}/{len(CURATED_IMPO_NORMS)} norms loaded)...", flush=True)
    rebuild_articulos_fts(conn)
    if os.environ.get("OPENROUTER_API_KEY", "").strip():
        try:
            from embeddings import embed_missing_articles

            embed_missing_articles(conn, verbose=True)
        except Exception as exc:
            print(f"  [SKIP] embeddings: {exc}", flush=True)


def _norm_key(d: dict[str, Any]) -> dict[str, str]:
    out = {}
    for k, v in d.items():
        if k is None:
            continue
        out[k.strip().upper()] = (v or "").strip() if isinstance(v, str) else str(v)
    return out


def ingest_budget_gastos(conn) -> int:
    print("==> Downloading Presupuesto 2026-2029 Gastos CSV...", flush=True)
    raw = _http_get_bytes(BUDGET_CSVS["gastos"], timeout=45).decode("latin-1", "replace")
    reader = csv.DictReader(io.StringIO(raw), delimiter=";")
    rows = []
    for raw_row in reader:
        r = _norm_key(raw_row)
        rows.append(
            (
                int(parse_uy_num(r.get("AÑO") or r.get("ANO") or "2025")),
                r.get("INSTITUCION", ""),
                r.get("INST_DESC", ""),
                r.get("CLASIFICACION_INCISO", ""),
                r.get("UNIDAD_EJECUTORA", ""),
                r.get("UE_DESC", ""),
                r.get("AREA_PROGRAMATICA", ""),
                r.get("AREA_PROGRAMATICA_DESC", ""),
                r.get("PROGRAMA", ""),
                r.get("PROG_DESC", ""),
                r.get("PROYECTO", ""),
                r.get("PROY_DESC", ""),
                r.get("AGRUPADOR_DESC", ""),
                r.get("OBJETO_DEL_GASTO", ""),
                r.get("OBJGAS_DENOMINACION", ""),
                r.get("FINANCIAMIENTO", ""),
                r.get("TIPO DE GASTO", ""),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_0") or r.get("MONTO_MON_NAC_ANO_0")),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_1") or r.get("MONTO_MON_NAC_ANO_1")),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_2") or r.get("MONTO_MON_NAC_ANO_2")),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_3") or r.get("MONTO_MON_NAC_ANO_3")),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_4") or r.get("MONTO_MON_NAC_ANO_4")),
            )
        )
    if not rows:
        raise RuntimeError("MEF devolvió 0 filas para presupuesto_gastos.")
    conn.execute("DELETE FROM presupuesto_gastos;")
    conn.executemany(
        """
        INSERT INTO presupuesto_gastos(
            anio_base, institucion_cod, inst_desc, clasificacion_inciso,
            unidad_ejecutora, ue_desc, area_programatica_cod, area_programatica,
            programa_cod, programa_desc, proyecto_cod, proyecto_desc,
            agrupador_desc, objeto_gasto, objgas_denominacion, financiamiento,
            tipo_gasto, monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    print(f"  [OK] presupuesto_gastos: {len(rows)} rows", flush=True)
    return len(rows)


def ingest_budget_recursos(conn) -> int:
    print("==> Downloading Presupuesto 2025-2029 Recursos CSV...", flush=True)
    raw = _http_get_bytes(BUDGET_CSVS["recursos"], timeout=45).decode("latin-1", "replace")
    reader = csv.DictReader(io.StringIO(raw), delimiter=";")
    rows = []
    for raw_row in reader:
        r = _norm_key(raw_row)
        rows.append(
            (
                int(parse_uy_num(r.get("AÑO") or r.get("ANO") or "2025")),
                r.get("INCISO_RECAUD", ""),
                r.get("DESC_INCISO_RECAUD", ""),
                r.get("CLASIFICACION_INCISO_RECAUD", ""),
                r.get("UE_RECAUD", ""),
                r.get("DESC_UE_RECAUD", ""),
                r.get("REC_CAPITULO_DESCRIPCION", ""),
                r.get("REC_CLASE_DESCRIPCION", ""),
                r.get("RECURSO", ""),
                r.get("DESC_RECURSO", ""),
                r.get("FINANCIAMIENTO", ""),
                r.get("DESC_INST_TIT", ""),
                r.get("DESC_DESTINO", ""),
                r.get("AGRUPADOR_DESCRIPCION", ""),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_0") or r.get("MONTO_MON_NAC_ANO_0")),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_1") or r.get("MONTO_MON_NAC_ANO_1")),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_2") or r.get("MONTO_MON_NAC_ANO_2")),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_3") or r.get("MONTO_MON_NAC_ANO_3")),
                parse_uy_num(r.get("MONTO_MON_NAC_AÑO_4") or r.get("MONTO_MON_NAC_ANO_4")),
            )
        )
    if not rows:
        raise RuntimeError("MEF devolvió 0 filas para presupuesto_recursos.")
    conn.execute("DELETE FROM presupuesto_recursos;")
    conn.executemany(
        """
        INSERT INTO presupuesto_recursos(
            anio_base, inciso_recaud, desc_inciso_recaud, clasificacion_inciso_recaud,
            ue_recaud, desc_ue_recaud, capitulo, clase, recurso_cod, desc_recurso,
            financiamiento, desc_inst_tit, destino, agrupador,
            monto_2025, monto_2026, monto_2027, monto_2028, monto_2029
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    print(f"  [OK] presupuesto_recursos: {len(rows)} rows", flush=True)
    return len(rows)


def ingest_puestos_trabajo(conn) -> int:
    print("==> Downloading Puestos de Trabajo 2025 CSV...", flush=True)
    raw = _http_get_bytes(BUDGET_CSVS["puestos"], timeout=45).decode("latin-1", "replace")
    reader = csv.DictReader(io.StringIO(raw), delimiter=";")
    rows = []
    for raw_row in reader:
        r = _norm_key(raw_row)
        rows.append(
            (
                int(parse_uy_num(r.get("AÑO") or r.get("ANO") or "2025")),
                r.get("INCISO", ""),
                r.get("DESC_CORTA_INST", ""),
                r.get("UNIDAD_EJECUTORA", ""),
                r.get("DESC_UE", ""),
                r.get("PROGRAMA", ""),
                r.get("DESC_PROGRAMA", ""),
                r.get("DESC_REG", ""),
                r.get("ESCALAFON", ""),
                r.get("GRADO", ""),
                r.get("DENOMINACION", ""),
                r.get("SERIE", ""),
                int(parse_uy_num(r.get("OCUPADO"))),
                int(parse_uy_num(r.get("VACANTE"))),
                parse_uy_num(r.get("IMPORTE_TOT")),
            )
        )
    if not rows:
        raise RuntimeError("MEF devolvió 0 filas para puestos_trabajo.")
    conn.execute("DELETE FROM puestos_trabajo;")
    conn.executemany(
        """
        INSERT INTO puestos_trabajo(
            anio, inciso, institucion, unidad_ejecutora, desc_ue,
            programa, desc_programa, desc_reg, escalafon, grado,
            denominacion, serie, ocupado, vacante, importe_tot
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        rows,
    )
    conn.commit()
    print(f"  [OK] puestos_trabajo: {len(rows)} rows", flush=True)
    return len(rows)


def ingest_ckan_transparencia(conn, max_packages: int = 3500, embed: bool = True) -> int:
    """Paginate the full catalogodatos.gub.uy CKAN metadata catalog (preserving resource_id & datastore_active)."""
    print("==> Indexing full metadata catalog from catalogodatos.gub.uy...", flush=True)
    page_size = 100
    offset = 0
    total_reported = None
    seen_ids: set[str] = set()
    rows: list[tuple[Any, ...]] = []

    while offset < max_packages:
        url = (
            "https://catalogodatos.gub.uy/api/3/action/package_search"
            f"?rows={page_size}&start={offset}&sort=metadata_modified+desc"
        )
        data = None
        for attempt in range(3):
            try:
                raw = _http_get_bytes(url, timeout=30).decode("utf-8", "replace")
                data = json.loads(raw)
                break
            except Exception as exc:
                if attempt == 2:
                    print(f"  [WARN] CKAN page offset={offset} failed: {exc}", flush=True)
                else:
                    time.sleep(1.5 * (attempt + 1))
        if not data:
            break
        result_obj = data.get("result") or {}
        if total_reported is None:
            total_reported = int(result_obj.get("count") or 0)
            print(f"  -> Catalog reports {total_reported} total datasets", flush=True)
        packages = result_obj.get("results") or []
        if not packages:
            break
        for p in packages:
            name = p.get("name") or ""
            if not name:
                continue
            pid = str(p.get("id") or name)
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            org = (p.get("organization") or {}).get("title") or ""
            notes = clean_html(p.get("notes") or "")
            resources = p.get("resources") or []
            fmts = sorted({str(r.get("format") or "").upper() for r in resources if r.get("format")})
            groups = sorted({str(g.get("name") or "") for g in (p.get("groups") or []) if g.get("name")})
            res_summary = [
                {
                    "id": str(r.get("id") or ""),
                    "name": r.get("name") or r.get("description") or "Recurso",
                    "format": (r.get("format") or "").upper(),
                    "url": r.get("url") or "",
                    "datastore_active": bool(r.get("datastore_active")),
                }
                for r in resources[:8]
                if r.get("url") or r.get("datastore_active")
            ]
            rows.append(
                (
                    pid,
                    name,
                    p.get("title") or name,
                    org,
                    notes,
                    (p.get("metadata_modified") or "")[:10],
                    ",".join(fmts),
                    ",".join(groups),
                    f"https://catalogodatos.gub.uy/dataset/{name}",
                    json.dumps(res_summary, ensure_ascii=False),
                )
            )
        offset += page_size
        if offset % 500 == 0 or (total_reported and offset >= total_reported):
            print(f"  -> fetched {len(rows)}/{total_reported or '?'} datasets", flush=True)
        if total_reported is not None and offset >= total_reported:
            break
        time.sleep(0.15)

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
    conn.execute("DELETE FROM dataset_embeddings WHERE dataset_id NOT IN (SELECT id FROM datasets_catalogo);")
    conn.commit()
    rebuild_datasets_fts(conn)
    if embed and os.environ.get("OPENROUTER_API_KEY", "").strip():
        try:
            from embeddings import embed_missing_datasets

            embed_missing_datasets(conn, verbose=True)
        except Exception as exc:
            print(f"  [WARN] dataset embedding failed: {exc}", flush=True)
    print(f"  [OK] datasets_catalogo: {len(rows)} datasets", flush=True)
    return len(rows)


def _decode_csv_text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1", "replace")


def _clean_int(raw: Any) -> int:
    try:
        return int(round(parse_uy_num(raw)))
    except Exception:
        return 0


def ingest_parlamento(conn) -> dict[str, int]:
    """Download and index official open datasets from Parlamento del Uruguay."""
    print("==> Downloading Parlamento del Uruguay open CSVs...", flush=True)
    counts: dict[str, int] = {}

    # 1. Remuneraciones (Senado + Diputados)
    try:
        rem_rows = []
        raw_s = _decode_csv_text(_http_get_bytes(PARLAMENTO_CSVS["remun_senado"], timeout=30))
        reader_s = csv.DictReader(io.StringIO(raw_s), delimiter=";")
        for rr in reader_s:
            r = _norm_key(rr)
            cargo = r.get("CARGO", "")
            if not cargo:
                continue
            basico = parse_uy_num(r.get("SUELDOBASICO"))
            dedic = parse_uy_num(r.get("DEDICACIÓNESPECIAL") or r.get("DEDICACIONESPECIAL"))
            gastos = parse_uy_num(r.get("GASTOSREPRESENTACIÓN") or r.get("GASTOSREPRESENTACION"))
            rem_rows.append(
                (
                    "Cámara de Senadores",
                    r.get("ESCALAFON", ""),
                    cargo,
                    _clean_int(r.get("PLAZAS")),
                    _clean_int(r.get("OCUPADOS")),
                    _clean_int(r.get("VACANTES")),
                    basico,
                    dedic,
                    gastos,
                    basico + dedic + gastos,
                    "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-remuneraciones-de-la-camara-de-senadores",
                )
            )

        raw_d = _decode_csv_text(_http_get_bytes(PARLAMENTO_CSVS["remun_diputados"], timeout=30))
        reader_d = csv.DictReader(io.StringIO(raw_d), delimiter=",")
        for rr in reader_d:
            r = _norm_key(rr)
            cargo = r.get("CARGO", "")
            if not cargo:
                continue
            basico = parse_uy_num(r.get("SUELDOBASICO"))
            dedic = parse_uy_num(r.get("DEDICACIONESPECIAL") or r.get("DEDICACIÓNESPECIAL"))
            # Official CSV header has typo 'GatosRepresentacion' (missing 's')
            gastos = parse_uy_num(
                r.get("GATOSREPRESENTACION")
                or r.get("GASTOSREPRESENTACION")
                or r.get("GASTOSREPRESENTACIÓN")
            )
            rem_rows.append(
                (
                    "Cámara de Representantes",
                    r.get("ESCALAFON", ""),
                    cargo,
                    _clean_int(r.get("PLAZAS")),
                    _clean_int(r.get("OCUPADOS")),
                    _clean_int(r.get("VACANTES")),
                    basico,
                    dedic,
                    gastos,
                    basico + dedic + gastos,
                    "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-remuneraciones-de-la-camara-de-representantes",
                )
            )

        conn.execute("DELETE FROM parlamento_remuneraciones;")
        conn.executemany(
            """
            INSERT INTO parlamento_remuneraciones(
                camara, escalafon, cargo, plazas, ocupados, vacantes,
                sueldo_basico, dedicacion_especial, gastos_representacion,
                total_nominal, url_fuente
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            rem_rows,
        )
        conn.commit()
        counts["parlamento_remuneraciones"] = len(rem_rows)
        print(f"  [OK] parlamento_remuneraciones: {len(rem_rows)} rows", flush=True)
    except Exception as exc:
        print(f"  [WARN] parlamento_remuneraciones failed: {exc}", flush=True)

    # 2. Nómina de Diputados (Legislatura 50)
    try:
        raw_n = _decode_csv_text(_http_get_bytes(PARLAMENTO_CSVS["nomina_diputados"], timeout=30))
        reader_n = csv.DictReader(io.StringIO(raw_n), delimiter=",")
        dip_rows = []
        for rr in reader_n:
            r = _norm_key(rr)
            nombre = (r.get("NOMBRE") or "").strip()
            if not nombre:
                continue
            hoja = (r.get("HOJAVOTACION") or "").strip()
            if hoja.endswith(".0"):
                hoja = hoja[:-2]
            dip_rows.append(
                (
                    nombre,
                    (r.get("GENERO") or r.get("GÉNERO") or "").strip(),
                    _clean_int(r.get("EDAD")),
                    (r.get("PARTIDOPOLITICO") or "").strip(),
                    (r.get("DEPARTAMENTO") or "").strip(),
                    hoja,
                    "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-nomina-de-representantes-nacionales",
                )
            )
        conn.execute("DELETE FROM parlamento_diputados;")
        conn.executemany(
            """
            INSERT INTO parlamento_diputados(
                nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            dip_rows,
        )
        conn.commit()
        counts["parlamento_diputados"] = len(dip_rows)
        print(f"  [OK] parlamento_diputados: {len(dip_rows)} rows", flush=True)
    except Exception as exc:
        print(f"  [WARN] parlamento_diputados failed: {exc}", flush=True)

    # 3. Pedidos de Informes de Diputados
    try:
        raw_p = _decode_csv_text(_http_get_bytes(PARLAMENTO_CSVS["pedidos_diputados"], timeout=45))
        reader_p = csv.DictReader(io.StringIO(raw_p), delimiter=",")
        ped_rows = []
        for rr in reader_p:
            r = _norm_key(rr)
            tema = (r.get("TEMA") or "").strip()
            if not tema:
                continue
            ped_rows.append(
                (
                    (r.get("ORGANISMO") or "").strip(),
                    (r.get("FECHA") or "").strip().replace("/", "-"),
                    (r.get("AUTORES") or "").strip(),
                    tema,
                    (r.get("ESTADO") or "").strip(),
                    (r.get("URLOFICIO") or "").strip(),
                    (r.get("URLCONTESTACION") or "").strip(),
                    "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-pedidos-de-informes-de-la-camara-de-representantes",
                )
            )
        conn.execute("DELETE FROM parlamento_pedidos;")
        conn.executemany(
            """
            INSERT INTO parlamento_pedidos(
                organismo, fecha, autores, tema, estado, url_oficio, url_contestacion, url_fuente
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            ped_rows,
        )
        conn.commit()
        rebuild_pedidos_fts(conn)
        counts["parlamento_pedidos"] = len(ped_rows)
        print(f"  [OK] parlamento_pedidos: {len(ped_rows)} rows (FTS5 indexed)", flush=True)
    except Exception as exc:
        print(f"  [WARN] parlamento_pedidos failed: {exc}", flush=True)

    # 4. Diarios de Sesiones de Diputados
    try:
        raw_ds = _decode_csv_text(_http_get_bytes(PARLAMENTO_CSVS["diario_diputados"], timeout=30))
        reader_ds = csv.DictReader(io.StringIO(raw_ds), delimiter=",")
        ds_rows = []
        for rr in reader_ds:
            r = _norm_key(rr)
            url_pdf = (r.get("URL") or "").strip()
            if not url_pdf and not r.get("DIARIO"):
                continue
            ds_rows.append(
                (
                    (r.get("LEGISLATURA") or "").strip(),
                    (r.get("PERIODO") or "").strip(),
                    (r.get("TIPO") or "").strip(),
                    (r.get("SESION") or "").strip(),
                    (r.get("SESIONTIPO") or "").strip(),
                    (r.get("SESIONFECHA") or "").strip().replace("/", "-"),
                    (r.get("DIARIO") or "").strip(),
                    url_pdf,
                )
            )
        conn.execute("DELETE FROM parlamento_diarios;")
        conn.executemany(
            """
            INSERT INTO parlamento_diarios(
                legislatura, periodo, tipo, sesion, sesion_tipo, sesion_fecha, diario, url_pdf
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            ds_rows,
        )
        conn.commit()
        counts["parlamento_diarios"] = len(ds_rows)
        print(f"  [OK] parlamento_diarios: {len(ds_rows)} rows", flush=True)
    except Exception as exc:
        print(f"  [WARN] parlamento_diarios failed: {exc}", flush=True)

    # 5. Comisiones (Senado + Diputados)
    try:
        com_rows = []
        for key, default_cuerpo, src_url in (
            (
                "comisiones_senado",
                "Cámara de Senadores",
                "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-comisiones-de-la-camara-de-senadores",
            ),
            (
                "comisiones_diputados",
                "Cámara de Representantes",
                "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-comisiones-de-la-camara-de-representantes",
            ),
        ):
            raw_c = _decode_csv_text(_http_get_bytes(PARLAMENTO_CSVS[key], timeout=30))
            reader_c = csv.DictReader(io.StringIO(raw_c), delimiter=",")
            for rr in reader_c:
                r = _norm_key(rr)
                nombre = (r.get("COMISIÓN") or r.get("COMISION") or "").strip()
                if not nombre:
                    continue
                com_rows.append(
                    (
                        (r.get("CÓDIGO") or r.get("CODIGO") or "").strip(),
                        (r.get("CUERPO") or default_cuerpo).strip(),
                        (r.get("TIPO") or "").strip(),
                        nombre,
                        (r.get("CREACIÓN") or r.get("CREACION") or "").strip(),
                        (r.get("CESE") or "").strip(),
                        src_url,
                    )
                )
        conn.execute("DELETE FROM parlamento_comisiones;")
        conn.executemany(
            """
            INSERT INTO parlamento_comisiones(
                codigo, cuerpo, tipo, comision, creacion, cese, url_fuente
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            com_rows,
        )
        conn.commit()
        counts["parlamento_comisiones"] = len(com_rows)
        print(f"  [OK] parlamento_comisiones: {len(com_rows)} rows", flush=True)
    except Exception as exc:
        print(f"  [WARN] parlamento_comisiones failed: {exc}", flush=True)

    return counts


def ingest_tramites_estado(conn, embed: bool = True) -> int:
    """Download, clean, index (FTS5), and embed AGESIC's official Catálogo de Trámites y Servicios."""
    print("==> Downloading AGESIC tramites.csv (~10 MB)...", flush=True)
    raw = _http_get_bytes(TRAMITES_CSV_URL, timeout=60)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", "replace")

    csv.field_size_limit(10 * 1024 * 1024)
    first_line = text.splitlines()[0] if text.splitlines() else ""
    delim = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)

    rows_to_insert: list[tuple[Any, ...]] = []
    seen_ids: set[str] = set()
    for r in reader:
        tid = (r.get("id") or "").strip()
        nombre = clean_html(r.get("nombre_tramite") or "").strip()
        if not tid or not nombre or tid in seen_ids:
            continue
        seen_ids.add(tid)

        inst = clean_html(r.get("institucion_nombre") or "").strip()
        inst_padre = clean_html(r.get("institucion_padre_organizacional_nombre") or "").strip()
        que_es = clean_html(r.get("ques_es") or "").strip()[:1200]

        req_parts = [
            clean_html(r.get("requisitos_generales") or "").strip(),
            clean_html(r.get("internet_requisitos") or "").strip(),
            clean_html(r.get("persona_requisitos") or "").strip(),
        ]
        seen_req: set[str] = set()
        req_clean = []
        for p in req_parts:
            if p and p not in seen_req:
                seen_req.add(p)
                req_clean.append(p)
        requisitos = " | ".join(req_clean)[:1400]

        tiene_costo = clean_html(r.get("tiene_costo") or "").strip()
        valor = clean_html(r.get("valor") or "").strip()
        unidad = clean_html(r.get("unidad") or "").strip()
        otros_costos = clean_html(r.get("otros_costos") or "").strip()
        costo_parts = []
        if valor:
            costo_parts.append(f"{valor} {unidad}".strip())
        if otros_costos:
            costo_parts.append(otros_costos)
        costo_detalle = " — ".join(costo_parts)[:500]

        canales = clean_html(r.get("canales_de_atencion") or "").strip()[:200]
        como_parts = [
            clean_html(r.get("internet_como_se_hace") or "").strip(),
            clean_html(r.get("persona_como_se_hace") or "").strip(),
        ]
        como_se_hace = " | ".join(p for p in como_parts if p)[:1400]

        dir_parts = [
            clean_html(r.get("persona_direcciones_listado_de_direcciones") or "").strip(),
            clean_html(r.get("persona_direcciones_otras_direcciones") or "").strip(),
        ]
        direcciones = " | ".join(p for p in dir_parts if p)[:600]

        url_tramite = (r.get("url") or "").strip()
        url_online = (r.get("internet_url_del_tramite") or "").strip()
        email = (r.get("email_de_consulta") or "").strip()[:160]
        actualizado = (r.get("actualizado") or "").strip()[:40]

        rows_to_insert.append(
            (
                tid,
                nombre[:300],
                inst[:240],
                inst_padre[:240],
                que_es,
                requisitos,
                tiene_costo[:60],
                costo_detalle,
                canales,
                como_se_hace,
                direcciones,
                url_tramite,
                url_online,
                email,
                actualizado,
            )
        )

    if not rows_to_insert:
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
        rows_to_insert,
    )
    conn.execute("DELETE FROM tramite_embeddings WHERE tramite_id NOT IN (SELECT id FROM tramites_estado);")
    conn.commit()
    rebuild_tramites_fts(conn)
    print(f"  [OK] tramites_estado: {len(rows_to_insert)} rows indexed into FTS5", flush=True)

    if embed and rows_to_insert:
        try:
            from embeddings import embed_missing_tramites

            embed_missing_tramites(conn, verbose=True)
        except Exception as exc:
            print(f"  [WARN] trámite embedding failed: {exc}", flush=True)

    return len(rows_to_insert)


def _clean_msp_year(raw: Any) -> int | None:
    m = re.search(r"(20\d{2})", str(raw or ""))
    return int(m.group(1)) if m else None


def _parse_msp_float(raw: Any) -> float | None:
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
        if v < 0:
            return None
        return round(v, 2)
    except ValueError:
        return None


_MSP_ESPERA_LABELS: dict[str, str] = {
    "TE-MG - SinDisc pres-telem": "Espera Medicina General (días)",
    "TE-PED - SinDisc pres-telem": "Espera Pediatría (días)",
    "TE-CG - SinDisc pres-telem": "Espera Cirugía General (días)",
    "TE-GINE - SinDisc pres-telem": "Espera Ginecología (días)",
    "TE-CARDIO - SinDisc pres-telem": "Espera Cardiología (días)",
    "TE-MG - Presencial": "Espera Medicina General presencial (días)",
    "TE-PED - Presencial": "Espera Pediatría presencial (días)",
    "TE-CG - Presencial": "Espera Cirugía General presencial (días)",
    "TE-GINE - Presencial": "Espera Ginecología presencial (días)",
    "TE-CARDIO - Presencial": "Espera Cardiología presencial (días)",
    "TE Medico de Referencia": "Espera Médico de Referencia (días)",
}

_MSP_TASAS_LABELS: dict[str, tuple[str, str]] = {
    "TICKET DE MEDICAMENTOS - GENERAL. FONASA": ("med_general_fonasa", "Ticket medicamentos general (FONASA)"),
    "TICKET DE MEDICAMENTOS - GENERAL. NO FONASA": ("med_general_no_fonasa", "Ticket medicamentos general (No FONASA)"),
    "TICKET DE MEDICAMENTOS topeados- ANTIHIPERTENSIVOS - FONASA": ("med_antihipert_fonasa", "Ticket antihipertensivos topeado (FONASA)"),
    "CONSULTA NO URGENTE CONSULTORIO: MEDICINA GENERAL. FONASA": ("cons_mg_fonasa", "Consulta Medicina General (FONASA)"),
    "CONSULTA NO URGENTE CONSULTORIO: PEDIATRIA. FONASA": ("cons_ped_fonasa", "Consulta Pediatría (FONASA)"),
    "CONSULTA NO URGENTE CONSULTORIO: GINECOLOGIA. FONASA": ("cons_gine_fonasa", "Consulta Ginecología (FONASA)"),
    "CONSULTA NO URGENTE CONSULTORIO: OTRAS ESPECIALIDADES. FONASA": ("cons_esp_fonasa", "Consulta otras especialidades (FONASA)"),
    "CONSULTA URGENCIA CENTRALIZADA. FONASA": ("urgencia_central_fonasa", "Urgencia centralizada (FONASA)"),
    "CONSULTA NO URGENCIA DOMICILIO. FONASA": ("domicilio_no_urg_fonasa", "Médico a domicilio no urgente (FONASA)"),
    "CONSULTA URGENCIA DOMICILIO. FONASA": ("domicilio_urg_fonasa", "Médico a domicilio urgente (FONASA)"),
    "CONSULTA ODONTOLOGICA. FONASA": ("odontologia_fonasa", "Consulta odontológica (FONASA)"),
    "CONSULTA MEDICO DE REFERENCIA. FONASA": ("med_ref_fonasa", "Consulta Médico de Referencia (FONASA)"),
    "ECOGRAFIA SIMPLE. FONASA": ("ecografia_fonasa", "Ecografía simple (FONASA)"),
    "RX TORAX. FONASA": ("rx_torax_fonasa", "Radiografía de tórax (FONASA)"),
    "RESONANCIA NUCLEAR MAGNETICA, UNA REGION. FONASA": ("rnm_fonasa", "Resonancia magnética (FONASA)"),
    "TOMOGRAFIA AXIAL COMPUTARIZADA, UNA REGION. FONASA": ("tac_fonasa", "Tomografía axial (FONASA)"),
    "LABORATORIO, RUTINA BASICA. FONASA": ("lab_rutina_fonasa", "Laboratorio rutina básica (FONASA)"),
}


def _decode_msp_csv(raw: bytes) -> list[dict[str, str]]:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", "replace")
    first = text.splitlines()[0] if text else ""
    delim = ";" if first.count(";") > first.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    out = []
    for row in reader:
        out.append({(k or "").strip(): (v or "").strip() for k, v in row.items() if k})
    return out


def ingest_salud_msp(conn) -> dict[str, int]:
    """Download and index MSP 'A tu Servicio' providers, waiting times, fees, goals, and HR."""
    print("==> Fetching MSP 'A tu Servicio' dataset metadata...", flush=True)
    src_url = "https://catalogodatos.gub.uy/dataset/msp-a-tu-servicio"
    pkg_raw = _http_get_bytes("https://catalogodatos.gub.uy/api/3/action/package_show?id=msp-a-tu-servicio", timeout=30)
    pkg = json.loads(pkg_raw.decode("utf-8"))["result"]

    res_by_key: dict[str, str] = {}
    for r in pkg.get("resources") or []:
        if (r.get("format") or "").upper() != "CSV":
            continue
        nm = (r.get("name") or "").lower()
        u = r.get("url") or ""
        if "estructura básica" in nm or "estructura basica" in nm:
            res_by_key["basica"] = u
        elif "tiempos de espera" in nm:
            res_by_key["espera"] = u
        elif "tasas moderadoras" in nm:
            res_by_key["tasas"] = u
        elif "metas asistenciales" in nm:
            res_by_key["metas"] = u
        elif "solicitud de consulta" in nm:
            res_by_key["solicitud"] = u
        elif "cargos especialistas" in nm:
            res_by_key["rrhh_esp"] = u
        elif "cargos policlínicas" in nm or "cargos policlinicas" in nm:
            res_by_key["rrhh_poli"] = u

    # 1. Estructura básica -> keep latest year/row per id_institucion
    latest_basic: dict[str, dict[str, Any]] = {}
    if "basica" in res_by_key:
        rows = _decode_msp_csv(_http_get_bytes(res_by_key["basica"], timeout=30))
        for r in rows:
            pid = (r.get("Id_institucion") or r.get("id_institucion") or "").strip()
            yr = _clean_msp_year(r.get("Año") or r.get("Ao"))
            if not pid or not yr:
                continue
            prev = latest_basic.get(pid)
            per = (r.get("Periodo") or "").strip()
            if prev is None or (yr, per) >= (prev["anio"], prev["periodo"]):
                u_fon = int(_parse_msp_float(r.get("Usuarios FONASA")) or 0)
                u_nofon = int(_parse_msp_float(r.get("Usuarios NO FONASA")) or 0)
                u_tot = int(_parse_msp_float(r.get("Total Usuarios")) or (u_fon + u_nofon))
                nombre = (r.get("Nombre abreviado") or r.get("Nombre completo") or pid).strip()
                n_comp = (r.get("Nombre completo") or nombre).strip()
                tipo = "Público" if "ASSE" in nombre.upper() or "ADMINISTRACION DE LOS SERVICIOS" in n_comp.upper() else "IAMC / Privado"
                latest_basic[pid] = {
                    "id_institucion": pid,
                    "nombre": nombre,
                    "nombre_completo": n_comp,
                    "tipo": tipo,
                    "web": (r.get("Web") or "").strip(),
                    "usuarios_fonasa": u_fon,
                    "usuarios_no_fonasa": u_nofon,
                    "total_usuarios": u_tot,
                    "anio": yr,
                    "periodo": per,
                    "vias_asignacion": "",
                    "recordatorio_cita": "",
                }

    # Enrich with Solicitud de consulta (latest year per id_institucion)
    if "solicitud" in res_by_key:
        latest_sol: dict[str, tuple[int, str, str]] = {}
        for r in _decode_msp_csv(_http_get_bytes(res_by_key["solicitud"], timeout=30)):
            pid = (r.get("id_institucion") or r.get("Id_institucion") or "").strip()
            yr = _clean_msp_year(r.get("Año") or r.get("Ao")) or 0
            if not pid or pid not in latest_basic:
                continue
            prev = latest_sol.get(pid)
            if prev is None or yr >= prev[0]:
                latest_sol[pid] = (
                    yr,
                    (r.get("Vias de asignacion") or "").strip(),
                    (r.get("Realiza recordatorio de cita") or "").strip(),
                )
        for pid, (_yr, vias, rec) in latest_sol.items():
            latest_basic[pid]["vias_asignacion"] = vias[:240]
            latest_basic[pid]["recordatorio_cita"] = rec[:160]

    if not latest_basic:
        raise RuntimeError("MSP A tu Servicio devolvió 0 prestadores.")
    # Insert providers
    conn.execute("DELETE FROM salud_indicadores;")
    conn.execute("DELETE FROM salud_prestadores;")
    conn.executemany(
        """
        INSERT OR REPLACE INTO salud_prestadores(
            id_institucion, nombre, nombre_completo, tipo, web,
            usuarios_fonasa, usuarios_no_fonasa, total_usuarios,
            anio_datos, periodo_datos, vias_asignacion, recordatorio_cita, url_fuente
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        [
            (
                v["id_institucion"], v["nombre"], v["nombre_completo"], v["tipo"], v["web"],
                v["usuarios_fonasa"], v["usuarios_no_fonasa"], v["total_usuarios"],
                v["anio"], v["periodo"], v["vias_asignacion"], v["recordatorio_cita"], src_url,
            )
            for v in latest_basic.values()
        ],
    )
    conn.commit()

    ind_rows: list[tuple[Any, ...]] = []

    def _keep_latest_ind(
        csv_key: str,
        id_cols: tuple[str, ...],
        categoria: str,
        col_map: dict[str, tuple[str, str, str]],
        keep_all_if_missing_map: bool = False,
    ) -> None:
        if csv_key not in res_by_key:
            return
        rows = _decode_msp_csv(_http_get_bytes(res_by_key[csv_key], timeout=45))
        best: dict[tuple[str, str], tuple[int, str, tuple[Any, ...]]] = {}
        for r in rows:
            pid = ""
            for ic in id_cols:
                if r.get(ic):
                    pid = r[ic].strip()
                    break
            if not pid or pid not in latest_basic:
                continue
            yr = _clean_msp_year(r.get("Año") or r.get("Ao")) or 0
            per = (r.get("Periodo") or "").strip()
            pname = latest_basic[pid]["nombre"]
            for col, (code, label, unit) in col_map.items():
                val = _parse_msp_float(r.get(col))
                if val is None:
                    continue
                k = (pid, code)
                prev = best.get(k)
                if prev is None or (yr, per) >= (prev[0], prev[1]):
                    best[k] = (yr, per, (pid, pname, categoria, code, label, val, str(val), unit, yr, per))
        for _k, (_yr, _per, tup) in best.items():
            ind_rows.append(tup)

    # 2. Tiempos de espera (days)
    espera_map = {
        col: (re.sub(r"[^a-z0-9]+", "_", col.lower()).strip("_"), lbl, "días")
        for col, lbl in _MSP_ESPERA_LABELS.items()
    }
    _keep_latest_ind("espera", ("Id_Institucion", "Id_institucion", "id_institucion"), "espera", espera_map)

    # 3. Precios tasas moderadoras ($U)
    tasas_map = {col: (code, lbl, "$U") for col, (code, lbl) in _MSP_TASAS_LABELS.items()}
    _keep_latest_ind("tasas", ("id_institucion", "Id_institucion"), "tasas", tasas_map)

    # 4. Metas asistenciales (0..100 % — convert 0..1 proportions cleanly)
    metas_cols = {
        "Captacion RN": ("captacion_rn", "Captación recién nacidos", "%"),
        "Control de desarrollo al 4to mes de vida": ("ctrl_4m", "Control desarrollo 4 meses", "%"),
        "Niños de 1 año correctamente controlados": ("ctrl_1a", "Niños de 1 año controlados", "%"),
        "Control embarazo": ("ctrl_embarazo", "Control de embarazo", "%"),
        "Tasa de Cesarea": ("tasa_cesarea", "Tasa de cesáreas", "%"),
        "Afiliados referenciados a un medico de referencia": ("med_referencia_pct", "Afiliados con médico de referencia", "%"),
        "Tamizaje de cancer colorrectal": ("tam_colorrectal", "Tamizaje cáncer colorrectal", "%"),
        "Tamizaje de cancer de cuello de utero": ("tam_cuello_utero", "Tamizaje cáncer cuello de útero", "%"),
        "Tamizaje de cancer de mama": ("tam_mama", "Tamizaje cáncer de mama", "%"),
    }
    _keep_latest_ind("metas", ("id_ institucion", "id_institucion", "Id_institucion"), "metas", metas_cols)

    # 5. RRHH cargos especialistas (total país, latest year, top specialties matched by name)
    if "rrhh_esp" in res_by_key:
        name_to_id: dict[str, str] = {}
        for pid, v in latest_basic.items():
            name_to_id[re.sub(r"[^a-z0-9]", "", v["nombre"].lower())] = pid
            name_to_id[re.sub(r"[^a-z0-9]", "", v["nombre_completo"].lower())] = pid

        best_rrhh: dict[tuple[str, str], tuple[int, tuple[Any, ...]]] = {}
        for r in _decode_msp_csv(_http_get_bytes(res_by_key["rrhh_esp"], timeout=45)):
            dep = (r.get("Departamento/Total pais") or "").strip().upper()
            if dep not in ("URUGUAY", "TOTAL PAIS", "TOTAL PAÍS"):
                continue
            inst_raw = (r.get("Institucion") or "").strip()
            inst_key = re.sub(r"[^a-z0-9]", "", inst_raw.lower())
            pid = name_to_id.get(inst_key)
            if not pid:
                for nk, npid in name_to_id.items():
                    if len(inst_key) >= 4 and (inst_key in nk or nk in inst_key):
                        pid = npid
                        break
            if not pid:
                continue
            yr = _clean_msp_year(r.get("Periodo")) or 0
            esp = (r.get("Especialidad") or "").strip()
            val = _parse_msp_float(r.get("Valor"))
            if not esp or val is None:
                continue
            code = "rrhh_" + re.sub(r"[^a-z0-9]+", "_", esp.lower()).strip("_")[:40]
            k = (pid, code)
            prev = best_rrhh.get(k)
            if prev is None or yr >= prev[0]:
                best_rrhh[k] = (
                    yr,
                    (pid, latest_basic[pid]["nombre"], "rrhh", code, f"Cargos {esp.title()} (cada 10.000 usuarios)", val, str(val), "cargos/10k", yr, str(yr)),
                )
        for _k, (_yr, tup) in best_rrhh.items():
            ind_rows.append(tup)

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
    print(f"  [OK] salud_prestadores: {len(latest_basic)} | salud_indicadores: {len(ind_rows)}", flush=True)
    return {"salud_prestadores": len(latest_basic), "salud_indicadores": len(ind_rows)}


_FX_TO_UYU_RANK_EST: dict[str, float] = {
    "UYU": 1.0,
    "UYP": 1.0,
    "USD": 41.5,
    "EUR": 44.5,
    "UI": 6.74,
    "UYI": 6.74,
    "UR": 1951.0,
    "BRL": 7.35,
    "ARS": 0.026,
    "GBP": 52.0,
    "CHF": 47.0,
}

_CURR_NORM: dict[str, str] = {
    "UYI": "UI",
    "UYP": "UYU",
}


def ingest_compras_estatales(conn, gz_path: str | None = None) -> int:
    """Ingest ARCE OCDS compiled releases for current year (fallback to prior year on Jan 1)."""
    uy_now = datetime.now(timezone(timedelta(hours=-3)))
    cur_year = uy_now.year
    fallback_url = "https://data.open-contracting.org/es/publication/43"
    active_year = cur_year
    downloaded_here = False
    target_path = gz_path or f"/tmp/arce-{cur_year}.jsonl.gz"

    if gz_path and os.path.exists(gz_path) and os.path.getsize(gz_path) >= 500_000:
        m_y = re.search(r"(20\d{2})", os.path.basename(gz_path))
        if m_y:
            active_year = int(m_y.group(1))
        print(f"==> Using existing {target_path} ({os.path.getsize(target_path)/1024/1024:.2f} MB)...", flush=True)
    else:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        last_err: Exception | None = None
        found = False
        for yr in (cur_year, cur_year - 1):
            url_gz = f"https://data.open-contracting.org/en/publication/43/download?name={yr}.jsonl.gz"
            cand_path = gz_path or f"/tmp/arce-{yr}.jsonl.gz"
            print(f"==> Downloading ARCE {yr} OCDS stream...", flush=True)
            try:
                req = urllib.request.Request(url_gz, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=180, context=ctx) as resp, open(cand_path, "wb") as f:
                    while True:
                        chunk = resp.read(1024 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                if os.path.getsize(cand_path) >= 500_000:
                    active_year = yr
                    target_path = cand_path
                    downloaded_here = True
                    found = True
                    break
                else:
                    try:
                        os.remove(cand_path)
                    except OSError:
                        pass
            except Exception as exc:
                last_err = exc
                print(f"  [WARN] ARCE {yr} download unavailable: {exc}", flush=True)
                try:
                    if os.path.exists(cand_path):
                        os.remove(cand_path)
                except OSError:
                    pass
        if not found:
            raise RuntimeError(f"No se pudo descargar el flujo ARCE {cur_year}/{cur_year-1}: {last_err}")

    year_start = f"{active_year}-01-01"
    vigente_cutoff = (uy_now - timedelta(days=90)).strftime("%Y-%m-%d")

    conn.execute("DELETE FROM compras_estatales;")
    conn.commit()

    total_inserted = 0
    adjudicadas = 0
    vigentes = 0
    batch: list[tuple[Any, ...]] = []
    seen_ocids: set[str] = set()

    print(f"  Streaming {os.path.basename(target_path)} (year={active_year}, vigentes>={vigente_cutoff})...", flush=True)
    with gzip.open(target_path, "rt", encoding="utf-8", errors="replace") as gz_f:
        for line in gz_f:
            line = line.strip()
            if not line:
                continue
            try:
                rel = json.loads(line)
            except json.JSONDecodeError:
                continue

            ocid = str(rel.get("ocid") or "").strip()
            if not ocid or ocid in seen_ocids:
                continue

            buyer = rel.get("buyer") or {}
            parties = rel.get("parties") or []
            org = str(buyer.get("name") or "").strip()[:180]
            uc = ""
            party_suppliers: dict[str, str] = {}
            all_party_suppliers: list[tuple[str, str]] = []
            for pt in parties:
                roles = pt.get("roles") or []
                pname = str(pt.get("name") or "").strip()
                pid = str(pt.get("id") or "").strip()
                if "procuringEntity" in roles and not uc:
                    uc = pname[:160]
                if "supplier" in roles and pname:
                    if pid:
                        party_suppliers[pid] = pname
                    all_party_suppliers.append((pid, pname))

            tender = rel.get("tender") or {}
            tipo_compra = str(tender.get("procurementMethodDetails") or tender.get("procurementMethod") or "Adjudicación ARCE").strip()[:80]
            metodo = str(tender.get("procurementMethod") or "").strip()[:40]
            t_title = str(tender.get("title") or "").strip()
            t_desc = re.sub(r"\s+", " ", str(tender.get("description") or "")).strip()
            titulo = f"{t_title} — {t_desc}".strip(" —") if (t_title and t_desc and t_desc not in t_title) else (t_desc or t_title)

            rel_fecha = str(rel.get("date") or "")[:10]
            awards = rel.get("awards") or []
            doc_url = ""

            if awards:
                suppliers: list[str] = []
                ruts: list[str] = []
                totals_curr: dict[str, float] = {}
                first_desc = ""
                best_aw_date = ""

                for aw in awards:
                    aw_date = str(aw.get("date") or "")[:10]
                    if aw_date >= year_start and aw_date > best_aw_date:
                        best_aw_date = aw_date
                    if not doc_url:
                        for doc in aw.get("documents") or []:
                            du = str(doc.get("url") or "").strip()
                            if "comprasestatales.gub.uy" in du:
                                doc_url = du.replace("http://", "https://", 1)
                                break

                    aw_sups = aw.get("suppliers") or []
                    if aw_sups:
                        for sp in aw_sups:
                            sname = str(sp.get("name") or "").strip()
                            sid = str(sp.get("id") or "").strip()
                            if sname and sname not in suppliers:
                                suppliers.append(sname)
                            if sid and sid not in ruts:
                                ruts.append(sid)
                    else:
                        aw_id = str(aw.get("id") or "").strip()
                        if aw_id and aw_id in party_suppliers:
                            sname = party_suppliers[aw_id]
                            if sname not in suppliers:
                                suppliers.append(sname)
                            if aw_id not in ruts:
                                ruts.append(aw_id)

                    for it in aw.get("items") or []:
                        if not first_desc:
                            c = it.get("classification") or {}
                            first_desc = re.sub(r"\s+", " ", str(c.get("description") or it.get("description") or "")).strip()
                        try:
                            qty = float(it.get("quantity") or 0.0)
                            uv = (it.get("unit") or {}).get("value") or {}
                            amt = float(uv.get("amount") or 0.0)
                        except (TypeError, ValueError):
                            continue
                        raw_cur = str(uv.get("currency") or "UYU").strip().upper() or "UYU"
                        cur = _CURR_NORM.get(raw_cur, raw_cur)
                        if amt > 0 and qty > 0:
                            totals_curr[cur] = totals_curr.get(cur, 0.0) + (amt * qty)

                if not suppliers and all_party_suppliers:
                    for pid, pname in all_party_suppliers[:5]:
                        if pname not in suppliers:
                            suppliers.append(pname)
                        if pid and pid not in ruts:
                            ruts.append(pid)

                fecha = best_aw_date or rel_fecha
                if not fecha or not re.match(r"^\d{4}-\d{2}-\d{2}$", fecha):
                    fecha = year_start
                anio = int(fecha[:4])
                estado = "adjudicada"

                if totals_curr:
                    moneda, monto = max(
                        totals_curr.items(),
                        key=lambda kv: kv[1] * _FX_TO_UYU_RANK_EST.get(kv[0], 1.0),
                    )
                    monto_uyu_est = monto * _FX_TO_UYU_RANK_EST.get(moneda, 1.0)
                else:
                    moneda, monto, monto_uyu_est = "UYU", 0.0, 0.0

                prov_str = (
                    f"{suppliers[0]} (y {len(suppliers)-1} más)"
                    if len(suppliers) > 1
                    else (suppliers[0] if suppliers else "")
                )[:180]
                rut_str = ruts[0].lstrip("RU/").strip()[:40] if ruts else ""
                if not titulo:
                    titulo = first_desc[:260]
                adjudicadas += 1
            else:
                t_status = str(tender.get("status") or "").strip().lower()
                if not (rel_fecha >= vigente_cutoff and t_status == "active"):
                    continue
                fecha = rel_fecha
                anio = int(fecha[:4])
                estado = "vigente"
                t_val = tender.get("value") or {}
                raw_cur = str(t_val.get("currency") or "UYU").strip().upper() or "UYU"
                moneda = _CURR_NORM.get(raw_cur, raw_cur)
                monto = 0.0
                monto_uyu_est = 0.0
                prov_str = ""
                rut_str = ""
                vigentes += 1

            seen_ocids.add(ocid)
            if not org:
                org = uc[:180]

            m_id = re.search(r"ocds-yfs5dr-i?(\d+)", ocid)
            url_oficial = (
                f"https://www.comprasestatales.gub.uy/consultas/detalle/mostrar-llamado/1/id/{m_id.group(1)}"
                if m_id
                else (doc_url or fallback_url)
            )

            batch.append(
                (
                    ocid, anio, fecha, org, uc, tipo_compra, metodo, estado,
                    titulo[:260], prov_str, rut_str,
                    round(monto, 2), moneda, round(monto_uyu_est, 2), url_oficial,
                )
            )
            if len(batch) >= 5000:
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO compras_estatales(
                        ocid, anio, fecha, organismo, unidad_compradora, tipo_compra,
                        metodo, estado, titulo, proveedor, rut_proveedor,
                        monto, moneda, monto_uyu_est, url_oficial
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    batch,
                )
                conn.commit()
                total_inserted += len(batch)
                batch.clear()

    if batch:
        conn.executemany(
            """
            INSERT OR IGNORE INTO compras_estatales(
                ocid, anio, fecha, organismo, unidad_compradora, tipo_compra,
                metodo, estado, titulo, proveedor, rut_proveedor,
                monto, moneda, monto_uyu_est, url_oficial
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            batch,
        )
        conn.commit()
        total_inserted += len(batch)

    if total_inserted == 0:
        raise RuntimeError("El flujo ARCE descargado no devolvió registros válidos.")
    print("  Rebuilding compras_fts...", flush=True)
    rebuild_compras_fts(conn)
    if downloaded_here and os.path.exists(target_path):
        try:
            os.remove(target_path)
        except OSError:
            pass
    print(f"  [OK] compras_estatales: {total_inserted} total ({adjudicadas} adjudicadas, {vigentes} vigentes)", flush=True)
    return total_inserted


def _parse_jutep_pdf_meta(link_text: str, pdf_url: str, page_title: str) -> tuple[str, str, str, int | None, str]:
    """Extract (nombre, cargo, organismo, anio, tipo_declaracion) from a JUTEP PDF filename & page title."""
    fname = urllib.parse.unquote(pdf_url.rsplit("/", 1)[-1]).replace(".pdf", "").replace(".PDF", "")
    fname_clean = re.sub(r"[_-]+", " ", fname).strip()
    raw_name = re.sub(r"\s+", " ", link_text or "").strip()
    label = raw_name if (raw_name and len(raw_name) >= 4 and "pdf" not in raw_name.lower() and "descargar" not in raw_name.lower()) else fname_clean

    m_yr = re.search(r"(20\d{2})", f"{fname_clean} {page_title}")
    anio = int(m_yr.group(1)) if m_yr else None

    low_all = f"{label} {fname_clean} {page_title}".lower()
    tipo_dec = ""
    if "cese" in low_all:
        tipo_dec = "cese"
    elif "inicio" in low_all or "asunc" in low_all or "ingreso" in low_all:
        tipo_dec = "inicio"
    elif "candidat" in low_all:
        tipo_dec = "candidato"
    elif "peri" in low_all or "bienal" in low_all:
        tipo_dec = "periodica"

    # Extract organismo from page title (after "-")
    org = ""
    m_org = re.search(r"[-–]\s*([^-–]+)$", page_title)
    if m_org:
        org = re.sub(r"\s*20\d{2}.*$", "", m_org.group(1)).strip()

    cargo = ""
    for kw, lbl in (
        ("senador", "Senador/a"),
        ("diputad", "Diputado/a"),
        ("representante", "Representante Nacional"),
        ("ministr", "Ministro/a"),
        ("subsecretari", "Subsecretario/a"),
        ("intendent", "Intendente/a"),
        ("edil", "Edil"),
        ("alcald", "Alcalde/sa"),
        ("presidente", "Presidente/a"),
        ("director", "Director/a"),
        ("juez", "Juez/a"),
        ("fiscal", "Fiscal"),
    ):
        if kw in low_all:
            cargo = lbl
            break

    # Clean name tokens from years/type suffixes
    nombre = re.sub(r"\b(20\d{2}|cese|inicio|bienal|ddjj|declaracion|jurada|diputado|diputada|senador|senadora|ministro|ministra|pdf|modificada|rectificativa|complementaria)\b", "", label, flags=re.I)
    nombre = re.sub(r"\s+", " ", nombre).strip(" -–_,.")
    if len(nombre) < 3:
        nombre = fname_clean[:120]
    return (nombre[:180], cargo[:100], org[:180], anio, tipo_dec)


def ingest_jutep(conn) -> dict[str, int]:
    """Index JUTEP sworn asset declarations (PDF links) and open-data omisos/candidatos CSVs."""
    print("==> Crawling JUTEP declarations hub...", flush=True)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    def _get_html(url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            return resp.read(500_000).decode("utf-8", errors="replace")

    hub_url = "https://www.gub.uy/junta-transparencia-etica-publica/politicas-y-gestion/publicacion-declaraciones-juradas-bienes-ingresos"
    seed_pages: set[str] = set()
    try:
        hub_html = _get_html(hub_url)
        for href in re.findall(r'href=["\']([^"\']*/comunicacion/publicaciones/[^"\']+)["\']', hub_html, re.I):
            full = href if href.startswith("http") else f"https://www.gub.uy{href}"
            if "junta-transparencia-etica-publica" in full:
                seed_pages.add(full.split("#")[0].split("?")[0])
    except Exception as exc:
        print(f"  [WARN] JUTEP hub fetch failed: {exc}", flush=True)

    # Also crawl paginated tematica pages (0..5) to catch latest 2025-2026 declarations
    for pg in range(6):
        turl = f"https://www.gub.uy/junta-transparencia-etica-publica/tematica/sistema-de-declaraciones-juradas-electronicas?page={pg}"
        try:
            th = _get_html(turl)
            found_p = re.findall(r'href=["\']([^"\']*/comunicacion/publicaciones/publicacion-declaraciones[^"\']*)["\']', th, re.I)
            for href in found_p:
                full = href if href.startswith("http") else f"https://www.gub.uy{href}"
                seed_pages.add(full.split("#")[0].split("?")[0])
        except Exception:
            break

    # One hop expansion inside seed pages (Power Legislative -> Senadores/Diputados by year, Ministerios -> each ministry)
    visited: set[str] = set()
    to_visit = list(seed_pages)
    dec_rows: dict[str, tuple[Any, ...]] = {}

    def _scrape_page(url: str) -> tuple[str, list[tuple[str, str]], list[str]]:
        try:
            body = _get_html(url)
        except Exception:
            return ("", [], [])
        m_t = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.I | re.S)
        title = re.sub(r"\s+", " ", clean_html(m_t.group(1))).strip() if m_t else ""
        pdfs: list[tuple[str, str]] = []
        for m in re.finditer(r'<a[^>]+href=["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\'][^>]*>(.*?)</a>', body, re.I | re.S):
            href, ltxt = m.group(1), re.sub(r"\s+", " ", clean_html(m.group(2))).strip()
            full_pdf = href if href.startswith("http") else f"https://www.gub.uy{href}"
            if "junta-transparencia-etica-publica" in full_pdf:
                pdfs.append((full_pdf.split("?")[0], ltxt))
        subs: list[str] = []
        for href in re.findall(r'href=["\']([^"\']*/comunicacion/publicaciones/publicacion-declaraciones[^"\']*)["\']', body, re.I):
            full = href if href.startswith("http") else f"https://www.gub.uy{href}"
            subs.append(full.split("#")[0].split("?")[0])
        return (title, pdfs, subs)

    # Wave 1
    next_wave: set[str] = set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(_scrape_page, u): u for u in to_visit}
        for fut in concurrent.futures.as_completed(futs):
            u = futs[fut]
            visited.add(u)
            title, pdfs, subs = fut.result()
            cat = "Declaraciones Juradas"
            for pdf_url, ltxt in pdfs:
                if pdf_url in dec_rows:
                    continue
                nombre, cargo, org, anio, tipo_dec = _parse_jutep_pdf_meta(ltxt, pdf_url, title)
                dec_rows[pdf_url] = (nombre, cargo, org, cat, anio, tipo_dec, title[:240], u, pdf_url)
            for s in subs:
                if s not in visited and len(next_wave) < 120:
                    next_wave.add(s)

    # Wave 2 (subpages discovered in wave 1)
    if next_wave:
        print(f"  Expanding {len(next_wave)} JUTEP organism subpages...", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(_scrape_page, u): u for u in list(next_wave)[:120]}
            for fut in concurrent.futures.as_completed(futs):
                u = futs[fut]
                title, pdfs, _subs = fut.result()
                for pdf_url, ltxt in pdfs:
                    if pdf_url in dec_rows:
                        continue
                    nombre, cargo, org, anio, tipo_dec = _parse_jutep_pdf_meta(ltxt, pdf_url, title)
                    dec_rows[pdf_url] = (nombre, cargo, org, "Declaraciones Juradas", anio, tipo_dec, title[:240], u, pdf_url)

    if not dec_rows:
        raise RuntimeError("JUTEP devolvió 0 declaraciones juradas.")
    conn.execute("DELETE FROM jutep_declaraciones;")
    conn.executemany(
        """
        INSERT OR IGNORE INTO jutep_declaraciones(
            nombre, cargo, organismo, categoria, anio, tipo_declaracion,
            titulo_pagina, url_pagina, url_pdf
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        list(dec_rows.values()),
    )
    conn.commit()
    rebuild_jutep_fts(conn)
    print(f"  [OK] jutep_declaraciones: {len(dec_rows)} PDFs indexed", flush=True)

    # 2. Omisos & Candidatos en incumplimiento CSVs from CKAN
    omiso_rows: list[tuple[Any, ...]] = []
    for tipo_lista, csv_url, src_url in (
        (
            "funcionario_omiso",
            "https://catalogodatos.gub.uy/dataset/83d67528-aa57-4d7e-8141-027054d5352e/resource/e8903a2c-b53f-4f5c-9ea5-496e2cf58810/download/funcionarios-declarados-omisos-1.csv",
            "https://catalogodatos.gub.uy/dataset/jutep-funcionarios_declarados_omisos",
        ),
        (
            "candidato_incumplimiento",
            "https://catalogodatos.gub.uy/dataset/7def6b2b-c499-4223-b7d5-5ae695d31d13/resource/78446455-0f68-483b-8f16-5209922cc59b/download/candidatos-en-incumplimiento.csv",
            "https://catalogodatos.gub.uy/dataset/jutep-candidatos_a_elecciones_departamentales_2025_en_incumplimiento",
        ),
    ):
        try:
            raw = _http_get_bytes(csv_url, timeout=30)
            rows = _decode_msp_csv(raw)
            for r in rows:
                vals = list(r.values())
                nombre = (
                    r.get("Nombre") or r.get("Nombres") or r.get("Apellido y Nombre")
                    or r.get("Nombre y Apellido") or r.get("Funcionario") or r.get("Candidato")
                    or (f"{r.get('Apellidos','')} {r.get('Nombres','')}".strip())
                    or (vals[0] if vals else "")
                ).strip()
                if not nombre:
                    continue
                org = (r.get("Organismo") or r.get("Partido") or r.get("Lema") or r.get("Inciso") or (vals[1] if len(vals) > 1 else "")).strip()
                cargo = (r.get("Cargo") or r.get("Departamento") or (vals[2] if len(vals) > 2 else "")).strip()
                anio = (r.get("Año") or r.get("Ao") or r.get("Fecha") or r.get("Resolución") or "").strip()
                det = " · ".join(f"{k}: {v}" for k, v in list(r.items())[:6] if v)[:300]
                omiso_rows.append((tipo_lista, nombre[:180], org[:180], cargo[:160], anio[:40], det, src_url))
        except Exception as exc:
            print(f"  [WARN] JUTEP CSV {tipo_lista} failed: {exc}", flush=True)

    if omiso_rows:
        conn.execute("DELETE FROM jutep_omisos;")
        conn.executemany(
            """
            INSERT INTO jutep_omisos(
                tipo_lista, nombre, organismo_o_partido, cargo_o_departamento, anio, detalle, url_fuente
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            omiso_rows,
        )
        conn.commit()
    else:
        print("  [WARN] jutep_omisos returned 0 rows — keeping previous data", flush=True)
    print(f"  [OK] jutep_omisos: {len(omiso_rows)} rows indexed", flush=True)
    return {"jutep_declaraciones": len(dec_rows), "jutep_omisos": len(omiso_rows)}


def main() -> None:
    conn = get_conn()
    init_db(conn)
    only = {a.lstrip("-").lower() for a in sys.argv[1:]}
    parl_only = "parlamento-only" in only or "parlamento_only" in only
    impo_only = "impo-only" in only or "impo_only" in only
    catalog_only = "catalog-only" in only or "catalog_only" in only
    tramites_only = "tramites-only" in only or "tramites_only" in only
    only_missing = "only-missing" in only or "only_missing" in only
    only.discard("only-missing")
    only.discard("only_missing")

    if parl_only:
        ingest_parlamento(conn)
    elif impo_only:
        ingest_curated_impo(conn, only_missing=only_missing)
    elif catalog_only:
        ingest_ckan_transparencia(conn)
    elif tramites_only:
        ingest_tramites_estado(conn, embed=True)
    else:
        if not only or "impo" in only:
            ingest_curated_impo(conn, only_missing=only_missing)
        if not only or "budget" in only:
            ingest_budget_gastos(conn)
            ingest_budget_recursos(conn)
            ingest_puestos_trabajo(conn)
        if not only or "ckan" in only:
            try:
                ingest_ckan_transparencia(conn)
            except Exception as exc:
                print(f"  [WARN] CKAN ingestion failed: {exc}", flush=True)
        if not only or "parlamento" in only:
            ingest_parlamento(conn)
        if not only or "tramites" in only:
            ingest_tramites_estado(conn, embed=True)
        if not only or "salud" in only:
            ingest_salud_msp(conn)
        if not only or "compras" in only:
            ingest_compras_estatales(conn)
        if not only or "jutep" in only:
            ingest_jutep(conn)

    print("\n=== DATABASE SUMMARY ===", flush=True)
    for tbl in [
        "normas",
        "articulos",
        "articulo_embeddings",
        "presupuesto_gastos",
        "presupuesto_recursos",
        "puestos_trabajo",
        "datasets_catalogo",
        "dataset_embeddings",
        "tramites_estado",
        "tramite_embeddings",
        "parlamento_remuneraciones",
        "parlamento_diputados",
        "parlamento_pedidos",
        "parlamento_diarios",
        "parlamento_comisiones",
        "salud_prestadores",
        "salud_indicadores",
        "compras_estatales",
        "jutep_declaraciones",
        "jutep_omisos",
    ]:
        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"  {tbl}: {cnt}", flush=True)


if __name__ == "__main__":
    main()
