"""Command-line interface for the EDL dispatch agent (spec §6.10).

    python cli.py                          interactive: type an emergency
    python cli.py --status                 fleet table and pending requests
    python cli.py --release INC-0003       free the incident's units (serves the queue)
    python cli.py --discharge INC-0003     return the incident's hospital bed
    python cli.py --reset                  delete and re-seed the database
    python cli.py --parser antlr           parse the rules with the ANTLR parser

Options for every command: --db PATH (default: $EDL_DB, else edl.db next to
this file) and --rules PATH (default: rules/dispatch_rules.edl).

This module only reads input and prints output. Extraction, dispatch,
release and discharge are done by the agent, the engine and the runtime.
Output is plain ASCII, and unencodable characters are replaced, so it works
in any Windows console code page (BUG-001).
"""

from __future__ import annotations

import argparse
import io
import os
import sys
from pathlib import Path
from typing import TextIO

from agent.agent import LABEL_WIDTH, AgentOutcome, DispatchAgent, format_report
from agent.extractor import ExtractionResult
from agent.gazetteer import lookup_name
from agent.incident import TYPES, format_facts
from dsl.db import HOSPITALS, RESOURCES, init_db, reset_db
from dsl.engine import DispatchEngine, RuleSetInvalid
from dsl.executor import UnknownIncident
from dsl.lexer import DSLSyntaxError
from dsl.parser import PARSERS
from runtime.queries import fleet, incident_exists, pending

ROOT = Path(__file__).resolve().parent
RULES = ROOT / "rules" / "dispatch_rules.edl"
QUIT_WORDS = ("quit", "exit")
LOCATION_PROMPT = "Location (place name or sector, e.g. Blue Area or G-9/2): "


def build_parser() -> argparse.ArgumentParser:
    """The argument parser (one command at most; no command = interactive)."""
    p = argparse.ArgumentParser(
        prog="cli.py", description="EDL emergency dispatch agent (command line)."
    )
    command = p.add_mutually_exclusive_group()
    command.add_argument(
        "--status", action="store_true", help="show the fleet and pending requests"
    )
    command.add_argument(
        "--release", metavar="INCIDENT_ID", help="free an incident's units"
    )
    command.add_argument(
        "--discharge", metavar="INCIDENT_ID", help="return an incident's hospital bed"
    )
    command.add_argument(
        "--reset", action="store_true", help="delete and re-seed the database"
    )
    p.add_argument(
        "--parser", choices=PARSERS, default="handwritten", help="EDL parser to use"
    )
    p.add_argument("--db", help="database file (default: $EDL_DB or edl.db)")
    p.add_argument("--rules", default=str(RULES), help="EDL rule file")
    return p


class Console:
    """Line-based input and output on two text streams."""

    def __init__(self, stdin: TextIO, stdout: TextIO) -> None:
        self.stdin = stdin
        self.stdout = stdout

    def say(self, text: str = "") -> None:
        print(text, file=self.stdout)

    def line(self, label: str, value: str) -> None:
        self.say(f"{label:<{LABEL_WIDTH}}: {value}")

    def ask(self, prompt: str) -> str | None:
        """Prompt and read one line; None at end of input."""
        self.stdout.write(prompt)
        self.stdout.flush()
        text = self.stdin.readline()
        if text == "":
            return None
        return text.rstrip("\r\n")


def _label(kind: str, capability: str | None) -> str:
    return kind + (f' WITH "{capability}"' if capability else "")


def _value(value: object) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)


# ---------------------------------------------------------------- interactive


def _show_extraction(con: Console, extraction: ExtractionResult) -> None:
    fields = extraction.fields
    summary = format_facts(fields)
    if "location_name" in fields:
        summary += (
            f" location={fields['location_name']} "
            f"({float(fields['lat']):.4f}, {float(fields['lon']):.4f})"  # type: ignore[arg-type]
        ).rstrip()
    con.line("Extracted", summary.strip() or "-")
    for i, ev in enumerate(extraction.evidence):
        text = f'{ev.field}={_value(ev.value)}  "{ev.text}"'
        if i == 0:
            con.line("Evidence", text)
        else:
            con.say(" " * (LABEL_WIDTH + 2) + text)


def _ask_missing(con: Console, field: str) -> dict[str, object] | None:
    """Ask for one missing required fact; None if the operator gives up."""
    while True:
        if field == "type":
            answer = con.ask(f"Type ({', '.join(TYPES)}): ")
        else:
            answer = con.ask(LOCATION_PROMPT)
        if answer is None or not answer.strip():
            return None
        answer = answer.strip()
        if field == "type":
            if answer.lower() in TYPES:
                return {"type": answer.lower()}
            con.say(f"unknown type '{answer}'")
        elif lookup_name(answer) is not None:
            return {"location": answer}
        else:
            con.say(f"unknown place '{answer}'")


def _show_dispatch(con: Console, outcome: AgentOutcome) -> None:
    assert outcome.result is not None
    con.line("Incident ID", outcome.result.incident_id)
    con.say(format_report(outcome))
    for q in outcome.result.queued:
        con.line(
            "Queued",
            f"{q.count_remaining} {_label(q.kind, q.capability)} "
            f"(request {q.id}, waits for a unit within {q.max_radius_km:g} km)",
        )


def _handle_text(con: Console, agent: DispatchAgent, text: str) -> None:
    overrides: dict[str, object] = {}
    try:
        outcome = agent.handle(text)
    except ValueError as exc:
        con.say(f"error: {exc}")
        return
    _show_extraction(con, outcome.extraction)
    while not outcome.dispatched:
        con.line("Missing", ", ".join(outcome.missing))
        for field in outcome.missing:
            answer = _ask_missing(con, field)
            if answer is None:
                con.say("Cancelled: nothing dispatched.")
                return
            overrides.update(answer)
        try:
            outcome = agent.handle(text, overrides)
        except ValueError as exc:
            con.say(f"error: {exc}")
            return
    _show_dispatch(con, outcome)


def interactive(con: Console, engine: DispatchEngine, parser: str, db: str) -> int:
    """Read emergencies until 'quit', end of input or Ctrl+C."""
    agent = DispatchAgent(engine)
    con.say(
        f"EDL dispatch console - {len(engine.program.rules)} rules loaded "
        f"({parser} parser), database {db}"
    )
    con.say("Describe the emergency, or type 'quit' to leave.")
    try:
        while True:
            text = con.ask("> ")
            if text is None or text.strip().lower() in QUIT_WORDS:
                break
            if text.strip():
                _handle_text(con, agent, text.strip())
                con.say()
    except KeyboardInterrupt:
        con.say()
    con.say("Bye.")
    return 0


# ---------------------------------------------------------------- commands


def show_status(con: Console, db: str) -> int:
    """Print the fleet table, then the pending requests (oldest first)."""
    header = ("Unit", "Kind", "Capabilities", "Station", "Status", "Incident")
    rows = [
        (
            u.id,
            u.kind,
            ",".join(u.capabilities),
            u.station,
            u.status,
            u.incident_id or "-",
        )
        for u in fleet(db)
    ]
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(len(header))]
    for row in [header, tuple("-" * w for w in widths), *rows]:
        con.say("  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip())
    waiting = pending(db)
    con.say()
    if not waiting:
        con.say("Pending requests: none")
        return 0
    con.say(f"Pending requests: {len(waiting)} (served oldest first)")
    for q in waiting:
        con.say(
            f"  request {q.id}  {q.incident_id}  {q.count_remaining} "
            f"{_label(q.kind, q.capability)}  within {q.max_radius_km:g} km  "
            f"since {q.created_at}"
        )
    return 0


def release(con: Console, engine: DispatchEngine, db: str, incident_id: str) -> int:
    """Release an incident and show which pending requests its units served."""
    try:
        result = engine.release(incident_id)
    except UnknownIncident:
        con.say(f"error: unknown incident {incident_id}")
        return 1
    if not result.released and not result.cancelled:
        con.say(f"{incident_id} has no units assigned; nothing to release.")
        return 0
    con.line("Released", ", ".join(result.released) or "-")
    for s in result.served:
        con.line(
            "Served",
            f"{s.resource_id} -> {s.incident_id} (request {s.request_id}, "
            f"{s.distance_km:.1f} km, {s.remaining} still needed)",
        )
    for c in result.cancelled:
        con.line(
            "Cancelled",
            f"request {c.id}: {c.count_remaining} {_label(c.kind, c.capability)}",
        )
    con.line("Pending", f"{len(pending(db))} request(s) waiting")
    return 0


def discharge(con: Console, engine: DispatchEngine, db: str, incident_id: str) -> int:
    """Return the hospital bed held for an incident."""
    if not incident_exists(db, incident_id):
        con.say(f"error: unknown incident {incident_id}")
        return 1
    bed = engine.discharge(incident_id)
    if bed is None:
        con.say(
            f"{incident_id} holds no hospital bed "
            "(none was reserved, or it was already discharged)."
        )
    else:
        con.line(
            "Discharged",
            f"{incident_id}, bed returned to {bed.hospital_id} ({bed.unit})",
        )
    return 0


def _make_safe(stream: object) -> None:
    # never crash on a character the console code page cannot encode (BUG-001)
    if isinstance(stream, io.TextIOWrapper):
        stream.reconfigure(errors="replace")


def main(
    argv: list[str] | None = None,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """Run one CLI command; returns the exit code (0 ok, 1 error).

    Raises
    ------
    SystemExit
        With code 2 on a usage error (argparse).
    """
    if stdin is None:
        _make_safe(sys.stdin)
    if stdout is None:
        _make_safe(sys.stdout)
    con = Console(stdin or sys.stdin, stdout or sys.stdout)
    args = build_parser().parse_args(argv)
    db = args.db or os.environ.get("EDL_DB") or str(ROOT / "edl.db")

    if args.reset:
        reset_db(db)
        con.say(
            f"Database {db} reset: {len(RESOURCES)} units, "
            f"{len(HOSPITALS)} hospitals, no incidents."
        )
        return 0
    if not os.path.exists(db):
        init_db(db)
    if args.status:
        return show_status(con, db)

    try:
        engine = DispatchEngine.from_file(args.rules, db, parser=args.parser)
    except (OSError, DSLSyntaxError, RuleSetInvalid) as exc:
        con.say(f"error: cannot load rules from {args.rules}: {exc}")
        return 1
    if args.release:
        return release(con, engine, db, args.release)
    if args.discharge:
        return discharge(con, engine, db, args.discharge)
    return interactive(con, engine, args.parser, db)


if __name__ == "__main__":
    sys.exit(main())
