"""Load local settings from a git-ignored `.env` file (no extra dependency).

The backend (`api/main.py`) and `scripts/eval_extractors.py` call
`load_env_file(ROOT / ".env")` at startup, so API keys and options can live in
`.env` instead of being typed into every shell. Variables already set in the
environment always win, so a shell `$env:EDL_DEV = "0"` still overrides the
file. The README lists every setting; `.env` itself is never committed.
"""

from __future__ import annotations

import os
from collections.abc import MutableMapping
from pathlib import Path

ENV_NAMES: tuple[str, ...] = (
    "EDL_LLM_PROVIDER",
    "EDL_LLM_MODEL",
    "EDL_LLM_BASE_URL",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "EDL_DEV",
    "EDL_DB",
    "EDL_RULES",
    "EDL_APPROVED_RULES",
)
"""Every setting the project reads from the environment (listed in the README)."""


def _value(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    comment = raw.find(" #")
    return raw[:comment].rstrip() if comment != -1 else raw


def load_env_file(
    path: Path, environ: MutableMapping[str, str] | None = None
) -> list[str]:
    """Set variables from a ``KEY=value`` file, never overriding existing ones.

    Parameters
    ----------
    path : Path
        The `.env` file; a missing file is not an error.
    environ : MutableMapping[str, str], optional
        Where to set the variables (default: `os.environ`).

    Returns
    -------
    list[str]
        Names that were set, in file order.

    Notes
    -----
    Pre: none.
    Post: for every valid ``KEY=value`` line (optionally ``export KEY=value``)
    whose KEY was not already in `environ`, ``environ[KEY]`` is the value with
    surrounding quotes removed, or, unquoted, with a trailing `` # comment``
    removed. Blank lines, ``#`` comments, lines without ``=`` and names that are
    not identifiers are skipped. A UTF-8 byte-order mark is ignored.
    """
    env = os.environ if environ is None else environ
    if not path.is_file():
        return []
    names: list[str] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        if text.startswith("export "):
            text = text[len("export ") :].lstrip()
        key, sep, raw = text.partition("=")
        key = key.strip()
        if not sep or not key.isidentifier() or key in env:
            continue
        env[key] = _value(raw)
        names.append(key)
    return names
