"""Shared pytest setup.

Importing `api.main` loads the developer's local `.env` into `os.environ`
(runtime/env_file.py). Tests must not depend on it: no real LLM calls (spec
§0.5), no dev endpoints or databases switched on by local settings.

1. While pytest loads this file, before any test module imports `api.main`,
   every project setting is set to "" unless the shell already set it. The
   loader never overrides an existing variable, so `.env` is never applied,
   and "" means "not set" to every reader (`client_from_env`, `create_app`).
2. Every test then starts with those variables removed; a test that needs one
   sets it with `monkeypatch`.
"""

from __future__ import annotations

import os

import pytest

from runtime.env_file import ENV_NAMES

for _name in ENV_NAMES:
    os.environ.setdefault(_name, "")


@pytest.fixture(autouse=True)
def _hide_local_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
