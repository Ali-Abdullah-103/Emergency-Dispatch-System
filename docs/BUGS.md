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

## BUG-003 — Equally distant hospitals were picked in arbitrary order

- **Found:** M4, while writing the hospital tie-break test (open question 3).
- **Reproduce:** insert two general hospitals at the same coordinates, `H-ZZZ` first and then `H-AAA`, and dispatch a minor medical call there. The bed went to `H-ZZZ`, the first row SQLite returned.
- **Locate:** `dsl/executor.py`, `_reserve_hospital`: `ORDER BY d`.
- **Cause:** with only the distance as the sort key, SQLite returns equally distant rows in whatever order it finds them, so the choice depended on the order of insertion. Units already used `ORDER BY d, id`.
- **Fix:** `ORDER BY d, id`. Equally distant hospitals now go to the lowest id, the same rule as units (decision D20).
- **Regression test:** `tests/test_lifecycle.py::test_hospitals_at_equal_distance_lowest_id_wins`.

## BUG-004 — Original DSL tests left SQLite connections open

- **Found:** M1 (the 5 `ResourceWarning: unclosed database` warnings); fixed in M4.
- **Reproduce:** `python -m pytest tests/test_dsl.py -W error::ResourceWarning` reported unclosed connections from four tests.
- **Locate:** `tests/test_dsl.py`. `test_dispatch_assigns_nearest_matching_units`, `test_database_rejects_second_active_assignment`, `test_conditional_update_detects_lost_race` and `test_concurrent_dispatch_never_double_assigns` call `connect(db)` and never close the connection.
- **Cause:** a defect in the tests, not in the engine. CPython closes the connection only when it is garbage-collected, and warns.
- **Fix:** an autouse fixture in `tests/test_dsl.py` records every connection the tests open and closes them after each test. No test input or assertion changed (decision D21).
- **Regression check:** `bash scripts/check.sh` shows no warnings; the suite also passes with `-W error::ResourceWarning`.

## BUG-005 — Intermittent `CancelledError` when closing `/ws/events` under `TestClient`

- **Found:** M7, while re-running `bash scripts/check.sh --slow` to verify M1–M7.
- **Reproduce:** `tests/test_api.py::test_websocket_receives_unit_assigned_after_dispatch` intermittently raised `concurrent.futures._base.CancelledError` on exiting `with client.websocket_connect("/ws/events")`.
- **Locate:** `api/routers/events.py`, `stream_events` `finally:` block (`await asyncio.gather(recv_task, next_task, return_exceptions=True)`).
- **Cause:** Starlette's `TestClient.__exit__` sends `websocket.disconnect` and immediately cancels the `anyio.CancelScope` wrapping the WebSocket task. Calling `await asyncio.gather(...)` inside `finally:` yielded to the event loop, so cancellation interrupted `finally:` before `worker.join(timeout=1.0)` ran and propagated `CancelledError` back out of `TestClient.__exit__`.
- **Fix:** kept the `finally:` block synchronous (stop event, unsubscribe, cancel pending tasks with a done-callback to consume any non-cancellation exception, then `worker.join(timeout=1.0)`).
- **Regression check:** `tests/test_api.py::test_websocket_receives_unit_assigned_after_dispatch` also asserts `bus.subscriber_count() == 0` after disconnect; `bash scripts/check.sh --slow` passes cleanly.

## BUG-006 — API tests counted rules approved on the developer's machine

- **Found:** after M11, when a `git push` was blocked by the pre-push hook. The rule assistant had been tried with a real LLM, and one generated rule was approved locally.
- **Reproduce:** approve any generated rule (it is appended to `rules/approved_generated.edl`), then run `python -m pytest tests/test_api.py`. `test_health` failed with `assert 13 == 12`.
- **Locate:** `tests/test_api.py`, `make_client` and two other `create_app(...)` calls. They passed the repository's `rules/dispatch_rules.edl`, and `create_app` defaults the approved-rules file to `approved_generated.edl` next to it.
- **Cause:** a test isolation defect. The tests read a file the running application writes, so results depended on what had been approved locally. The M11 rule-assistant tests already used a temporary file; these older tests did not.
- **Fix:** every `create_app` call in `tests/test_api.py` passes `approved_rules_path` inside the test's `tmp_path`. The application code is unchanged.
- **Regression test:** `tests/test_api.py` passes whatever `rules/approved_generated.edl` contains. Checked by approving a rule locally and running `bash scripts/check.sh`.

## BUG-007 — Hand-written lexer crashed on `<` or `>` at the end of the input

- **Found:** M13, by the differential test between the new DFA lexer and the hand-written lexer, on the inputs `<<`, `a <` and random strings.
- **Reproduce:** `tokenize("RULE r: WHEN incident.injured >")` raised `IndexError: string index out of range` instead of `DSLSyntaxError`. Through the API, `POST /api/rules/validate` with `parser="handwritten"` returned **HTTP 500**, so typing a condition in the Rules lab could hit it. The ANTLR parser reported the error correctly at line 1, col 32.
- **Locate:** `dsl/lexer.py`, the operator branch: `two = source[i : i + 2]`, then `if two in COMPARE_OPS: ... advance(2)`.
- **Cause:** `COMPARE_OPS` holds the one-character operators `<` and `>` as well as the two-character ones. At the end of the input the slice `source[i : i + 2]` is a single character, so `"<"` matched the two-character branch, and `advance(2)` read past the end of the string. In the middle of the input the slice always has two characters, which hid the bug.
- **Fix:** the two-character branch also requires `len(two) == 2`. The DFA lexer cannot have this bug: `LT` is an accepting state, and the automaton only moves to `LE` on a following `=`.
- **Regression tests:** the invalid-snippet corpus entries `trailing_greater_than`, `trailing_less_than` and `lone_less_than` (`tests/data/invalid_edl.py`, run by `tests/test_parsers.py` on both parsers), `tests/test_api.py::test_validate_operator_at_end_of_input_is_an_error_not_a_500`, and the `<<` and random-string cases in `tests/test_dfa_lexer.py`.
