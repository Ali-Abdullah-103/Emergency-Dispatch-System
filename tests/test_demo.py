"""Regression tests for the command-line demo (docs/BUGS.md, BUG-001).

Partitions
----------
stdout encoding : UTF-8 · legacy Windows code page (cp1252) that cannot
                  encode the AST tree characters (U+251C, U+2500, U+2514)
flags           : none · --ast
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("encoding", ["utf-8", "cp1252"])
@pytest.mark.parametrize("flags", [[], ["--ast"]])
def test_demo_runs_whatever_the_stdout_encoding(
    encoding: str, flags: list[str], tmp_path: Path
) -> None:
    env = {
        **os.environ,
        "PYTHONIOENCODING": encoding,
        "EDL_DEMO_DB": str(tmp_path / "demo.db"),
    }
    proc = subprocess.run(
        [sys.executable, str(ROOT / "demo.py"), *flags],
        cwd=ROOT,
        env=env,
        capture_output=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr.decode(errors="replace")
    out = proc.stdout.decode("utf-8")
    assert "Loaded and validated 12 rules." in out
    if "--ast" in flags:
        assert "Rule('cardiac_arrest', priority=90)" in out
