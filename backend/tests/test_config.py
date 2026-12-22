"""Tests for config paths, .env loading, and package catalog loader."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from uruguay_claro_backend import project_name
from uruguay_claro_backend.catalog.loader import (
    load_curated_person_links,
    load_organismos_catalog,
)
from uruguay_claro_backend.config import (
    find_repo_root,
    get_db_path,
    get_frontend_dist_dir,
    is_readonly_db,
    load_project_env,
)


def test_project_name() -> None:
    assert project_name() == "uruguay-claro"


def test_find_repo_root_and_env_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("URUGUAY_CLARO_ROOT", raising=False)
    monkeypatch.delenv("URUGUAY_CLARO_DB_PATH", raising=False)
    root = find_repo_root()
    assert (root / "scripts").is_dir()
    assert get_db_path() == root / "data" / "uruguay_claro.db"
    assert get_frontend_dist_dir() == root / "frontend" / "dist"

    monkeypatch.setenv("URUGUAY_CLARO_ROOT", str(tmp_path))
    assert find_repo_root() == tmp_path.resolve()
    assert get_db_path() == tmp_path.resolve() / "data" / "uruguay_claro.db"

    custom_db = tmp_path / "custom.db"
    monkeypatch.setenv("URUGUAY_CLARO_DB_PATH", str(custom_db))
    assert get_db_path() == custom_db


def test_is_readonly_db(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("READONLY_DB", raising=False)
    assert is_readonly_db() is False
    for truthy in ("1", "true", "TRUE", "yes", " Yes "):
        monkeypatch.setenv("READONLY_DB", truthy)
        assert is_readonly_db() is True
    for falsy in ("0", "false", ""):
        monkeypatch.setenv("READONLY_DB", falsy)
        assert is_readonly_db() is False


def test_load_project_env_missing_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("PLAIN", raising=False)
    result = load_project_env(tmp_path / "missing.env")
    assert result == {}


def test_load_project_env_parses_formats_and_precedence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = tmp_path / ".env"
    content = (
        "\ufeff"
        "# leading comment\n"
        "\n"
        "PLAIN=value\n"
        "export EXPORTED = trimmed \n"
        "WITH_COMMENT=bar # trailing note\n"
        "HASH_IN_VALUE=abc#123\n"
        'SPACES="hello world # keep"\n'
        r'ESCAPED="quote:\" slash:\\ nl:\n cr:\r tab:\t"'
        "\n"
        r"LITERAL='keep \n \\ # spaces'"
        "\n"
        "TOKEN=a=b==\n"
        "NO_EQUALS\n"
        "=missing\n"
        "BAD KEY=nope\n"
    )
    env_file.write_text(content, encoding="utf-8")

    monkeypatch.setenv("PLAIN", "from-shell")
    for k in (
        "EXPORTED",
        "WITH_COMMENT",
        "HASH_IN_VALUE",
        "SPACES",
        "ESCAPED",
        "LITERAL",
        "TOKEN",
    ):
        monkeypatch.delenv(k, raising=False)

    loaded = load_project_env(env_file)
    assert loaded["PLAIN"] == "value"
    assert os.environ["PLAIN"] == "from-shell"
    assert os.environ["EXPORTED"] == "trimmed"
    assert os.environ["WITH_COMMENT"] == "bar"
    assert os.environ["HASH_IN_VALUE"] == "abc#123"
    assert os.environ["SPACES"] == "hello world # keep"
    assert os.environ["ESCAPED"] == 'quote:" slash:\\ nl:\n cr:\r tab:\t'
    assert os.environ["LITERAL"] == r"keep \n \\ # spaces"
    assert os.environ["TOKEN"] == "a=b=="

    load_project_env(env_file, override=True)
    assert os.environ["PLAIN"] == "value"


def test_catalog_loaders() -> None:
    orgs = load_organismos_catalog()
    assert len(orgs) >= 20
    assert any(item.get("short_name") == "MSP" for item in orgs)
    curated = load_curated_person_links()
    assert isinstance(curated, dict)
