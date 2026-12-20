"""Table-driven DFA lexer for EDL (spec §6.2, optional M13).

The same tokens as the hand-written lexer in `dsl/lexer.py`, but produced by
a deterministic finite automaton whose transition table is plain data:

    char_class(ch)                    each character -> one of CLASSES
    TRANSITIONS[(state, char class)]  -> next state (a missing entry = no move)
    ACCEPTING[state]                  -> the token kind recognised there

`tokenize` runs the automaton from START and uses the *maximal munch* rule:
it follows transitions as far as they go, then emits the longest prefix that
ended in an accepting state. That is how "12." followed by a letter becomes
NUMBER 12 and PUNCT "." (state NUM_DOT is not accepting, so the lexer backs
up to the last accepting state, NUM). Identifiers and keywords share one
state; a word is a KEYWORD when it is in `dsl.lexer.KEYWORDS`.

`to_mermaid()` draws the state diagram from the same table, so the diagram
in docs/uml/dfa.md cannot drift from the code (tests/test_dfa_lexer.py).
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from .lexer import DIGITS, KEYWORDS, DSLSyntaxError, Token

# ---------------------------------------------------------------- alphabet

CLASSES: tuple[str, ...] = (
    "LETTER",  # str.isalpha() or "_"
    "DIGIT",  # ASCII 0-9 only (BUG-002)
    "ALNUM",  # other str.isalnum(): "²", "٣" - allowed inside identifiers only
    "SPACE",  # " ", "\t", "\r"
    "NEWLINE",  # "\n"
    "HASH",  # "#"
    "QUOTE",  # '"'
    "DOT",  # "."
    "PUNCT",  # ":", ",", "(", ")"
    "LT",  # "<"
    "GT",  # ">"
    "EQ",  # "="
    "BANG",  # "!"
    "OTHER",  # anything else
)

_SINGLE = MappingProxyType(
    {
        " ": "SPACE",
        "\t": "SPACE",
        "\r": "SPACE",
        "\n": "NEWLINE",
        "#": "HASH",
        '"': "QUOTE",
        ".": "DOT",
        ":": "PUNCT",
        ",": "PUNCT",
        "(": "PUNCT",
        ")": "PUNCT",
        "<": "LT",
        ">": "GT",
        "=": "EQ",
        "!": "BANG",
    }
)


def char_class(ch: str) -> str:
    """The character class of one character.

    Pre: len(ch) == 1.
    Post: the result is in CLASSES; every character has exactly one class.
    """
    if ch in _SINGLE:
        return _SINGLE[ch]
    if ch in DIGITS:
        return "DIGIT"
    if ch.isalpha() or ch == "_":
        return "LETTER"
    if ch.isalnum():
        return "ALNUM"
    return "OTHER"


# ---------------------------------------------------------------- automaton

START = "START"
SKIP = "SKIP"  # accepted, but no token (whitespace, comments)

STATES: tuple[str, ...] = (
    START,
    "WS",
    "COMMENT",
    "IDENT",
    "NUM",
    "NUM_DOT",
    "FRAC",
    "STR",
    "STR_END",
    "LT",
    "LE",
    "GT",
    "GE",
    "EQ",
    "EQ_EQ",
    "BANG",
    "NEQ",
    "PUNCT",
)


def _build_transitions() -> dict[tuple[str, str], str]:
    t: dict[tuple[str, str], str] = {}

    def add(state: str, classes: tuple[str, ...], target: str) -> None:
        for cls in classes:
            t[(state, cls)] = target

    add(START, ("SPACE", "NEWLINE"), "WS")
    add(START, ("HASH",), "COMMENT")
    add(START, ("LETTER",), "IDENT")
    add(START, ("DIGIT",), "NUM")
    add(START, ("QUOTE",), "STR")
    add(START, ("LT",), "LT")
    add(START, ("GT",), "GT")
    add(START, ("EQ",), "EQ")
    add(START, ("BANG",), "BANG")
    add(START, ("DOT", "PUNCT"), "PUNCT")

    add("WS", ("SPACE", "NEWLINE"), "WS")
    add("COMMENT", tuple(c for c in CLASSES if c != "NEWLINE"), "COMMENT")
    add("IDENT", ("LETTER", "DIGIT", "ALNUM"), "IDENT")

    add("NUM", ("DIGIT",), "NUM")
    add("NUM", ("DOT",), "NUM_DOT")
    add("NUM_DOT", ("DIGIT",), "FRAC")
    add("FRAC", ("DIGIT",), "FRAC")

    add("STR", tuple(c for c in CLASSES if c not in ("QUOTE", "NEWLINE")), "STR")
    add("STR", ("QUOTE",), "STR_END")

    add("LT", ("EQ",), "LE")
    add("GT", ("EQ",), "GE")
    add("EQ", ("EQ",), "EQ_EQ")
    add("BANG", ("EQ",), "NEQ")
    return t


TRANSITIONS: Mapping[tuple[str, str], str] = MappingProxyType(_build_transitions())

ACCEPTING: Mapping[str, str] = MappingProxyType(
    {
        "WS": SKIP,
        "COMMENT": SKIP,
        "IDENT": "KEYWORD|IDENT",
        "NUM": "NUMBER",
        "FRAC": "NUMBER",
        "STR_END": "STRING",
        "LT": "OP",
        "LE": "OP",
        "GT": "OP",
        "GE": "OP",
        "EQ_EQ": "OP",
        "NEQ": "OP",
        "PUNCT": "PUNCT",
    }
)

# Error when the automaton gets stuck before any accepting state. A state not
# listed here reports the first character of the attempted token.
STUCK_ERRORS: Mapping[str, str] = MappingProxyType({"STR": "unterminated string"})


# ---------------------------------------------------------------- driver


def _token(kind: str, lexeme: str, line: int, col: int) -> Token:
    if kind == "KEYWORD|IDENT":
        return Token("KEYWORD" if lexeme in KEYWORDS else "IDENT", lexeme, line, col)
    if kind == "NUMBER":
        value: object = float(lexeme) if "." in lexeme else int(lexeme)
        return Token("NUMBER", value, line, col)
    if kind == "STRING":
        return Token("STRING", lexeme[1:-1], line, col)
    return Token(kind, lexeme, line, col)


def tokenize(source: str) -> list[Token]:
    """Split EDL source into tokens by running the DFA with maximal munch.

    Parameters
    ----------
    source : str
        EDL program text.

    Returns
    -------
    list[Token]
        The tokens, each with the line and column (1-based) of its first
        character, ending with one EOF token at the end of the input.

    Raises
    ------
    DSLSyntaxError
        "unterminated string" at the opening quote, or "unexpected character"
        at a character that cannot start a token.

    Notes
    -----
    Pre: none (any str).
    Post: the result equals dsl.lexer.tokenize(source), and an error is raised
    exactly when dsl.lexer.tokenize raises, with the same message, line and
    column (tests/test_dfa_lexer.py).
    """
    tokens: list[Token] = []
    i, line, col, n = 0, 1, 1, len(source)
    while i < n:
        state, j = START, i
        last: tuple[int, str] | None = None  # (end, accepting state)
        while j < n:
            nxt = TRANSITIONS.get((state, char_class(source[j])))
            if nxt is None:
                break
            state, j = nxt, j + 1
            if state in ACCEPTING:
                last = (j, state)
        if last is None:
            message = STUCK_ERRORS.get(state, f"unexpected character {source[i]!r}")
            raise DSLSyntaxError(message, line, col)
        end, accepted = last
        lexeme = source[i:end]
        kind = ACCEPTING[accepted]
        if kind != SKIP:
            tokens.append(_token(kind, lexeme, line, col))
        newlines = lexeme.count("\n")
        if newlines:
            line, col = line + newlines, len(lexeme) - lexeme.rfind("\n")
        else:
            col += len(lexeme)
        i = end
    tokens.append(Token("EOF", None, line, col))
    return tokens


# ---------------------------------------------------------------- diagram


def to_mermaid() -> str:
    """The automaton as a Mermaid state diagram, one edge per state pair.

    Post: every transition in TRANSITIONS appears in exactly one edge label;
    a label that would list most classes is written "any except ...".
    Accepting states have an edge to [*] labelled with their token kind.
    """
    edges: dict[tuple[str, str], list[str]] = {}
    for (src, cls), dst in TRANSITIONS.items():
        edges.setdefault((src, dst), []).append(cls)
    lines = ["stateDiagram-v2", "    direction LR", f"    [*] --> {START}"]
    for (src, dst), classes in edges.items():
        ordered = [c for c in CLASSES if c in classes]
        missing = [c for c in CLASSES if c not in classes]
        if len(ordered) > len(CLASSES) // 2:
            label = "any except " + ", ".join(missing)
        else:
            label = ", ".join(ordered)
        lines.append(f"    {src} --> {dst}: {label}")
    for state, kind in ACCEPTING.items():
        label = "skip" if kind == SKIP else kind.replace("|", " or ")
        lines.append(f"    {state} --> [*]: {label}")
    return "\n".join(lines) + "\n"
