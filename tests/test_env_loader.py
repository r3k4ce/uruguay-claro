"""Unit and wiring tests for the zero-dependency .env loader."""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
WIRED_MODULES = (
    "db.py",
    "app.py",
    "rag.py",
    "embeddings.py",
    "ingest.py",
    "updater.py",
    "fuentes_estado.py",
)


def _import_env_loader():
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    import env_loader  # type: ignore

    return env_loader


def _uses_os_environ(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if (
            isinstance(child, ast.Attribute)
            and child.attr == "environ"
            and isinstance(child.value, ast.Name)
            and child.value.id == "os"
        ):
            return True
    return False


def _is_load_dotenv_call(node: ast.stmt) -> bool:
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        return False
    func = node.value.func
    return isinstance(func, ast.Name) and func.id == "load_dotenv"


class TestEnvLoader(unittest.TestCase):
    def test_missing_file_returns_empty_dict(self) -> None:
        env_loader = _import_env_loader()
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "does-not-exist.env"
            with mock.patch.dict(os.environ, {}, clear=True):
                result = env_loader.load_dotenv(missing)
                self.assertEqual(result, {})
                self.assertEqual(dict(os.environ), {})

    def test_parses_basic_export_comments_bom_and_skips_invalid(self) -> None:
        env_loader = _import_env_loader()
        content = (
            "\ufeff"
            "# leading comment\n"
            "\n"
            "   # indented comment\n"
            "PLAIN=value\n"
            "export EXPORTED = trimmed \n"
            "NO_EQUALS_HERE\n"
            "=missing_key\n"
            "BAD KEY=nope\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(content, encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                loaded = env_loader.load_dotenv(env_file)
                self.assertEqual(
                    loaded,
                    {"PLAIN": "value", "EXPORTED": "trimmed"},
                )
                self.assertEqual(os.environ["PLAIN"], "value")
                self.assertEqual(os.environ["EXPORTED"], "trimmed")

    def test_unquoted_inline_comments(self) -> None:
        env_loader = _import_env_loader()
        content = "WITH_COMMENT=bar # trailing note\nHASH_IN_VALUE=abc#123\n"
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(content, encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                loaded = env_loader.load_dotenv(env_file)
                self.assertEqual(
                    loaded,
                    {"WITH_COMMENT": "bar", "HASH_IN_VALUE": "abc#123"},
                )

    def test_double_quoted_values_and_escapes(self) -> None:
        env_loader = _import_env_loader()
        content = (
            'SPACES="hello world # keep"\n'
            r'ESCAPED="quote:\" slash:\\ nl:\n cr:\r tab:\t literal_nl:\\n"'
            "\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(content, encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                loaded = env_loader.load_dotenv(env_file)
                self.assertEqual(loaded["SPACES"], "hello world # keep")
                self.assertEqual(
                    loaded["ESCAPED"],
                    'quote:" slash:\\ nl:\n cr:\r tab:\t literal_nl:\\n',
                )

    def test_single_quoted_values_are_literal(self) -> None:
        env_loader = _import_env_loader()
        content = r"LITERAL='keep \n \\ # spaces here'" + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(content, encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                loaded = env_loader.load_dotenv(env_file)
                self.assertEqual(loaded["LITERAL"], r"keep \n \\ # spaces here")

    def test_preserves_equals_in_values(self) -> None:
        env_loader = _import_env_loader()
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text("TOKEN=a=b==\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                loaded = env_loader.load_dotenv(env_file)
                self.assertEqual(loaded["TOKEN"], "a=b==")
                self.assertEqual(os.environ["TOKEN"], "a=b==")

    def test_override_precedence(self) -> None:
        env_loader = _import_env_loader()
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text("API_KEY=from-file\nNEW_KEY=added\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"API_KEY": "from-shell"}, clear=True):
                env_loader.load_dotenv(env_file)
                self.assertEqual(os.environ["API_KEY"], "from-shell")
                self.assertEqual(os.environ["NEW_KEY"], "added")

            with mock.patch.dict(os.environ, {"API_KEY": "from-shell"}, clear=True):
                env_loader.load_dotenv(env_file, override=True)
                self.assertEqual(os.environ["API_KEY"], "from-file")
                self.assertEqual(os.environ["NEW_KEY"], "added")


class TestEnvLoaderWiring(unittest.TestCase):
    def test_modules_call_load_dotenv_before_environ_access(self) -> None:
        for filename in WIRED_MODULES:
            path = REPO_ROOT / filename
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=filename)

            load_idx: int | None = None
            first_env_idx: int | None = None
            for idx, stmt in enumerate(tree.body):
                if load_idx is None and _is_load_dotenv_call(stmt):
                    load_idx = idx
                if first_env_idx is None and _uses_os_environ(stmt):
                    first_env_idx = idx

            self.assertIsNotNone(
                load_idx,
                f"{filename} must invoke load_dotenv() at module top level",
            )
            if first_env_idx is not None:
                self.assertLess(
                    load_idx,
                    first_env_idx,
                    f"{filename} must call load_dotenv() before accessing os.environ",
                )

    def test_db_module_imports_cleanly_in_subprocess(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-c", "import db; print(db.DB_PATH.name)"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "uruguay_claro.db")


if __name__ == "__main__":
    unittest.main()
