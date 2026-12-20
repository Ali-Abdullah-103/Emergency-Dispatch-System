"""Tests for the local `.env` loader (runtime/env_file.py).

Partitions
----------
file          : missing (nothing set) · present
lines         : KEY=value · blank · comment · no '=' (ignored) · `export KEY=v` ·
                invalid name (ignored) · value containing '='
values        : plain · empty · "double" / 'single' quoted (quotes removed) ·
                unquoted with trailing ` # comment` (comment removed)
precedence    : variable already set (kept, not overridden) · not set (set)
encoding      : UTF-8 with a byte-order mark (Notepad / PowerShell)
isolation     : the autouse fixture in conftest.py hides LLM and backend
                variables from every test
"""

from __future__ import annotations

import os
from pathlib import Path

from runtime.env_file import ENV_NAMES, load_env_file


def test_missing_file_sets_nothing(tmp_path: Path) -> None:
    env: dict[str, str] = {}
    assert load_env_file(tmp_path / "nope.env", env) == []
    assert env == {}


def test_parses_lines_and_values(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text(
        "# comment line\n"
        "\n"
        "EDL_LLM_PROVIDER=openai_compatible\n"
        "EMPTY=\n"
        'DOUBLE="has spaces"\n'
        "SINGLE='x # not a comment'\n"
        "INLINE=value # trailing comment\n"
        "export EXPORTED=yes\n"
        "URL=https://api.example.com/v1?a=b\n"
        "no equals sign here\n"
        "1BAD=ignored\n",
        encoding="utf-8",
    )
    env: dict[str, str] = {}
    names = load_env_file(path, env)
    assert env == {
        "EDL_LLM_PROVIDER": "openai_compatible",
        "EMPTY": "",
        "DOUBLE": "has spaces",
        "SINGLE": "x # not a comment",
        "INLINE": "value",
        "EXPORTED": "yes",
        "URL": "https://api.example.com/v1?a=b",
    }
    assert names == list(env)


def test_existing_variables_win(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("EDL_DEV=1\nEDL_DB=file.db\n", encoding="utf-8")
    env = {"EDL_DEV": "0"}
    assert load_env_file(path, env) == ["EDL_DB"]
    assert env == {"EDL_DEV": "0", "EDL_DB": "file.db"}


def test_byte_order_mark_is_ignored(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("EDL_LLM_MODEL=m\n", encoding="utf-8-sig")
    env: dict[str, str] = {}
    load_env_file(path, env)
    assert env == {"EDL_LLM_MODEL": "m"}


def test_tests_never_see_local_settings() -> None:
    for name in ENV_NAMES:
        assert name not in os.environ
