"""Zero-downtime, fault-isolated auto-updater for Uruguay Claro.

Works in two modes seamlessly:
1. Local / VM autonomous mode: copies the live SQLite database to a staging file,
   runs only due sources (or explicitly requested ones), rolls back any individual
   source that errors or drops unexpectedly, compacts and integrity-checks the
   staging file, and atomically swaps it into place with os.replace().
2. Google Cloud mode: optional GCS pull/push (stdlib urllib + GCE metadata token,
   zero extra dependencies) or public HTTPS manifest pull via SYNC_DB_URL.

CLI usage:
    python3 updater.py --auto
    python3 updater.py --tier daily
    python3 updater.py --sources jutep,compras --force
    python3 updater.py --seed-metadata
    python3 updater.py --status
    python3 updater.py --auto --gcs-bucket my-bucket
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from env_loader import load_dotenv

load_dotenv()

from db import DB_PATH, get_conn, get_sync_metadata, init_db
import ingest

SYNC_LOCK_PATH = Path(os.environ.get("URUGUAY_CLARO_SYNC_LOCK", "/tmp/uruguay_claro_sync.lock"))


def _run_presupuesto(conn: sqlite3.Connection) -> dict[str, int]:
    return {
        "gastos": ingest.ingest_budget_gastos(conn),
        "recursos": ingest.ingest_budget_recursos(conn),
        "puestos": ingest.ingest_puestos_trabajo(conn),
    }


SYNC_SOURCES: "OrderedDict[str, dict[str, Any]]" = OrderedDict(
    [
        (
            "compras",
            {
                "tier": "daily",
                "interval_hours": 24.0,
                "table": "compras_estatales",
                "min_ratio": 0.50,
                "label": "Compras Estatales (ARCE)",
                "cadencia": "Diaria",
                "fn": ingest.ingest_compras_estatales,
            },
        ),
        (
            "jutep",
            {
                "tier": "daily",
                "interval_hours": 24.0,
                "table": "jutep_declaraciones",
                "min_ratio": 0.50,
                "label": "Declaraciones juradas (JUTEP)",
                "cadencia": "Diaria",
                "fn": ingest.ingest_jutep,
            },
        ),
        (
            "parlamento",
            {
                "tier": "daily",
                "interval_hours": 24.0,
                "table": "parlamento_pedidos",
                "min_ratio": 0.50,
                "label": "Parlamento (actividad y nóminas)",
                "cadencia": "Diaria",
                "fn": ingest.ingest_parlamento,
            },
        ),
        (
            "tramites",
            {
                "tier": "weekly",
                "interval_hours": 168.0,
                "table": "tramites_estado",
                "min_ratio": 0.70,
                "label": "Trámites del Estado (gub.uy)",
                "cadencia": "Semanal",
                "fn": lambda conn: ingest.ingest_tramites_estado(conn, embed=True),
            },
        ),
        (
            "catalogo",
            {
                "tier": "weekly",
                "interval_hours": 168.0,
                "table": "datasets_catalogo",
                "min_ratio": 0.70,
                "label": "Catálogo de Datos Abiertos",
                "cadencia": "Semanal",
                "fn": lambda conn: ingest.ingest_ckan_transparencia(conn, embed=True),
            },
        ),
        (
            "rupe",
            {
                "tier": "weekly",
                "interval_hours": 168.0,
                "table": "rupe_proveedores",
                "min_ratio": 0.70,
                "label": "Proveedores del Estado (RUPE)",
                "cadencia": "Semanal",
                "fn": ingest.ingest_rupe,
            },
        ),
        (
            "uaip",
            {
                "tier": "weekly",
                "interval_hours": 168.0,
                "table": "uaip_reservas",
                "min_ratio": 0.60,
                "label": "Información Reservada (UAIP)",
                "cadencia": "Semanal",
                "fn": ingest.ingest_uaip_reservas,
            },
        ),
        (
            "impo",
            {
                "tier": "weekly",
                "interval_hours": 168.0,
                "table": "articulos",
                "min_ratio": 0.85,
                "label": "Leyes y Códigos (IMPO)",
                "cadencia": "Semanal",
                "fn": lambda conn: ingest.ingest_curated_impo(conn, only_missing=False),
            },
        ),
        (
            "salud",
            {
                "tier": "monthly",
                "interval_hours": 720.0,
                "table": "salud_indicadores",
                "min_ratio": 0.60,
                "label": "Salud — Mutualistas y ASSE (MSP)",
                "cadencia": "Mensual",
                "fn": ingest.ingest_salud_msp,
            },
        ),
        (
            "presupuesto",
            {
                "tier": "monthly",
                "interval_hours": 720.0,
                "table": "presupuesto_gastos",
                "min_ratio": 0.80,
                "label": "Presupuesto Nacional y Puestos",
                "cadencia": "Mensual",
                "fn": _run_presupuesto,
            },
        ),
        (
            "fx_bcu",
            {
                "tier": "daily",
                "interval_hours": 24.0,
                "table": "fx_oficial_bcu",
                "min_ratio": 0.50,
                "label": "Cotizaciones oficiales BCU (USD/EUR/UI/UR)",
                "cadencia": "Diaria",
                "fn": ingest.ingest_fx_oficial_bcu,
            },
        ),
        (
            "ejecucion",
            {
                "tier": "monthly",
                "interval_hours": 720.0,
                "table": "presupuesto_ejecucion",
                "min_ratio": 0.70,
                "label": "Presupuesto Ejecutado (MEF RC2025)",
                "cadencia": "Mensual",
                "fn": ingest.ingest_presupuesto_ejecucion,
            },
        ),
    ]
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso(raw: str | None) -> datetime | None:
    if not raw:
        return None
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _count_table(conn: sqlite3.Connection, table: str) -> int:
    try:
        row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        return int(row[0]) if row else 0
    except sqlite3.OperationalError:
        return 0


def _cleanup_sidecars(path: Path) -> None:
    for suffix in ("-wal", "-shm", "-journal"):
        p = path.with_name(path.name + suffix)
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass


def _copy_sqlite_consistent(src: Path, dst: Path) -> None:
    """Copy a SQLite file cleanly (handling read-only or WAL-mode source)."""
    _cleanup_sidecars(dst)
    if dst.exists():
        dst.unlink()
    tmp_src_conn = sqlite3.connect(f"file:{src}?mode=ro&immutable=1", uri=True, timeout=30.0)
    try:
        dst_conn = sqlite3.connect(str(dst), timeout=30.0)
        try:
            tmp_src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    except sqlite3.Error:
        shutil.copy2(src, dst)
    finally:
        tmp_src_conn.close()


def _finalize_and_swap(staging_path: Path, target_path: Path) -> None:
    """Checkpoint, VACUUM, quick_check, remove sidecars, and atomically swap into place."""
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
    # Preserve readable permissions for non-root containers
    try:
        os.chmod(staging_path, 0o644)
    except OSError:
        pass
    os.replace(staging_path, target_path)
    _cleanup_sidecars(target_path)


def _upsert_metadata(
    conn: sqlite3.Connection,
    source: str,
    tier: str,
    interval_hours: float,
    last_attempt_at: str,
    last_success_at: str | None,
    status: str,
    rows_before: int,
    rows_after: int,
    duration_ms: int,
    detail: str = "",
) -> None:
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
            source,
            tier,
            float(interval_hours),
            last_attempt_at,
            last_success_at,
            status,
            int(rows_before),
            int(rows_after),
            int(duration_ms),
            (detail or "")[:400],
        ),
    )
    conn.commit()


def _acquire_lock() -> Any | None:
    SYNC_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    fh = open(SYNC_LOCK_PATH, "a+")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()} {_utc_iso()}\n")
        fh.flush()
        return fh
    except BlockingIOError:
        fh.close()
        return None


def _release_lock(fh: Any | None) -> None:
    if fh is None:
        return
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


def seed_metadata(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Initialize sync_metadata on an existing DB without re-downloading upstream sources."""
    target = Path(db_path)
    if not target.exists():
        return {"status": "missing_db", "seeded": 0}
    lock_fh = _acquire_lock()
    if lock_fh is None:
        return {"status": "skipped", "reason": "locked"}

    staging = target.with_name(target.name + ".staging")
    try:
        mtime_iso = _utc_iso(datetime.fromtimestamp(os.stat(target).st_mtime, tz=timezone.utc))
        _copy_sqlite_consistent(target, staging)
        conn = get_conn(readonly=False, db_path=staging)
        seeded = 0
        try:
            init_db(conn)
            existing = {r["source"] for r in get_sync_metadata(conn)}
            for name, spec in SYNC_SOURCES.items():
                if name in existing:
                    continue
                cnt = _count_table(conn, spec["table"])
                _upsert_metadata(
                    conn,
                    source=name,
                    tier=spec["tier"],
                    interval_hours=spec["interval_hours"],
                    last_attempt_at=mtime_iso,
                    last_success_at=mtime_iso if cnt > 0 else None,
                    status="seeded" if cnt > 0 else "never",
                    rows_before=cnt,
                    rows_after=cnt,
                    duration_ms=0,
                    detail="Estado inicial registrado desde base existente.",
                )
                seeded += 1
        finally:
            conn.close()

        if seeded > 0:
            _finalize_and_swap(staging, target)
            return {"status": "ok", "seeded": seeded}
        return {"status": "ok", "seeded": 0}
    finally:
        _cleanup_sidecars(staging)
        if staging.exists():
            try:
                staging.unlink()
            except OSError:
                pass
        _release_lock(lock_fh)


def select_due_sources(
    conn: sqlite3.Connection,
    mode: str = "auto",
    tier: str | None = None,
    sources: list[str] | None = None,
    force: bool = False,
) -> list[str]:
    """Return ordered list of source keys that should be refreshed."""
    if sources:
        out: list[str] = []
        for s in sources:
            k = s.strip().lower()
            if k not in SYNC_SOURCES:
                raise ValueError(f"Fuente desconocida: '{k}'. Opciones: {', '.join(SYNC_SOURCES)}")
            if k not in out:
                out.append(k)
        return out

    if tier:
        t = tier.strip().lower()
        if t == "all":
            return list(SYNC_SOURCES.keys())
        matched = [k for k, v in SYNC_SOURCES.items() if v["tier"] == t]
        if not matched:
            raise ValueError(f"Nivel desconocido: '{t}'. Opciones: daily, weekly, monthly, all")
        return matched

    if force:
        return list(SYNC_SOURCES.keys())

    meta_map = {r["source"]: r for r in get_sync_metadata(conn)}
    now = _utc_now()
    due: list[str] = []
    for k, spec in SYNC_SOURCES.items():
        row = meta_map.get(k)
        last_ok = _parse_iso(row["last_success_at"]) if row else None
        if last_ok is None:
            due.append(k)
            continue
        elapsed_h = (now - last_ok).total_seconds() / 3600.0
        if elapsed_h >= float(spec["interval_hours"]):
            due.append(k)
    return due


def run_sync(
    mode: str = "auto",
    tier: str | None = None,
    sources: list[str] | None = None,
    force: bool = False,
    db_path: Path = DB_PATH,
    source_overrides: dict[str, Callable[[sqlite3.Connection], Any]] | None = None,
) -> dict[str, Any]:
    """Execute due updates inside an atomic staging DB copy with per-source rollback."""
    target = Path(db_path)
    lock_fh = _acquire_lock()
    if lock_fh is None:
        return {"status": "skipped", "reason": "locked", "ran": []}

    t_all = time.time()
    staging = target.with_name(target.name + ".staging")
    bak = target.with_name(target.name + ".staging.bak")
    try:
        if not target.exists():
            boot_conn = get_conn(readonly=False, db_path=target)
            try:
                init_db(boot_conn)
            finally:
                boot_conn.close()

        # Fast read-only due check (< 50 ms) before copying the DB
        ro_conn = get_conn(readonly=True, db_path=target)
        try:
            due = select_due_sources(ro_conn, mode=mode, tier=tier, sources=sources, force=force)
        finally:
            ro_conn.close()

        if not due:
            return {
                "status": "up_to_date",
                "ran": [],
                "results": {},
                "elapsed_ms": int((time.time() - t_all) * 1000),
            }

        print(f"==> Staging DB copy for sync: {', '.join(due)}", flush=True)
        _copy_sqlite_consistent(target, staging)

        # Ensure sync_metadata exists in staging
        s_init = get_conn(readonly=False, db_path=staging)
        try:
            init_db(s_init)
        finally:
            s_init.close()

        results: dict[str, dict[str, Any]] = {}
        any_updated = False
        any_recorded = False

        for src_name in due:
            spec = SYNC_SOURCES[src_name]
            table = spec["table"]
            min_ratio = float(spec["min_ratio"])
            fn = (source_overrides or {}).get(src_name, spec["fn"])

            # Checkpoint staging & create per-source rollback backup
            c_pre = get_conn(readonly=False, db_path=staging)
            try:
                rows_before = _count_table(c_pre, table)
                c_pre.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            finally:
                c_pre.close()
            _copy_sqlite_consistent(staging, bak)

            attempt_iso = _utc_iso()
            t0 = time.time()
            err_msg = ""
            rows_after = rows_before
            ok = False

            print(f"\n--- [{src_name}] starting (rows_before={rows_before}) ---", flush=True)
            c_work = get_conn(readonly=False, db_path=staging)
            try:
                fn(c_work)
                rows_after = _count_table(c_work, table)
                min_expected = int(rows_before * min_ratio) if rows_before > 0 else 1
                if rows_after <= 0:
                    raise RuntimeError(f"La fuente '{src_name}' devolvió 0 registros (antes: {rows_before}).")
                if rows_before > 0 and rows_after < min_expected:
                    raise RuntimeError(
                        f"Caída anómala en '{src_name}': {rows_after} registros (antes: {rows_before}, mínimo esperado: {min_expected})."
                    )
                c_work.commit()
                ok = True
            except Exception as exc:
                err_msg = f"{exc.__class__.__name__}: {exc}"
                print(f"  [ROLLBACK] [{src_name}] failed — {err_msg}", flush=True)
            finally:
                c_work.close()

            duration_ms = int((time.time() - t0) * 1000)

            if not ok:
                # Restore staging DB from pre-source snapshot so earlier good sources stay intact
                _cleanup_sidecars(staging)
                os.replace(bak, staging)
                c_meta = get_conn(readonly=False, db_path=staging)
                try:
                    init_db(c_meta)
                    restored_rows = _count_table(c_meta, table)
                    _upsert_metadata(
                        c_meta,
                        source=src_name,
                        tier=spec["tier"],
                        interval_hours=spec["interval_hours"],
                        last_attempt_at=attempt_iso,
                        last_success_at=None,  # COALESCE preserves prior success timestamp
                        status="failed",
                        rows_before=rows_before,
                        rows_after=restored_rows,
                        duration_ms=duration_ms,
                        detail=err_msg,
                    )
                    any_recorded = True
                finally:
                    c_meta.close()
                results[src_name] = {
                    "status": "failed",
                    "rows_before": rows_before,
                    "rows_after": restored_rows,
                    "duration_ms": duration_ms,
                    "error": err_msg,
                }
            else:
                if bak.exists():
                    try:
                        bak.unlink()
                    except OSError:
                        pass
                _cleanup_sidecars(bak)
                c_meta = get_conn(readonly=False, db_path=staging)
                try:
                    _upsert_metadata(
                        c_meta,
                        source=src_name,
                        tier=spec["tier"],
                        interval_hours=spec["interval_hours"],
                        last_attempt_at=attempt_iso,
                        last_success_at=_utc_iso(),
                        status="ok",
                        rows_before=rows_before,
                        rows_after=rows_after,
                        duration_ms=duration_ms,
                        detail="",
                    )
                    any_updated = True
                    any_recorded = True
                finally:
                    c_meta.close()
                print(
                    f"  [OK] [{src_name}] {rows_before} -> {rows_after} rows ({duration_ms/1000:.1f}s)",
                    flush=True,
                )
                results[src_name] = {
                    "status": "ok",
                    "rows_before": rows_before,
                    "rows_after": rows_after,
                    "duration_ms": duration_ms,
                }

        if any_updated:
            c_res = get_conn(readonly=False, db_path=staging)
            try:
                import resolver

                print("==> Rebuilding canonical entity layer (resolver.py)...", flush=True)
                res_stats = resolver.resolve_entities(c_res)
                print(f"  [OK] entity_resolver: {res_stats['detail']}", flush=True)
            except Exception as exc:
                print(f"  [WARN] entity_resolver failed: {exc}", flush=True)
            finally:
                c_res.close()

        if any_updated or any_recorded:
            print("==> Compacting, verifying quick_check, and swapping live DB...", flush=True)
            _finalize_and_swap(staging, target)
            size_mb = os.path.getsize(target) / (1024 * 1024)
            print(f"==> Atomic swap complete ({size_mb:.2f} MB).", flush=True)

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
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
        _release_lock(lock_fh)


# ==============================================================================
# Optional Google Cloud Storage / HTTPS Manifest Sync (zero extra dependencies)
# ==============================================================================

def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _get_gcp_access_token() -> str | None:
    """Fetch default service-account token from GCE/Cloud Run metadata server."""
    env_tok = os.environ.get("GCS_ACCESS_TOKEN", "").strip()
    if env_tok:
        return env_tok
    req = urllib.request.Request(
        "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
        headers={"Metadata-Flavor": "Google"},
    )
    try:
        with urllib.request.urlopen(req, timeout=2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return str(data.get("access_token") or "").strip() or None
    except Exception:
        return None


def _gcs_object_url(bucket: str, obj_name: str, upload: bool = False) -> str:
    enc_obj = urllib.parse.quote(obj_name.lstrip("/"), safe="")
    if upload:
        return f"https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o?uploadType=media&name={enc_obj}"
    return f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/{enc_obj}?alt=media"


def pull_db_from_gcs(
    bucket: str = "",
    prefix: str = "uruguay-claro",
    dest_path: Path = DB_PATH,
    sync_db_url: str | None = None,
) -> dict[str, Any]:
    """Pull latest DB snapshot from GCS (or HTTPS SYNC_DB_URL) if manifest SHA-256 differs."""
    target = Path(dest_path)
    direct_url = (sync_db_url or os.environ.get("SYNC_DB_URL", "")).strip()
    headers: dict[str, str] = {"User-Agent": "UruguayClaroSync/1.0"}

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
        manifest_url = direct_url.rsplit("/", 1)[0] + "/manifest.json"
    else:
        return {"updated": False, "skipped": "no_remote_configured"}

    try:
        req_m = urllib.request.Request(manifest_url, headers=headers)
        with urllib.request.urlopen(req_m, timeout=15) as resp:
            manifest = json.loads(resp.read().decode("utf-8"))
        remote_sha = str(manifest.get("sha256") or "").strip().lower()
    except Exception as exc:
        return {"updated": False, "error": f"No se pudo leer manifest remoto: {exc}"}

    if target.exists() and remote_sha:
        local_sha = _sha256_file(target)
        if local_sha == remote_sha:
            return {"updated": False, "status": "up_to_date", "sha256": remote_sha}

    staging = target.with_name(target.name + ".pull.staging")
    try:
        req_db = urllib.request.Request(db_url, headers=headers)
        with urllib.request.urlopen(req_db, timeout=180) as resp, open(staging, "wb") as f:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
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
        return {"updated": True, "status": "pulled", "sha256": got_sha, "updated_at": manifest.get("updated_at")}
    except Exception as exc:
        if staging.exists():
            try:
                staging.unlink()
            except OSError:
                pass
        return {"updated": False, "error": str(exc)}


def push_db_to_gcs(
    bucket: str,
    prefix: str = "uruguay-claro",
    db_path: Path = DB_PATH,
    summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Upload compacted DB snapshot + manifest.json to Google Cloud Storage."""
    target = Path(db_path)
    if not bucket:
        return {"pushed": False, "skipped": "no_bucket"}
    token = _get_gcp_access_token()
    if not token:
        return {"pushed": False, "error": "Sin credencial de acceso a Cloud Storage."}

    clean_prefix = prefix.strip("/")
    sha = _sha256_file(target)
    size_bytes = os.path.getsize(target)
    manifest = {
        "updated_at": _utc_iso(),
        "sha256": sha,
        "size_bytes": size_bytes,
        "summary": summary or {},
    }

    with open(target, "rb") as f:
        db_bytes = f.read()

    req_db = urllib.request.Request(
        _gcs_object_url(bucket, f"{clean_prefix}/uruguay_claro.db", upload=True),
        data=db_bytes,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-sqlite3",
        },
    )
    with urllib.request.urlopen(req_db, timeout=180) as resp:
        _ = resp.read()

    req_m = urllib.request.Request(
        _gcs_object_url(bucket, f"{clean_prefix}/manifest.json", upload=True),
        data=json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req_m, timeout=30) as resp:
        _ = resp.read()

    return {"pushed": True, "bucket": bucket, "prefix": clean_prefix, "sha256": sha, "size_bytes": size_bytes}


def _print_status(db_path: Path = DB_PATH) -> None:
    if not db_path.exists():
        print("Base de datos no encontrada.")
        return
    conn = get_conn(readonly=True, db_path=db_path)
    try:
        meta_map = {r["source"]: r for r in get_sync_metadata(conn)}
        now = _utc_now()
        print(f"{'FUENTE':<13} {'CADENCIA':<9} {'ESTADO':<8} {'FILAS':>8}  {'ÚLTIMA OK':<21} {'PRÓXIMA'}")
        print("-" * 82)
        for name, spec in SYNC_SOURCES.items():
            row = meta_map.get(name)
            cnt = _count_table(conn, spec["table"])
            last_ok = _parse_iso(row["last_success_at"]) if row else None
            status = row["status"] if row else "never"
            last_str = row["last_success_at"] if (row and row["last_success_at"]) else "—"
            if last_ok:
                nxt = last_ok + timedelta(hours=float(spec["interval_hours"]))
                due_lbl = "vencida" if nxt <= now else f"en {(nxt - now).total_seconds()/3600:.1f} h"
            else:
                due_lbl = "pendiente"
            print(f"{name:<13} {spec['cadencia']:<9} {status:<8} {cnt:>8}  {last_str:<21} {due_lbl}")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Actualizador automático de Uruguay Claro")
    parser.add_argument("--auto", action="store_true", help="Actualiza solo las fuentes vencidas")
    parser.add_argument("--tier", choices=("daily", "weekly", "monthly", "all"), help="Fuerza un nivel de frecuencia")
    parser.add_argument("--sources", help="Lista separada por comas (ej: compras,jutep)")
    parser.add_argument("--force", action="store_true", help="Ignora los intervalos y ejecuta las fuentes seleccionadas")
    parser.add_argument("--seed-metadata", action="store_true", help="Registra estado inicial sin volver a descargar")
    parser.add_argument("--status", action="store_true", help="Muestra el estado de frescura de todas las fuentes")
    parser.add_argument("--gcs-bucket", default=os.environ.get("SYNC_GCS_BUCKET", "").strip(), help="Bucket GCS opcional")
    parser.add_argument("--gcs-prefix", default=os.environ.get("SYNC_GCS_PREFIX", "uruguay-claro").strip("/"))
    args = parser.parse_args()

    if args.status:
        _print_status()
        return

    if args.seed_metadata:
        res = seed_metadata()
        print(json.dumps(res, ensure_ascii=False))
        return

    src_list = [s.strip() for s in args.sources.split(",") if s.strip()] if args.sources else None
    mode = "auto" if (args.auto or (not args.tier and not src_list)) else "explicit"
    res = run_sync(mode=mode, tier=args.tier, sources=src_list, force=args.force)

    if args.gcs_bucket and res.get("updated"):
        push_res = push_db_to_gcs(args.gcs_bucket, args.gcs_prefix, DB_PATH, summary=res)
        res["gcs_push"] = push_res
        print(f"==> GCS push: {json.dumps(push_res, ensure_ascii=False)}", flush=True)

    print(json.dumps(res, ensure_ascii=False))
    if res.get("status") == "failed":
        sys.exit(1)


if __name__ == "__main__":
    main()
