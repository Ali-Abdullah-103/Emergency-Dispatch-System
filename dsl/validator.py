"""Static semantic checks ("specs") run on the AST before any rule executes.

A program that parses can still be wrong: an unknown resource kind, a
string compared with a number, a capability the fleet does not have.
These checks reject such programs before they can touch the database.
"""

import re
from dataclasses import dataclass
from .ast_nodes import Program, Rule, Field, Literal, Compare, Matches, And, Or, Not

# Incident schema: field name -> Python type expected in comparisons
INCIDENT_SCHEMA: dict[str, type | tuple[type, ...]] = {
    "type": str,
    "building": str,
    "condition": str,
    "severity": str,
    "floors": (int, float),
    "injured": (int, float),
    "armed": bool,
    "hazmat": bool,
    "trapped": bool,
    "lat": (int, float),
    "lon": (int, float),
    "description": str,  # free text from the caller, searched with MATCHES
}

# Resource kinds and the capabilities each kind may carry
RESOURCE_CAPABILITIES = {
    "ambulance": {"ALS", "BLS"},
    "fire_truck": {"ladder", "hazmat", "rescue"},
    "police_unit": {"patrol", "armed_response", "traffic"},
}

HOSPITAL_UNITS = {"cardiac", "burns", "trauma", "general"}

MAX_UNITS_PER_REQUEST = 10
MAX_RADIUS_KM = 100
MAX_PATTERN_LENGTH = 200  # keeps regex patterns short and reviewable


@dataclass
class ValidationError:
    rule: str
    line: int
    message: str

    def __str__(self):
        return f"[{self.rule} @ line {self.line}] {self.message}"


def _type_name(t):
    if isinstance(t, tuple):
        return "number"
    return {str: "string", bool: "boolean"}.get(t, t.__name__)


def _check_expr(expr, rule: Rule, errors: list):
    if isinstance(expr, (And, Or)):
        _check_expr(expr.left, rule, errors)
        _check_expr(expr.right, rule, errors)
    elif isinstance(expr, Not):
        _check_expr(expr.operand, rule, errors)
    elif isinstance(expr, Compare):
        field, lit = expr.left, expr.right
        if isinstance(lit, Field) and isinstance(
            field, Literal
        ):  # allow 3 < incident.injured
            field, lit = lit, field
        if not isinstance(field, Field):
            errors.append(
                ValidationError(
                    rule.name,
                    rule.line,
                    f"comparison '{expr}' must involve an incident field",
                )
            )
            return
        _check_field(field, rule, errors)
        name = field.path[-1]
        if isinstance(lit, Literal) and name in INCIDENT_SCHEMA:
            expected = INCIDENT_SCHEMA[name]
            value = lit.value
            ok = isinstance(value, expected) and not (
                expected != bool and isinstance(value, bool)
            )
            if not ok:
                errors.append(
                    ValidationError(
                        rule.name,
                        rule.line,
                        f"type mismatch: '{field}' is a {_type_name(expected)}, compared with {lit}",
                    )
                )
            if expected in (str, bool) and expr.op not in ("==", "!="):
                errors.append(
                    ValidationError(
                        rule.name,
                        rule.line,
                        f"operator '{expr.op}' is not valid for {_type_name(expected)} field '{field}'",
                    )
                )
    elif isinstance(expr, Matches):
        target = expr.target
        if not isinstance(target, Field):
            errors.append(
                ValidationError(
                    rule.name,
                    rule.line,
                    f"MATCHES needs an incident field on the left, got '{target}'",
                )
            )
        else:
            _check_field(target, rule, errors)
            name = target.path[-1]
            if name in INCIDENT_SCHEMA and INCIDENT_SCHEMA[name] is not str:
                errors.append(
                    ValidationError(
                        rule.name,
                        rule.line,
                        f"MATCHES needs a string field, '{target}' is a {_type_name(INCIDENT_SCHEMA[name])}",
                    )
                )
        if len(expr.pattern) > MAX_PATTERN_LENGTH:
            errors.append(
                ValidationError(
                    rule.name,
                    rule.line,
                    f"regex pattern longer than {MAX_PATTERN_LENGTH} characters",
                )
            )
        try:
            re.compile(expr.pattern, re.IGNORECASE)
        except re.error as e:
            errors.append(
                ValidationError(
                    rule.name,
                    rule.line,
                    f"invalid regular expression {expr.pattern!r}: {e}",
                )
            )
    elif isinstance(expr, Field):
        _check_field(expr, rule, errors)
        name = expr.path[-1]
        if INCIDENT_SCHEMA.get(name) is not bool:
            errors.append(
                ValidationError(
                    rule.name, rule.line, f"bare field '{expr}' must be a boolean field"
                )
            )
    elif isinstance(expr, Literal):
        if not isinstance(expr.value, bool):
            errors.append(
                ValidationError(
                    rule.name, rule.line, f"condition literal {expr} is not boolean"
                )
            )


def _check_field(field: Field, rule: Rule, errors: list):
    if len(field.path) != 2 or field.path[0] != "incident":
        errors.append(
            ValidationError(
                rule.name,
                rule.line,
                f"field '{field}' must have the form incident.<name>",
            )
        )
    elif field.path[1] not in INCIDENT_SCHEMA:
        errors.append(
            ValidationError(
                rule.name, rule.line, f"unknown incident field '{field.path[1]}'"
            )
        )


def validate(program: Program) -> list[ValidationError]:
    errors: list[ValidationError] = []
    seen = set()
    for rule in program.rules:
        if rule.name in seen:
            errors.append(ValidationError(rule.name, rule.line, "duplicate rule name"))
        seen.add(rule.name)

        _check_expr(rule.condition, rule, errors)

        if not (rule.dispatch or rule.route or rule.notify):
            errors.append(
                ValidationError(
                    rule.name,
                    rule.line,
                    "rule has no action (DISPATCH, ROUTE or NOTIFY)",
                )
            )

        if rule.dispatch:
            kinds = [(r.kind, r.capability) for r in rule.dispatch.requests]
            if len(kinds) != len(set(kinds)):
                errors.append(
                    ValidationError(
                        rule.name,
                        rule.line,
                        "same resource kind/capability requested twice",
                    )
                )
            for req in rule.dispatch.requests:
                if req.kind not in RESOURCE_CAPABILITIES:
                    errors.append(
                        ValidationError(
                            rule.name, rule.line, f"unknown resource kind '{req.kind}'"
                        )
                    )
                elif (
                    req.capability
                    and req.capability not in RESOURCE_CAPABILITIES[req.kind]
                ):
                    errors.append(
                        ValidationError(
                            rule.name,
                            rule.line,
                            f"{req.kind} has no capability '{req.capability}' "
                            f"(valid: {', '.join(sorted(RESOURCE_CAPABILITIES[req.kind]))})",
                        )
                    )
                if not 1 <= req.count <= MAX_UNITS_PER_REQUEST:
                    errors.append(
                        ValidationError(
                            rule.name,
                            rule.line,
                            f"count {req.count} for {req.kind} must be 1..{MAX_UNITS_PER_REQUEST}",
                        )
                    )

        for label, km in (
            ("WITHIN", rule.within_km),
            ("FALLBACK RADIUS", rule.fallback_km),
        ):
            if km is not None and not 0 < km <= MAX_RADIUS_KM:
                errors.append(
                    ValidationError(
                        rule.name,
                        rule.line,
                        f"{label} {km} km must be in (0, {MAX_RADIUS_KM}]",
                    )
                )
        if rule.fallback_km is not None:
            if rule.within_km is None:
                errors.append(
                    ValidationError(
                        rule.name, rule.line, "FALLBACK RADIUS requires a WITHIN radius"
                    )
                )
            elif rule.fallback_km <= rule.within_km:
                errors.append(
                    ValidationError(
                        rule.name,
                        rule.line,
                        "FALLBACK RADIUS must be larger than WITHIN",
                    )
                )
        if (
            rule.within_km is not None or rule.fallback_km is not None
        ) and not rule.dispatch:
            errors.append(
                ValidationError(
                    rule.name, rule.line, "WITHIN/FALLBACK used without DISPATCH"
                )
            )

        if rule.route and rule.route.unit and rule.route.unit not in HOSPITAL_UNITS:
            errors.append(
                ValidationError(
                    rule.name, rule.line, f"unknown hospital unit '{rule.route.unit}'"
                )
            )
    return errors
