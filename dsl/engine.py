"""Facade: load + validate a rule file once, then dispatch incidents."""

from collections.abc import Iterable
from pathlib import Path

from runtime.events import EventBus, default_bus

from .executor import (
    BedRelease,
    DispatchResult,
    ReleaseResult,
    discharge_patient,
    dispatch,
    release_incident,
)
from .ast_nodes import Program, Rule
from .parser import parse
from .validator import validate


class RuleSetInvalid(Exception):
    def __init__(self, errors):
        super().__init__("rule set failed validation:\n" + "\n".join(map(str, errors)))
        self.errors = errors


def load_rule_program(paths: Iterable, parser: str = "handwritten") -> Program:
    """Parse several rule files into one Program, in the order given.

    Parameters
    ----------
    paths : iterable of path-like
        Rule files, e.g. ``[dispatch_rules.edl, approved_generated.edl]``.
    parser : {"handwritten", "antlr"}
        Front end used for every file.

    Returns
    -------
    Program
        The rules of every file, file by file. The result is not validated.

    Raises
    ------
    FileNotFoundError
        If a file does not exist.
    DSLSyntaxError
        If a file is not valid EDL.

    Notes
    -----
    Pre: none. Post: each file is parsed on its own, so every rule keeps the
    line number it has in its own file; a file holding only blank lines and
    comments contributes no rules (an empty approved file is allowed).
    """
    rules: list[Rule] = []
    for path in paths:
        source = Path(path).read_text(encoding="utf-8")
        if _has_rules(source):
            rules.extend(parse(source, parser=parser).rules)
    return Program(tuple(rules))


def _has_rules(source: str) -> bool:
    for line in source.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return True
    return False


class DispatchEngine:
    def __init__(
        self,
        source: str,
        db_path: str,
        bus: EventBus | None = None,
        parser: str = "handwritten",
    ):
        self.program = parse(source, parser=parser)  # syntax
        errors = validate(self.program)  # static semantics / specs
        if errors:
            raise RuleSetInvalid(errors)
        self.db_path = db_path
        self.bus = bus or default_bus()

    @classmethod
    def from_files(
        cls,
        paths: Iterable,
        db_path,
        bus: EventBus | None = None,
        parser: str = "handwritten",
    ) -> "DispatchEngine":
        """Load and validate the rules of several files as one rule set.

        Raises
        ------
        RuleSetInvalid
            If the combined rules fail validation, e.g. one rule name is
            used in two files.

        Notes
        -----
        Pre: every path exists. Post: `program` holds the rules of all files
        in order (see `load_rule_program`) and passes `validate`.
        """
        engine = cls.__new__(cls)
        engine.program = Program(())
        engine.db_path = db_path
        engine.bus = bus or default_bus()
        engine.reload_program(load_rule_program(paths, parser=parser))
        return engine

    @classmethod
    def from_file(
        cls,
        path,
        db_path,
        bus: EventBus | None = None,
        parser: str = "handwritten",
    ) -> "DispatchEngine":
        """Load rules from a file; `parser` is "handwritten" or "antlr"."""
        return cls(
            Path(path).read_text(encoding="utf-8"), db_path, bus=bus, parser=parser
        )

    def reload_program(self, program: Program) -> None:
        """Replace the rule set while the engine keeps running.

        Raises
        ------
        RuleSetInvalid
            If `program` fails validation; the old rules then stay in force.

        Notes
        -----
        Pre: none. Post: `self.program is program` and it passes `validate`.
        Swapping one reference is atomic, so a dispatch running in another
        thread finishes with whichever complete rule set it started with.
        """
        errors = validate(program)
        if errors:
            raise RuleSetInvalid(errors)
        self.program = program

    def handle(self, incident: dict) -> DispatchResult:
        return dispatch(self.db_path, self.program, incident, bus=self.bus)

    def release(self, incident_id: str) -> ReleaseResult:
        """Free the incident's units and serve the pending queue with them."""
        return release_incident(self.db_path, incident_id, bus=self.bus)

    def discharge(self, incident_id: str) -> BedRelease | None:
        """Return the incident's hospital bed, if it still holds one."""
        return discharge_patient(self.db_path, incident_id, bus=self.bus)
