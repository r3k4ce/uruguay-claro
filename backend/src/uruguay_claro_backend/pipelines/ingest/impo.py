"""IMPO curated Uruguayan legislation ingestion pipeline."""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import time
import urllib.error
from typing import cast

from uruguay_claro_backend.core.db import (
    clean_html,
    index_single_norma_fts,
    rebuild_articulos_fts,
)
from uruguay_claro_backend.core.embeddings import embed_missing_articles
from uruguay_claro_backend.pipelines.ingest.http_utils import http_get_bytes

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
    ("leyes", "20446", "2025", "Presupuesto Nacional 2025-2029"),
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
    ("leyes", "18345", "2008", "Licencias Especiales"),
    ("leyes", "18561", "2009", "Prevención y Sanción del Acoso Sexual Laboral"),
    ("leyes", "18065", "2006", "Trabajo Doméstico"),
    ("leyes", "18091", "2007", "Prescripción de Créditos Laborales"),
    ("leyes", "5350", "1915", "Jornada Laboral de 8 Horas"),
]


def _build_articulos_batch(
    norma_id: str,
    url_oficial: str,
    articulos: list[object],
) -> list[tuple[str, str, str, str, str, str, str, str]]:
    seen_keys: set[tuple[str, str]] = set()
    batch: list[tuple[str, str, str, str, str, str, str, str]] = []
    for idx, art_obj in enumerate(articulos, start=1):
        if not isinstance(art_obj, dict):
            continue
        art = cast("dict[str, object]", art_obj)
        nro_art = str(art.get("nroArticulo") or idx).strip()
        sec_art = str(art.get("secArticulo") or "").strip()
        if (nro_art, sec_art) in seen_keys:
            sec_art = f"{sec_art}_{idx}"
        seen_keys.add((nro_art, sec_art))

        texto_art = clean_html(str(art.get("textoArticulo") or ""))
        if not texto_art:
            continue
        raw_url = str(art.get("urlArticulo") or "").strip()
        if raw_url.startswith("http"):
            url_art = raw_url
        elif raw_url.startswith("/"):
            url_art = f"https://www.impo.com.uy{raw_url}"
        else:
            url_art = f"{url_oficial}/{nro_art}"
        batch.append(
            (
                norma_id,
                nro_art,
                sec_art,
                clean_html(str(art.get("titulosArticulo") or "")),
                clean_html(str(art.get("tituloArticulo") or f"Artículo {nro_art}")),
                texto_art,
                url_art,
                clean_html(str(art.get("notasArticulo") or ""))[:900],
            )
        )
    return batch


def fetch_and_index_impo_norma(
    conn: sqlite3.Connection,
    tipo: str,
    nro: str,
    anio: str | int,
    *,
    rebuild_fts: bool = True,
) -> dict[str, object]:
    """Fetch a Uruguayan norm from IMPO ``?json=true`` and upsert it into SQLite."""
    tipo_clean = (tipo or "leyes").strip().lower().strip("/")
    nro_clean = "".join(ch for ch in str(nro) if ch.isdigit())
    anio_clean = "".join(ch for ch in str(anio) if ch.isdigit())
    if not nro_clean or not anio_clean:
        raise ValueError("Número y año de la norma son obligatorios.")

    slug = f"{nro_clean}-{anio_clean}"
    norma_id = f"{tipo_clean}/{slug}"
    url_oficial = f"https://www.impo.com.uy/bases/{tipo_clean}/{slug}"
    url_json = f"{url_oficial}?json=true"
    raw = http_get_bytes(url_json, timeout=150.0).decode("latin-1", "replace")
    parsed = cast("object", json.loads(raw, strict=False))
    if not isinstance(parsed, dict):
        raise RuntimeError(f"IMPO devolvió JSON inválido para {norma_id}")
    data = cast("dict[str, object]", parsed)

    articulos_raw = data.get("articulos")
    if not isinstance(articulos_raw, list) or not articulos_raw:
        raise RuntimeError(f"IMPO devolvió 0 artículos para {norma_id}")
    batch = _build_articulos_batch(norma_id, url_oficial, cast("list[object]", articulos_raw))
    if not batch:
        raise RuntimeError(f"IMPO devolvió 0 artículos con texto para {norma_id}")

    tipo_norma = str(data.get("tipoNorma") or tipo_clean.title()).strip()
    nro_norma = str(data.get("nroNorma") or nro_clean).strip()
    anio_norma = int(str(data.get("anioNorma") or anio_clean))
    nombre_norma = clean_html(
        str(data.get("nombreNorma") or f"{tipo_norma} {nro_norma}/{anio_norma}")
    )
    leyenda = clean_html(str(data.get("leyenda") or ""))
    fecha_prom = str(data.get("fechaPromulgacion") or "").strip()
    fecha_pub = str(data.get("fechaPublicacion") or "").strip()
    referencias = clean_html(str(data.get("referenciasNorma") or ""))[:1500]
    active_keys = {(b[1], b[2]) for b in batch}

    conn.execute(
        """
        INSERT INTO normas(
            id, tipo, slug, tipo_norma, nro_norma, anio_norma,
            nombre_norma, leyenda, fecha_promulgacion, fecha_publicacion,
            url_oficial, url_json, articulos_count, referencias_norma, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(id) DO UPDATE SET
            tipo=excluded.tipo, slug=excluded.slug, tipo_norma=excluded.tipo_norma,
            nro_norma=excluded.nro_norma, anio_norma=excluded.anio_norma,
            nombre_norma=excluded.nombre_norma, leyenda=excluded.leyenda,
            fecha_promulgacion=excluded.fecha_promulgacion,
            fecha_publicacion=excluded.fecha_publicacion,
            url_oficial=excluded.url_oficial, url_json=excluded.url_json,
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
            len(batch),
            referencias,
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
        (int(cast("int", r[0])),)
        for r in existing_rows
        if (str(r[1] or ""), str(r[2] or "")) not in active_keys
    ]
    if stale_ids:
        conn.executemany("DELETE FROM articulos WHERE id = ?;", stale_ids)
    conn.execute("UPDATE normas SET articulos_count = ? WHERE id = ?;", (len(batch), norma_id))
    conn.commit()

    if rebuild_fts:
        index_single_norma_fts(conn, norma_id)
        if os.environ.get("OPENROUTER_API_KEY", "").strip():
            with contextlib.suppress(urllib.error.URLError, TimeoutError, OSError, ValueError):
                embed_missing_articles(conn)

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
        "articulos_count": len(batch),
    }


def ingest_curated_impo(conn: sqlite3.Connection, *, only_missing: bool = False) -> int:
    """Download curated IMPO norms sequentially and rebuild ``articulos_fts``."""
    existing: set[str] = (
        {str(r[0]) for r in conn.execute("SELECT id FROM normas;").fetchall()}
        if only_missing
        else set()
    )
    loaded = 0
    for tipo, nro, anio, _label in CURATED_IMPO_NORMS:
        norma_id = f"{tipo.strip().lower().strip('/')}/{nro}-{anio}"
        if only_missing and norma_id in existing:
            continue
        try:
            fetch_and_index_impo_norma(conn, tipo, nro, anio, rebuild_fts=False)
            loaded += 1
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, RuntimeError):
            continue
        time.sleep(0.35)
    rebuild_articulos_fts(conn)
    if os.environ.get("OPENROUTER_API_KEY", "").strip():
        with contextlib.suppress(urllib.error.URLError, TimeoutError, OSError, ValueError):
            embed_missing_articles(conn)
    return loaded
