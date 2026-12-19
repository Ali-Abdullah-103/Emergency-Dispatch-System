"""ANTLR front end: source -> ANTLR parse tree -> the same AST as dsl/parser.py.

Three pieces:

* `_RaiseOnError` - error listener that turns the first ANTLR lexer or parser
  error into DSLSyntaxError(message, line, col) (ANTLR columns are 0-based,
  EDL columns 1-based).
* `_InlineChecks` - parse listener for the context-sensitive checks the
  hand-written parser makes *while* parsing (a resource count must be a whole
  number; DISPATCH/WITHIN/ROUTE/FALLBACK at most once per rule). Running them
  as tokens are consumed, not after the parse, keeps the first-reported error
  identical to the hand-written parser's.
* `AstBuilder` - visitor from the parse tree to dsl.ast_nodes, including the
  `line` fields the validator uses.

Like the hand-written parser, the whole input is lexed before parsing, so a
lexer error anywhere is reported before any parser error.
"""

from __future__ import annotations

from typing import Any

from antlr4 import CommonTokenStream, InputStream
from antlr4.error.ErrorListener import ErrorListener
from antlr4.tree.Tree import ParseTreeListener

from .antlr.EDLLexer import EDLLexer
from .antlr.EDLParser import EDLParser
from .antlr.EDLVisitor import EDLVisitor
from .ast_nodes import (
    And,
    Compare,
    Dispatch,
    Expr,
    Field,
    Literal,
    Matches,
    Not,
    Or,
    Program,
    ResourceRequest,
    Route,
    Rule,
)
from .lexer import DSLSyntaxError


class _RaiseOnError(ErrorListener):  # type: ignore[misc]  # untyped runtime
    def syntaxError(  # noqa: N802 (ANTLR API name)
        self,
        recognizer: Any,
        offendingSymbol: Any,  # noqa: N803
        line: int,
        column: int,
        msg: str,
        e: Any,
    ) -> None:
        raise DSLSyntaxError(msg.replace("<EOF>", "end of input"), line, column + 1)


_CLAUSE_KEYWORDS = {
    EDLParser.DISPATCH: EDLParser.DispatchContext,
    EDLParser.WITHIN: EDLParser.WithinContext,
    EDLParser.ROUTE: EDLParser.RouteContext,
    EDLParser.FALLBACK: EDLParser.FallbackContext,
}


class _InlineChecks(ParseTreeListener):  # type: ignore[misc]
    """Checks made at the moment a token is consumed (see module docstring)."""

    def __init__(self) -> None:
        self.rule_name = ""
        self.seen: set[str] = set()

    def enterEveryRule(self, ctx: Any) -> None:  # noqa: N802
        if isinstance(ctx, EDLParser.Rule_Context):
            self.rule_name, self.seen = "", set()

    def visitTerminal(self, node: Any) -> None:  # noqa: N802
        tok, parent = node.getSymbol(), node.parentCtx
        if isinstance(parent, EDLParser.Rule_Context) and tok.type == EDLParser.IDENT:
            self.rule_name = tok.text
        elif (
            isinstance(parent, EDLParser.RequestContext)
            and tok.type == EDLParser.NUMBER
            and "." in tok.text
        ):
            raise DSLSyntaxError(
                "resource count must be a whole number", tok.line, tok.column + 1
            )
        elif isinstance(parent, _CLAUSE_KEYWORDS.get(tok.type, ())):
            if tok.text in self.seen:
                raise DSLSyntaxError(
                    f"duplicate {tok.text} clause in rule '{self.rule_name}'",
                    tok.line,
                    tok.column + 1,
                )
            self.seen.add(tok.text)


def _number(node: Any) -> int | float:
    text = node.getText()
    return float(text) if "." in text else int(text)


def _string(node: Any) -> str:
    return str(node.getText()[1:-1])


class AstBuilder(EDLVisitor):
    """Parse tree -> dsl.ast_nodes (identical to dsl.parser.Parser's output)."""

    def visitProgram(self, ctx: Any) -> Program:  # noqa: N802
        return Program(tuple(self.visit(r) for r in ctx.rule_()))

    def visitRule_(self, ctx: Any) -> Rule:  # noqa: N802
        clauses: dict[str, Any] = {}
        notify: list[str] = []
        for clause in ctx.clause():
            if clause.notify():
                notify.append(_string(clause.notify().STRING()))
            elif clause.dispatch():
                clauses["DISPATCH"] = self.visit(clause.dispatch())
            elif clause.within():
                clauses["WITHIN"] = float(_number(clause.within().NUMBER()))
            elif clause.route():
                clauses["ROUTE"] = self.visit(clause.route())
            else:
                clauses["FALLBACK"] = float(_number(clause.fallback().NUMBER()))
        return Rule(
            ctx.IDENT().getText(),
            _number(ctx.NUMBER()) if ctx.PRIORITY() else 0,
            self.visit(ctx.expr()),
            clauses.get("DISPATCH"),
            clauses.get("WITHIN"),
            clauses.get("ROUTE"),
            clauses.get("FALLBACK"),
            tuple(notify),
            ctx.RULE().getSymbol().line,
        )

    def visitDispatch(self, ctx: Any) -> Dispatch:  # noqa: N802
        return Dispatch(tuple(self.visit(r) for r in ctx.request()))

    def visitRequest(self, ctx: Any) -> ResourceRequest:  # noqa: N802
        cap = _string(ctx.STRING()) if ctx.WITH() else None
        return ResourceRequest(int(ctx.NUMBER().getText()), ctx.IDENT().getText(), cap)

    def visitRoute(self, ctx: Any) -> Route:  # noqa: N802
        return Route(_string(ctx.STRING()) if ctx.WITH() else None)

    def visitExpr(self, ctx: Any) -> Expr:  # noqa: N802
        parts = [self.visit(a) for a in ctx.andExpr()]
        left = parts[0]
        for right in parts[1:]:  # left-associative, as in the hand-written parser
            left = Or(left, right)
        return left

    def visitAndExpr(self, ctx: Any) -> Expr:  # noqa: N802
        parts = [self.visit(n) for n in ctx.notExpr()]
        left = parts[0]
        for right in parts[1:]:
            left = And(left, right)
        return left

    def visitNotExpr(self, ctx: Any) -> Expr:  # noqa: N802
        if ctx.NOT():
            return Not(self.visit(ctx.notExpr()))
        return self.visit(ctx.comparison())

    def visitComparison(self, ctx: Any) -> Expr:  # noqa: N802
        left = self.visit(ctx.operand(0))
        if ctx.COMPARE_OP():
            return Compare(ctx.COMPARE_OP().getText(), left, self.visit(ctx.operand(1)))
        if ctx.MATCHES():
            return Matches(left, _string(ctx.STRING()))
        return left

    def visitOperand(self, ctx: Any) -> Expr:  # noqa: N802
        if ctx.field():
            return self.visit(ctx.field())
        if ctx.NUMBER():
            return Literal(_number(ctx.NUMBER()))
        if ctx.STRING():
            return Literal(_string(ctx.STRING()))
        if ctx.TRUE():
            return Literal(True)
        if ctx.FALSE():
            return Literal(False)
        return self.visit(ctx.expr())

    def visitField(self, ctx: Any) -> Field:  # noqa: N802
        idents = ctx.IDENT()
        return Field(tuple(i.getText() for i in idents), idents[0].getSymbol().line)


def parse_antlr(source: str) -> Program:
    """Parse EDL source with the ANTLR-generated parser.

    Parameters
    ----------
    source : str
        EDL program text.

    Returns
    -------
    Program
        Equal to dsl.parser.parse(source, parser="handwritten").

    Raises
    ------
    DSLSyntaxError
        At the first lexical, syntactic or inline-checked error, with the same
        line and column as the hand-written parser (message wording differs).

    Notes
    -----
    Pre: none. Post: as Returns/Raises; no state is kept between calls.
    """
    listener = _RaiseOnError()
    lexer = EDLLexer(InputStream(source))
    lexer.removeErrorListeners()
    lexer.addErrorListener(listener)
    tokens = CommonTokenStream(lexer)
    tokens.fill()  # lex everything first: lexer errors win, as in dsl.lexer
    parser = EDLParser(tokens)
    parser.removeErrorListeners()
    parser.addErrorListener(listener)
    parser.addParseListener(_InlineChecks())
    tree = parser.program()
    if not tree.rule_():
        raise DSLSyntaxError("program contains no rules", 1, 1)
    return AstBuilder().visit(tree)
