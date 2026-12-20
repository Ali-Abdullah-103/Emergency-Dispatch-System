"""Rule-authoring assistant: plain-English policy -> verified EDL rule (spec §7.3).

Flow per `RuleGenerator.generate(policy, base)` call::

    policy -> LLM (system prompt = EDL grammar + validator constraints
                   + 3 example rules)
           -> {rule, trigger_incident, non_trigger_incident}
           -> Gate 1 parse     both parsers, identical ASTs, exactly one rule
           -> Gate 2 validate  the whole validator on existing rules + candidate
           -> Gate 3 trigger   the rule fires on trigger_incident and not on
                               non_trigger_incident
           -> Gate 4 suite     regression scenarios (rules/regression_scenarios.json)
                               still get at least what the existing rules gave them
    a failed gate -> the exact errors go back to the model, at most
    `max_attempts` (3) attempts -> GenerationReport

The LLM stays boxed in (spec §0.6): it only returns text. It never writes SQL,
touches the database or chooses units, and nothing here approves a rule:
approval is a separate human step (`runtime.rule_store.approve_generation`).
"""

from __future__ import annotations

import json
import tempfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from agent.incident import BUILDINGS, CONDITIONS, SEVERITIES, TYPES, Incident
from agent.llm.client import LLMClient, LLMError
from dsl.ast_nodes import Program
from dsl.db import init_db
from dsl.executor import dispatch
from dsl.interpreter import DispatchPlan, EvaluationError, plan_for
from dsl.lexer import DSLSyntaxError
from dsl.parser import parse
from dsl.validator import (
    HOSPITAL_UNITS,
    MAX_PATTERN_LENGTH,
    MAX_RADIUS_KM,
    MAX_UNITS_PER_REQUEST,
    RESOURCE_CAPABILITIES,
    validate,
)
from runtime.events import EventBus

DEFAULT_MAX_ATTEMPTS = 3
GATE_NAMES: tuple[str, ...] = ("parse", "validate", "trigger", "suite")
GATE_STATUSES: tuple[str, ...] = ("passed", "failed", "skipped")
MAX_POLICY = 1000

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCENARIOS = ROOT / "rules" / "regression_scenarios.json"

# Where a generated test incident happens when the model gives no place.
_DEFAULT_PLACE: tuple[str, float, float] = ("Blue Area", 33.7100, 73.0550)

SuiteRunner = Callable[[Program, Program], list[str]]
"""Gate 4 check: ``runner(existing_rules, existing_plus_candidate) -> errors``."""

RULE_SCHEMA: dict[str, object] = {
    "type": "object",
    "required": ["rule", "trigger_incident", "non_trigger_incident"],
    "properties": {
        "rule": {"type": "string", "description": "exactly one EDL rule"},
        "trigger_incident": {"type": "object"},
        "non_trigger_incident": {"type": "object"},
    },
}

_EXAMPLE_RULES = """\
RULE cardiac_arrest PRIORITY 90:
  WHEN incident.type == "medical" AND incident.condition == "cardiac"
  DISPATCH 1 ambulance WITH "ALS"
  WITHIN 8 km
  FALLBACK RADIUS 20 km
  ROUTE TO hospital WITH unit "cardiac"
END

RULE armed_crime PRIORITY 85:
  WHEN incident.type == "crime" AND incident.armed == true
  DISPATCH 2 police_unit WITH "armed_response", 1 ambulance WITH "BLS"
  WITHIN 10 km
  FALLBACK RADIUS 25 km
  NOTIFY "police_control"
END

RULE hazmat_spill PRIORITY 80:
  WHEN incident.hazmat == true OR incident.type == "chemical"
       OR incident.description MATCHES "(gas|chemical|toxic|fuel).{0,15}(leak|spill)"
  DISPATCH 1 fire_truck WITH "hazmat", 1 police_unit WITH "patrol", 1 ambulance WITH "ALS"
  WITHIN 20 km
  FALLBACK RADIUS 40 km
  NOTIFY "environment_agency"
END
"""

_GRAMMAR = """\
program   := rule+
rule      := "RULE" NAME ["PRIORITY" NUMBER] ":" "WHEN" expr clause* "END"
clause    := "DISPATCH" request ("," request)*
           | "WITHIN" NUMBER "km"
           | "FALLBACK" "RADIUS" NUMBER "km"
           | "ROUTE" "TO" "hospital" ["WITH" "unit" STRING]
           | "NOTIFY" STRING
request   := INT KIND ["WITH" STRING]          (STRING = capability)
expr      := and ("OR" and)*
and       := not ("AND" not)*
not       := "NOT" not | comparison
comparison:= operand [("==" | "!=" | ">" | ">=" | "<" | "<=") operand]
           | operand "MATCHES" STRING          (case-insensitive regex search)
operand   := "(" expr ")" | NUMBER | STRING | "true" | "false" | incident.FIELD
Comments start with #. Strings use double quotes."""


def _constraints() -> str:
    kinds = "\n".join(
        f"  - {kind}: capabilities {', '.join(sorted(caps))}"
        for kind, caps in RESOURCE_CAPABILITIES.items()
    )
    return f"""\
Validator constraints (a rule breaking any of them is rejected):
- Fields: incident.type (string: {', '.join(TYPES)}), incident.building
  (string: {', '.join(BUILDINGS)}), incident.condition (string: {', '.join(CONDITIONS)}),
  incident.severity (string: {', '.join(SEVERITIES)}), incident.floors and
  incident.injured (numbers), incident.armed / incident.hazmat / incident.trapped
  (booleans), incident.lat / incident.lon (numbers), incident.description (free
  text, use only with MATCHES). Compare each field only with a value of its type.
- Resource kinds and their capabilities:
{kinds}
- Each count is a whole number 1..{MAX_UNITS_PER_REQUEST}; never request the same
  kind and capability twice in one rule.
- WITHIN and FALLBACK RADIUS are in (0, {MAX_RADIUS_KM}] km; FALLBACK RADIUS needs
  WITHIN and must be larger; WITHIN/FALLBACK need a DISPATCH clause.
- A rule needs at least one action: DISPATCH, ROUTE or NOTIFY.
- Hospital units: {', '.join(sorted(HOSPITAL_UNITS))}.
- Regex patterns are at most {MAX_PATTERN_LENGTH} characters.
- The rule name must be new: it may not equal any existing rule name.
- Higher PRIORITY is considered first; it decides the hospital unit when rules
  overlap, so do not out-rank existing rules without a reason."""


def build_system_prompt() -> str:
    """Return the system prompt: grammar, validator constraints, 3 example rules.

    Notes
    -----
    Pre: none. Post: the text names every resource kind, capability and
    hospital unit the validator accepts.
    """
    return f"""\
You write rules in EDL, the Emergency Dispatch Language, from a plain-English
dispatch policy. Write exactly ONE rule implementing the policy.

EDL grammar:
{_GRAMMAR}

{_constraints()}

Example rules:
{_EXAMPLE_RULES}
Also invent two test incidents as JSON objects using the incident fields above
(type is required; omit location): "trigger_incident", on which your rule must
fire, and "non_trigger_incident", a similar incident on which it must NOT fire.

Return one JSON object: {{"rule": "<EDL source>", "trigger_incident": {{...}},
"non_trigger_incident": {{...}}}}."""


# ---------------------------------------------------------------- ADTs


@dataclass(frozen=True)
class GateResult:
    """Outcome of one verification gate.

    AF: gate number `gate` (named `name`) ended with `status`; `detail`
        explains a failure (or why the gate was skipped).
    RI: 1 <= gate <= 4; name == GATE_NAMES[gate - 1]; status in GATE_STATUSES.

    Safety from rep exposure: frozen, all fields immutable.
    """

    gate: int
    name: str
    status: str
    detail: str = ""

    def __post_init__(self) -> None:
        self._check_rep()

    def _check_rep(self) -> None:
        if not 1 <= self.gate <= len(GATE_NAMES):
            raise ValueError(f"gate must be 1..{len(GATE_NAMES)}, got {self.gate}")
        if self.name != GATE_NAMES[self.gate - 1]:
            raise ValueError(
                f"gate {self.gate} is {GATE_NAMES[self.gate - 1]!r}, not {self.name!r}"
            )
        if self.status not in GATE_STATUSES:
            raise ValueError(
                f"status must be one of {GATE_STATUSES}, got {self.status!r}"
            )

    @property
    def passed(self) -> bool:
        return self.status == "passed"


@dataclass(frozen=True)
class GenerationReport:
    """Outcome of one rule generation (spec §9).

    AF: for policy `policy`, the model's last candidate `candidate` (defining
        rule `rule_name`, None if it did not parse) was checked with the test
        incidents `trigger_incident` / `non_trigger_incident` through `gates`,
        after `attempts` model calls; `approved` says whether a human approved
        it; `generation_id` is its audit-trail row (None until saved).
    RI: gates are the four GATE_NAMES in order; every gate after the first
        non-passed one is skipped, and that first one is failed; attempts >= 1;
        approved => all gates passed; all gates passed => rule_name is not None
        and candidate is not blank; generation_id is None or >= 1.

    Safety from rep exposure: frozen; gates is a tuple of frozen values and
    the incidents are read-only mapping proxies over private copies.
    """

    policy: str
    candidate: str
    rule_name: str | None
    trigger_incident: Mapping[str, object] | None
    non_trigger_incident: Mapping[str, object] | None
    gates: tuple[GateResult, ...]
    attempts: int
    approved: bool = False
    generation_id: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "gates", tuple(self.gates))
        for name in ("trigger_incident", "non_trigger_incident"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, MappingProxyType(dict(value)))
        self._check_rep()

    def _check_rep(self) -> None:
        if tuple(g.name for g in self.gates) != GATE_NAMES:
            raise ValueError(f"gates must be {GATE_NAMES} in order")
        stopped = False
        for g in self.gates:
            if stopped and g.status != "skipped":
                raise ValueError(f"gate {g.name!r} ran after an earlier gate failed")
            if not stopped and g.status != "passed":
                if g.status != "failed":
                    raise ValueError(f"gate {g.name!r} skipped without a failed gate")
                stopped = True
        if self.attempts < 1:
            raise ValueError(f"attempts must be >= 1, got {self.attempts}")
        if self.approved and not self.all_passed:
            raise ValueError("a report can only be approved when all gates passed")
        if self.all_passed and (self.rule_name is None or not self.candidate.strip()):
            raise ValueError("a passing report needs a candidate and its rule name")
        if self.generation_id is not None and self.generation_id < 1:
            raise ValueError("generation_id must be >= 1")

    @property
    def all_passed(self) -> bool:
        return all(g.passed for g in self.gates)

    @property
    def status(self) -> str:
        """Audit-trail status: ``approved``, ``ready`` (approvable) or ``failed``."""
        if self.approved:
            return "approved"
        return "ready" if self.all_passed else "failed"

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly copy of the report (the audit trail's report_json)."""
        return {
            "generation_id": self.generation_id,
            "policy": self.policy,
            "candidate": self.candidate,
            "rule_name": self.rule_name,
            "trigger_incident": _plain(self.trigger_incident),
            "non_trigger_incident": _plain(self.non_trigger_incident),
            "gates": [
                {"gate": g.gate, "name": g.name, "status": g.status, "detail": g.detail}
                for g in self.gates
            ],
            "attempts": self.attempts,
            "all_passed": self.all_passed,
            "approved": self.approved,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> GenerationReport:
        """Rebuild a report written by `to_dict` (checks the rep invariant)."""
        return cls(
            policy=str(data["policy"]),
            candidate=str(data["candidate"]),
            rule_name=data.get("rule_name"),
            trigger_incident=data.get("trigger_incident"),
            non_trigger_incident=data.get("non_trigger_incident"),
            gates=tuple(
                GateResult(
                    int(g["gate"]), str(g["name"]), str(g["status"]), str(g["detail"])
                )
                for g in data["gates"]
            ),
            attempts=int(data["attempts"]),
            approved=bool(data.get("approved", False)),
            generation_id=data.get("generation_id"),
        )


def _plain(value: Mapping[str, object] | None) -> dict[str, object] | None:
    return None if value is None else dict(value)


# ---------------------------------------------------------------- gates


def incident_facts(
    raw: object, *, description: str = "Generated test incident"
) -> dict[str, object]:
    """Turn a model-proposed test incident into interpreter facts.

    Parameters
    ----------
    raw : object
        JSON value from the model; must be an object of Incident fields.
    description : str
        Description used when the model gives none.

    Returns
    -------
    dict[str, object]
        `Incident.as_facts()` of the incident, placed in Blue Area unless the
        model gave a location.

    Raises
    ------
    ValueError
        If `raw` is not an object, lacks `type`, names an unknown field or
        breaks the Incident rep invariant.

    Notes
    -----
    Pre: none. Post: the result has the keys and value types the validator's
    incident schema expects.
    """
    if not isinstance(raw, dict):
        raise ValueError(f"must be a JSON object, got {type(raw).__name__}")
    data: dict[str, object] = {str(k): v for k, v in raw.items()}
    if "type" not in data:
        raise ValueError("needs a 'type'")
    place, lat, lon = _DEFAULT_PLACE
    data.setdefault("description", description)
    data.setdefault("location_name", place)
    data.setdefault("lat", lat)
    data.setdefault("lon", lon)
    return Incident.from_mapping(data).as_facts()


def _gate_results(statuses: Sequence[tuple[str, str]]) -> tuple[GateResult, ...]:
    """Fill in the four gates: given (status, detail) pairs, the rest skipped."""
    results = [
        GateResult(i + 1, GATE_NAMES[i], status, detail)
        for i, (status, detail) in enumerate(statuses)
    ]
    if results and not results[-1].passed:
        failed = results[-1]
        reason = f"not run: gate {failed.gate} ({failed.name}) failed"
    else:
        reason = "not run"
    for i in range(len(results), len(GATE_NAMES)):
        results.append(GateResult(i + 1, GATE_NAMES[i], "skipped", reason))
    return tuple(results)


def verify_candidate(
    candidate: str,
    trigger_incident: object,
    non_trigger_incident: object,
    base: Program,
    *,
    suite_runner: SuiteRunner | None = None,
) -> tuple[tuple[GateResult, ...], str | None]:
    """Run the four gates on one candidate rule.

    Parameters
    ----------
    candidate : str
        EDL source proposed by the model.
    trigger_incident, non_trigger_incident : object
        Model-proposed test incidents (JSON objects of Incident fields).
    base : Program
        The rules currently in force (valid).
    suite_runner : SuiteRunner, optional
        Gate 4 check; defaults to `regression_check`.

    Returns
    -------
    tuple
        The four gate results, and the candidate's rule name (None if it did
        not get through gate 1).

    Notes
    -----
    Pre: `base` passes `validate`. Post: gates stop at the first failure (the
    rest are skipped); nothing is written anywhere. Deterministic: the same
    inputs give the same gates, so approval can re-run them.
    """
    runner = suite_runner or regression_check
    done: list[tuple[str, str]] = []

    # Gate 1: both parsers, identical ASTs, exactly one rule.
    try:
        handwritten = parse(candidate, parser="handwritten")
    except DSLSyntaxError as exc:
        return _gate_results([("failed", f"hand-written parser: {exc}")]), None
    try:
        antlr = parse(candidate, parser="antlr")
    except DSLSyntaxError as exc:
        return _gate_results([("failed", f"ANTLR parser: {exc}")]), None
    if handwritten != antlr:
        return _gate_results([("failed", "the two parsers built different ASTs")]), None
    if len(handwritten.rules) != 1:
        return (
            _gate_results(
                [
                    (
                        "failed",
                        f"candidate must contain exactly one RULE, found {len(handwritten.rules)}",
                    )
                ]
            ),
            None,
        )
    rule = handwritten.rules[0]
    name: str = rule.name
    done.append(("passed", f"rule {name!r} parsed identically by both parsers"))

    # Gate 2: the whole validator on existing rules + candidate.
    merged = Program(base.rules + handwritten.rules)
    errors = validate(merged)
    if errors:
        done.append(("failed", "; ".join(str(e) for e in errors)))
        return _gate_results(done), name
    done.append(("passed", f"{len(merged.rules)} rules validate together"))

    # Gate 3: fires on the trigger incident, not on the non-trigger incident.
    failure = _trigger_failure(name, merged, trigger_incident, non_trigger_incident)
    if failure is not None:
        done.append(("failed", failure))
        return _gate_results(done), name
    done.append(
        (
            "passed",
            f"{name!r} fires on trigger_incident and not on non_trigger_incident",
        )
    )

    # Gate 4: regression scenarios.
    try:
        problems = runner(base, merged)
    except Exception as exc:  # a crashing check is a failed gate, not a 500
        problems = [f"suite check crashed: {exc!r}"]
    if problems:
        done.append(("failed", "; ".join(problems)))
    else:
        done.append(("passed", "existing scenarios keep what they had"))
    return _gate_results(done), name


def _trigger_failure(
    name: str, merged: Program, trigger: object, non_trigger: object
) -> str | None:
    facts: dict[str, dict[str, object]] = {}
    for label, raw in (
        ("trigger_incident", trigger),
        ("non_trigger_incident", non_trigger),
    ):
        try:
            facts[label] = incident_facts(raw)
        except ValueError as exc:
            return f"{label}: {exc}"
    try:
        fired_on_trigger = plan_for(merged, facts["trigger_incident"]).fired_rules
        fired_on_other = plan_for(merged, facts["non_trigger_incident"]).fired_rules
    except EvaluationError as exc:
        return f"rule could not be evaluated: {exc}"
    if name not in fired_on_trigger:
        others = ", ".join(fired_on_trigger) or "none"
        return f"rule {name!r} did not fire on trigger_incident (rules fired: {others})"
    if name in fired_on_other:
        return f"rule {name!r} also fired on non_trigger_incident {facts['non_trigger_incident']}"
    return None


# ---------------------------------------------------------------- gate 4 default


def load_scenarios(path: Path | None = None) -> tuple[dict[str, Any], ...]:
    """Load the regression scenarios (``[{name, incident}, ...]``).

    Notes
    -----
    Pre: the file is a JSON list of objects with ``name`` and ``incident``.
    Post: returns fresh copies; the caller may change them.
    """
    data = json.loads((path or DEFAULT_SCENARIOS).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("regression scenarios must be a JSON list")
    return tuple(dict(item) for item in data)


def regression_check(
    base: Program,
    merged: Program,
    scenarios: Sequence[Mapping[str, Any]] | None = None,
) -> list[str]:
    """Default gate 4: adding the candidate must not take anything away from
    an existing scenario.

    For every scenario, the plan with the candidate must still fire every rule
    that fired before, request at least as many units of every kind, keep the
    hospital unit and not search a smaller radius. Where the plan changed, both
    plans are also carried out on fresh seeded databases: the executor must
    succeed and find at least as many units for every earlier request.

    Returns
    -------
    list[str]
        One message per problem, naming the scenario; empty if none.

    Notes
    -----
    Pre: `base` and `merged` pass `validate`. Post: only temporary databases
    are written; they are deleted before returning.
    """
    problems: list[str] = []
    for scenario in scenarios if scenarios is not None else load_scenarios():
        label = f"scenario '{scenario['name']}'"
        facts = dict(scenario["incident"])
        try:
            before = plan_for(base, facts)
            after = plan_for(merged, facts)
        except (EvaluationError, ValueError) as exc:
            problems.append(f"{label}: {exc}")
            continue
        problems.extend(f"{label}: {p}" for p in _plan_regressions(before, after))
        if after.fired_rules != before.fired_rules:
            problems.extend(
                f"{label}: {p}"
                for p in _execution_regressions(base, merged, before, facts)
            )
    return problems


def _plan_regressions(before: DispatchPlan, after: DispatchPlan) -> list[str]:
    problems: list[str] = []
    lost = [r for r in before.fired_rules if r not in after.fired_rules]
    if lost:
        problems.append(f"rules no longer fire: {', '.join(lost)}")
    for (kind, cap), count in before.requests.items():
        if after.requests.get((kind, cap), 0) < count:
            problems.append(f"fewer {kind} ({cap or 'any'}) requested than before")
    if before.requests and after.radius_km < before.radius_km:
        problems.append(
            f"search radius shrank from {before.radius_km:g} km to {after.radius_km:g} km"
        )
    if before.hospital_unit is not None and after.hospital_unit != before.hospital_unit:
        problems.append(
            f"hospital unit changed from {before.hospital_unit!r} to {after.hospital_unit!r}"
        )
    return problems


def _execution_regressions(
    base: Program, merged: Program, before: DispatchPlan, facts: dict[str, object]
) -> list[str]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        assigned: list[Counter[tuple[str, str | None]]] = []
        for label, program in (("before", base), ("after", merged)):
            db = str(Path(tmp) / f"{label}.db")
            init_db(db)
            try:
                result = dispatch(db, program, dict(facts), bus=EventBus())
            except Exception as exc:  # report, never crash the gate
                return [f"executor failed with the new rules: {exc!r}"]
            assigned.append(Counter((a.kind, a.capability) for a in result.assignments))
    old, new = assigned
    return [
        f"{kind} ({cap or 'any'}): {new[(kind, cap)]} assigned, {old[(kind, cap)]} before"
        for (kind, cap) in before.requests
        if new[(kind, cap)] < old[(kind, cap)]
    ]


# ---------------------------------------------------------------- generator


class RuleGenerator:
    """Turns a plain-English policy into a verified candidate EDL rule.

    AF: asks `client` for a rule at most `max_attempts` times, feeding gate
        failures back, and checks each answer with `verify_candidate` (gate 4
        using `suite_runner`).
    RI: max_attempts >= 1.
    """

    def __init__(
        self,
        client: LLMClient,
        *,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        suite_runner: SuiteRunner | None = None,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self.client = client
        self.max_attempts = max_attempts
        self.suite_runner = suite_runner
        self.system_prompt = build_system_prompt()

    def generate(self, policy: str, base: Program) -> GenerationReport:
        """Generate and verify one candidate rule for `policy`.

        Parameters
        ----------
        policy : str
            Plain-English dispatch policy.
        base : Program
            The rules currently in force.

        Returns
        -------
        GenerationReport
            The first attempt whose four gates all passed, else the last
            attempt. Never approved; `generation_id` is None (not yet saved).

        Raises
        ------
        ValueError
            If `policy` is blank or longer than MAX_POLICY characters.

        Notes
        -----
        Pre: `base` passes `validate`. Post: at most `max_attempts` calls to the
        client; no file or database is changed.
        """
        if not policy.strip():
            raise ValueError("policy must be non-empty")
        if len(policy) > MAX_POLICY:
            raise ValueError(f"policy longer than {MAX_POLICY} characters")

        existing = ", ".join(r.name for r in base.rules)
        feedback = ""
        report: GenerationReport | None = None
        for attempt in range(1, self.max_attempts + 1):
            user = (
                f"Policy:\n{policy.strip()}\n\n"
                f"Existing rule names (do not reuse): {existing}\n"
                f"{feedback}"
            )
            candidate = ""
            trigger: object = None
            non_trigger: object = None
            try:
                raw = self.client.complete_json(self.system_prompt, user, RULE_SCHEMA)
            except LLMError as exc:
                gates, name = (
                    _gate_results([("failed", f"LLM request failed: {exc}")]),
                    None,
                )
            else:
                trigger = raw.get("trigger_incident")
                non_trigger = raw.get("non_trigger_incident")
                rule = raw.get("rule")
                if isinstance(rule, str) and rule.strip():
                    candidate = rule
                    gates, name = verify_candidate(
                        rule, trigger, non_trigger, base, suite_runner=self.suite_runner
                    )
                else:
                    gates, name = (
                        _gate_results(
                            [
                                (
                                    "failed",
                                    "the response has no 'rule' string with EDL source",
                                )
                            ]
                        ),
                        None,
                    )
            report = GenerationReport(
                policy=policy,
                candidate=candidate,
                rule_name=name,
                trigger_incident=trigger if isinstance(trigger, dict) else None,
                non_trigger_incident=(
                    non_trigger if isinstance(non_trigger, dict) else None
                ),
                gates=gates,
                attempts=attempt,
            )
            if report.all_passed:
                return report
            feedback = _feedback(attempt, candidate, gates)
        assert report is not None  # max_attempts >= 1
        return report


def _feedback(attempt: int, candidate: str, gates: Sequence[GateResult]) -> str:
    failed = [g for g in gates if g.status == "failed"]
    reasons = "\n".join(
        f"- gate {g.gate} ({g.name}) failed: {g.detail}" for g in failed
    )
    shown = candidate.strip() or "(no rule)"
    return (
        f"\nYour previous answer (attempt {attempt}) was rejected.\n"
        f"Previous rule:\n{shown}\n"
        f"Errors:\n{reasons}\n"
        "Fix these errors and return the corrected JSON object."
    )
