"""Facade: load + validate a rule file once, then dispatch incidents."""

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
from .parser import parse
from .validator import validate


class RuleSetInvalid(Exception):
    def __init__(self, errors):
        super().__init__("rule set failed validation:\n" + "\n".join(map(str, errors)))
        self.errors = errors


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

    def handle(self, incident: dict) -> DispatchResult:
        return dispatch(self.db_path, self.program, incident, bus=self.bus)

    def release(self, incident_id: str) -> ReleaseResult:
        """Free the incident's units and serve the pending queue with them."""
        return release_incident(self.db_path, incident_id, bus=self.bus)

    def discharge(self, incident_id: str) -> BedRelease | None:
        """Return the incident's hospital bed, if it still holds one."""
        return discharge_patient(self.db_path, incident_id, bus=self.bus)
