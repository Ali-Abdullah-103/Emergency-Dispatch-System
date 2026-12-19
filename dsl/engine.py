"""Facade: load + validate a rule file once, then dispatch incidents."""
from pathlib import Path
from .parser import parse
from .validator import validate
from .executor import dispatch, DispatchResult


class RuleSetInvalid(Exception):
    def __init__(self, errors):
        super().__init__("rule set failed validation:\n" + "\n".join(map(str, errors)))
        self.errors = errors


class DispatchEngine:
    def __init__(self, source: str, db_path: str):
        self.program = parse(source)               # syntax
        errors = validate(self.program)            # static semantics / specs
        if errors:
            raise RuleSetInvalid(errors)
        self.db_path = db_path

    @classmethod
    def from_file(cls, path, db_path):
        return cls(Path(path).read_text(encoding="utf-8"), db_path)

    def handle(self, incident: dict) -> DispatchResult:
        return dispatch(self.db_path, self.program, incident)
