"""AST / data model for the Emergency Dispatch DSL.

Every rule in the language is represented as a tree of these immutable
node types. The parser builds them; the validator and interpreter walk them.
"""

from dataclasses import dataclass, field
from typing import Union

# ---------- expressions (the WHEN condition) ----------


@dataclass(frozen=True)
class Field:
    """Reference to an incident attribute, e.g. incident.type."""

    path: tuple[str, ...]
    line: int = 0

    def __str__(self):
        return ".".join(self.path)


@dataclass(frozen=True)
class Literal:
    value: Union[str, int, float, bool]

    def __str__(self):
        if isinstance(self.value, str):
            return f'"{self.value}"'
        if isinstance(self.value, bool):
            return "true" if self.value else "false"
        return str(self.value)


@dataclass(frozen=True)
class Compare:
    op: str  # == != > >= < <=
    left: "Expr"
    right: "Expr"

    def __str__(self):
        return f"{self.left} {self.op} {self.right}"


@dataclass(frozen=True)
class Matches:
    """Regular-expression test on a text field: incident.description MATCHES "gas|chemical".

    The pattern is searched anywhere in the text, ignoring case.
    """

    target: "Expr"
    pattern: str

    def __str__(self):
        return f'{self.target} MATCHES "{self.pattern}"'


@dataclass(frozen=True)
class And:
    left: "Expr"
    right: "Expr"

    def __str__(self):
        return f"({self.left} AND {self.right})"


@dataclass(frozen=True)
class Or:
    left: "Expr"
    right: "Expr"

    def __str__(self):
        return f"({self.left} OR {self.right})"


@dataclass(frozen=True)
class Not:
    operand: "Expr"

    def __str__(self):
        return f"NOT {self.operand}"


Expr = Union[Field, Literal, Compare, Matches, And, Or, Not]


# ---------- actions ----------


@dataclass(frozen=True)
class ResourceRequest:
    """'2 fire_truck WITH "ladder"'"""

    count: int
    kind: str
    capability: str | None = None


@dataclass(frozen=True)
class Dispatch:
    requests: tuple[ResourceRequest, ...]


@dataclass(frozen=True)
class Route:
    """'ROUTE TO hospital WITH unit "burns"' (unit optional)."""

    unit: str | None = None


# ---------- top level ----------


@dataclass(frozen=True)
class Rule:
    name: str
    priority: int | float  # PRIORITY 2.5 is accepted by both parsers
    condition: Expr
    dispatch: Dispatch | None = None
    within_km: float | None = None
    route: Route | None = None
    fallback_km: float | None = None
    notify: tuple[str, ...] = ()
    line: int = 0


@dataclass(frozen=True)
class Program:
    rules: tuple[Rule, ...] = field(default_factory=tuple)


def pretty(node, indent=0) -> str:
    """Render any AST node as an indented tree (used in docs and the UI)."""
    pad = "    " * indent
    if isinstance(node, Program):
        return "\n".join(pretty(r, indent) for r in node.rules)
    if isinstance(node, Rule):
        out = [
            f"{pad}Rule({node.name!r}, priority={node.priority})",
            f"{pad}├── condition:",
            pretty(node.condition, indent + 2),
        ]
        if node.dispatch:
            out.append(f"{pad}├── dispatch:")
            for r in node.dispatch.requests:
                cap = f", capability={r.capability!r}" if r.capability else ""
                out.append(f"{pad}│       Request({r.count}, {r.kind!r}{cap})")
        if node.within_km is not None:
            out.append(f"{pad}├── within_km: {node.within_km}")
        if node.route:
            out.append(f"{pad}├── route: Route(unit={node.route.unit!r})")
        if node.fallback_km is not None:
            out.append(f"{pad}├── fallback_km: {node.fallback_km}")
        for n in node.notify:
            out.append(f"{pad}├── notify: {n!r}")
        out[-1] = out[-1].replace("├──", "└──", 1)
        return "\n".join(out)
    if isinstance(node, (And, Or)):
        name = type(node).__name__
        return "\n".join(
            [
                f"{pad}{name}",
                pretty(node.left, indent + 1),
                pretty(node.right, indent + 1),
            ]
        )
    if isinstance(node, Not):
        return "\n".join([f"{pad}Not", pretty(node.operand, indent + 1)])
    if isinstance(node, Compare):
        return (
            f"{pad}Compare({node.op!r}, Field({str(node.left)!r}), Literal({node.right}))"
            if isinstance(node.left, Field) and isinstance(node.right, Literal)
            else "\n".join(
                [
                    f"{pad}Compare({node.op!r})",
                    pretty(node.left, indent + 1),
                    pretty(node.right, indent + 1),
                ]
            )
        )
    if isinstance(node, Matches):
        return f"{pad}Matches(Field({str(node.target)!r}), /{node.pattern}/i)"
    if isinstance(node, Field):
        return f"{pad}Field({str(node)!r})"
    if isinstance(node, Literal):
        return f"{pad}Literal({node})"
    return f"{pad}{node!r}"
