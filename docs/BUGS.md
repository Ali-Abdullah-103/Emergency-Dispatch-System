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
