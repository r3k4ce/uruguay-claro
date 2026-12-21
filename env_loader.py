"""Zero-dependency .env loader for Uruguay Claro."""

from __future__ import annotations

import os
import re
from pathlib import Path

DEFAULT_ENV_PATH = Path(__file__).resolve().parent / ".env"

_ESCAPE_MAP = {
    '"': '"',
    "\\": "\\",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}
_DOUBLE_QUOTE_ESCAPE_RE = re.compile(r'\\(["\\nrt])')
_EXPORT_PREFIX_RE = re.compile(r"^export\s+")
_INLINE_COMMENT_RE = re.compile(r"\s+#")


def load_dotenv(env_path: Path | str | None = None, *, override: bool = False) -> dict[str, str]:
    """Load KEY=VALUE pairs from a .env file into os.environ.

    Existing environment variables are preserved unless override=True.
    Returns the dictionary of variables parsed from the file.
    """
    path = Path(env_path) if env_path is not None else DEFAULT_ENV_PATH
    if not path.is_file():
        return {}

    loaded: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        stripped = _EXPORT_PREFIX_RE.sub("", stripped)
        if "=" not in stripped:
            continue
        key, _, raw_val = stripped.partition("=")
        key = key.strip()
        if not key or any(ch.isspace() for ch in key):
            continue

        val = raw_val.strip()
        if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
            val = _DOUBLE_QUOTE_ESCAPE_RE.sub(lambda m: _ESCAPE_MAP[m.group(1)], val[1:-1])
        elif len(val) >= 2 and val[0] == "'" and val[-1] == "'":
            val = val[1:-1]
        else:
            val = _INLINE_COMMENT_RE.split(val, maxsplit=1)[0].strip()

        loaded[key] = val
        if override or key not in os.environ:
            os.environ[key] = val

    return loaded
