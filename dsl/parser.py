"""Recursive-descent parser: tokens -> AST.

Grammar (EBNF):

    program     ::= rule+ EOF
    rule        ::= "RULE" IDENT ["PRIORITY" NUMBER] ":"
                    "WHEN" expr
                    {clause}
                    "END"
    clause      ::= dispatch | within | route | fallback | notify
                    (any order; each clause at most once except NOTIFY)
    dispatch    ::= "DISPATCH" request {"," request}
    request     ::= NUMBER IDENT ["WITH" STRING]
    within      ::= "WITHIN" NUMBER "km"
    route       ::= "ROUTE" "TO" "hospital" ["WITH" "unit" STRING]
    fallback    ::= "FALLBACK" "RADIUS" NUMBER "km"
    notify      ::= "NOTIFY" STRING
    expr        ::= and_expr {"OR" and_expr}
    and_expr    ::= not_expr {"AND" not_expr}
    not_expr    ::= "NOT" not_expr | comparison
    comparison  ::= operand [COMPARE_OP operand | "MATCHES" STRING]
    operand     ::= field | NUMBER | STRING | "true" | "false" | "(" expr ")"
    field       ::= IDENT {"." IDENT}
"""

from typing import Any

from .lexer import Token, tokenize, DSLSyntaxError
from .ast_nodes import (
    Program,
    Rule,
    Dispatch,
    ResourceRequest,
    Route,
    Field,
    Literal,
    Compare,
    Matches,
    And,
    Or,
    Not,
    Expr,
)


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0

    # ---- token helpers ----
    @property
    def cur(self) -> Token:
        return self.tokens[self.pos]

    def check(self, kind, value=None) -> bool:
        t = self.cur
        return t.kind == kind and (value is None or t.value == value)

    def accept(self, kind, value=None):
        if self.check(kind, value):
            tok = self.cur
            self.pos += 1
            return tok
        return None

    def expect(self, kind, value=None, what=None) -> Token:
        tok = self.accept(kind, value)
        if tok is None:
            want = what or (repr(value) if value is not None else kind)
            got = "end of input" if self.cur.kind == "EOF" else repr(self.cur.value)
            raise DSLSyntaxError(
                f"expected {want}, got {got}", self.cur.line, self.cur.col
            )
        return tok

    # ---- grammar ----
    def parse_program(self) -> Program:
        rules = []
        while not self.check("EOF"):
            rules.append(self.parse_rule())
        if not rules:
            raise DSLSyntaxError("program contains no rules", 1, 1)
        return Program(tuple(rules))

    def parse_rule(self) -> Rule:
        start = self.expect("KEYWORD", "RULE")
        name = self.expect("IDENT", what="rule name").value
        priority = 0
        if self.accept("KEYWORD", "PRIORITY"):
            priority = self.expect("NUMBER", what="priority number").value
        self.expect("PUNCT", ":")
        self.expect("KEYWORD", "WHEN")
        condition = self.parse_expr()

        clauses: dict[str, Any] = {}
        notify: list[str] = []
        while not self.check("KEYWORD", "END"):
            tok = self.cur
            if tok.kind != "KEYWORD" or tok.value not in (
                "DISPATCH",
                "WITHIN",
                "ROUTE",
                "FALLBACK",
                "NOTIFY",
            ):
                got = "end of input" if tok.kind == "EOF" else repr(tok.value)
                raise DSLSyntaxError(
                    f"expected END or a DISPATCH/WITHIN/ROUTE/FALLBACK/NOTIFY clause, got {got}",
                    tok.line,
                    tok.col,
                )
            self.pos += 1
            if tok.value == "NOTIFY":
                notify.append(self.expect("STRING", what="notification target").value)
                continue
            if tok.value in clauses:
                raise DSLSyntaxError(
                    f"duplicate {tok.value} clause in rule '{name}'", tok.line, tok.col
                )
            if tok.value == "DISPATCH":
                clauses["DISPATCH"] = self.parse_dispatch()
            elif tok.value == "WITHIN":
                clauses["WITHIN"] = self.parse_distance()
            elif tok.value == "ROUTE":
                clauses["ROUTE"] = self.parse_route()
            else:
                self.expect("KEYWORD", "RADIUS")
                clauses["FALLBACK"] = self.parse_distance()
        self.expect("KEYWORD", "END")
        dispatch, within = clauses.get("DISPATCH"), clauses.get("WITHIN")
        route, fallback = clauses.get("ROUTE"), clauses.get("FALLBACK")

        return Rule(
            name,
            priority,
            condition,
            dispatch,
            within,
            route,
            fallback,
            tuple(notify),
            start.line,
        )

    def parse_dispatch(self) -> Dispatch:
        reqs = [self.parse_request()]
        while self.accept("PUNCT", ","):
            reqs.append(self.parse_request())
        return Dispatch(tuple(reqs))

    def parse_request(self) -> ResourceRequest:
        count_tok = self.expect("NUMBER", what="resource count")
        if not isinstance(count_tok.value, int):
            raise DSLSyntaxError(
                "resource count must be a whole number", count_tok.line, count_tok.col
            )
        kind = self.expect("IDENT", what="resource kind").value
        cap = None
        if self.accept("KEYWORD", "WITH"):
            cap = self.expect("STRING", what="capability string").value
        return ResourceRequest(count_tok.value, kind, cap)

    def parse_distance(self) -> float:
        n = self.expect("NUMBER", what="distance").value
        self.expect("KEYWORD", "km")
        return float(n)

    def parse_route(self) -> Route:
        self.expect("KEYWORD", "TO")
        self.expect("KEYWORD", "hospital")
        unit = None
        if self.accept("KEYWORD", "WITH"):
            self.expect("KEYWORD", "unit")
            unit = self.expect("STRING", what="hospital unit").value
        return Route(unit)

    # ---- expressions (precedence: NOT > AND > OR) ----
    def parse_expr(self) -> Expr:
        left = self.parse_and()
        while self.accept("KEYWORD", "OR"):
            left = Or(left, self.parse_and())
        return left

    def parse_and(self) -> Expr:
        left = self.parse_not()
        while self.accept("KEYWORD", "AND"):
            left = And(left, self.parse_not())
        return left

    def parse_not(self) -> Expr:
        if self.accept("KEYWORD", "NOT"):
            return Not(self.parse_not())
        return self.parse_comparison()

    def parse_comparison(self) -> Expr:
        left = self.parse_operand()
        op = self.accept("OP")
        if op:
            return Compare(op.value, left, self.parse_operand())
        if self.accept("KEYWORD", "MATCHES"):
            pattern = self.expect("STRING", what="regex pattern string")
            return Matches(left, pattern.value)
        return left

    def parse_operand(self) -> Expr:
        t = self.cur
        if self.accept("PUNCT", "("):
            e = self.parse_expr()
            self.expect("PUNCT", ")")
            return e
        if self.accept("NUMBER") or self.accept("STRING"):
            return Literal(t.value)
        if self.accept("KEYWORD", "true"):
            return Literal(True)
        if self.accept("KEYWORD", "false"):
            return Literal(False)
        if self.accept("IDENT"):
            parts = [t.value]
            while self.accept("PUNCT", "."):
                parts.append(self.expect("IDENT", what="field name").value)
            return Field(tuple(parts), t.line)
        got = "end of input" if t.kind == "EOF" else repr(t.value)
        raise DSLSyntaxError(
            f"expected a value, field or '(', got {got}", t.line, t.col
        )


PARSERS = ("handwritten", "antlr")


def parse(source: str, parser: str = "handwritten") -> Program:
    """Parse EDL source into a Program.

    Parameters
    ----------
    source : str
        EDL program text.
    parser : {"handwritten", "antlr"}
        Front end to use. Both build identical ASTs and report the first error
        at the same line and column (tests/test_parsers.py).

    Raises
    ------
    DSLSyntaxError
        If the source is not a valid EDL program.
    ValueError
        If `parser` is not one of PARSERS.
    """
    if parser == "handwritten":
        return Parser(tokenize(source)).parse_program()
    if parser == "antlr":
        from .antlr_builder import parse_antlr  # needs the ANTLR runtime

        return parse_antlr(source)
    raise ValueError(f"unknown parser {parser!r}; expected one of {PARSERS}")
