"""Lexer for the Emergency Dispatch DSL (EDL).

Turns rule source text into a flat list of tokens, each carrying its
line and column so later stages can report precise error locations.
"""

from dataclasses import dataclass
from typing import Any

KEYWORDS = {
    # rule structure
    "RULE",
    "PRIORITY",
    "WHEN",
    "DISPATCH",
    "WITH",
    "WITHIN",
    "ROUTE",
    "TO",
    "FALLBACK",
    "RADIUS",
    "NOTIFY",
    "END",
    # boolean logic
    "AND",
    "OR",
    "NOT",
    "MATCHES",
    "true",
    "false",
    # domain words
    "km",
    "hospital",
    "unit",
}

COMPARE_OPS = {"==", "!=", ">=", "<=", ">", "<"}

# ASCII only: str.isdigit() also accepts e.g. "\u00b2" (int() then crashes) and
# "\u0663" (silently read as 3). See docs/BUGS.md, BUG-002.
DIGITS = frozenset("0123456789")


@dataclass(frozen=True)
class Token:
    kind: str  # KEYWORD, IDENT, NUMBER, STRING, OP, PUNCT, EOF
    value: Any  # str | int | float for literals, None for EOF
    line: int
    col: int

    def __repr__(self):
        return f"{self.kind}({self.value!r})@{self.line}:{self.col}"


class DSLSyntaxError(Exception):
    def __init__(self, message, line, col):
        super().__init__(f"line {line}, col {col}: {message}")
        self.line, self.col = line, col


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    i, line, col = 0, 1, 1
    n = len(source)

    def advance(k=1):
        nonlocal i, line, col
        for _ in range(k):
            if source[i] == "\n":
                line, col = line + 1, 1
            else:
                col += 1
            i += 1

    while i < n:
        ch = source[i]

        if ch in " \t\r\n":
            advance()
            continue
        if ch == "#":  # comment to end of line
            while i < n and source[i] != "\n":
                advance()
            continue

        start_line, start_col = line, col

        if ch.isalpha() or ch == "_":  # identifier / keyword
            j = i
            while j < n and (source[j].isalnum() or source[j] == "_"):
                j += 1
            word = source[i:j]
            kind = "KEYWORD" if word in KEYWORDS else "IDENT"
            tokens.append(Token(kind, word, start_line, start_col))
            advance(j - i)
            continue

        if ch in DIGITS:  # integer or decimal
            j = i
            while j < n and source[j] in DIGITS:
                j += 1
            if j < n and source[j] == "." and j + 1 < n and source[j + 1] in DIGITS:
                j += 1
                while j < n and source[j] in DIGITS:
                    j += 1
            text = source[i:j]
            value = float(text) if "." in text else int(text)
            tokens.append(Token("NUMBER", value, start_line, start_col))
            advance(j - i)
            continue

        if ch == '"':  # string literal
            j = i + 1
            while j < n and source[j] != '"':
                if source[j] == "\n":
                    raise DSLSyntaxError("unterminated string", start_line, start_col)
                j += 1
            if j >= n:
                raise DSLSyntaxError("unterminated string", start_line, start_col)
            tokens.append(Token("STRING", source[i + 1 : j], start_line, start_col))
            advance(j - i + 1)
            continue

        two = source[i : i + 2]
        # len check: at the end of input the slice is one character, and "<" or
        # ">" alone must not take the two-character branch (BUG-007)
        if len(two) == 2 and two in COMPARE_OPS:
            tokens.append(Token("OP", two, start_line, start_col))
            advance(2)
            continue
        if ch in "<>":
            tokens.append(Token("OP", ch, start_line, start_col))
            advance()
            continue
        if ch in ":,.()":
            tokens.append(Token("PUNCT", ch, start_line, start_col))
            advance()
            continue

        raise DSLSyntaxError(f"unexpected character {ch!r}", start_line, start_col)

    tokens.append(Token("EOF", None, line, col))
    return tokens
