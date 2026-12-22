"""Central configuration, path anchoring, and zero-dependency .env loader."""

from __future__ import annotations

import os
import re
from pathlib import Path

_ESCAPE_MAP: dict[str, str] = {
    '"': '"',
    "\\": "\\",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}
_DOUBLE_QUOTE_ESCAPE_RE = re.compile(r'\\(["\\nrt])')
_EXPORT_PREFIX_RE = re.compile(r"^export\s+")
_INLINE_COMMENT_RE = re.compile(r"\s+#")
_TRUTHY_VALUES: frozenset[str] = frozenset({"1", "true", "yes"})


def find_repo_root() -> Path:
    """Resolve the repository root directory.

    Honors URUGUAY_CLARO_ROOT when set; otherwise walks upward from this file
    until finding a directory containing ``scripts`` or ``data``.
    """
    override = os.environ.get("URUGUAY_CLARO_ROOT", "").strip()
    if override:
        return Path(override).resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "scripts").is_dir() or (parent / "data").is_dir():
            return parent
    return Path.cwd().resolve()


def get_db_path() -> Path:
    """Return the SQLite database path (overrideable via URUGUAY_CLARO_DB_PATH)."""
    override = os.environ.get("URUGUAY_CLARO_DB_PATH", "").strip()
    if override:
        return Path(override)
    return find_repo_root() / "data" / "uruguay_claro.db"


def get_frontend_dist_dir() -> Path:
    """Return the built frontend dist directory path."""
    return find_repo_root() / "frontend" / "dist"


def is_readonly_db() -> bool:
    """Return True when READONLY_DB is configured to a truthy value."""
    return os.environ.get("READONLY_DB", "").strip().lower() in _TRUTHY_VALUES


def _parse_env_value(raw_val: str) -> str:
    val = raw_val.strip()
    if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
        return _DOUBLE_QUOTE_ESCAPE_RE.sub(lambda m: _ESCAPE_MAP[m.group(1)], val[1:-1])
    if len(val) >= 2 and val[0] == "'" and val[-1] == "'":
        return val[1:-1]
    return _INLINE_COMMENT_RE.split(val, maxsplit=1)[0].strip()


def load_project_env(
    env_path: Path | str | None = None, *, override: bool = False
) -> dict[str, str]:
    """Load KEY=VALUE pairs from a .env file into os.environ.

    Existing environment variables are preserved unless override=True.
    Returns the dictionary of variables parsed from the file.
    """
    path = Path(env_path) if env_path is not None else find_repo_root() / ".env"
    if not path.is_file():
        return {}

    loaded: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        stripped = _EXPORT_PREFIX_RE.sub("", line.strip())
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, raw_val = stripped.partition("=")
        key = key.strip()
        if not key or any(ch.isspace() for ch in key):
            continue
        val = _parse_env_value(raw_val)
        loaded[key] = val
        if override or key not in os.environ:
            os.environ[key] = val

    return loaded
