"""Zero-downtime, fault-isolated atomic SQLite updater with optional GCS sync."""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TextIO, cast

from uruguay_claro_backend.config import get_db_path
from uruguay_claro_backend.core.db import get_conn, get_sync_metadata, init_db
from uruguay_claro_backend.hub.resolver import resolve_entities
from uruguay_claro_backend.pipelines.ingest import (
    ingest_budget_gastos,
    ingest_budget_recursos,
    ingest_ckan_transparencia,
    ingest_compras_estatales,
    ingest_curated_impo,
    ingest_fx_oficial_bcu,
    ingest_jutep,
    ingest_parlamento,
    ingest_presupuesto_ejecucion,
    ingest_puestos_trabajo,
    ingest_rupe,
    ingest_salud_msp,
    ingest_tramites_estado,
    ingest_uaip_reservas,
)

SourceFn = Callable[[sqlite3.Connection], object]


@dataclass(frozen=True)
class SyncSourceSpec:
    """Configuration for a single managed data source."""

    tier: str
    interval_hours: float
    table: str
    min_ratio: float
    label: str
    cadencia: str
    fn: SourceFn


def _run_presupuesto(conn: sqlite3.Connection) -> dict[str, int]:
    return {
        "gastos": ingest_budget_gastos(conn),
        "recursos": ingest_budget_recursos(conn),
        "puestos": ingest_puestos_trabajo(conn),
    }


SYNC_SOURCES: OrderedDict[str, SyncSourceSpec] = OrderedDict(
    [
        (
            "compras",
            SyncSourceSpec(
                "daily",
                24.0,
                "compras_estatales",
                0.50,
                "Compras Estatales (ARCE)",
                "Diaria",
                ingest_compras_estatales,
            ),
        ),
        (
            "jutep",
            SyncSourceSpec(
                "daily",
                24.0,
                "jutep_declaraciones",
                0.50,
                "Declaraciones juradas (JUTEP)",
                "Diaria",
                ingest_jutep,
            ),
        ),
        (
            "parlamento",
            SyncSourceSpec(
                "daily",
                24.0,
                "parlamento_pedidos",
                0.50,
                "Parlamento (actividad y nóminas)",
                "Diaria",
                ingest_parlamento,
            ),
        ),
        (
            "tramites",
            SyncSourceSpec(
                "weekly",
                168.0,
                "tramites_estado",
                0.70,
                "Trámites del Estado (gub.uy)",
                "Semanal",
                ingest_tramites_estado,
            ),
        ),
        (
            "catalogo",
            SyncSourceSpec(
                "weekly",
                168.0,
                "datasets_catalogo",
                0.70,
                "Catálogo de Datos Abiertos",
                "Semanal",
                ingest_ckan_transparencia,
            ),
        ),
        (
            "rupe",
            SyncSourceSpec(
                "weekly",
                168.0,
                "rupe_proveedores",
                0.70,
                "Proveedores del Estado (RUPE)",
                "Semanal",
                ingest_rupe,
            ),
        ),
        (
            "uaip",
            SyncSourceSpec(
                "weekly",
                168.0,
                "uaip_reservas",
                0.60,
                "Información Reservada (UAIP)",
                "Semanal",
                ingest_uaip_reservas,
            ),
        ),
        (
            "impo",
            SyncSourceSpec(
                "weekly",
                168.0,
                "articulos",
                0.85,
                "Leyes y Códigos (IMPO)",
                "Semanal",
                ingest_curated_impo,
            ),
        ),
        (
            "salud",
            SyncSourceSpec(
                "monthly",
                720.0,
                "salud_indicadores",
                0.60,
                "Salud - Mutualistas y ASSE (MSP)",
                "Mensual",
                ingest_salud_msp,
            ),
        ),
        (
            "presupuesto",
            SyncSourceSpec(
                "monthly",
                720.0,
                "presupuesto_gastos",
                0.80,
                "Presupuesto Nacional y Puestos",
                "Mensual",
                _run_presupuesto,
            ),
        ),
        (
            "fx_bcu",
            SyncSourceSpec(
                "daily",
                24.0,
                "fx_oficial_bcu",
                0.50,
                "Cotizaciones oficiales BCU (USD/EUR/UI/UR)",
                "Diaria",
                ingest_fx_oficial_bcu,
            ),
        ),
        (
            "ejecucion",
            SyncSourceSpec(
                "monthly",
                720.0,
                "presupuesto_ejecucion",
                0.70,
                "Presupuesto Ejecutado (MEF RC2025)",
                "Mensual",
                ingest_presupuesto_ejecucion,
            ),
        ),
    ]
)


def _sync_lock_path() -> Path:
    default = str(Path(tempfile.gettempdir()) / "uruguay_claro_sync.lock")
    return Path(os.environ.get("URUGUAY_CLARO_SYNC_LOCK", default))


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso(raw: object) -> datetime | None:
    if not raw:
        return None
    s = str(raw).strip().removesuffix("Z")
    if "T" in s and "+" not in s[10:] and "-" not in s[10:]:
        s = f"{s}+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _count_table(conn: sqlite3.Connection, table: str) -> int:
    try:
        row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(cast("int", row[0])) if row else 0


def _cleanup_sidecars(path: Path) -> None:
    for suffix in ("-wal", "-shm", "-journal"):
        side = path.with_name(f"{path.name}{suffix}")
        with contextlib.suppress(OSError):
            side.unlink(missing_ok=True)


def _copy_sqlite_consistent(src: Path, dst: Path) -> None:
    _cleanup_sidecars(dst)
    dst.unlink(missing_ok=True)
    src_conn = sqlite3.connect(f"file:{src}?mode=ro&immutable=1", uri=True, timeout=30.0)
    try:
        dst_conn = sqlite3.connect(str(dst), timeout=30.0)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    except sqlite3.Error:
        shutil.copy2(src, dst)
    finally:
        src_conn.close()


def _finalize_and_swap(staging_path: Path, target_path: Path) -> None:
    conn = sqlite3.connect(str(staging_path), timeout=30.0)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        conn.execute("VACUUM;")
        chk = conn.execute("PRAGMA quick_check;").fetchone()
        if not chk or str(chk[0]).lower() != "ok":
            raise RuntimeError(f"PRAGMA quick_check failed: {chk[0] if chk else 'none'}")
    finally:
        conn.close()
    _cleanup_sidecars(staging_path)
    with contextlib.suppress(OSError):
        staging_path.chmod(0o644)
    os.replace(staging_path, target_path)
    _cleanup_sidecars(target_path)


@dataclass(frozen=True)
class _MetaRecord:
    source: str
    tier: str
    interval_hours: float
    last_attempt_at: str
    last_success_at: str | None
    status: str
    rows_before: int
    rows_after: int
    duration_ms: int
    detail: str = ""


def _upsert_metadata(conn: sqlite3.Connection, rec: _MetaRecord) -> None:
    conn.execute(
        """
        INSERT INTO sync_metadata(
            source, tier, interval_hours, last_attempt_at, last_success_at,
            status, rows_before, rows_after, duration_ms, detail
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source) DO UPDATE SET
            tier=excluded.tier,
            interval_hours=excluded.interval_hours,
            last_attempt_at=excluded.last_attempt_at,
            last_success_at=COALESCE(excluded.last_success_at, sync_metadata.last_success_at),
            status=excluded.status,
            rows_before=excluded.rows_before,
            rows_after=excluded.rows_after,
            duration_ms=excluded.duration_ms,
            detail=excluded.detail;
        """,
        (
            rec.source,
            rec.tier,
            float(rec.interval_hours),
            rec.last_attempt_at,
            rec.last_success_at,
            rec.status,
            int(rec.rows_before),
            int(rec.rows_after),
            int(rec.duration_ms),
            rec.detail[:400],
        ),
    )
    conn.commit()


def _acquire_lock() -> TextIO | None:
    lock_path = _sync_lock_path()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = lock_path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()} {_utc_iso()}\n")
        fh.flush()
    except BlockingIOError:
        fh.close()
        return None
    return fh


def _release_lock(fh: TextIO | None) -> None:
    if fh is None:
        return
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


def seed_metadata(*, db_path: Path | None = None) -> dict[str, object]:
    """Initialize ``sync_metadata`` on an existing DB without re-downloading sources."""
    target = Path(db_path) if db_path is not None else get_db_path()
    if not target.exists():
        return {"status": "missing_db", "seeded": 0}
    lock_fh = _acquire_lock()
    if lock_fh is None:
        return {"status": "skipped", "reason": "locked"}

    staging = target.with_name(f"{target.name}.staging")
    try:
        mtime_iso = _utc_iso(datetime.fromtimestamp(target.stat().st_mtime, tz=UTC))
        _copy_sqlite_consistent(target, staging)
        conn = get_conn(readonly=False, db_path=staging)
        seeded = 0
        try:
            init_db(conn)
            existing = {str(r["source"]) for r in get_sync_metadata(conn)}
            for name, spec in SYNC_SOURCES.items():
                if name in existing:
                    continue
                cnt = _count_table(conn, spec.table)
                _upsert_metadata(
                    conn,
                    _MetaRecord(
                        source=name,
                        tier=spec.tier,
                        interval_hours=spec.interval_hours,
                        last_attempt_at=mtime_iso,
                        last_success_at=mtime_iso if cnt > 0 else None,
                        status="seeded" if cnt > 0 else "never",
                        rows_before=cnt,
                        rows_after=cnt,
                        duration_ms=0,
                        detail="Estado inicial registrado desde base existente.",
                    ),
                )
                seeded += 1
        finally:
            conn.close()
        if seeded > 0:
            _finalize_and_swap(staging, target)
        return {"status": "ok", "seeded": seeded}
    finally:
        _cleanup_sidecars(staging)
        staging.unlink(missing_ok=True)
        _release_lock(lock_fh)


def _parse_explicit_sources(sources: list[str]) -> list[str]:
    out: list[str] = []
    for s in sources:
        k = s.strip().lower()
        if k not in SYNC_SOURCES:
            raise ValueError(f"Fuente desconocida: '{k}'.")
        if k not in out:
            out.append(k)
    return out


def _select_tier_sources(tier: str) -> list[str]:
    t = tier.strip().lower()
    if t == "all":
        return list(SYNC_SOURCES.keys())
    matched = [k for k, sp in SYNC_SOURCES.items() if sp.tier == t]
    if not matched:
        raise ValueError(f"Nivel desconocido: '{t}'.")
    return matched


def select_due_sources(
    conn: sqlite3.Connection,
    *,
    mode: str = "auto",
    tier: str | None = None,
    sources: list[str] | None = None,
    force: bool = False,
) -> list[str]:
    """Return ordered list of source keys that should be refreshed."""
    _ = mode
    if sources:
        return _parse_explicit_sources(sources)
    if tier:
        return _select_tier_sources(tier)
    if force:
        return list(SYNC_SOURCES.keys())

    meta_map = {str(r["source"]): r for r in get_sync_metadata(conn)}
    now = _utc_now()
    return [
        k
        for k, spec in SYNC_SOURCES.items()
        if (last_ok := _parse_iso(meta_map[k]["last_success_at"]) if k in meta_map else None)
        is None
        or (now - last_ok).total_seconds() / 3600.0 >= spec.interval_hours
    ]


def _run_single_source(
    staging: Path,
    bak: Path,
    src_name: str,
    spec: SyncSourceSpec,
    fn: SourceFn,
) -> tuple[bool, dict[str, object]]:
    c_pre = get_conn(readonly=False, db_path=staging)
    try:
        rows_before = _count_table(c_pre, spec.table)
        c_pre.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    finally:
        c_pre.close()
    _copy_sqlite_consistent(staging, bak)

    attempt_iso = _utc_iso()
    t0 = time.time()
    err_msg = ""
    rows_after = rows_before
    ok = False
    c_work = get_conn(readonly=False, db_path=staging)
    try:
        fn(c_work)
        rows_after = _count_table(c_work, spec.table)
        min_expected = int(rows_before * spec.min_ratio) if rows_before > 0 else 1
        if rows_after <= 0:
            raise RuntimeError(
                f"La fuente '{src_name}' devolvió 0 registros (antes: {rows_before})."
            )
        if rows_before > 0 and rows_after < min_expected:
            raise RuntimeError(f"Caída anómala en '{src_name}': {rows_after} < {min_expected}.")
        c_work.commit()
        ok = True
    except (RuntimeError, ValueError, OSError, sqlite3.Error, urllib.error.URLError) as exc:
        err_msg = f"{type(exc).__name__}: {exc}"
    finally:
        c_work.close()

    duration_ms = int((time.time() - t0) * 1000)
    if not ok:
        _cleanup_sidecars(staging)
        os.replace(bak, staging)
        c_meta = get_conn(readonly=False, db_path=staging)
        try:
            init_db(c_meta)
            restored_rows = _count_table(c_meta, spec.table)
            _upsert_metadata(
                c_meta,
                _MetaRecord(
                    src_name,
                    spec.tier,
                    spec.interval_hours,
                    attempt_iso,
                    None,
                    "failed",
                    rows_before,
                    restored_rows,
                    duration_ms,
                    err_msg,
                ),
            )
        finally:
            c_meta.close()
        return False, {
            "status": "failed",
            "rows_before": rows_before,
            "rows_after": restored_rows,
            "duration_ms": duration_ms,
            "error": err_msg,
        }

    bak.unlink(missing_ok=True)
    _cleanup_sidecars(bak)
    c_meta = get_conn(readonly=False, db_path=staging)
    try:
        _upsert_metadata(
            c_meta,
            _MetaRecord(
                src_name,
                spec.tier,
                spec.interval_hours,
                attempt_iso,
                _utc_iso(),
                "ok",
                rows_before,
                rows_after,
                duration_ms,
            ),
        )
    finally:
        c_meta.close()
    return True, {
        "status": "ok",
        "rows_before": rows_before,
        "rows_after": rows_after,
        "duration_ms": duration_ms,
    }


def run_sync(
    *,
    tier: str | None = None,
    sources: list[str] | None = None,
    force: bool = False,
    db_path: Path | None = None,
    source_overrides: dict[str, SourceFn] | None = None,
) -> dict[str, object]:
    """Run due updates inside an atomic staging DB copy, running resolver before swap."""
    target = Path(db_path) if db_path is not None else get_db_path()
    lock_fh = _acquire_lock()
    if lock_fh is None:
        return {"status": "skipped", "reason": "locked", "ran": []}

    t_all = time.time()
    staging = target.with_name(f"{target.name}.staging")
    bak = target.with_name(f"{target.name}.staging.bak")
    try:
        if not target.exists():
            boot = get_conn(readonly=False, db_path=target)
            try:
                init_db(boot)
            finally:
                boot.close()
        ro_conn = get_conn(readonly=True, db_path=target)
        try:
            due = select_due_sources(ro_conn, tier=tier, sources=sources, force=force)
        finally:
            ro_conn.close()
        if not due:
            return {
                "status": "up_to_date",
                "ran": [],
                "results": {},
                "elapsed_ms": int((time.time() - t_all) * 1000),
            }

        _copy_sqlite_consistent(target, staging)
        s_init = get_conn(readonly=False, db_path=staging)
        try:
            init_db(s_init)
        finally:
            s_init.close()

        results: dict[str, dict[str, object]] = {}
        any_updated = False
        for src_name in due:
            spec = SYNC_SOURCES[src_name]
            fn = (source_overrides or {}).get(src_name, spec.fn)
            ok, item = _run_single_source(staging, bak, src_name, spec, fn)
            results[src_name] = item
            any_updated = any_updated or ok

        if any_updated:
            c_res = get_conn(readonly=False, db_path=staging)
            try:
                resolve_entities(c_res)
            finally:
                c_res.close()

        _finalize_and_swap(staging, target)
        return {
            "status": "ok" if any_updated else "failed",
            "ran": due,
            "updated": any_updated,
            "results": results,
            "elapsed_ms": int((time.time() - t_all) * 1000),
        }
    finally:
        for p in (staging, bak):
            _cleanup_sidecars(p)
            p.unlink(missing_ok=True)
        _release_lock(lock_fh)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _get_gcp_access_token() -> str | None:
    env_tok = os.environ.get("GCS_ACCESS_TOKEN", "").strip()
    if env_tok:
        return env_tok
    req = urllib.request.Request(
        "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
        headers={"Metadata-Flavor": "Google"},
    )
    try:
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = cast("dict[str, object]", json.loads(resp.read().decode("utf-8")))
            return str(data.get("access_token") or "").strip() or None
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None


def _gcs_object_url(bucket: str, obj_name: str, *, upload: bool = False) -> str:
    enc_obj = urllib.parse.quote(obj_name.lstrip("/"), safe="")
    if upload:
        return (
            f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o"
            f"?uploadType=media&name={enc_obj}"
        )
    return f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/{enc_obj}?alt=media"


def pull_db_from_gcs(
    bucket: str = "",
    prefix: str = "uruguay-claro",
    *,
    dest_path: Path | None = None,
    sync_db_url: str | None = None,
) -> dict[str, object]:
    """Pull DB snapshot from GCS or HTTPS manifest if SHA-256 differs."""
    target = Path(dest_path) if dest_path is not None else get_db_path()
    direct_url = (sync_db_url or os.environ.get("SYNC_DB_URL", "")).strip()
    headers = {"User-Agent": "UruguayClaroSync/1.0"}
    if bucket:
        token = _get_gcp_access_token()
        if not token:
            return {"updated": False, "error": "Sin credencial de acceso a Cloud Storage."}
        headers["Authorization"] = f"Bearer {token}"
        clean_prefix = prefix.strip("/")
        manifest_url = _gcs_object_url(bucket, f"{clean_prefix}/manifest.json")
        db_url = _gcs_object_url(bucket, f"{clean_prefix}/uruguay_claro.db")
    elif direct_url:
        db_url = direct_url
        manifest_url = f"{direct_url.rsplit('/', 1)[0]}/manifest.json"
    else:
        return {"updated": False, "skipped": "no_remote_configured"}

    try:
        req_m = urllib.request.Request(manifest_url, headers=headers)
        with urllib.request.urlopen(req_m, timeout=15.0) as resp:
            manifest = cast("dict[str, object]", json.loads(resp.read().decode("utf-8")))
        remote_sha = str(manifest.get("sha256") or "").strip().lower()
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {"updated": False, "error": f"No se pudo leer manifest remoto: {exc}"}

    if target.exists() and remote_sha and _sha256_file(target) == remote_sha:
        return {"updated": False, "status": "up_to_date", "sha256": remote_sha}

    staging = target.with_name(f"{target.name}.pull.staging")
    try:
        req_db = urllib.request.Request(db_url, headers=headers)
        with urllib.request.urlopen(req_db, timeout=180.0) as resp, staging.open("wb") as fh:
            while chunk := resp.read(1024 * 1024):
                fh.write(chunk)
        got_sha = _sha256_file(staging)
        if remote_sha and got_sha != remote_sha:
            raise RuntimeError("SHA-256 del archivo descargado no coincide con el manifiesto.")
        c_chk = sqlite3.connect(str(staging), timeout=15.0)
        try:
            chk = c_chk.execute("PRAGMA quick_check;").fetchone()
            if not chk or str(chk[0]).lower() != "ok":
                raise RuntimeError(f"Integridad inválida tras descarga: {chk}")
        finally:
            c_chk.close()
        _cleanup_sidecars(staging)
        os.replace(staging, target)
        _cleanup_sidecars(target)
        return {
            "updated": True,
            "status": "pulled",
            "sha256": got_sha,
            "updated_at": manifest.get("updated_at"),
        }
    except (urllib.error.URLError, TimeoutError, OSError, RuntimeError, sqlite3.Error) as exc:
        staging.unlink(missing_ok=True)
        return {"updated": False, "error": str(exc)}


def push_db_to_gcs(
    bucket: str,
    prefix: str = "uruguay-claro",
    *,
    db_path: Path | None = None,
    summary: dict[str, object] | None = None,
) -> dict[str, object]:
    """Upload compacted DB snapshot and ``manifest.json`` to Google Cloud Storage."""
    target = Path(db_path) if db_path is not None else get_db_path()
    if not bucket:
        return {"pushed": False, "skipped": "no_bucket"}
    token = _get_gcp_access_token()
    if not token:
        return {"pushed": False, "error": "Sin credencial de acceso a Cloud Storage."}

    clean_prefix = prefix.strip("/")
    sha = _sha256_file(target)
    size_bytes = target.stat().st_size
    manifest: dict[str, object] = {
        "updated_at": _utc_iso(),
        "sha256": sha,
        "size_bytes": size_bytes,
        "summary": summary or {},
    }
    req_db = urllib.request.Request(
        _gcs_object_url(bucket, f"{clean_prefix}/uruguay_claro.db", upload=True),
        data=target.read_bytes(),
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/x-sqlite3"},
    )
    with urllib.request.urlopen(req_db, timeout=180.0) as resp:
        _ = resp.read()
    req_m = urllib.request.Request(
        _gcs_object_url(bucket, f"{clean_prefix}/manifest.json", upload=True),
        data=json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req_m, timeout=30.0) as resp:
        _ = resp.read()
    return {
        "pushed": True,
        "bucket": bucket,
        "prefix": clean_prefix,
        "sha256": sha,
        "size_bytes": size_bytes,
    }


def _print_status(db_path: Path | None = None) -> None:
    target = Path(db_path) if db_path is not None else get_db_path()
    if not target.exists():
        print("Base de datos no encontrada.")
        return
    conn = get_conn(readonly=True, db_path=target)
    try:
        meta_map = {str(r["source"]): r for r in get_sync_metadata(conn)}
        now = _utc_now()
        print(
            f"{'FUENTE':<13} {'CADENCIA':<9} {'ESTADO':<8} {'FILAS':>8}  {'ÚLTIMA OK':<21} PRÓXIMA"
        )
        print("-" * 82)
        for name, spec in SYNC_SOURCES.items():
            row = meta_map.get(name)
            cnt = _count_table(conn, spec.table)
            last_ok = _parse_iso(row["last_success_at"]) if row else None
            status = str(row["status"]) if row else "never"
            last_str = str(row["last_success_at"] or "-") if row else "-"
            if last_ok:
                nxt = last_ok + timedelta(hours=spec.interval_hours)
                due_lbl = (
                    "vencida" if nxt <= now else f"en {(nxt - now).total_seconds() / 3600:.1f} h"
                )
            else:
                due_lbl = "pendiente"
            print(f"{name:<13} {spec.cadencia:<9} {status:<8} {cnt:>8}  {last_str:<21} {due_lbl}")
    finally:
        conn.close()


def main(argv: Sequence[str] | None = None) -> None:
    """CLI entrypoint for ``uruguay-claro-update``."""
    parser = argparse.ArgumentParser(
        prog="uruguay-claro-update",
        description="Actualizador automático atómico de Uruguay Claro.",
    )
    parser.add_argument("--auto", action="store_true", help="Actualiza solo fuentes vencidas.")
    parser.add_argument("--tier", choices=("daily", "weekly", "monthly", "all"))
    parser.add_argument("--sources", help="Lista separada por comas (ej: compras,jutep).")
    parser.add_argument("--force", action="store_true", help="Ignora intervalos configurados.")
    parser.add_argument("--seed-metadata", action="store_true", help="Siembra sync_metadata.")
    parser.add_argument("--status", action="store_true", help="Muestra estado de frescura.")
    parser.add_argument(
        "--gcs-bucket",
        default=os.environ.get("SYNC_GCS_BUCKET", "").strip(),
    )
    parser.add_argument(
        "--gcs-prefix",
        default=os.environ.get("SYNC_GCS_PREFIX", "uruguay-claro").strip("/"),
    )
    args = parser.parse_args(argv)

    if args.status:
        _print_status()
        return
    if args.seed_metadata:
        print(json.dumps(seed_metadata(), ensure_ascii=False))
        return

    src_list = (
        [s.strip() for s in str(args.sources).split(",") if s.strip()] if args.sources else None
    )
    res = run_sync(tier=args.tier, sources=src_list, force=bool(args.force))
    if args.gcs_bucket and res.get("updated"):
        res["gcs_push"] = push_db_to_gcs(str(args.gcs_bucket), str(args.gcs_prefix), summary=res)
    print(json.dumps(res, ensure_ascii=False))
    if res.get("status") == "failed":
        sys.exit(1)


if __name__ == "__main__":
    main()
