# PROGRESS

Milestones from PROJECT_SPEC.md §14. One milestone at a time; stop and report after each.

| # | Milestone | Status |
|---|---|---|
| M1 | Repo & tooling | ✅ done (2026-12-19) |
| M2 | `Incident` ADT, gazetteer, `RuleBasedExtractor`, agent loop | ✅ done (2026-12-19) |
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

## M2 — Incident ADT, gazetteer, rule-based extractor, agent loop

**Done**
- Tests first (commit `tests: M2 partition tests ...`), each file opening with its partition table: `tests/test_incident.py`, `test_gazetteer.py`, `test_extractor.py`, `test_agent.py`.
- `agent/incident.py` — frozen `Incident` with AF/RI, `_check_rep()` in `__post_init__`, `field_error()` (one place for the per-field rule, reused by `ExtractionResult`), `from_mapping()` for untyped input, `as_facts()`, `summary()` in the §1.1 format.
- `agent/gazetteer.py` — 33 places (20 sectors, 13 named areas/landmarks) + 6 aliases; sub-sectors `G-9/2` (1–4); station coordinates taken from `dsl.db.STATIONS`.
- `agent/extractor.py` — `Evidence`, `ExtractionResult` (read-only fields, RI checked on construction), `Extractor` protocol, `RuleBasedExtractor`; all patterns in module-level tables.
- `agent/agent.py` — `DispatchAgent`: perceive → verify input (missing type/location stops before the database; operator overrides, incl. `location` by place name) → decide/act via `DispatchEngine` → `verify_outcome` postconditions (`OutcomeError`). `format_report()` renders the §1.1 text.

**Acceptance**
- §1.1 sentence: fields exactly `type=fire floors=14 injured=2 trapped=true location=Blue Area (33.7100, 73.0550)`, evidence spans checked, and the full report through the real engine equals the §1.1 text character for character (`test_agent.py::test_spec_example_end_to_end`).
- 10 hand-written sentences extract exactly (`test_extractor.py::test_hand_written_sentences`), covering digits, number words, sub-sector, landmark, alias, every type.
- Every evidence span equals the input slice, and every extracted field has evidence.

**Checks**

| Check | Result |
|---|---|
| `python -m pytest` | 244 passed (61 from M1 + 183 new) |
| `python -m pytest --cov=agent` | 98 % (`agent.py` 98, `extractor.py` 98, `gazetteer.py` 100, `incident.py` 99) |
| `python -m mypy` | Success: no issues found in 22 source files (`agent/` strict) |
| `python -m black --check .` | 22 files unchanged |

**Observation (not fixed):** the run now shows 5 `ResourceWarning: unclosed database` warnings. All come from `tests/test_dsl.py` (original tests call `connect(db)` without closing); a bigger suite just changes when garbage collection reports them. Left alone because the 57 original tests are kept unedited — fix with a closing fixture if the team agrees (could go in M4, which touches the executor).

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

- **D7 (M2) — Open questions 4 and 5 settled as proposed** (team approval 2026-12-19): the engine keeps accepting free dicts; `Incident`'s RI applies to agent/API input; `as_facts()` omits `location_name` and unreported (None) fields; station places reuse `dsl.db.STATIONS`.
- **D8 (M2) — Extractor pattern extensions** ("starting set; extend with tests", §6.2):
  - injury count needs an injury word within two words of the number (`2 people injured`, `12 workers hurt`, `nine people were injured`); the spec's bare `N people` would have counted `5 people trapped` as injured. Added `no one injured` / `no injuries` → 0 (and `no one` is not read as 1);
  - several counts → the maximum (reports repeat the same casualties; sum would double count);
  - a weapon word alone (gun, pistol, knife, shot, …) makes the type `crime`; `shooting`/`stabbing` also set `armed`;
  - conditions beyond `cardiac`: `breathing`, `burns`, `trauma`, first match in that order;
  - severity: high beats medium beats low; building: first word in the text; `shop/store/bank` → commercial;
  - floors also from `floor 3`, `20-storey`, `12-story`, `fifth floor`; floor 0 ignored;
  - location: earliest place in the text wins, ties → longest; named places match longest-first, so `Saddar RWP` beats `Saddar`;
  - type evidence lists only the winning type's spans (otherwise the UI would highlight "crash" as type=fire).
- **D9 (M2) — No type ≠ `other`.** When no type pattern matches, `type` is reported missing (spec: "missing: type, location") rather than defaulting to `other`; the operator chooses.
- **D10 (M2) — Evidence for location.** One `Evidence(field="location", …)` covers `lat`, `lon` and `location_name`; the RI maps those three fields to the `location` key.
- **D11 (M2) — `verify_outcome` runs after commit.** A failed postcondition raises `OutcomeError` (an `AssertionError`): it reports an engine bug, it does not roll back. Shortfall → pending queue is added in M4.
- **D12 (M2) — Report layout.** `format_report` prints exactly the §1.1 lines; extra lines only when relevant (`Shortfall` per shortfall, `Hospital`/`Notify` only if any; incomplete input → `Extracted` + `Missing`). The incident id is not printed (not in §1.1); the CLI (M6) can add it.

## Open questions (to settle before the milestone named)

1. **(M11)** §7.3 Gate 2 says "all 13 static checks", but `dsl/validator.py` emits 22 distinct error kinds. Is "13" a stale count (we will run the whole validator), or a specific subset?
2. **(M4)** §9 `DispatchResult` RI says "shortfall ⇔ assigned < requested", but the executor also appends hospital-bed shortfalls ("no 'burns' bed free…", "no hospital bed available") to the same list. Proposal: separate unit shortfalls from hospital shortfalls in the frozen result.
3. **(M4)** §6.6 post (b) specifies "ties → lowest id" for units; hospital selection (`_reserve_hospital`) orders by distance only. Proposal: add `id` as tie-break for hospitals too.
4. ~~**(M2)**~~ *Settled, see D7.* `Incident` RI restricts `condition` to cardiac/trauma/breathing/burns/other and requires a non-empty `description`, but the engine accepts free dicts (an existing test uses `condition: "sprain"`; demo incidents have no description). Proposal: the engine keeps accepting dicts (`Incident.as_facts()` feeds it); the RI applies only to agent/API input; `as_facts()` omits `location_name` (not in `INCIDENT_SCHEMA`).
5. ~~**(M2)**~~ *Settled, see D7.* The §1.1 distances hold only if the gazetteer maps "Blue Area" to the station coordinates `(33.7100, 73.0550)` from `dsl/db.py`. Proposal: gazetteer reuses `dsl.db.STATIONS` for station sectors. (Verified in M1: dispatching the §1.1 facts at those coordinates reproduces the §1.1 rules, units, distances, hospital and notification exactly.)
6. Spec cross-references are off by one in places (§0.3 "partition table, §11" → §12; §1 "concept map is §12" → §13). Treated as typos.
