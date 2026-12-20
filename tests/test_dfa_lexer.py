"""Table-driven DFA lexer vs the hand-written lexer (spec §6.2 optional, M13).

Spec: for every input, dfa_lexer.tokenize(src) returns exactly the tokens of
dsl.lexer.tokenize(src) (kind, value, value type, line, col), or both raise
DSLSyntaxError with the same message at the same line and column.

Partitions
----------
token kind    : KEYWORD · IDENT · NUMBER (int, float) · STRING · OP (each of
                == != < <= > >=) · PUNCT (each of : , . ( )) · EOF only
identifier    : ASCII · leading underscore · Unicode letters · Unicode digit
                inside (x²) · keyword look-alikes (Rule, RULEX) · keyword glued
                to digits (END1)
number        : integer · decimal · "12." then non-digit (backtrack to the last
                accepting state) · "1.2.3" · glued to a word (5km) · leading
                "." (.5) · Unicode digit at the start (BUG-002, error)
string        : empty · '#' inside · Unicode inside · unterminated by newline ·
                unterminated by end of input
skipped text  : spaces, tabs, CR, LF (CRLF line ends) · comment mid-line ·
                comment at end of input without newline · empty input
errors        : lone '=' · lone '!' · '! =' · unknown character (@, $, ;) ·
                error after valid tokens (position)
corpus        : rules/dispatch_rules.edl · rules/approved_generated.edl ·
                every valid and invalid snippet of tests/test_parsers.py ·
                2000 random strings over the EDL alphabet (seeded)
table         : every target state is declared · every state reachable from
                START · every state can reach an accepting state · accepting
                states map to token kinds · every character has exactly one
                class · START has no move on OTHER
parser        : the hand-written parser gives the same AST from DFA tokens
diagram       : docs/uml/dfa.md contains exactly the diagram generated from
                the table
"""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from dsl import dfa_lexer
from dsl.dfa_lexer import (
    ACCEPTING,
    CLASSES,
    SKIP,
    START,
    STATES,
    TRANSITIONS,
    char_class,
    to_mermaid,
)
from dsl.lexer import DSLSyntaxError, Token
from dsl.lexer import tokenize as hand_tokenize
from dsl.parser import Parser
from tests.data.invalid_edl import INVALID
from tests.test_parsers import VALID

ROOT = Path(__file__).resolve().parent.parent
RULE_FILES = [
    ROOT / "rules" / "dispatch_rules.edl",
    ROOT / "rules" / "approved_generated.edl",
]


def outcome(tokenize, source: str) -> object:
    """Tokens as comparable tuples (with value type), or the error raised."""
    try:
        return [
            (t.kind, t.value, type(t.value), t.line, t.col) for t in tokenize(source)
        ]
    except DSLSyntaxError as e:
        return ("error", str(e), e.line, e.col)


def assert_same(source: str) -> None:
    assert outcome(dfa_lexer.tokenize, source) == outcome(hand_tokenize, source), source


def kinds_values(source: str) -> list[tuple[str, object]]:
    return [(t.kind, t.value) for t in dfa_lexer.tokenize(source)]


# ---------------------------------------------------------------- tokens


def test_returns_lexer_tokens() -> None:
    tokens = dfa_lexer.tokenize("RULE r")
    assert all(isinstance(t, Token) for t in tokens)
    assert tokens[-1] == Token("EOF", None, 1, 7)


@pytest.mark.parametrize(
    "source,expected",
    [
        ("RULE", [("KEYWORD", "RULE")]),
        ("Rule RULEX END1", [("IDENT", "Rule"), ("IDENT", "RULEX"), ("IDENT", "END1")]),
        ("_x_1 café x²", [("IDENT", "_x_1"), ("IDENT", "café"), ("IDENT", "x²")]),
        ("42 2.5", [("NUMBER", 42), ("NUMBER", 2.5)]),
        ("12.x", [("NUMBER", 12), ("PUNCT", "."), ("IDENT", "x")]),
        ("1.2.3", [("NUMBER", 1.2), ("PUNCT", "."), ("NUMBER", 3)]),
        ("5km", [("NUMBER", 5), ("KEYWORD", "km")]),
        (".5", [("PUNCT", "."), ("NUMBER", 5)]),
        (
            '"" "a # b" "naïve"',
            [("STRING", ""), ("STRING", "a # b"), ("STRING", "naïve")],
        ),
        (
            "== != < <= > >= <<",
            [("OP", o) for o in ("==", "!=", "<", "<=", ">", ">=", "<", "<")],
        ),
        (": , . ( )", [("PUNCT", p) for p in ":,.()"]),
        ("", []),
        ("  \t\r\n# only a comment", []),
    ],
)
def test_token_partitions(source: str, expected: list[tuple[str, object]]) -> None:
    assert kinds_values(source)[:-1] == expected
    assert_same(source)


def test_number_types() -> None:
    values = [t.value for t in dfa_lexer.tokenize("7 7.0")[:-1]]
    assert values == [7, 7.0]
    assert [type(v) for v in values] == [int, float]


def test_positions_across_lines_and_crlf() -> None:
    tokens = dfa_lexer.tokenize('RULE r:\r\n\tWHEN # c\n  "s"')
    assert [(t.value, t.line, t.col) for t in tokens] == [
        ("RULE", 1, 1),
        ("r", 1, 6),
        (":", 1, 7),
        ("WHEN", 2, 2),
        ("s", 3, 3),
        (None, 3, 6),
    ]


# ---------------------------------------------------------------- errors


@pytest.mark.parametrize(
    "source,message,line,col",
    [
        ("a = b", "unexpected character '='", 1, 3),
        ("!", "unexpected character '!'", 1, 1),
        ("x ! = y", "unexpected character '!'", 1, 3),
        ("RULE r @", "unexpected character '@'", 1, 8),
        ("$", "unexpected character '$'", 1, 1),
        ("a;", "unexpected character ';'", 1, 2),
        ("²", "unexpected character '²'", 1, 1),
        ('NOTIFY "abc\n"', "unterminated string", 1, 8),
        ('x\n  "abc', "unterminated string", 2, 3),
    ],
)
def test_errors(source: str, message: str, line: int, col: int) -> None:
    with pytest.raises(DSLSyntaxError) as info:
        dfa_lexer.tokenize(source)
    assert (info.value.line, info.value.col) == (line, col)
    assert message in str(info.value)
    assert_same(source)


# ---------------------------------------------------------------- corpus


@pytest.mark.parametrize("path", RULE_FILES, ids=lambda p: p.name)
def test_rule_files_tokenize_identically(path: Path) -> None:
    assert_same(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("source", list(VALID.values()), ids=list(VALID))
def test_valid_snippets_tokenize_identically(source: str) -> None:
    assert_same(source)


@pytest.mark.parametrize(
    "source", [case[1] for case in INVALID], ids=[case[0] for case in INVALID]
)
def test_invalid_snippets_tokenize_identically(source: str) -> None:
    assert_same(source)


def test_random_strings_tokenize_identically() -> None:
    alphabet = list('RULEWHN rx_é²1290."#=!<>:,()@\n\t\r') + ["RULE", "km", "1.5"]
    rng = random.Random(314)
    for _ in range(2000):
        source = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 25)))
        assert_same(source)


def test_parser_builds_same_ast_from_dfa_tokens() -> None:
    source = RULE_FILES[0].read_text(encoding="utf-8")
    from_dfa = Parser(dfa_lexer.tokenize(source)).parse_program()
    from_hand = Parser(hand_tokenize(source)).parse_program()
    assert from_dfa == from_hand


# ---------------------------------------------------------------- table


def test_every_target_state_is_declared() -> None:
    for (state, cls), target in TRANSITIONS.items():
        assert state in STATES and target in STATES
        assert cls in CLASSES


def test_every_state_is_reachable_from_start() -> None:
    seen, todo = {START}, [START]
    while todo:
        state = todo.pop()
        for (src, _), target in TRANSITIONS.items():
            if src == state and target not in seen:
                seen.add(target)
                todo.append(target)
    assert seen == set(STATES)


def test_every_state_can_reach_an_accepting_state() -> None:
    good = set(ACCEPTING)
    changed = True
    while changed:
        changed = False
        for (src, _), target in TRANSITIONS.items():
            if target in good and src not in good:
                good.add(src)
                changed = True
    assert good == set(STATES)


def test_accepting_states_name_token_kinds() -> None:
    assert START not in ACCEPTING
    assert set(ACCEPTING) <= set(STATES)
    kinds = {"KEYWORD|IDENT", "NUMBER", "STRING", "OP", "PUNCT", SKIP}
    assert set(ACCEPTING.values()) <= kinds


@pytest.mark.parametrize("ch", list('aZ_é09²٣ \t\r\n#".:,()<>=!@;$\x00'))
def test_every_character_has_one_class(ch: str) -> None:
    assert char_class(ch) in CLASSES


def test_start_rejects_other_characters() -> None:
    assert (START, "OTHER") not in TRANSITIONS
    assert (START, "ALNUM") not in TRANSITIONS


# ---------------------------------------------------------------- diagram


def test_docs_state_diagram_matches_the_table() -> None:
    doc = (ROOT / "docs" / "uml" / "dfa.md").read_text(encoding="utf-8")
    assert "```mermaid\n" + to_mermaid() + "```" in doc
