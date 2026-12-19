"""The agent loop (spec §4), rules only:

    perceive        text -> ExtractionResult           (Extractor)
    verify input    fields + operator overrides -> Incident, or "missing: ..."
    decide + act    Incident.as_facts() -> DispatchEngine (interpreter + executor)
    verify outcome  postconditions on the DispatchResult

The agent never chooses units itself: the EDL rules decide what is needed and
the executor decides which units go.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from agent.extractor import ExtractionResult, Extractor, RuleBasedExtractor
from agent.gazetteer import lookup_name
from agent.incident import Incident, format_facts
from dsl.engine import DispatchEngine
from dsl.executor import DispatchResult

LABEL_WIDTH = 11  # "Rules fired"


class OutcomeError(AssertionError):
    """A dispatch result broke a postcondition: a bug in the engine, not bad input."""


@dataclass(frozen=True)
class AgentOutcome:
    """Result of handling one operator message.

    AF: the operator's `text`, what the extractor read from it, the required
        facts still `missing`, and - once nothing is missing - the Incident
        that was dispatched and the engine's result.
    RI: (incident is None) == (result is None) == (len(missing) > 0).
    """

    text: str
    extraction: ExtractionResult
    missing: tuple[str, ...]
    incident: Incident | None
    result: DispatchResult | None

    def __post_init__(self) -> None:
        if not (self.incident is None) == (self.result is None) == bool(self.missing):
            raise ValueError("an outcome is either incomplete or fully dispatched")

    @property
    def dispatched(self) -> bool:
        """True iff the incident was complete and sent to the engine."""
        return self.result is not None


class DispatchAgent:
    """Operator text -> dispatched incident, through the EDL engine."""

    def __init__(self, engine: DispatchEngine, extractor: Extractor | None = None):
        """
        Parameters
        ----------
        engine : DispatchEngine
            Loaded, validated rule set bound to a database.
        extractor : Extractor, optional
            Defaults to RuleBasedExtractor.
        """
        self.engine = engine
        self.extractor: Extractor = extractor or RuleBasedExtractor()

    def perceive(self, text: str) -> ExtractionResult:
        """Extract incident fields from operator text.

        Pre: text non-blank, at most 1000 characters (else ValueError).
        Post: as Extractor.extract.
        """
        return self.extractor.extract(text)

    def handle(
        self, text: str, overrides: Mapping[str, object] | None = None
    ) -> AgentOutcome:
        """Run the whole loop for one operator message.

        Parameters
        ----------
        text : str
            What the operator typed; becomes Incident.description.
        overrides : Mapping[str, object], optional
            Operator corrections and answers to "missing" follow-ups, keyed by
            Incident field name. The extra key ``"location"`` takes a place name
            or sector (e.g. ``"G-9/2"``) and sets lat, lon and location_name.
            Overrides win over extracted values.

        Returns
        -------
        AgentOutcome
            If type or location is still missing: missing non-empty, nothing
            dispatched, database untouched. Otherwise the dispatched incident
            and its DispatchResult.

        Raises
        ------
        ValueError
            If text breaks the extractor's precondition, an override names an
            unknown place or field, or the merged facts break Incident's rep
            invariant.
        OutcomeError
            If the engine's result breaks a postcondition (see verify_outcome).

        Notes
        -----
        Pre: text non-blank, at most 1000 characters.
        Post: outcome.dispatched iff no required fact is missing; when
        dispatched, the result satisfies verify_outcome.
        """
        extraction = self.perceive(text)
        facts: dict[str, object] = dict(extraction.fields)
        facts.update(_expand_overrides(overrides or {}))
        missing = tuple(
            req
            for req, present in (
                ("type", "type" in facts),
                ("location", "lat" in facts),
            )
            if not present
        )
        if missing:
            return AgentOutcome(text, extraction, missing, None, None)
        incident = Incident.from_mapping({**facts, "description": text})
        result = self.engine.handle(incident.as_facts())
        self.verify_outcome(result)
        return AgentOutcome(text, extraction, (), incident, result)

    def verify_outcome(self, result: DispatchResult) -> None:
        """Check the executor's postconditions on one result.

        Raises
        ------
        OutcomeError
            If a unit appears twice; a request got more units than it asked
            for; unit shortfalls do not match the under-filled requests; or a
            unit or hospital shortfall was not escalated to the supervisor.

        Notes
        -----
        Pre: result was produced by the engine for one incident.
        Post: returns normally iff all checks above hold. The checks run after
        the transaction committed: a failure signals a bug, it does not undo
        the dispatch. DispatchResult checks the same invariant when it is
        built; this re-check guards against results changed afterwards.
        """
        ids = [a.resource_id for a in result.assignments]
        twice = sorted(i for i, n in Counter(ids).items() if n > 1)
        if twice:
            raise OutcomeError(f"unit(s) assigned twice: {', '.join(twice)}")
        got = Counter((a.kind, a.capability) for a in result.assignments)
        underfilled = 0
        for key, requested in result.plan.requests.items():
            if got[key] > requested:
                raise OutcomeError(f"{key} got {got[key]}, more than requested")
            underfilled += got[key] < requested
        unit_shortfalls = len(result.shortfalls)
        if unit_shortfalls != underfilled:
            raise OutcomeError(
                f"{underfilled} under-filled request(s) but "
                f"{unit_shortfalls} unit shortfall(s) recorded"
            )
        if (result.shortfalls or result.hospital_shortfall) and (
            "supervisor" not in notified_targets(result)
        ):
            raise OutcomeError("shortfall not escalated to supervisor")


def _expand_overrides(overrides: Mapping[str, object]) -> dict[str, object]:
    out = {k: v for k, v in overrides.items() if k != "location"}
    if "location" in overrides:
        name = overrides["location"]
        place = lookup_name(name) if isinstance(name, str) else None
        if place is None:
            raise ValueError(f"unknown place {name!r}")
        out.update(lat=place.lat, lon=place.lon, location_name=place.name)
    return out


def notified_targets(result: DispatchResult) -> list[str]:
    """Targets notified for this incident, in notification order."""
    return [n.split(":", 1)[0] for n in result.notifications]


def _line(label: str, value: str) -> str:
    return f"{label:<{LABEL_WIDTH}}: {value}"


def format_report(outcome: AgentOutcome) -> str:
    """Render an outcome in the spec §1.1 format.

    Returns
    -------
    str
        Dispatched: Incident / Rules fired / Assigned / [Hospital] /
        [Shortfall ...] / [Notify] lines. Incomplete: Extracted / Missing lines.
    """
    if outcome.incident is None or outcome.result is None:
        return "\n".join(
            [
                _line("Extracted", format_facts(outcome.extraction.fields) or "-"),
                _line("Missing", ", ".join(outcome.missing)),
            ]
        )
    r = outcome.result
    lines = [
        _line("Incident", outcome.incident.summary()),
        _line("Rules fired", ", ".join(r.plan.fired_rules) or "(none)"),
    ]
    units = [
        f"{a.resource_id} {a.kind}{f' [{a.capability}]' if a.capability else ''} "
        f"{a.station} {a.distance_km:.1f} km"
        for a in r.assignments
    ] or ["(none)"]
    lines.append(_line("Assigned", units[0]))
    lines += [" " * (LABEL_WIDTH + 2) + u for u in units[1:]]
    if r.hospital:
        h = r.hospital
        lines.append(
            _line("Hospital", f"{h['name']} ({h['unit']}), {h['distance_km']:.1f} km")
        )
    lines += [_line("Shortfall", s) for s in r.all_shortfalls()]
    targets = notified_targets(r)
    if targets:
        lines.append(_line("Notify", ", ".join(targets)))
    return "\n".join(lines)
