"""Tests for the command-line interface (cli.py, spec §6.10).

The CLI is driven through `cli.main(argv, stdin, stdout)` with scripted input,
and through a subprocess for the real-terminal cases (encoding, Ctrl+C-free
exit on end of input).

Partitions
----------
command      : interactive · --status · --release · --discharge · --reset ·
               --parser {handwritten, antlr} · two commands at once (usage
               error) · unknown parser (usage error)
interactive  : §1.1 sentence (exact report) · nothing missing · location missing
               -> answered with a place · answered with an unknown place (asked
               again) · answered blank (cancelled) · type and location missing ·
               text too long (error, loop continues) · blank line (ignored) ·
               'quit' · end of input · Ctrl+C
dispatch out : assignments · hospital · notifications · shortfall + queued
release      : known incident serving a pending request FCFS · nothing to free
               · unknown id (exit 1)
discharge    : bed returned · no bed held · unknown id (exit 1)
status       : fresh fleet · after a dispatch (assigned, incident id) · pending
database     : created on first use · reset re-seeds
encoding     : output is ASCII; runs with a cp1252 stdout (BUG-001)
"""

import io
import os
import subprocess
import sys
from pathlib import Path
from typing import TextIO, cast

import pytest

import cli
from tests.test_agent import SPEC_REPORT, SPEC_SENTENCE

ROOT = Path(__file__).resolve().parent.parent
HEART = "Heart attack in Blue Area"


@pytest.fixture
def db(tmp_path: Path) -> str:
    return str(tmp_path / "cli.db")


def run_cli(
    args: list[str], db: str, lines: list[str] | None = None
) -> tuple[int, str]:
    stdin = io.StringIO("".join(f"{line}\n" for line in (lines or [])))
    stdout = io.StringIO()
    code = cli.main([*args, "--db", db], stdin=stdin, stdout=stdout)
    return code, stdout.getvalue()


def dispatch(db: str, *texts: str) -> str:
    code, out = run_cli([], db, [*texts, "quit"])
    assert code == 0, out
    return out


# ---------------- interactive ----------------


def test_spec_example_prints_the_spec_report(db: str) -> None:
    out = dispatch(db, SPEC_SENTENCE)
    assert SPEC_REPORT in out
    assert "Incident ID: INC-0001" in out
    assert "type=fire" in out and '"14th floor"' in out  # evidence shown
    assert '"Blue Area"' in out and '"2 people injured"' in out


def test_banner_names_rules_parser_and_database(db: str) -> None:
    out = dispatch(db)
    assert "12 rules loaded (handwritten parser)" in out
    assert db in out


def test_antlr_parser_gives_the_same_report(db: str) -> None:
    code, out = run_cli(["--parser", "antlr"], db, [SPEC_SENTENCE, "quit"])
    assert code == 0
    assert "12 rules loaded (antlr parser)" in out and SPEC_REPORT in out


def test_missing_location_is_asked_for(db: str) -> None:
    code, out = run_cli([], db, ["Car crash, three people injured", "G-9", "quit"])
    assert code == 0
    assert "Missing    : location" in out
    assert "Location (place name or sector" in out
    assert "Rules fired: accident_major" in out
    assert "location=G-9" in out


def test_unknown_place_is_asked_again(db: str) -> None:
    code, out = run_cli(
        [], db, ["Car crash, three people injured", "Atlantis", "Blue Area", "quit"]
    )
    assert code == 0
    assert "unknown place 'Atlantis'" in out
    assert out.count("Location (place name or sector") == 2
    assert "Rules fired: accident_major" in out


def test_blank_answer_cancels_the_incident(db: str) -> None:
    code, out = run_cli([], db, ["Car crash, three people injured", "", "quit"])
    assert code == 0
    assert "Cancelled: nothing dispatched." in out
    assert "Rules fired" not in out
    code, status = run_cli(["--status"], db)
    assert "assigned" not in status


def test_type_and_location_both_asked(db: str) -> None:
    code, out = run_cli([], db, ["Please hurry!", "boat", "medical", "F-6", "quit"])
    assert code == 0
    assert "Missing    : type, location" in out
    assert "unknown type 'boat'" in out
    assert "location=F-6" in out and "Incident ID: INC-0001" in out


def test_shortfall_and_queue_are_shown(db: str) -> None:
    out = dispatch(db, *[HEART] * 5)
    assert 'Shortfall  : needed 1 ambulance WITH "ALS", assigned 0' in out
    assert 'Queued     : 1 ambulance WITH "ALS"' in out
    assert "supervisor" in out


def test_text_too_long_is_reported_and_loop_continues(db: str) -> None:
    out = dispatch(db, "x" * 1001, HEART)
    assert "error:" in out and "Incident ID: INC-0001" in out


@pytest.mark.parametrize("ending", [["quit"], ["exit"], []])
def test_loop_ends_cleanly(db: str, ending: list[str]) -> None:
    code, out = run_cli([], db, ["", *ending])
    assert code == 0 and out.rstrip().endswith("Bye.")


def test_ctrl_c_exits_cleanly(db: str) -> None:
    class Interrupting:
        """A stdin whose next read is interrupted by Ctrl+C."""

        def readline(self) -> str:
            raise KeyboardInterrupt

    stdout = io.StringIO()
    code = cli.main(["--db", db], stdin=cast(TextIO, Interrupting()), stdout=stdout)
    assert code == 0 and stdout.getvalue().rstrip().endswith("Bye.")


# ---------------- status / release / discharge / reset ----------------


def test_status_on_a_fresh_database(db: str) -> None:
    assert not os.path.exists(db)
    code, out = run_cli(["--status"], db)
    assert code == 0 and os.path.exists(db)
    lines = out.splitlines()
    assert lines[0].split() == [
        "Unit",
        "Kind",
        "Capabilities",
        "Station",
        "Status",
        "Incident",
    ]
    assert sum(" available " in line for line in lines) == 31
    assert "AMB-01" in out and "ladder,rescue" in out and "Chak Shahzad" in out
    assert "Pending requests: none" in out


def test_status_after_dispatch(db: str) -> None:
    dispatch(db, *[HEART] * 5)
    code, out = run_cli(["--status"], db)
    row = next(line for line in out.splitlines() if line.startswith("AMB-03"))
    assert "assigned" in row and "INC-0001" in row
    assert "Pending requests: 1" in out and "INC-0005" in out


def test_release_serves_the_pending_queue(db: str) -> None:
    dispatch(db, *[HEART] * 5)
    code, out = run_cli(["--release", "INC-0001"], db)
    assert code == 0
    assert "Released   : AMB-03" in out
    assert "Served     : AMB-03 -> INC-0005" in out
    code, status = run_cli(["--status"], db)
    row = next(line for line in status.splitlines() if line.startswith("AMB-03"))
    assert "INC-0005" in row and "Pending requests: none" in status


def test_release_with_nothing_assigned(db: str) -> None:
    dispatch(db, HEART)
    run_cli(["--release", "INC-0001"], db)
    code, out = run_cli(["--release", "INC-0001"], db)
    assert code == 0 and "INC-0001 has no units assigned" in out


@pytest.mark.parametrize("command", ["--release", "--discharge"])
def test_unknown_incident(db: str, command: str) -> None:
    dispatch(db, HEART)
    code, out = run_cli([command, "INC-9999"], db)
    assert code == 1 and "error: unknown incident INC-9999" in out


def test_discharge_returns_the_bed(db: str) -> None:
    dispatch(db, HEART)
    code, out = run_cli(["--discharge", "INC-0001"], db)
    assert code == 0
    assert "Discharged : INC-0001, bed returned to H-PIMS (cardiac)" in out
    code, out = run_cli(["--discharge", "INC-0001"], db)
    assert code == 0 and "INC-0001 holds no hospital bed" in out


def test_reset_reseeds(db: str) -> None:
    dispatch(db, *[HEART] * 5)
    code, out = run_cli(["--reset"], db)
    assert code == 0 and "31 units, 5 hospitals" in out
    code, status = run_cli(["--status"], db)
    assert " assigned " not in status and "Pending requests: none" in status
    assert "Incident ID: INC-0001" in dispatch(db, HEART)


@pytest.mark.parametrize(
    "args", [["--status", "--reset"], ["--parser", "yacc"], ["--release"]]
)
def test_usage_errors(db: str, args: list[str], capsys: pytest.CaptureFixture) -> None:
    with pytest.raises(SystemExit) as exc:
        run_cli(args, db)
    assert exc.value.code == 2


# ---------------- encoding ----------------


def test_output_is_ascii(db: str) -> None:
    out = dispatch(
        db, SPEC_SENTENCE, "Car crash, three people injured", "G-9", *[HEART] * 5
    )
    out += run_cli(["--status"], db)[1] + run_cli(["--release", "INC-0001"], db)[1]
    assert out.isascii()


@pytest.mark.parametrize("encoding", ["cp1252", "utf-8"])
def test_real_terminal_session(encoding: str, tmp_path: Path) -> None:
    env = {**os.environ, "PYTHONIOENCODING": encoding, "EDL_DB": str(tmp_path / "t.db")}
    script = f"{SPEC_SENTENCE} \u2014 hurry \U0001f525\n"  # dash and emoji in input
    proc = subprocess.run(
        [sys.executable, str(ROOT / "cli.py")],
        cwd=ROOT,
        env=env,
        input=script.encode("utf-8"),
        capture_output=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr.decode(errors="replace")
    out = proc.stdout.decode(encoding)
    assert "Rules fired: burn_victims, trapped_persons, fire_highrise" in out
    assert out.rstrip().endswith("Bye.")
    status = subprocess.run(
        [sys.executable, str(ROOT / "cli.py"), "--status"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        timeout=60,
    )
    assert status.returncode == 0 and b"INC-0001" in status.stdout
