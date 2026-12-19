# PROGRESS

Milestones from PROJECT_SPEC.md §14. One milestone at a time; stop and report after each.

| # | Milestone | Status |
|---|---|---|
| M1 | Repo & tooling | ✅ done (2026-12-19) |
| M2 | `Incident` ADT, gazetteer, `RuleBasedExtractor`, agent loop | ⬜ |
| M3 | ANTLR grammar, visitor, error listener | ⬜ |
| M4 | Pending queue, `incident_hospital`, discharge, event bus, frozen plan/result | ⬜ |
| M5 | Dispatcher, unsafe executor, race lab | ⬜ |
| M6 | CLI | ⬜ |
| M7 | FastAPI backend + WebSocket | ⬜ |
| M8 | Frontend pages 1–3 | ⬜ |
| M9 | Frontend pages 4–5 | ⬜ |
| M10 | LLM client, `LLMExtractor`, evaluation | ⬜ |
| M11 | Rule-authoring assistant | ⬜ |
| M12 | Docs | ⬜ |
| M13 | DFA lexer (optional) | ⬜ |

---

## M1 — Repo & tooling

**Done**
- Imported the Assignment 2 code (`dsl/`, `rules/`, `tests/`, `demo.py`, `README.md`) as an unchanged baseline commit.
- `pyproject.toml`: project metadata, pinned dev dependencies (`pytest`, `pytest-cov`, `mypy`, `black`), black and pytest config (`slow` marker registered for M5).
- `mypy.ini`: strict globally (so new packages are strict by default); relaxed for `dsl/`, `tests/`, `demo.py`.
- `.env.example`, `.gitignore`, `README.md` setup/run/check instructions, `docs/BUGS.md`.
- Existing code formatted with black (no logic changes).
- Type-only annotations in `dsl/` so mypy passes (see Decisions).
- Fixed BUG-001 (`demo.py --ast` crash with piped output on Windows) with a regression test.

**Checks**

| Check | Result |
|---|---|
| `python -m pytest` | 61 passed (57 original + 4 new in `tests/test_demo.py`) |
| `python -m mypy` | Success: no issues found in 13 source files |
| `python -m black --check .` | 13 files unchanged |
| `python demo.py --ast` | runs, 12 rules validated |

---

## Decisions

- **D1 (M1) — Source of the starting code.** The project folder was empty; the starting code was taken from `edl_dispatch_dsl.zip` (Assignment 2, 14 files, dated 2026-12-06). Its suite has exactly 57 tests, matching the spec. Committed unchanged as the first commit so later diffs are reviewable.
- **D2 (M1) — Black reformats existing code.** §0 requires `black --check .` clean, so `dsl/`, `tests/test_dsl.py` and `demo.py` were reformatted (line length 88, the black default). Formatting only, in its own commit. `rules/*.edl` is not Python and is untouched.
- **D3 (M1) — mypy layout.** mypy's `strict` is a global-only option, so `mypy.ini` sets `strict = True` globally and relaxes it per module for `dsl.*`, `tests.*` and `demo`. For `dsl/` "tighten if cheap" was applied: `check_untyped_defs = True` (function bodies are checked). `tests/test_dsl.py` alone keeps `check_untyped_defs = False`, so the original 57 tests stay unedited (they rely on implicit narrowing of the `Expr` union); new tests are body-checked. New packages must be added to `files =` in `mypy.ini` when created.
- **D4 (M1) — Type-only fixes in `dsl/`.** 17 mypy errors (non-strict) were fixed without behaviour change: `Token.value: object` → `Any` (it is str/int/float/None by token kind), and annotations on `clauses`/`notify` (parser), `INCIDENT_SCHEMA` (validator), `taken` (executor).
- **D5 (M1) — Dependencies pinned per milestone.** The engine is standard-library only. Only dev tools are pinned now (exact versions that installed and pass on Python 3.14); FastAPI, the ANTLR runtime (`antlr4-python3-runtime==4.13.2`), LLM SDKs etc. are added, pinned, by the milestone that needs them. The pinned versions are not tested on Python 3.10 here.
- **D6 (M1) — `EDL_DEMO_DB`.** `demo.py` reads an optional `EDL_DEMO_DB` environment variable (default `./demo.db`) so tests do not overwrite the working demo database.

## Open questions (raised in M1, to settle before the milestone named)

1. **(M11)** §7.3 Gate 2 says "all 13 static checks", but `dsl/validator.py` emits 22 distinct error kinds. Is "13" a stale count (we will run the whole validator), or a specific subset?
2. **(M4)** §9 `DispatchResult` RI says "shortfall ⇔ assigned < requested", but the executor also appends hospital-bed shortfalls ("no 'burns' bed free…", "no hospital bed available") to the same list. Proposal: separate unit shortfalls from hospital shortfalls in the frozen result.
3. **(M4)** §6.6 post (b) specifies "ties → lowest id" for units; hospital selection (`_reserve_hospital`) orders by distance only. Proposal: add `id` as tie-break for hospitals too.
4. **(M2)** `Incident` RI restricts `condition` to cardiac/trauma/breathing/burns/other and requires a non-empty `description`, but the engine accepts free dicts (an existing test uses `condition: "sprain"`; demo incidents have no description). Proposal: the engine keeps accepting dicts (`Incident.as_facts()` feeds it); the RI applies only to agent/API input; `as_facts()` omits `location_name` (not in `INCIDENT_SCHEMA`).
5. **(M2)** The §1.1 distances hold only if the gazetteer maps "Blue Area" to the station coordinates `(33.7100, 73.0550)` from `dsl/db.py`. Proposal: gazetteer reuses `dsl.db.STATIONS` for station sectors. (Verified in M1: dispatching the §1.1 facts at those coordinates reproduces the §1.1 rules, units, distances, hospital and notification exactly.)
6. Spec cross-references are off by one in places (§0.3 "partition table, §11" → §12; §1 "concept map is §12" → §13). Treated as typos.
