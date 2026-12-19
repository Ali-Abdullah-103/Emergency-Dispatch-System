"""Semantics: evaluate rules against an incident and build a dispatch plan.

The interpreter is pure (no database access). It decides WHAT should be
sent; the executor (executor.py) decides WHICH physical units go, inside
a transaction that guarantees no unit is assigned twice.

Combination semantics when several rules match:
  * resource requests for the same (kind, capability) take the MAXIMUM
    count, so overlapping rules never over-dispatch;
  * the search radius is the smallest WITHIN among matching rules
    (tightest response-time requirement), the fallback is the largest;
  * the highest-priority rule naming a hospital unit decides the unit;
    a ROUTE without a unit means "nearest hospital with a free bed";
  * all NOTIFY targets are collected.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from functools import lru_cache
from .ast_nodes import (
    Program,
    Rule,
    Field,
    Literal,
    Compare,
    Matches,
    And,
    Or,
    Not,
    Expr,
)

DEFAULT_RADIUS_KM = 15.0


class EvaluationError(Exception):
    pass


@lru_cache(maxsize=256)
def _regex(pattern: str):
    """Compile once per distinct pattern; matching ignores case."""
    return re.compile(pattern, re.IGNORECASE)


def eval_expr(expr: Expr, incident: dict):
    if isinstance(expr, Literal):
        return expr.value
    if isinstance(expr, Field):
        return incident.get(expr.path[-1])
    if isinstance(expr, And):
        return bool(eval_expr(expr.left, incident)) and bool(
            eval_expr(expr.right, incident)
        )
    if isinstance(expr, Or):
        return bool(eval_expr(expr.left, incident)) or bool(
            eval_expr(expr.right, incident)
        )
    if isinstance(expr, Not):
        return not bool(eval_expr(expr.operand, incident))
    if isinstance(expr, Matches):
        text = eval_expr(expr.target, incident)
        if not isinstance(text, str):  # missing data never matches
            return False
        return _regex(expr.pattern).search(text) is not None
    if isinstance(expr, Compare):
        left, right = eval_expr(expr.left, incident), eval_expr(expr.right, incident)
        if left is None or right is None:  # missing data never matches
            return False
        try:
            return {
                "==": lambda: left == right,
                "!=": lambda: left != right,
                ">": lambda: left > right,
                ">=": lambda: left >= right,
                "<": lambda: left < right,
                "<=": lambda: left <= right,
            }[expr.op]()
        except TypeError as e:
            raise EvaluationError(f"cannot evaluate '{expr}': {e}") from e
    raise EvaluationError(f"unknown node {expr!r}")


MAX_UNITS_PER_REQUEST = 10  # same bound as the validator's


@dataclass(frozen=True)
class DispatchPlan:
    """What to send for one incident (the interpreter's output).

    Immutable since M4: one plan is shared between the dispatching thread,
    the result, the event consumers and the API, so nobody may change it
    after the interpreter built it (docs/CONCEPT_MAP.md).

    AF: the rules `fired_rules` (highest priority first) ask for
        `requests[(kind, capability)]` units of each kind, searched within
        `radius_km`, widened to `fallback_km` if set; a hospital bed is needed
        iff `route_needed`, in `hospital_unit` (None: any unit); `notify` are
        the targets to inform.
    RI: every count in 1..MAX_UNITS_PER_REQUEST; (kind, capability) unique
        (mapping keys); radius_km > 0; fallback_km is None or > radius_km;
        hospital_unit is not None => route_needed; no rule or notify target
        listed twice. Collections are tuples / a read-only mapping.
    """

    fired_rules: tuple[str, ...] = ()
    requests: Mapping[tuple[str, str | None], int] = field(
        default_factory=lambda: MappingProxyType({})
    )
    radius_km: float = DEFAULT_RADIUS_KM
    fallback_km: float | None = None
    hospital_unit: str | None = None  # None + route_needed -> any hospital
    route_needed: bool = False
    notify: tuple[str, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "fired_rules", tuple(self.fired_rules))
        object.__setattr__(self, "requests", MappingProxyType(dict(self.requests)))
        object.__setattr__(self, "notify", tuple(self.notify))
        self._check_rep()

    def _check_rep(self):
        for (kind, cap), count in self.requests.items():
            if not 1 <= count <= MAX_UNITS_PER_REQUEST:
                raise ValueError(
                    f"count {count} for {kind} must be 1..{MAX_UNITS_PER_REQUEST}"
                )
        if not self.radius_km > 0:
            raise ValueError(f"radius {self.radius_km} must be > 0")
        if self.fallback_km is not None and not self.fallback_km > self.radius_km:
            raise ValueError("fallback radius must be larger than the radius")
        if self.hospital_unit is not None and not self.route_needed:
            raise ValueError("a hospital unit needs route_needed")
        if len(set(self.fired_rules)) != len(self.fired_rules):
            raise ValueError("a rule is listed twice in fired_rules")
        if len(set(self.notify)) != len(self.notify):
            raise ValueError("a notify target is listed twice")

    def __hash__(self):
        return hash(
            (
                self.fired_rules,
                frozenset(self.requests.items()),
                self.radius_km,
                self.fallback_km,
                self.hospital_unit,
                self.route_needed,
                self.notify,
            )
        )

    @property
    def empty(self):
        return not (self.requests or self.route_needed or self.notify)


def plan_for(program: Program, incident: dict) -> DispatchPlan:
    matched: list[Rule] = sorted(
        (r for r in program.rules if eval_expr(r.condition, incident)),
        key=lambda r: -r.priority,
    )

    fired: list[str] = []
    requests: dict[tuple[str, str | None], int] = {}
    notify: list[str] = []
    hospital_unit: str | None = None
    route_needed = False
    radii, fallbacks = [], []
    for rule in matched:
        fired.append(rule.name)
        if rule.dispatch:
            for req in rule.dispatch.requests:
                key = (req.kind, req.capability)
                requests[key] = max(requests.get(key, 0), req.count)
        if rule.within_km is not None:
            radii.append(rule.within_km)
        if rule.fallback_km is not None:
            fallbacks.append(rule.fallback_km)
        if rule.route:
            route_needed = True
            # rules are visited highest priority first: the first specific unit wins
            if hospital_unit is None and rule.route.unit:
                hospital_unit = rule.route.unit
        for target in rule.notify:
            if target not in notify:
                notify.append(target)

    return DispatchPlan(
        fired_rules=tuple(fired),
        requests=requests,
        radius_km=min(radii) if radii else DEFAULT_RADIUS_KM,
        fallback_km=max(fallbacks) if fallbacks else None,
        hospital_unit=hospital_unit,
        route_needed=route_needed,
        notify=tuple(notify),
    )
