# Bug log

Every real bug found: reproduce → locate → cause → fix → regression test (PROJECT_SPEC.md §12).

## BUG-001 — `demo.py --ast` crashes when output is piped on Windows

- **Found:** M1, while checking the baseline.
- **Reproduce:** on Windows, `python demo.py --ast > out.txt` (or run it from a tool that pipes stdout).
  Result: `UnicodeEncodeError: 'charmap' codec can't encode characters in position 37-39`.
- **Locate:** traceback points at `print(pretty(rule))` in `demo.py`; `dsl.ast_nodes.pretty` draws the tree with `├──` / `└──` (U+251C, U+2500, U+2514).
- **Cause:** when stdout is not a console, Python encodes it with the locale code page (cp1252 on this machine), which has no box-drawing characters. In an interactive console Python writes UTF-16 to the console and the bug is hidden.
- **Fix:** `demo.py` reconfigures `sys.stdout` to UTF-8 at start-up. `pretty()` itself is unchanged (the UI will use the same tree).
- **Regression test:** `tests/test_demo.py::test_demo_runs_whatever_the_stdout_encoding` runs the demo with `PYTHONIOENCODING=cp1252` and `utf-8`, with and without `--ast`.

## BUG-002 — Unicode digits crash the lexer or are read as numbers

- **Found:** M3, while choosing the ANTLR `NUMBER` rule. The question "does the grammar's `[0-9]` match what the hand-written lexer accepts?" exposed it.
- **Reproduce:** `parse('RULE r PRIORITY ²: WHEN incident.trapped NOTIFY "x" END')` raised `ValueError: invalid literal for int() with base 10: '²'` instead of `DSLSyntaxError`. With `PRIORITY ٣` (Arabic-Indic three) the rule parsed with priority 3.
- **Locate:** `dsl/lexer.py`, number branch: `ch.isdigit()` and `source[j].isdigit()`.
- **Cause:** `str.isdigit()` is true for every Unicode digit, including superscripts (`²`), which `int()` rejects, and other scripts' digits (`٣`, full-width `３`), which `int()` accepts. The EBNF's NUMBER means ASCII digits.
- **Fix:** the lexer accepts only `0-9` (`DIGITS`); any other digit is an "unexpected character" `DSLSyntaxError`. Identifiers are unchanged (`x²` is still an identifier, as `str.isalnum` allows).
- **Regression tests:** `tests/test_parsers.py::test_non_ascii_digit_is_a_syntax_error_not_a_crash`, `test_non_ascii_digits_still_allowed_inside_identifiers`, and the corpus entries `unicode_superscript_digit` and `arabic_indic_digit`, which check both parsers.
