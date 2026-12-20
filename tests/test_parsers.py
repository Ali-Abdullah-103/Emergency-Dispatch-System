"""Differential tests: ANTLR-generated parser vs hand-written parser (spec §6.4).

Spec: for all valid inputs parse(src, "antlr") == parse(src, "handwritten")
(AST equality, including the `line` fields); for invalid inputs both raise
DSLSyntaxError at the same line (and, stronger than the spec, the same column).

Partitions
----------
rule files    : every rule of rules/dispatch_rules.edl, one at a time · the whole file
valid snippet : each clause kind · clauses in any order · repeated NOTIFY · no
                PRIORITY · int / float numbers · literal on the left · NOT NOT ·
                nested parentheses · AND/OR precedence · MATCHES · bare boolean ·
                multi-line expression (Field.line) · comments (end of line, end of
                file without newline, '#' inside a string) · CRLF · tabs ·
                identifiers that look like keywords (Rule, RULEX) · Unicode letters
invalid       : tests/data/invalid_edl.py (36 snippets): lexer errors, parser
                errors, semantic errors raised while parsing (whole-number count,
                duplicate clause), error ordering (lexer before parser, earliest
                error wins), empty program, Unicode digits (BUG-002), comparison
                operator as the last character (BUG-007)
entry point   : unknown parser name
"""

import shutil
import subprocess
from pathlib import Path

import pytest

from dsl.ast_nodes import And, Compare, Field, Literal, Or
from dsl.lexer import DSLSyntaxError, tokenize
from dsl.parser import PARSERS, parse
from tests.data.invalid_edl import INVALID

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "rules" / "dispatch_rules.edl"


def _split_rules(source: str) -> list[str]:
    """One source string per RULE ... END block of a rule file."""
    blocks, current = [], []
    for line in source.splitlines(keepends=True):
        current.append(line)
        if line.strip() == "END":
            blocks.append("".join(current))
            current = []
    return blocks


RULE_FILE = RULES.read_text(encoding="utf-8")
SINGLE_RULES = _split_rules(RULE_FILE)

VALID = {
    "minimal": 'RULE r: WHEN incident.trapped NOTIFY "x" END',
    "all_clauses_any_order": (
        'RULE r PRIORITY 7: WHEN incident.trapped NOTIFY "a" ROUTE TO hospital '
        'WITH unit "trauma" FALLBACK RADIUS 30 km DISPATCH 1 fire_truck WITH '
        '"rescue", 2 ambulance WITHIN 10 km NOTIFY "b" END'
    ),
    "route_without_unit": "RULE r: WHEN incident.trapped ROUTE TO hospital END",
    "float_numbers": (
        "RULE r PRIORITY 2.5: WHEN incident.floors >= 10.5 "
        "DISPATCH 1 fire_truck WITHIN 7.25 km END"
    ),
    "literal_on_left": 'RULE r: WHEN 3 < incident.injured NOTIFY "x" END',
    "not_not": 'RULE r: WHEN NOT NOT incident.armed NOTIFY "x" END',
    "nested_parens": (
        "RULE r: WHEN ((incident.armed OR (incident.hazmat)) AND NOT (incident.type "
        '== "fire")) NOTIFY "x" END'
    ),
    "precedence": (
        "RULE r: WHEN incident.hazmat OR incident.armed AND incident.trapped OR NOT "
        'incident.injured != 0 NOTIFY "x" END'
    ),
    "all_operators": (
        "RULE r: WHEN incident.injured == 1 OR incident.injured != 2 OR "
        "incident.injured > 3 OR incident.injured >= 4 OR incident.injured < 5 OR "
        'incident.injured <= 6 NOTIFY "x" END'
    ),
    "matches": (
        'RULE r: WHEN incident.description MATCHES "(gas|fuel).{0,15}leak" '
        'NOTIFY "x" END'
    ),
    "bare_booleans": 'RULE r: WHEN true AND NOT false OR incident.trapped NOTIFY "x" END',
    "multiline_field_lines": (
        'RULE r:\n  WHEN incident.type == "fire"\n       AND incident.floors > 10\n'
        '       OR\n  incident.trapped\n  NOTIFY "x"\nEND'
    ),
    "comments_everywhere": (
        "# header\nRULE r: # after colon\n  WHEN incident.trapped # cond\n"
        '  NOTIFY "a # not a comment" # tail\nEND # no newline at end'
    ),
    "crlf_and_tabs": 'RULE r:\r\n\tWHEN\tincident.trapped\r\n\tNOTIFY "x"\r\nEND\r\n',
    "keyword_lookalike_names": (
        'RULE Rule: WHEN incident.trapped NOTIFY "x" END\n'
        'RULE RULEX: WHEN incident.armed NOTIFY "y" END\n'
        'RULE _x_1: WHEN incident.hazmat NOTIFY "z" END'
    ),
    "unicode_identifier": 'RULE café_règle: WHEN incident.trapped NOTIFY "x" END',
    "number_glued_to_word": "RULE r: WHEN incident.trapped DISPATCH 1fire_truck WITHIN 5km END",
    "empty_string_literal": 'RULE r: WHEN incident.type == "" NOTIFY "" END',
}


def both(source: str):
    return parse(source, parser="handwritten"), parse(source, parser="antlr")


# ---------------- valid inputs: AST equality ----------------


def test_rule_file_has_12_rules() -> None:
    assert len(SINGLE_RULES) == 12


@pytest.mark.parametrize("source", SINGLE_RULES, ids=lambda s: s.split()[1])
def test_each_rule_parses_identically(source: str) -> None:
    hand, antlr = both(source)
    assert antlr == hand


def test_whole_rule_file_parses_identically() -> None:
    hand, antlr = both(RULE_FILE)
    assert antlr == hand
    assert len(antlr.rules) == 12


@pytest.mark.parametrize("source", VALID.values(), ids=VALID.keys())
def test_valid_snippets_parse_identically(source: str) -> None:
    hand, antlr = both(source)
    assert antlr == hand


def test_line_fields_survive_the_antlr_builder() -> None:
    prog = parse(VALID["multiline_field_lines"], parser="antlr")
    rule = prog.rules[0]
    assert rule.line == 1
    # Or(And(type == "fire", floors > 10), trapped): fields on lines 2, 3 and 5
    cond = rule.condition
    assert isinstance(cond, Or) and isinstance(cond.left, And)
    first, second = cond.left.left, cond.left.right
    assert isinstance(first, Compare) and isinstance(first.left, Field)
    assert isinstance(second, Compare) and isinstance(second.left, Field)
    assert isinstance(cond.right, Field)
    assert (first.left.line, second.left.line, cond.right.line) == (2, 3, 5)


def _right_literal(source: str) -> Literal:
    cond = parse(source, parser="antlr").rules[0].condition
    assert isinstance(cond, Compare) and isinstance(cond.right, Literal)
    return cond.right


def test_number_types_are_preserved() -> None:
    assert parse(VALID["float_numbers"], parser="antlr").rules[0].priority == 2.5
    assert type(_right_literal(VALID["float_numbers"]).value) is float
    source = VALID["minimal"].replace("trapped", "injured > 3")
    assert type(_right_literal(source).value) is int


# ---------------- invalid inputs: same error position ----------------


def test_invalid_corpus_has_at_least_15_snippets() -> None:
    assert len(INVALID) >= 15


@pytest.mark.parametrize(
    "source, line, col", [c[1:] for c in INVALID], ids=[c[0] for c in INVALID]
)
@pytest.mark.parametrize("parser", PARSERS)
def test_invalid_snippets_fail_at_the_same_place(
    parser: str, source: str, line: int, col: int
) -> None:
    with pytest.raises(DSLSyntaxError) as e:
        parse(source, parser=parser)
    assert (e.value.line, e.value.col) == (line, col), str(e.value)
    assert f"line {line}" in str(e.value)


def test_unknown_parser_name() -> None:
    with pytest.raises(ValueError, match="unknown parser"):
        parse(VALID["minimal"], parser="yacc")


# ---------------- BUG-002: Unicode digits in the hand-written lexer ----------------


@pytest.mark.parametrize("digit", ["\u00b2", "\u0663", "\uff13"])
def test_non_ascii_digit_is_a_syntax_error_not_a_crash(digit: str) -> None:
    with pytest.raises(DSLSyntaxError, match="unexpected character"):
        tokenize(f"PRIORITY {digit}")


def test_non_ascii_digits_still_allowed_inside_identifiers() -> None:
    tok = tokenize("x\u00b2")[0]
    assert (tok.kind, tok.value) == ("IDENT", "x\u00b2")


# ---------------- generated code is up to date ----------------


@pytest.mark.skipif(
    not (shutil.which("java") and shutil.which("bash"))
    or not (ROOT / "tools" / "antlr-4.13.2-complete.jar").exists(),
    reason="needs java, bash and tools/antlr-4.13.2-complete.jar",
)
def test_gen_parser_script_reproduces_committed_files(tmp_path: Path) -> None:
    out = tmp_path / "antlr"
    subprocess.run(
        # full path: on Windows a bare "bash" can resolve to the WSL stub in System32
        [str(shutil.which("bash")), "scripts/gen_parser.sh", out.as_posix()],
        cwd=ROOT,
        check=True,
        capture_output=True,
        timeout=120,
    )
    committed = ROOT / "dsl" / "antlr"
    for name in ("EDLLexer.py", "EDLParser.py", "EDLVisitor.py", "EDLListener.py"):
        assert (out / name).read_text() == (committed / name).read_text(), name
