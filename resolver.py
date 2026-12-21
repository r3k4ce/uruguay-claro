"""Deterministic entity resolution engine for Uruguay Claro's Hub (Phase 1).

Rebuilds the canonical Layer 2 tables (`entities`, `entity_aliases`,
`entity_source_links`, `entity_match_review`, `entity_search_fts`) and links
normalized Layer 3 fact tables (`compras_adjudicaciones`, `uaip_reservas`,
`pedido_autores`) idempotently with zero false positives.

CLI usage:
    python3 resolver.py
    python3 resolver.py --db data/uruguay_claro.db
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from db import DB_PATH, get_conn, init_db, rebuild_entity_search_fts, rebuild_jutep_fts, scrub_legacy_ci
from entity_ids import classify_provider_id, norm_text, slugify_uy

BASE_DIR = Path(__file__).resolve().parent
CATALOG_PATH = BASE_DIR / "organismos_uy.json"
PERSON_LINKS_CURATED_PATH = BASE_DIR / "person_links_curated.json"

# Accounting / transfer-only Incisos in Presupuesto Nacional (never valid UE parents for procurement/trámites)
ACCOUNTING_INCISOS: frozenset[str] = frozenset({"20", "21", "22", "23", "24"})

_BUYER_PATTERNS = (
    # e.g. UY-INC-12-UE-001 or UY-ARCE-12-001 or UY-INC-12-001
    re.compile(r"(?:UY-)?(?:INC|ARCE)[-/ ]*(\d{1,2})[-/ ]*(?:UE[-/ ]*)?(\d{1,3})", re.IGNORECASE),
    # e.g. ARCE numeric "12/001" or "12-001"
    re.compile(r"^(\d{1,2})[-/](\d{1,3})$"),
    # e.g. "UY-ARCE-102" or "UY-ROP-..."
    re.compile(r"(?:INC|INCISO)[_\s:-]*(\d{1,2})\b", re.IGNORECASE),
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _pad_inciso(raw: str) -> str:
    s = str(raw or "").strip()
    if s.isdigit():
        return str(int(s)).zfill(2)
    return s


def _pad_ue(raw: str) -> str:
    s = str(raw or "").strip()
    if s.isdigit():
        return str(int(s)).zfill(3)
    return s


def parse_buyer_inciso_ue(buyer_id_raw: str) -> tuple[str, str]:
    """Extract (inciso_2d, ue_3d) from ARCE OCDS buyer/procuringEntity IDs when present."""
    s = str(buyer_id_raw or "").strip()
    if not s:
        return ("", "")
    # UY-INC-12-UE-001 or UY-ARCE-12-001 or 12-001
    m = _BUYER_PATTERNS[0].search(s) or _BUYER_PATTERNS[1].match(s)
    if m:
        inc_int = int(m.group(1))
        if 1 <= inc_int <= 40:
            return (str(inc_int).zfill(2), str(int(m.group(2))).zfill(3))
    m2 = _BUYER_PATTERNS[2].search(s)
    if m2:
        inc_int = int(m2.group(1))
        if 1 <= inc_int <= 40:
            return (str(inc_int).zfill(2), "")
    return ("", "")


def split_pedido_autores(autores_raw: str) -> list[str]:
    """Split Cámara de Representantes co-author strings (separated by '+')."""
    raw = str(autores_raw or "").strip()
    if not raw:
        return []
    parts = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\s*\+\s*", raw)]
    return [p for p in parts if p]


def _load_catalog() -> list[dict[str, Any]]:
    with open(CATALOG_PATH, encoding="utf-8") as f:
        return json.load(f)


def _load_curated_person_links() -> dict[str, dict[str, str]]:
    if not PERSON_LINKS_CURATED_PATH.exists():
        return {}
    try:
        data = json.loads(PERSON_LINKS_CURATED_PATH.read_text(encoding="utf-8"))
        out: dict[str, dict[str, str]] = {}
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and item.get("url_pdf") and item.get("persona_entity_id"):
                    out[str(item["url_pdf"]).strip()] = {
                        "persona_entity_id": str(item["persona_entity_id"]).strip(),
                        "reason": str(item.get("reason") or "Vínculo curado manualmente").strip(),
                    }
        return out
    except Exception:
        return {}


def _normalize_partido(raw: str) -> str:
    s = re.sub(r"\s+", " ", str(raw or "").strip())
    n = norm_text(s)
    if not n:
        return ""
    if n in ("nacional", "partido nacional"):
        return "Partido Nacional"
    if n in ("frente amplio", "partido frente amplio"):
        return "Frente Amplio"
    if n in ("colorado", "partido colorado"):
        return "Partido Colorado"
    if n in ("cabildo abierto", "partido cabildo abierto"):
        return "Cabildo Abierto"
    if n in ("identidad soberana", "partido identidad soberana"):
        return "Identidad Soberana"
    if n in ("independiente", "partido independiente"):
        return "Partido Independiente"
    if n == "partido ecologista radical intransigente" or n == "peri":
        return "PERI"
    return s.title()


def _format_diputado_display(raw_name: str) -> str:
    """Convert 'APELLIDOS, NOMBRES' into readable 'Nombres Apellidos'."""
    s = str(raw_name or "").strip()
    if "," in s:
        ap, nm = s.split(",", 1)
        return f"{nm.strip().title()} {ap.strip().title()}".strip()
    return s.title()


def _unique_slug(base: str, used: set[str]) -> str:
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


def _sync_date_map(conn: sqlite3.Connection) -> dict[str, str]:
    try:
        rows = conn.execute("SELECT source, last_success_at FROM sync_metadata").fetchall()
        return {str(r[0]): str(r[1] or "") for r in rows}
    except sqlite3.OperationalError:
        return {}


def resolve_entities(conn: sqlite3.Connection) -> dict[str, Any]:
    """Idempotently rebuild canonical entities, aliases, links, and normalized fact FKs."""
    init_db(conn)
    now_iso = _utc_iso()
    sync_dates = _sync_date_map(conn)

    # Ensure legacy compras_estatales has no plaintext C.I.
    scrub_legacy_ci(conn)

    # Re-classify any ARCE R-prefixed 12-digit RUTs (or other prefix variants) already stored in compras_adjudicaciones
    reclass_rows = conn.execute(
        """
        SELECT DISTINCT proveedor_id_raw
        FROM compras_adjudicaciones
        WHERE proveedor_id_tipo = 'OTRO'
          AND proveedor_id_raw IS NOT NULL
          AND TRIM(proveedor_id_raw) != ''
        """
    ).fetchall()
    reclass_updates: list[tuple[str, str, str, str]] = []
    for (raw_pid,) in reclass_rows:
        info = classify_provider_id(raw_pid)
        if info["id_tipo"] == "RUT_UY":
            reclass_updates.append((info["rut_12"], "RUT_UY", info["rut_12"], str(raw_pid)))
    if reclass_updates:
        conn.executemany(
            """
            UPDATE compras_adjudicaciones
            SET proveedor_id_raw = ?, proveedor_id_tipo = ?, proveedor_id_masked = ?
            WHERE proveedor_id_raw = ? AND proveedor_id_tipo = 'OTRO'
            """,
            reclass_updates,
        )
        conn.commit()

    # Clear derived Layer 2 tables inside a clean rebuild
    conn.execute("DELETE FROM entity_match_review;")
    conn.execute("DELETE FROM entity_source_links;")
    conn.execute("DELETE FROM entity_aliases;")
    conn.execute("DELETE FROM entities;")
    conn.execute("DELETE FROM pedido_autores;")
    conn.execute("UPDATE compras_adjudicaciones SET organismo_entity_id=NULL, ue_entity_id=NULL, proveedor_entity_id=NULL;")
    conn.execute("UPDATE uaip_reservas SET organismo_entity_id=NULL;")
    conn.execute("UPDATE parlamento_asistencias SET persona_entity_id=NULL, match_confidence='';")
    conn.execute("UPDATE jutep_declaraciones SET organismo_entity_id=NULL, persona_entity_id=NULL, match_confidence='';")
    conn.execute("UPDATE presupuesto_ejecucion SET organismo_entity_id=NULL, ue_entity_id=NULL;")
    conn.commit()

    used_slugs: set[str] = set()
    entities_batch: list[tuple[Any, ...]] = []
    aliases_seen: set[tuple[str, str, str]] = set()
    aliases_batch: list[tuple[str, str, str, str, str]] = []
    links_batch: list[tuple[str, str, str, str, str, str, str, str]] = []
    reviews_batch: list[tuple[str, str, str, str, str, str]] = []

    entity_parent: dict[str, str | None] = {}
    entity_type_map: dict[str, str] = {}
    alias_index: dict[str, set[str]] = defaultdict(set)
    inciso_to_entity: dict[str, str] = {}
    ue_key_to_entity: dict[tuple[str, str], str] = {}

    def _add_entity(
        entity_id: str,
        entity_type: str,
        canonical_name: str,
        short_name: str,
        canonical_key: str,
        parent_entity_id: str | None,
        subtitle: str,
        metadata: dict[str, Any],
        preferred_slug: str = "",
    ) -> str:
        slug = _unique_slug(preferred_slug or canonical_name, used_slugs)
        entities_batch.append(
            (
                entity_id,
                entity_type,
                slug,
                canonical_name,
                short_name,
                canonical_key,
                parent_entity_id,
                subtitle,
                json.dumps(metadata, ensure_ascii=False),
                now_iso,
            )
        )
        entity_parent[entity_id] = parent_entity_id
        entity_type_map[entity_id] = entity_type
        return entity_id

    def _add_alias(entity_id: str, raw: str, source: str, rule: str = "exact_alias", index_for_match: bool = True) -> None:
        r = str(raw or "").strip()
        n = norm_text(r)
        if not r or not n:
            return
        key = (entity_id, n, source)
        if key not in aliases_seen:
            aliases_seen.add(key)
            aliases_batch.append((entity_id, r, n, source, rule))
        if index_for_match:
            alias_index[n].add(entity_id)

    def _add_review(src_table: str, src_row_id: str, raw_label: str, candidates: list[str], reason: str) -> None:
        reviews_batch.append(
            (src_table, str(src_row_id), str(raw_label)[:200], json.dumps(candidates[:10]), reason, now_iso)
        )

    # ------------------------------------------------------------------
    # 1. Seed canonical organisms & curated UE aliases from JSON catalog
    # ------------------------------------------------------------------
    catalog = _load_catalog()
    curated_ue_entries: list[dict[str, Any]] = []
    for item in catalog:
        eid = item["entity_id"]
        inc_raw = str(item.get("inciso_cod") or "").strip()
        parent_id = item.get("parent_entity_id")
        if item.get("clasificacion") == "Unidad Ejecutora" and parent_id:
            curated_ue_entries.append(item)
            continue

        inc_2d = _pad_inciso(inc_raw) if inc_raw else ""
        cname = item["canonical_name"]
        sname = item.get("short_name", "")
        clasif = item.get("clasificacion", "")
        sub = f"{clasif} · Inciso {inc_2d}" if inc_2d else clasif
        ckey = f"inciso:{inc_2d}" if inc_2d else eid
        meta = {
            "clasificacion": clasif,
            "inciso_cod": inc_2d,
            "is_accounting_inciso": False,
        }
        # Stable readable slug for Intendencias / main entities
        pref_slug = cname
        if eid == "org:inciso-29":
            pref_slug = "asse"
        elif eid == "org:inciso-25":
            pref_slug = "anep"
        elif eid == "org:inciso-26":
            pref_slug = "udelar"
        elif eid == "org:ute":
            pref_slug = "ute"
        elif eid == "org:ose":
            pref_slug = "ose"
        elif eid == "org:antel":
            pref_slug = "antel"
        elif eid == "org:ancap":
            pref_slug = "ancap"
        elif eid == "org:bps":
            pref_slug = "bps"
        elif eid == "org:brou":
            pref_slug = "brou"
        elif eid == "org:bcu":
            pref_slug = "bcu"
        elif eid == "org:bhu":
            pref_slug = "bhu"
        elif eid == "org:bse":
            pref_slug = "bse"
        elif eid == "org:anp":
            pref_slug = "anp"
        elif eid == "org:correo":
            pref_slug = "correo-uruguayo"

        _add_entity(eid, "organismo", cname, sname, ckey, None, sub, meta, preferred_slug=pref_slug)
        if inc_2d:
            inciso_to_entity[inc_2d] = eid
        _add_alias(eid, cname, "catalog", "canonical_name")
        if sname and len(norm_text(sname)) >= 2:
            _add_alias(eid, sname, "catalog", "short_name")
        for al in item.get("aliases") or []:
            _add_alias(eid, al, "catalog", "curated_alias")

    # ------------------------------------------------------------------
    # 2. Enrich UEs from presupuesto_gastos & puestos_trabajo (skip accounting 20-24)
    # ------------------------------------------------------------------
    ue_rows = conn.execute(
        """
        SELECT DISTINCT institucion_cod, inst_desc, clasificacion_inciso, unidad_ejecutora, ue_desc
        FROM presupuesto_gastos
        WHERE institucion_cod IS NOT NULL AND TRIM(institucion_cod) != ''
        ORDER BY CAST(institucion_cod AS INT), CAST(unidad_ejecutora AS INT)
        """
    ).fetchall()

    # Map curated UE aliases by (parent_id, norm_name) so we enrich them with official UE code
    curated_ue_by_parent_norm: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in curated_ue_entries:
        pid = entry["parent_entity_id"]
        for al in [entry["canonical_name"], entry.get("short_name", ""), *(entry.get("ue_aliases") or [])]:
            na = norm_text(al)
            if na:
                curated_ue_by_parent_norm[(pid, na)] = entry

    matched_curated_ue_ids: set[str] = set()
    ue_name_to_entities: dict[str, list[str]] = defaultdict(list)

    for r in ue_rows:
        inc_raw = str(r["institucion_cod"] or "").strip()
        if not inc_raw.isdigit():
            continue
        inc_int = int(inc_raw)
        inc_2d = str(inc_int).zfill(2)
        if inc_2d in ACCOUNTING_INCISOS:
            # Do NOT add accounting incisos (20-24) into alias_index or as UE parents
            continue
        parent_eid = inciso_to_entity.get(inc_2d)
        if not parent_eid:
            continue
        ue_raw = str(r["unidad_ejecutora"] or "").strip()
        ue_desc = str(r["ue_desc"] or "").strip()
        if not ue_raw or not ue_desc:
            continue
        ue_3d = _pad_ue(ue_raw)
        ue_eid = f"ue:{inc_2d}-{ue_3d}"
        if ue_eid in entity_type_map:
            continue

        cur_match = curated_ue_by_parent_norm.get((parent_eid, norm_text(ue_desc)))
        short_name = cur_match.get("short_name", "") if cur_match else ""
        if cur_match:
            matched_curated_ue_ids.add(cur_match["entity_id"])

        parent_name = str(r["inst_desc"] or "")
        sub = f"Unidad Ejecutora {inc_2d}-{ue_3d} · {parent_name}"
        meta = {
            "clasificacion": str(r["clasificacion_inciso"] or "Unidad Ejecutora"),
            "inciso_cod": inc_2d,
            "ue_cod": ue_3d,
            "parent_name": parent_name,
        }
        pref_slug = short_name.lower() if short_name and len(short_name) >= 3 else f"{ue_desc}-{inc_2d}-{ue_3d}"
        _add_entity(ue_eid, "ue", ue_desc, short_name, f"ue:{inc_2d}-{ue_3d}", parent_eid, sub, meta, preferred_slug=pref_slug)
        ue_key_to_entity[(inc_2d, ue_3d)] = ue_eid
        ue_name_to_entities[norm_text(ue_desc)].append(ue_eid)

        # Register aliases on UE (only unambiguous lookup happens at resolution time)
        _add_alias(ue_eid, ue_desc, "presupuesto", "ue_official_name", index_for_match=True)
        if cur_match:
            for al in cur_match.get("ue_aliases") or []:
                _add_alias(ue_eid, al, "catalog", "curated_ue_alias", index_for_match=True)

        links_batch.append(
            (
                ue_eid,
                "presupuesto_gastos",
                f"{inc_2d}-{ue_3d}",
                "unidad_ejecutora",
                "exact_key",
                f"Inciso {inc_2d} / UE {ue_3d}",
                "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029",
                sync_dates.get("presupuesto", ""),
            )
        )

    # Any curated UE not found in presupuesto_gastos still gets created under its parent
    for entry in curated_ue_entries:
        if entry["entity_id"] in matched_curated_ue_ids:
            continue
        eid = entry["entity_id"]
        pid = entry["parent_entity_id"]
        if pid not in entity_type_map:
            continue
        cname = entry["canonical_name"]
        sname = entry.get("short_name", "")
        sub = f"Unidad Ejecutora / Dependencia"
        _add_entity(
            eid,
            "ue",
            cname,
            sname,
            eid,
            pid,
            sub,
            {"clasificacion": "Unidad Ejecutora", "inciso_cod": pid.replace("org:inciso-", ""), "ue_cod": ""},
            preferred_slug=sname or cname,
        )
        _add_alias(eid, cname, "catalog", "curated_ue_name")
        if sname:
            _add_alias(eid, sname, "catalog", "short_name")
        for al in entry.get("ue_aliases") or []:
            _add_alias(eid, al, "catalog", "curated_ue_alias")

    # ------------------------------------------------------------------
    # Helper: resolve an organism/UE label strictly (unique exact alias only)
    # ------------------------------------------------------------------
    def _resolve_org_label(label: str) -> tuple[str | None, str | None, list[str]]:
        """Return (organismo_entity_id, ue_entity_id, ambiguous_candidates)."""
        n = norm_text(label)
        if not n:
            return (None, None, [])
        hits = sorted(alias_index.get(n, set()))
        if not hits:
            return (None, None, [])
        if len(hits) == 1:
            eid = hits[0]
            if entity_type_map.get(eid) == "ue":
                return (entity_parent.get(eid), eid, [])
            return (eid, None, [])
        # If multiple hits exist, check if a top-level 'organismo' shares the exact name with UEs
        # (e.g. a ministry name vs an internal UE with same label)
        top_hits = [h for h in hits if entity_type_map.get(h) == "organismo"]
        if len(top_hits) == 1:
            return (top_hits[0], None, [])
        # If all UE hits share the exact same parent organism, we can still resolve the parent safely
        parents = {entity_parent.get(h) or h for h in hits}
        if len(parents) == 1:
            return (next(iter(parents)), None, hits)
        return (None, None, hits)

    # ------------------------------------------------------------------
    # 3. Resolve proveedores (only RUT_UY / EXTRANJERO with ARCE awards)
    # ------------------------------------------------------------------
    rupe_by_rut: dict[str, sqlite3.Row] = {}
    for rr in conn.execute("SELECT * FROM rupe_proveedores WHERE id_tipo = 'RUT_UY' AND rut_12 != ''").fetchall():
        rupe_by_rut[str(rr["rut_12"])] = rr

    # Collect ARCE suppliers that have strong fiscal IDs (RUT_UY)
    prov_rows = conn.execute(
        """
        SELECT proveedor_id_raw, proveedor_id_tipo, proveedor_nombre_raw, COUNT(*) AS cnt
        FROM compras_adjudicaciones
        WHERE proveedor_id_tipo IN ('RUT_UY', 'EXTRANJERO')
          AND proveedor_id_raw IS NOT NULL AND TRIM(proveedor_id_raw) != ''
        GROUP BY proveedor_id_raw, proveedor_id_tipo, proveedor_nombre_raw
        ORDER BY cnt DESC
        """
    ).fetchall()

    prov_names_by_id: dict[str, list[tuple[str, str, int]]] = defaultdict(list)
    for pr in prov_rows:
        prov_names_by_id[str(pr["proveedor_id_raw"])].append(
            (str(pr["proveedor_id_tipo"]), str(pr["proveedor_nombre_raw"] or "").strip(), int(pr["cnt"]))
        )

    prov_entity_map: dict[str, str] = {}
    for pid_raw, variants in prov_names_by_id.items():
        id_tipo = variants[0][0]
        if id_tipo == "RUT_UY":
            eid = f"prov:rut-{pid_raw}"
            rupe_rec = rupe_by_rut.get(pid_raw)
            if rupe_rec and str(rupe_rec["denominacion"] or "").strip():
                cname = str(rupe_rec["denominacion"]).strip()
                depto = str(rupe_rec["departamento"] or "").strip()
                est = str(rupe_rec["estado"] or "").strip()
                sub_parts = [f"RUT {pid_raw}"]
                if depto:
                    sub_parts.append(depto)
                if est:
                    sub_parts.append(est)
                sub = " · ".join(sub_parts)
                meta = {"id_tipo": "RUT_UY", "rut_12": pid_raw, "en_rupe": True, "departamento": depto, "estado_rupe": est}
            else:
                cname = next((n for _, n, _ in variants if n), f"RUT {pid_raw}")
                sub = f"RUT {pid_raw} · Proveedor ARCE"
                meta = {"id_tipo": "RUT_UY", "rut_12": pid_raw, "en_rupe": False}
            _add_entity(eid, "proveedor", cname, "", f"rut:{pid_raw}", None, sub, meta, preferred_slug=pid_raw)
            _add_alias(eid, pid_raw, "arce", "rut_12", index_for_match=False)
            _add_alias(eid, cname, "rupe" if rupe_rec else "arce", "canonical_name", index_for_match=False)
            for _, vname, _ in variants:
                if vname and norm_text(vname) != norm_text(cname):
                    _add_alias(eid, vname, "arce", "arce_razon_social", index_for_match=False)
            prov_entity_map[pid_raw] = eid
        elif id_tipo == "EXTRANJERO":
            safe_key = re.sub(r"[^A-Za-z0-9]", "", pid_raw).upper()
            if not safe_key:
                continue
            eid = f"prov:ext-{safe_key}"
            cname = next((n for _, n, _ in variants if n), pid_raw)
            if eid not in entity_type_map:
                sub = f"Proveedor extranjero · {safe_key}"
                meta = {"id_tipo": "EXTRANJERO", "ext_id": safe_key, "en_rupe": False}
                _add_entity(eid, "proveedor", cname, "", f"ext:{safe_key}", None, sub, meta, preferred_slug=f"ext-{safe_key.lower()}")
            _add_alias(eid, cname, "arce", "canonical_name", index_for_match=False)
            prov_entity_map[pid_raw] = eid

    # ------------------------------------------------------------------
    # 4. Resolve compras_adjudicaciones (buyer_id first, then exact alias)
    # ------------------------------------------------------------------
    distinct_buyers = conn.execute(
        """
        SELECT DISTINCT COALESCE(buyer_id_raw, '') AS buyer_id_raw,
                        COALESCE(organismo_raw, '') AS organismo_raw
        FROM compras_adjudicaciones
        """
    ).fetchall()

    buyer_resolved: dict[tuple[str, str], tuple[str | None, str | None]] = {}
    ambig_buyer_logged: set[str] = set()
    for br in distinct_buyers:
        bid = str(br["buyer_id_raw"] or "")
        org_raw = str(br["organismo_raw"] or "")
        org_eid: str | None = None
        ue_eid: str | None = None

        inc_2d, ue_3d = parse_buyer_inciso_ue(bid)
        if inc_2d and inc_2d not in ACCOUNTING_INCISOS:
            if ue_3d and (inc_2d, ue_3d) in ue_key_to_entity:
                ue_eid = ue_key_to_entity[(inc_2d, ue_3d)]
                org_eid = inciso_to_entity.get(inc_2d)
            elif inc_2d in inciso_to_entity:
                org_eid = inciso_to_entity[inc_2d]

        if not org_eid:
            org_eid, ue_eid, cands = _resolve_org_label(org_raw)
            if not org_eid and cands and org_raw not in ambig_buyer_logged:
                ambig_buyer_logged.add(org_raw)
                _add_review(
                    "compras_adjudicaciones",
                    bid or org_raw,
                    org_raw,
                    cands,
                    "Nombre de organismo/UE ambiguo sin código de Inciso en buyer_id_raw",
                )
            elif not org_eid and not cands and org_raw and org_raw not in ambig_buyer_logged:
                ambig_buyer_logged.add(org_raw)
                _add_review(
                    "compras_adjudicaciones",
                    bid or org_raw,
                    org_raw,
                    [],
                    "Organismo/UE de ARCE sin coincidencia exacta en catálogo canónico",
                )

        if org_eid or ue_eid:
            buyer_resolved[(bid, org_raw)] = (org_eid, ue_eid)

    if buyer_resolved:
        all_buyers = conn.execute(
            "SELECT id, COALESCE(buyer_id_raw, ''), COALESCE(organismo_raw, '') FROM compras_adjudicaciones"
        ).fetchall()
        pk_updates = []
        for row_id, bid, org_raw in all_buyers:
            hit = buyer_resolved.get((str(bid), str(org_raw)))
            if hit is not None:
                pk_updates.append((hit[0], hit[1], int(row_id)))
        if pk_updates:
            conn.executemany(
                "UPDATE compras_adjudicaciones SET organismo_entity_id = ?, ue_entity_id = ? WHERE id = ?",
                pk_updates,
            )

    # Link proveedores in compras_adjudicaciones
    if prov_entity_map:
        conn.executemany(
            """
            UPDATE compras_adjudicaciones
            SET proveedor_entity_id = ?
            WHERE proveedor_id_raw = ? AND proveedor_id_tipo IN ('RUT_UY', 'EXTRANJERO')
            """,
            [(eid, pid_raw) for pid_raw, eid in prov_entity_map.items()],
        )

    # ------------------------------------------------------------------
    # 5. Resolve uaip_reservas
    # ------------------------------------------------------------------
    uaip_rows = conn.execute(
        "SELECT id, inciso_raw, organismo_raw, nombre_corto FROM uaip_reservas"
    ).fetchall()
    uaip_updates: list[tuple[str, int]] = []
    for ur in uaip_rows:
        matched_eid: str | None = None
        for cand in (ur["inciso_raw"], ur["nombre_corto"], ur["organismo_raw"]):
            if not cand:
                continue
            oe, ue, _ = _resolve_org_label(str(cand))
            if oe:
                matched_eid = ue or oe
                # Prefer top-level organism if inciso_raw matched directly
                if cand == ur["inciso_raw"]:
                    matched_eid = oe
                break
        if matched_eid:
            uaip_updates.append((matched_eid, int(ur["id"])))
    if uaip_updates:
        conn.executemany("UPDATE uaip_reservas SET organismo_entity_id = ? WHERE id = ?", uaip_updates)

    # ------------------------------------------------------------------
    # 6. Resolve personas (Diputados Legislatura 50) & pedido_autores
    # ------------------------------------------------------------------
    dip_rows = conn.execute(
        "SELECT id, nombre, genero, edad, partido, departamento, hoja_votacion, url_fuente FROM parlamento_diputados ORDER BY id"
    ).fetchall()
    dip_parsed: list[tuple[str, set[str], set[str], set[str]]] = []
    for dr in dip_rows:
        raw_name = str(dr["nombre"] or "").strip()
        if not raw_name:
            continue
        display_name = _format_diputado_display(raw_name)
        partido = _normalize_partido(str(dr["partido"] or ""))
        depto = str(dr["departamento"] or "").strip()
        eid = f"pers:dip-{slugify_uy(raw_name, max_len=70)}"
        # Guarantee uniqueness in case two records normalize identically
        if eid in entity_type_map:
            eid = f"{eid}-{dr['id']}"
        sub_parts = ["Diputado/a · Leg. 50"]
        if partido:
            sub_parts.append(partido)
        if depto:
            sub_parts.append(depto)
        meta = {
            "camara": "Cámara de Representantes",
            "legislatura": "50",
            "diputado_id": int(dr["id"]),
            "nombre_oficial": raw_name,
            "genero": str(dr["genero"] or ""),
            "edad": int(dr["edad"] or 0) if dr["edad"] else None,
            "partido": partido,
            "departamento": depto,
            "hoja_votacion": str(dr["hoja_votacion"] or ""),
            "url_fuente": str(dr["url_fuente"] or ""),
        }
        _add_entity(eid, "persona", display_name, "", f"dip50:{slugify_uy(raw_name, max_len=70)}-{dr['id']}", None, " · ".join(sub_parts), meta, preferred_slug=display_name)
        _add_alias(eid, raw_name, "parlamento_diputados", "official_name", index_for_match=False)
        links_batch.append(
            (
                eid,
                "parlamento_diputados",
                str(dr["id"]),
                "titular_o_suplente",
                "exact_key",
                "Nómina oficial Cámara de Representantes Leg. 50",
                str(dr["url_fuente"] or ""),
                sync_dates.get("parlamento", ""),
            )
        )
        if "," in raw_name:
            ap_str, nm_str = raw_name.split(",", 1)
            ap_toks = set(norm_text(ap_str).split())
            nm_toks = set(norm_text(nm_str).split())
        else:
            toks = norm_text(raw_name).split()
            ap_toks = set(toks[-1:])
            nm_toks = set(toks[:-1])
        all_toks = ap_toks | nm_toks
        dip_parsed.append((eid, ap_toks, nm_toks, all_toks))

    # Split co-authors on '+' and require unique subset match (>=1 surname + >=1 given name)
    ped_rows = conn.execute("SELECT id, organismo, autores, url_fuente FROM parlamento_pedidos").fetchall()
    pa_batch: list[tuple[int, str, str | None, str]] = []
    seen_review_author: set[str] = set()
    pa_total = 0
    pa_matched = 0

    for pr in ped_rows:
        pid = int(pr["id"])
        # Record organism link audit for pedidos
        org_eid, _, _ = _resolve_org_label(str(pr["organismo"] or ""))
        if org_eid:
            links_batch.append(
                (
                    org_eid,
                    "parlamento_pedidos",
                    str(pid),
                    "organismo_destinatario",
                    "verified_rule",
                    "Nombre ministerial exacto",
                    str(pr["url_fuente"] or ""),
                    sync_dates.get("parlamento", ""),
                )
            )
        autores = split_pedido_autores(str(pr["autores"] or ""))
        for aut in autores:
            pa_total += 1
            atoks = set(norm_text(aut).split())
            cands = [
                deid
                for deid, ap_t, nm_t, all_t in dip_parsed
                if len(atoks) >= 2 and atoks.issubset(all_t) and (atoks & ap_t) and (atoks & nm_t)
            ]
            if len(cands) == 1:
                pa_batch.append((pid, aut, cands[0], "verified_rule"))
                pa_matched += 1
            else:
                pa_batch.append((pid, aut, None, ""))
                if aut not in seen_review_author:
                    seen_review_author.add(aut)
                    reason = (
                        f"Coincidencia ambigua ({len(cands)} diputados candidatos)"
                        if len(cands) > 1
                        else "Autor de pedido de informes sin coincidencia única en nómina de Diputados Leg. 50"
                    )
                    _add_review("parlamento_pedidos", str(pid), aut, cands, reason)

    # ------------------------------------------------------------------
    # 6b. Resolve Senadores (Leg. 50, including Presidenta/Vicepresidenta)
    # ------------------------------------------------------------------
    sen_rows = conn.execute(
        "SELECT id, cuerpo, cargo, nombre, lema, sustituciones, url_fuente FROM parlamento_senadores ORDER BY id"
    ).fetchall()
    sen_parsed: list[tuple[str, set[str], set[str], set[str]]] = []
    for sr in sen_rows:
        raw_name = str(sr["nombre"] or "").strip()
        if not raw_name:
            continue
        display_name = _format_diputado_display(raw_name)
        partido = _normalize_partido(str(sr["lema"] or ""))
        cargo_raw = str(sr["cargo"] or "").strip()
        cargo_label = cargo_raw or "Senador/a"
        eid = f"pers:sen-{slugify_uy(raw_name, max_len=70)}"
        if eid in entity_type_map:
            eid = f"{eid}-{sr['id']}"
        sub_parts = [f"{cargo_label} · Senado · Leg. 50" if cargo_raw else f"{cargo_label} · Leg. 50"]
        if partido:
            sub_parts.append(partido)
        meta = {
            "camara": "Cámara de Senadores",
            "legislatura": "50",
            "senador_id": int(sr["id"]),
            "cargo": cargo_raw,
            "nombre_oficial": raw_name,
            "partido": partido,
            "departamento": "Nacional",
            "sustituciones": str(sr["sustituciones"] or ""),
            "url_fuente": str(sr["url_fuente"] or ""),
        }
        pref_slug = slugify_uy(display_name)
        if pref_slug in used_slugs:
            pref_slug = f"{pref_slug}-senado"
        _add_entity(
            eid,
            "persona",
            display_name,
            "",
            f"sen50:{slugify_uy(raw_name, max_len=70)}-{sr['id']}",
            None,
            " · ".join(sub_parts),
            meta,
            preferred_slug=pref_slug,
        )
        _add_alias(eid, raw_name, "parlamento_senadores", "official_name", index_for_match=False)
        links_batch.append(
            (
                eid,
                "parlamento_senadores",
                str(sr["id"]),
                cargo_raw.lower() or "senador",
                "exact_key",
                "Nómina oficial Cámara de Senadores Leg. 50",
                str(sr["url_fuente"] or ""),
                sync_dates.get("parlamento", ""),
            )
        )
        if "," in raw_name:
            ap_str, nm_str = raw_name.split(",", 1)
            ap_toks = set(norm_text(ap_str).split())
            nm_toks = set(norm_text(nm_str).split())
        else:
            toks = norm_text(raw_name).split()
            ap_toks = set(toks[-1:])
            nm_toks = set(toks[:-1])
        sen_parsed.append((eid, ap_toks, nm_toks, ap_toks | nm_toks))

    # ------------------------------------------------------------------
    # 6c. Resolve parlamento_asistencias strictly within matching chamber
    # ------------------------------------------------------------------
    asist_rows = conn.execute(
        "SELECT id, camara, nombre, url_fuente FROM parlamento_asistencias"
    ).fetchall()
    asist_updates: list[tuple[str, str, int]] = []
    asist_total = 0
    asist_matched = 0
    for ar in asist_rows:
        asist_total += 1
        cam = str(ar["camara"] or "")
        pool = sen_parsed if "Senadores" in cam else dip_parsed
        raw_an = str(ar["nombre"] or "").strip()
        if not raw_an:
            continue
        if "," in raw_an:
            a_ap, a_nm = raw_an.split(",", 1)
            a_ap_t = set(norm_text(a_ap).split())
            a_nm_t = set(norm_text(a_nm).split())
        else:
            toks = norm_text(raw_an).split()
            a_ap_t = set(toks[-1:])
            a_nm_t = set(toks[:-1])
        a_all = a_ap_t | a_nm_t
        if not a_ap_t or not a_nm_t:
            continue
        # 1) Exact full name token match within chamber
        exact_hits = [peid for peid, _ap, _nm, all_t in pool if a_all == all_t]
        if len(exact_hits) == 1:
            chosen = exact_hits[0]
        else:
            # 2) Unique subset match requiring >=1 surname and >=1 given name
            sub_hits = [
                peid
                for peid, ap_t, nm_t, all_t in pool
                if a_all.issubset(all_t) and (a_ap_t & ap_t) and (a_nm_t & nm_t)
            ]
            if len(sub_hits) == 1:
                chosen = sub_hits[0]
            else:
                # 3) Reverse subset when legislator record omits second surname/name
                rev_hits = [
                    peid
                    for peid, ap_t, nm_t, all_t in pool
                    if all_t.issubset(a_all) and (ap_t & a_ap_t) and (nm_t & a_nm_t)
                ]
                chosen = rev_hits[0] if len(rev_hits) == 1 else ""
        if chosen:
            asist_updates.append((chosen, "verified_rule", int(ar["id"])))
            asist_matched += 1
    if asist_updates:
        conn.executemany(
            "UPDATE parlamento_asistencias SET persona_entity_id = ?, match_confidence = ? WHERE id = ?",
            asist_updates,
        )

    # ------------------------------------------------------------------
    # 6d. Resolve jutep_declaraciones (NEVER jutep_omisos by name!)
    # ------------------------------------------------------------------
    from ingest import clean_jutep_nombre, extract_organismo_from_jutep_title

    curated_links = _load_curated_person_links()
    jutep_rows = conn.execute(
        """
        SELECT id, nombre, cargo, organismo, anio, tipo_declaracion, titulo_pagina, url_pdf,
               apellidos_pdf, nombres_pdf, metodo_extraccion
        FROM jutep_declaraciones
        """
    ).fetchall()
    jutep_updates: list[tuple[str, str, str, str, str | None, str | None, str, int]] = []
    jutep_org_matched = 0
    jutep_pers_matched = 0
    jutep_text_repaired = 0
    for jr in jutep_rows:
        jid = int(jr["id"])
        j_org_orig = str(jr["organismo"] or "").strip()
        j_tit = str(jr["titulo_pagina"] or "").strip()
        j_cargo_orig = str(jr["cargo"] or "").strip()
        j_cargo = j_cargo_orig
        j_tipo_orig = str(jr["tipo_declaracion"] or "").strip()
        j_tipo = j_tipo_orig
        j_nom_orig = str(jr["nombre"] or "").strip()
        j_nom = clean_jutep_nombre(j_nom_orig) or j_nom_orig
        j_url = str(jr["url_pdf"] or "").strip()
        j_url_low = j_url.lower()
        if "vicepresident" in j_url_low and j_cargo_orig == "Presidente/a":
            j_cargo = "Vicepresidente/a"
        if "complementaria" in j_url_low and j_tipo_orig != "complementaria":
            j_tipo = "complementaria"
        j_anio = jr["anio"]
        j_ap = str(jr["apellidos_pdf"] or "").strip()
        j_nm = str(jr["nombres_pdf"] or "").strip()
        j_met = str(jr["metodo_extraccion"] or "").strip()

        extracted_org = extract_organismo_from_jutep_title(j_tit) if j_tit else ""
        j_org = j_org_orig or extracted_org
        if (j_org != j_org_orig) or (j_nom != j_nom_orig) or (j_cargo != j_cargo_orig) or (j_tipo != j_tipo_orig):
            jutep_text_repaired += 1

        # Resolve organism
        org_eid: str | None = None
        candidates_org: list[str] = []
        if j_org:
            candidates_org.append(j_org)
        if extracted_org and extracted_org != j_org:
            candidates_org.append(extracted_org)
        for cand in candidates_org:
            if not cand:
                continue
            cand_n = norm_text(cand)
            if any(k in cand_n for k in ("senadores", "representantes", "diputados", "poder legislativo", "parlamento")):
                if "org:poder-legislativo" in entity_type_map:
                    org_eid = "org:poder-legislativo"
                    break
            oe, ue, _ = _resolve_org_label(cand)
            if oe:
                org_eid = ue or oe
                break
        if org_eid:
            jutep_org_matched += 1

        # Determine if legislative declaration (eligible for legislator linking)
        leg_blob = norm_text(f"{j_cargo} {j_org} {j_tit}")
        is_sen = "senador" in leg_blob or "senadores" in leg_blob
        is_dip = "diputad" in leg_blob or "representante" in leg_blob
        compatible_period = (j_anio is None) or (int(j_anio) >= 2025)

        pers_eid: str | None = None
        match_conf = ""

        # Priority 1: curated manual override
        cur_item = curated_links.get(j_url)
        if cur_item and cur_item["persona_entity_id"] in entity_type_map:
            pers_eid = cur_item["persona_entity_id"]
            match_conf = "curated_manual"
            links_batch.append(
                (
                    pers_eid,
                    "jutep_declaraciones",
                    str(jid),
                    "declaracion_jurada",
                    "curated_manual",
                    cur_item["reason"],
                    j_url,
                    sync_dates.get("jutep", ""),
                )
            )
        # Priority 2: strict digital PDF header match inside exact chamber & period
        elif (is_sen or is_dip) and compatible_period:
            if j_met == "pypdf_digital" and j_ap and j_nm:
                pdf_ap = set(norm_text(j_ap).split())
                pdf_nm = set(norm_text(j_nm).split())
                pool = sen_parsed if (is_sen and not is_dip) else dip_parsed if (is_dip and not is_sen) else []
                if pool and pdf_ap and pdf_nm:
                    # Prefer exact surname + >=1 given name match uniquely
                    cands = [
                        peid
                        for peid, ap_t, nm_t, _all_t in pool
                        if ap_t and nm_t and (ap_t.issubset(pdf_ap) or pdf_ap.issubset(ap_t)) and (ap_t & pdf_ap) and (nm_t & pdf_nm)
                    ]
                    if len(cands) == 1:
                        pers_eid = cands[0]
                        match_conf = "verified_rule"
                        links_batch.append(
                            (
                                pers_eid,
                                "jutep_declaraciones",
                                str(jid),
                                "declaracion_jurada",
                                "verified_rule",
                                f"Coincidencia única PDF digital ({j_ap}, {j_nm}) + cámara + período",
                                j_url,
                                sync_dates.get("jutep", ""),
                            )
                        )
                    else:
                        _add_review(
                            "jutep_declaraciones",
                            str(jid),
                            f"{j_ap}, {j_nm} ({j_nom})",
                            cands,
                            "PDF digital legislativo sin coincidencia única en nómina de la cámara"
                            if not cands
                            else f"Coincidencia ambigua ({len(cands)} legisladores candidatos)",
                        )
            else:
                # Scanned or surname-only legislative PDF -> review queue, NEVER auto-link
                _add_review(
                    "jutep_declaraciones",
                    str(jid),
                    f"{j_nom} ({j_org or j_tit[:60]})",
                    [],
                    "PDF escaneado o sin nombre/apellido digital verificable en página 1",
                )

        if pers_eid:
            jutep_pers_matched += 1
        if org_eid or pers_eid or j_org != j_org_orig or j_nom != j_nom_orig or j_cargo != j_cargo_orig or j_tipo != j_tipo_orig:
            jutep_updates.append((j_nom, j_cargo, j_tipo, j_org, org_eid, pers_eid, match_conf, jid))

    if jutep_updates:
        conn.executemany(
            """
            UPDATE jutep_declaraciones
            SET nombre = ?, cargo = ?, tipo_declaracion = ?, organismo = ?, organismo_entity_id = ?, persona_entity_id = ?, match_confidence = ?
            WHERE id = ?
            """,
            jutep_updates,
        )
    if jutep_text_repaired:
        conn.commit()
        rebuild_jutep_fts(conn)

    # ------------------------------------------------------------------
    # 7. Resolve presupuesto_ejecucion (RC2025) by (inciso_2d, ue_3d)
    # ------------------------------------------------------------------
    ejec_rows = conn.execute(
        "SELECT DISTINCT inciso_cod, ue_cod FROM presupuesto_ejecucion"
    ).fetchall()
    ejec_updates: list[tuple[str | None, str | None, str, str]] = []
    for er in ejec_rows:
        inc_2d = _pad_inciso(str(er["inciso_cod"] or ""))
        ue_3d = _pad_ue(str(er["ue_cod"] or ""))
        if not inc_2d or inc_2d in ACCOUNTING_INCISOS:
            continue
        if inc_2d == "01" and "org:poder-legislativo" in entity_type_map:
            org_eid = "org:poder-legislativo"
            ue_eid = ue_key_to_entity.get((inc_2d, ue_3d))
        else:
            org_eid = inciso_to_entity.get(inc_2d)
            ue_eid = ue_key_to_entity.get((inc_2d, ue_3d))
        if org_eid or ue_eid:
            ejec_updates.append((org_eid, ue_eid, str(er["inciso_cod"] or ""), str(er["ue_cod"] or "")))
    if ejec_updates:
        conn.executemany(
            "UPDATE presupuesto_ejecucion SET organismo_entity_id = ?, ue_entity_id = ? WHERE inciso_cod = ? AND ue_cod = ?",
            ejec_updates,
        )
    conn.commit()

    # Apply official BCU FX conversions to non-anomalous compras_adjudicaciones
    from ingest import apply_bcu_fx_to_adjudicaciones

    apply_bcu_fx_to_adjudicaciones(conn)

    # Flush all batches
    conn.executemany(
        """
        INSERT INTO entities(
            entity_id, entity_type, slug, canonical_name, short_name,
            canonical_key, parent_entity_id, subtitle, metadata_json, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        entities_batch,
    )
    conn.executemany(
        """
        INSERT OR IGNORE INTO entity_aliases(entity_id, alias_raw, alias_norm, source, match_rule)
        VALUES (?, ?, ?, ?, ?)
        """,
        aliases_batch,
    )
    conn.executemany(
        """
        INSERT INTO entity_source_links(
            entity_id, source_table, source_row_id, role, confidence, match_reason, source_url, source_updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        links_batch,
    )
    conn.executemany(
        """
        INSERT INTO entity_match_review(source_table, source_row_id, raw_label, candidate_entity_ids, reason, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        reviews_batch,
    )
    conn.executemany(
        """
        INSERT OR IGNORE INTO pedido_autores(pedido_id, autor_raw, persona_entity_id, confidence)
        VALUES (?, ?, ?, ?)
        """,
        pa_batch,
    )
    conn.commit()

    rebuild_entity_search_fts(conn)

    # Compute coverage metrics
    by_type = dict(Counter(entity_type_map.values()))
    tot_cadj = conn.execute("SELECT COUNT(*) FROM compras_adjudicaciones").fetchone()[0]
    org_cadj = conn.execute("SELECT COUNT(*) FROM compras_adjudicaciones WHERE organismo_entity_id IS NOT NULL").fetchone()[0]
    prov_cadj = conn.execute("SELECT COUNT(*) FROM compras_adjudicaciones WHERE proveedor_entity_id IS NOT NULL").fetchone()[0]
    pct_org = round((org_cadj / tot_cadj) * 100.0, 1) if tot_cadj else 0.0
    pct_prov = round((prov_cadj / tot_cadj) * 100.0, 1) if tot_cadj else 0.0
    pct_aut = round((pa_matched / pa_total) * 100.0, 1) if pa_total else 0.0
    pct_asist = round((asist_matched / asist_total) * 100.0, 1) if asist_total else 0.0
    ejec_matched = conn.execute("SELECT COUNT(*) FROM presupuesto_ejecucion WHERE organismo_entity_id IS NOT NULL").fetchone()[0]
    fx_elig = conn.execute("SELECT COUNT(*) FROM compras_adjudicaciones WHERE is_amount_anomaly = 0 AND COALESCE(monto, 0) > 0").fetchone()[0]
    fx_done = conn.execute("SELECT COUNT(*) FROM compras_adjudicaciones WHERE is_amount_anomaly = 0 AND COALESCE(monto, 0) > 0 AND monto_uyu_bcu IS NOT NULL").fetchone()[0]
    pct_fx = round((fx_done / fx_elig) * 100.0, 1) if fx_elig else 0.0

    detail = (
        f"org={by_type.get('organismo', 0)}, ue={by_type.get('ue', 0)}, "
        f"prov={by_type.get('proveedor', 0)}, pers={by_type.get('persona', 0)} | "
        f"ARCE org={pct_org}% prov={pct_prov}% fx={pct_fx}% | ejec={ejec_matched} | "
        f"pedidos_autores={pct_aut}% | asist={pct_asist}% | "
        f"jutep_org={jutep_org_matched} jutep_pers={jutep_pers_matched} | review={len(reviews_batch)}"
    )
    total_entities = len(entities_batch)
    conn.execute(
        """
        INSERT INTO sync_metadata(
            source, tier, interval_hours, last_attempt_at, last_success_at,
            status, rows_before, rows_after, duration_ms, detail
        ) VALUES ('entity_resolver', 'derived', 24.0, ?, ?, 'ok', 0, ?, 0, ?)
        ON CONFLICT(source) DO UPDATE SET
            last_attempt_at=excluded.last_attempt_at,
            last_success_at=excluded.last_success_at,
            status='ok',
            rows_after=excluded.rows_after,
            detail=excluded.detail
        """,
        (now_iso, now_iso, total_entities, detail),
    )
    conn.commit()

    return {
        "entities_total": total_entities,
        "entities_by_type": by_type,
        "compras_total": tot_cadj,
        "compras_org_matched": org_cadj,
        "compras_org_matched_pct": pct_org,
        "compras_prov_matched": prov_cadj,
        "compras_prov_matched_pct": pct_prov,
        "pedidos_autores_total": pa_total,
        "pedidos_autores_matched": pa_matched,
        "pedidos_autores_matched_pct": pct_aut,
        "asistencias_total": asist_total,
        "asistencias_matched": asist_matched,
        "asistencias_matched_pct": pct_asist,
        "jutep_org_matched": jutep_org_matched,
        "jutep_pers_matched": jutep_pers_matched,
        "ejec_matched": int(ejec_matched),
        "fx_covered_pct": pct_fx,
        "review_queue_count": len(reviews_batch),
        "detail": detail,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Motor de resolución de entidades de Uruguay Claro")
    parser.add_argument("--db", default=str(DB_PATH), help="Ruta a la base SQLite")
    args = parser.parse_args()
    conn = get_conn(readonly=False, db_path=Path(args.db))
    try:
        stats = resolve_entities(conn)
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
