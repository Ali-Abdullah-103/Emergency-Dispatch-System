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
from dataclasses import dataclass, field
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


@dataclass
class DispatchPlan:
    fired_rules: list[str] = field(default_factory=list)
    requests: dict[tuple[str, str | None], int] = field(default_factory=dict)
    radius_km: float = DEFAULT_RADIUS_KM
    fallback_km: float | None = None
    hospital_unit: str | None = None  # None + route_needed -> any hospital
    route_needed: bool = False
    notify: list[str] = field(default_factory=list)

    @property
    def empty(self):
        return not (self.requests or self.route_needed or self.notify)


def plan_for(program: Program, incident: dict) -> DispatchPlan:
    plan = DispatchPlan()
    matched: list[Rule] = sorted(
        (r for r in program.rules if eval_expr(r.condition, incident)),
        key=lambda r: -r.priority,
    )

    radii, fallbacks = [], []
    for rule in matched:
        plan.fired_rules.append(rule.name)
        if rule.dispatch:
            for req in rule.dispatch.requests:
                key = (req.kind, req.capability)
                plan.requests[key] = max(plan.requests.get(key, 0), req.count)
        if rule.within_km is not None:
            radii.append(rule.within_km)
        if rule.fallback_km is not None:
            fallbacks.append(rule.fallback_km)
        if rule.route:
            plan.route_needed = True
            # rules are visited highest priority first: the first specific unit wins
            if plan.hospital_unit is None and rule.route.unit:
                plan.hospital_unit = rule.route.unit
        for target in rule.notify:
            if target not in plan.notify:
                plan.notify.append(target)

    if radii:
        plan.radius_km = min(radii)
    if fallbacks:
        plan.fallback_km = max(fallbacks)
    return plan
