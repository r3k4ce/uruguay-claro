"""ARCE OCDS procurement ingestion pipeline (multi-year awards + legacy snapshot)."""

from __future__ import annotations

import gzip
import json
import os
import re
import sqlite3
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import cast

from uruguay_claro_backend.core.db import rebuild_compras_fts
from uruguay_claro_backend.core.entity_ids import classify_provider_id, detect_amount_anomaly
from uruguay_claro_backend.hub.resolver.adjudicaciones import apply_bcu_fx_to_adjudicaciones
from uruguay_claro_backend.pipelines.ingest.http_utils import BROWSER_UA

_FALLBACK_URL = "https://data.open-contracting.org/es/publication/43"
_OCID_ID_RE = re.compile(r"ocds-yfs5dr-i?(\d+)")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_YEAR_RE = re.compile(r"(20\d{2})")
_WS_RE = re.compile(r"\s+")
_MIN_GZ_BYTES = 500_000
_BATCH_SIZE = 2000
_UY_TZ = timezone(timedelta(hours=-3))

_CURR_NORM: dict[str, str] = {
    "$": "UYU",
    "$U": "UYU",
    "UYU": "UYU",
    "USD": "USD",
    "U$S": "USD",
    "US$": "USD",
    "EUR": "EUR",
    "UI": "UI",
    "UR": "UR",
}
_FX_RANK_EST: dict[str, float] = {
    "UYU": 1.0,
    "USD": 40.0,
    "EUR": 44.0,
    "UI": 6.2,
    "UR": 1800.0,
}

LegacyCompraRow = tuple[
    str, int, str, str, str, str, str, str, str, str, str, float, str, float, str
]
AdjudicacionRow = tuple[
    str,
    int,
    int,
    str,
    str,
    str,
    str,
    str,
    str,
    str,
    str,
    str,
    str,
    str,
    str,
    str,
    str,
    float,
    str,
    int,
    str,
    str,
]


@dataclass(frozen=True)
class _ReleaseHeader:
    ocid: str
    buyer_id_raw: str
    org: str
    uc: str
    tipo_compra: str
    metodo: str
    titulo: str
    rel_fecha: str
    default_url: str
    has_match_id: bool
    party_suppliers: dict[str, str]
    all_party_suppliers: list[tuple[str, str]]


def _as_dict(val: object) -> dict[str, object]:
    return cast("dict[str, object]", val) if isinstance(val, dict) else {}


def _as_dict_list(val: object) -> list[dict[str, object]]:
    if not isinstance(val, list):
        return []
    return [cast("dict[str, object]", x) for x in cast("list[object]", val) if isinstance(x, dict)]


def _safe_num(val: object) -> float:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    try:
        return float(str(val or 0.0))
    except ValueError:
        return 0.0


def _norm_cur(raw: object) -> str:
    cur = str(raw or "UYU").strip().upper() or "UYU"
    return _CURR_NORM.get(cur, cur)


def _extract_release_header(rel: dict[str, object]) -> _ReleaseHeader | None:
    ocid = str(rel.get("ocid") or "").strip()
    if not ocid:
        return None
    buyer = _as_dict(rel.get("buyer"))
    buyer_id_raw = str(buyer.get("id") or "").strip()[:80]
    org = str(buyer.get("name") or "").strip()[:180]
    uc = ""
    uc_id_raw = ""
    party_suppliers: dict[str, str] = {}
    all_party_suppliers: list[tuple[str, str]] = []
    for pt in _as_dict_list(rel.get("parties")):
        roles = pt.get("roles")
        role_list = [str(r) for r in cast("list[object]", roles)] if isinstance(roles, list) else []
        pname = str(pt.get("name") or "").strip()
        pid = str(pt.get("id") or "").strip()
        if "procuringEntity" in role_list and not uc:
            uc = pname[:160]
            uc_id_raw = pid[:80]
        if "supplier" in role_list and pname:
            if pid:
                party_suppliers[pid] = pname
            all_party_suppliers.append((pid, pname))

    tender = _as_dict(rel.get("tender"))
    tipo_compra = str(
        tender.get("procurementMethodDetails")
        or tender.get("procurementMethod")
        or "Adjudicación ARCE"
    ).strip()[:80]
    t_title = str(tender.get("title") or "").strip()
    t_desc = _WS_RE.sub(" ", str(tender.get("description") or "")).strip()
    titulo = (
        f"{t_title} - {t_desc}".strip(" -")
        if (t_title and t_desc and t_desc not in t_title)
        else (t_desc or t_title)
    )
    m_id = _OCID_ID_RE.search(ocid)
    default_url = (
        f"https://www.comprasestatales.gub.uy/consultas/detalle/mostrar-llamado/1/id/{m_id.group(1)}"
        if m_id
        else _FALLBACK_URL
    )
    return _ReleaseHeader(
        ocid=ocid,
        buyer_id_raw=buyer_id_raw or uc_id_raw,
        org=org or uc[:180],
        uc=uc,
        tipo_compra=tipo_compra,
        metodo=str(tender.get("procurementMethod") or "").strip()[:40],
        titulo=titulo,
        rel_fecha=str(rel.get("date") or "")[:10],
        default_url=default_url,
        has_match_id=bool(m_id),
        party_suppliers=party_suppliers,
        all_party_suppliers=all_party_suppliers,
    )


def _resolve_award_suppliers(
    aw: dict[str, object],
    hdr: _ReleaseHeader,
) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for sp in _as_dict_list(aw.get("suppliers")):
        sname = str(sp.get("name") or "").strip()
        sid = str(sp.get("id") or "").strip()
        if (sname or sid) and (sid, sname) not in seen:
            seen.add((sid, sname))
            out.append((sid, sname))
    if not out:
        aw_id = str(aw.get("id") or "").strip()
        if aw_id and aw_id in hdr.party_suppliers:
            out.append((aw_id, hdr.party_suppliers[aw_id]))
    if not out and len(hdr.all_party_suppliers) == 1:
        out.append(hdr.all_party_suppliers[0])
    return out or [("", "")]


def _award_date_and_year(
    aw: dict[str, object], rel_fecha: str, active_year: int
) -> tuple[str, int]:
    year_start = f"{active_year}-01-01"
    aw_date = str(aw.get("date") or "")[:10]
    aw_fecha = (
        aw_date
        if _ISO_DATE_RE.match(aw_date)
        else (rel_fecha if _ISO_DATE_RE.match(rel_fecha) else year_start)
    )
    aw_anio = int(aw_fecha[:4])
    if aw_anio < 2015 or aw_anio > 2030:
        return (f"{active_year}{aw_fecha[4:]}" if len(aw_fecha) == 10 else year_start), active_year
    return aw_fecha, aw_anio


def _award_currency_entries(
    aw: dict[str, object],
    leg_totals: dict[str, float],
) -> tuple[list[tuple[str, float, str, float | None, float | None]], str]:
    aw_items: dict[str, float] = {}
    first_desc = ""
    for it in _as_dict_list(aw.get("items")):
        if not first_desc:
            cls = _as_dict(it.get("classification"))
            first_desc = str(cls.get("description") or it.get("description") or "").strip()
        qty = _safe_num(it.get("quantity"))
        uv = _as_dict(_as_dict(it.get("unit")).get("value"))
        amt = _safe_num(uv.get("amount"))
        cur = _norm_cur(uv.get("currency"))
        if amt > 0 and qty > 0:
            aw_items[cur] = aw_items.get(cur, 0.0) + (amt * qty)
            leg_totals[cur] = leg_totals.get(cur, 0.0) + (amt * qty)

    aw_val = _as_dict(aw.get("value"))
    val_amt = _safe_num(aw_val.get("amount"))
    val_cur = _norm_cur(aw_val.get("currency"))
    if not aw_items and val_amt > 0:
        leg_totals[val_cur] = leg_totals.get(val_cur, 0.0) + val_amt

    if val_amt > 0 and (not aw_items or (len(aw_items) == 1 and val_cur in aw_items)):
        return [(val_cur, val_amt, "award_value", val_amt, aw_items.get(val_cur))], first_desc
    if aw_items:
        return [
            (cur, tot, "items_sum", val_amt if (val_amt > 0 and val_cur == cur) else None, tot)
            for cur, tot in aw_items.items()
        ], first_desc
    return [("UYU", 0.0, "none", None, None)], first_desc


def _build_adjudicacion_rows(
    hdr: _ReleaseHeader,
    aw_idx: int,
    aw: dict[str, object],
    active_year: int,
    leg_totals: dict[str, float],
) -> tuple[list[AdjudicacionRow], str, str, list[tuple[str, str]], str]:
    aw_fecha, aw_anio = _award_date_and_year(aw, hdr.rel_fecha, active_year)
    doc_url = next(
        (
            str(d.get("url") or "").strip().replace("http://", "https://", 1)
            for d in _as_dict_list(aw.get("documents"))
            if "comprasestatales.gub.uy" in str(d.get("url") or "")
        ),
        "",
    )
    url_oficial = hdr.default_url if hdr.has_match_id else (doc_url or _FALLBACK_URL)
    cur_entries, first_desc = _award_currency_entries(aw, leg_totals)
    aw_sups = _resolve_award_suppliers(aw, hdr)
    shared = len(aw_sups) > 1
    rows: list[AdjudicacionRow] = []
    for sid_raw, sname in aw_sups:
        info = classify_provider_id(sid_raw)
        clean_id = (
            info["id_masked"]
            if info["id_tipo"] == "CI_UY"
            else (info["rut_12"] or info["id_clean"])
        )
        for cur, amt, m_src, av_ref, it_ref in cur_entries:
            if shared:
                eff_amt, eff_src, flagged, reason = 0.0, "shared_award_unsplit", False, ""
            else:
                eff_amt = round(amt, 2)
                eff_src = m_src
                flagged, reason = detect_amount_anomaly(
                    hdr.tipo_compra, cur, eff_amt, award_value=av_ref, items_sum=it_ref
                )
            rows.append(
                (
                    hdr.ocid,
                    aw_idx,
                    aw_anio,
                    aw_fecha,
                    hdr.buyer_id_raw,
                    hdr.org,
                    hdr.uc,
                    hdr.tipo_compra,
                    hdr.metodo,
                    "adjudicada",
                    (hdr.titulo or first_desc)[:260],
                    sname[:180],
                    clean_id[:40],
                    info["id_tipo"],
                    info["id_masked"][:40],
                    info["ci_hash"],
                    cur,
                    eff_amt,
                    eff_src,
                    1 if flagged else 0,
                    reason[:240],
                    url_oficial,
                )
            )
    return rows, aw_fecha, first_desc, aw_sups, doc_url


def parse_arce_ocds_release(
    rel: dict[str, object],
    active_year: int,
    vigente_cutoff: str,
) -> tuple[LegacyCompraRow | None, list[AdjudicacionRow]]:
    """Parse one ARCE OCDS compiled release into legacy + normalized award rows."""
    hdr = _extract_release_header(rel)
    if hdr is None:
        return None, []
    awards = _as_dict_list(rel.get("awards"))
    if not awards:
        tender = _as_dict(rel.get("tender"))
        t_status = str(tender.get("status") or "").strip().lower()
        if not (hdr.rel_fecha >= vigente_cutoff and t_status == "active"):
            return None, []
        moneda = _norm_cur(_as_dict(tender.get("value")).get("currency"))
        return (
            hdr.ocid,
            int(hdr.rel_fecha[:4]),
            hdr.rel_fecha,
            hdr.org,
            hdr.uc,
            hdr.tipo_compra,
            hdr.metodo,
            "vigente",
            hdr.titulo[:260],
            "",
            "",
            0.0,
            moneda,
            0.0,
            hdr.default_url,
        ), []

    adj_rows: list[AdjudicacionRow] = []
    leg_totals: dict[str, float] = {}
    leg_suppliers: list[str] = []
    leg_ruts: list[str] = []
    best_date = ""
    first_desc = ""
    doc_url = ""
    for aw_idx, aw in enumerate(awards):
        rows, aw_fecha, desc, sups, d_url = _build_adjudicacion_rows(
            hdr, aw_idx, aw, active_year, leg_totals
        )
        adj_rows.extend(rows)
        best_date = max(best_date, aw_fecha)
        first_desc = first_desc or desc
        doc_url = doc_url or d_url
        for sid_raw, sname in sups:
            if sname and sname not in leg_suppliers:
                leg_suppliers.append(sname)
            info = classify_provider_id(sid_raw)
            disp = (
                info["id_masked"]
                if info["id_tipo"] == "CI_UY"
                else (info["rut_12"] or info["id_clean"])
            )
            if disp and disp not in leg_ruts:
                leg_ruts.append(disp)

    fecha = best_date or hdr.rel_fecha or f"{active_year}-01-01"
    anio = int(fecha[:4]) if _ISO_DATE_RE.match(fecha) else active_year
    if leg_totals:
        moneda, monto = max(leg_totals.items(), key=lambda kv: kv[1] * _FX_RANK_EST.get(kv[0], 1.0))
        monto_est = monto * _FX_RANK_EST.get(moneda, 1.0)
    else:
        moneda, monto, monto_est = "UYU", 0.0, 0.0
    prov_str = (
        f"{leg_suppliers[0]} (y {len(leg_suppliers) - 1} más)"
        if len(leg_suppliers) > 1
        else (leg_suppliers[0] if leg_suppliers else "")
    )[:180]
    url_oficial = hdr.default_url if hdr.has_match_id else (doc_url or _FALLBACK_URL)
    return (
        hdr.ocid,
        anio,
        fecha,
        hdr.org,
        hdr.uc,
        hdr.tipo_compra,
        hdr.metodo,
        "adjudicada",
        (hdr.titulo or first_desc)[:260],
        prov_str,
        leg_ruts[0][:40] if leg_ruts else "",
        round(monto, 2),
        moneda,
        round(monto_est, 2),
        url_oficial,
    ), adj_rows


def _flush_arce_batches(
    conn: sqlite3.Connection,
    leg_batch: list[LegacyCompraRow],
    adj_batch: list[AdjudicacionRow],
) -> tuple[int, int]:
    t_ins = 0
    t_adj = 0
    if leg_batch:
        conn.executemany(
            """
            INSERT OR IGNORE INTO compras_estatales(
                ocid, anio, fecha, organismo, unidad_compradora, tipo_compra,
                metodo, estado, titulo, proveedor, rut_proveedor,
                monto, moneda, monto_uyu_est, url_oficial
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            leg_batch,
        )
        t_ins = len(leg_batch)
        leg_batch.clear()
    if adj_batch:
        conn.executemany(
            """
            INSERT INTO compras_adjudicaciones(
                ocid, award_idx, anio, fecha, buyer_id_raw, organismo_raw, uc_raw,
                tipo_compra, metodo, estado, titulo,
                proveedor_nombre_raw, proveedor_id_raw, proveedor_id_tipo,
                proveedor_id_masked, proveedor_ci_hash,
                moneda, monto, monto_source, is_amount_anomaly, anomaly_reason, url_oficial
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            adj_batch,
        )
        t_adj = len(adj_batch)
        adj_batch.clear()
    return t_ins, t_adj


@dataclass(frozen=True)
class _StreamConfig:
    active_year: int
    write_legacy: bool
    vigente_cutoff: str


def _stream_arce_gz(
    conn: sqlite3.Connection,
    path: Path,
    cfg: _StreamConfig,
    seen_ocids: set[str],
) -> int:
    total_ins = 0
    leg_batch: list[LegacyCompraRow] = []
    adj_batch: list[AdjudicacionRow] = []
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as gz_f:
        for raw_line in gz_f:
            line = raw_line.strip()
            if not line:
                continue
            try:
                rel_obj = cast("object", json.loads(line))
            except json.JSONDecodeError:
                continue
            if not isinstance(rel_obj, dict):
                continue
            rel = cast("dict[str, object]", rel_obj)
            ocid = str(rel.get("ocid") or "").strip()
            if not ocid or ocid in seen_ocids:
                continue
            seen_ocids.add(ocid)
            leg, adjs = parse_arce_ocds_release(rel, cfg.active_year, cfg.vigente_cutoff)
            if cfg.write_legacy and leg is not None:
                leg_batch.append(leg)
            adj_batch.extend(adjs)
            if len(leg_batch) >= _BATCH_SIZE or len(adj_batch) >= _BATCH_SIZE:
                ins, _ = _flush_arce_batches(conn, leg_batch, adj_batch)
                total_ins += ins
    ins, _ = _flush_arce_batches(conn, leg_batch, adj_batch)
    conn.commit()
    return total_ins + ins


def _download_arce_streams(target_years: tuple[int, ...]) -> list[tuple[int, Path]]:
    downloaded: list[tuple[int, Path]] = []
    last_err: Exception | None = None
    for yr in target_years:
        url_gz = f"https://data.open-contracting.org/en/publication/43/download?name={yr}.jsonl.gz"
        tmp_path = Path(tempfile.gettempdir()) / f"arce-{yr}.jsonl.gz"
        try:
            req = urllib.request.Request(url_gz, headers={"User-Agent": BROWSER_UA})
            with urllib.request.urlopen(req, timeout=180.0) as resp, tmp_path.open("wb") as fh:
                while chunk := resp.read(1024 * 1024):
                    fh.write(chunk)
            if tmp_path.stat().st_size >= _MIN_GZ_BYTES:
                downloaded.append((yr, tmp_path))
            else:
                tmp_path.unlink(missing_ok=True)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            tmp_path.unlink(missing_ok=True)
    if not downloaded:
        raise RuntimeError(f"No se pudo descargar ningún flujo ARCE {target_years}: {last_err}")
    return downloaded


def ingest_compras_estatales(
    conn: sqlite3.Connection,
    *,
    gz_path: str | None = None,
    years: tuple[int, ...] | None = None,
) -> int:
    """Ingest ARCE OCDS releases into ``compras_estatales`` and ``compras_adjudicaciones``."""
    uy_now = datetime.now(_UY_TZ)
    vigente_cutoff = (uy_now - timedelta(days=90)).strftime("%Y-%m-%d")

    if gz_path and Path(gz_path).exists():
        path_obj = Path(gz_path)
        m_y = _YEAR_RE.search(path_obj.name)
        active_year = int(m_y.group(1)) if m_y else uy_now.year
        conn.execute("DELETE FROM compras_estatales;")
        conn.execute("DELETE FROM compras_adjudicaciones;")
        conn.commit()
        total = _stream_arce_gz(
            conn,
            path_obj,
            _StreamConfig(active_year, True, vigente_cutoff),
            set(),
        )
        if total == 0:
            raise RuntimeError("El flujo ARCE local no devolvió registros válidos.")
        rebuild_compras_fts(conn)
        apply_bcu_fx_to_adjudicaciones(conn)
        return total

    target_years = years or (uy_now.year, uy_now.year - 1, uy_now.year - 2)
    downloaded = _download_arce_streams(target_years)
    conn.execute("DELETE FROM compras_estatales;")
    conn.execute("DELETE FROM compras_adjudicaciones;")
    conn.commit()
    seen_ocids: set[str] = set()
    legacy_year = max(yr for yr, _ in downloaded)
    total_inserted = 0
    try:
        for yr, p in sorted(downloaded, key=lambda x: -x[0]):
            total_inserted += _stream_arce_gz(
                conn,
                p,
                _StreamConfig(yr, yr == legacy_year, vigente_cutoff),
                seen_ocids,
            )
    finally:
        for _yr, p in downloaded:
            if os.path.exists(p):
                p.unlink(missing_ok=True)

    if total_inserted == 0:
        raise RuntimeError("El flujo ARCE descargado no devolvió registros válidos.")
    rebuild_compras_fts(conn)
    apply_bcu_fx_to_adjudicaciones(conn)
    return total_inserted
