# PROGRESS

Milestones from PROJECT_SPEC.md §14. One milestone at a time; stop and report after each.

| # | Milestone | Status |
|---|---|---|
| M1 | Repo & tooling | ✅ done (2026-12-19) |
| M2 | `Incident` ADT, gazetteer, `RuleBasedExtractor`, agent loop | ✅ done (2026-12-19) |
| M3 | ANTLR grammar, visitor, error listener | ✅ done (2026-12-19) |
| M4 | Pending queue, `incident_hospital`, discharge, event bus, frozen plan/result | ✅ done (2026-12-19) |
| M5 | Dispatcher, unsafe executor, race lab | ✅ done (2026-12-19) |
| M6 | CLI | ✅ done (2026-12-19) |
| M7 | FastAPI backend + WebSocket | ✅ done (2026-12-20) |
| M8 | Frontend pages 1–3 | ✅ done (2026-12-20) |
| M9 | Frontend pages 4–5 | ✅ done (2026-12-20) |
| M10 | LLM client, `LLMExtractor`, evaluation | ✅ done (2026-12-20) |
| M11 | Rule-authoring assistant | ✅ done (2026-12-20) |
| M12 | Docs | ✅ done (2026-12-20) |
| M13 | DFA lexer (optional) | ✅ done (2026-12-20) |

---

## M13 — DFA lexer

**Done (on `m13-dfa-lexer`)**
- `dsl/dfa_lexer.py`, a table-driven DFA lexer:
  - The automaton is data: 14 character classes (`char_class`), 18 states, a read-only `TRANSITIONS` table, `ACCEPTING` mapping states to token kinds, and `STUCK_ERRORS`.
  - `tokenize` uses maximal munch: it backs up to the last accepting state, so `12.x` gives NUMBER, PUNCT, IDENT.
  - Keywords are looked up after the `IDENT` state accepts a word.
  - It returns the same `Token` objects and raises the same `DSLSyntaxError` as `dsl/lexer.py`.
- `to_mermaid()` generates the state diagram from the table. `docs/uml/dfa.md` holds the generated diagram, a character-class table and maximal-munch examples. A test fails if the diagram and the table differ.
- Tests first, in `tests/test_dfa_lexer.py`:
  - partitions for each token kind and each error;
  - identical results (tokens, value types, positions, or the same error) to the hand-written lexer on both rule files, every valid and invalid parser snippet, and 2000 seeded random strings;
  - the table is well-formed: targets declared, every state reachable and able to reach an accepting state, every character in exactly one class;
  - the parser builds the same AST from DFA tokens.
- **BUG-007 found and fixed.** The hand-written lexer crashed with `IndexError` on `<` or `>` at the end of the input, and `POST /api/rules/validate` (handwritten) returned 500. It now gives the same syntax error as ANTLR. New corpus entries and an API test were added (`docs/BUGS.md`).
- Docs: concept map weeks 1, 8 and 12, the README layout and links, and the `dfa.md` entry in `tests/test_docs.py`. The diagram was rendered with Mermaid 11 in a browser.

**Checks**

| Check | Result |
|---|---|
| `bash scripts/check.sh --slow` | All checks passed (`black` clean, `mypy`: 75 files clean, `pytest -m "not slow"`: 758 passed, coverage 94 %, `dsl/dfa_lexer.py` 100 %; `pytest -m slow`: 1 passed; frontend `npm ci`, lint, typecheck, Vitest: 25 passed) |

---

## M12 — Docs

**Done (on `m12-docs`)**
- `docs/uml/` with Mermaid diagrams that render on GitHub:
  - `class.md`: the AST as a recursive data type; agent, engine and result types; runtime, API state and rule assistant. The six §9 ADTs carry their RI.
  - `sequence.md`: a web dispatch (extract → check → dispatch → transaction → events after commit), the CLI agent loop with a missing-location follow-up, and the rule assistant's generate-and-approve flow.
  - `component.md`: packages in layers and how they depend on each other, plus a responsibility table.
  - `concurrency.md`: the message-passing dispatcher (queues and sentinel shutdown), and the unsafe vs safe executor race.
- `docs/CONCEPT_MAP.md`: a table with one row per week of §13 and file pointers for each row. The M4 and M5 design notes are kept, and a note on the rule assistant as "code as data" is added.
- `docs/BUGS.md`: BUG-006 added. The API tests had read the developer's own `rules/approved_generated.edl`, fixed in `68a4578`.
- README: links to the concept map, the UML diagrams and the evaluation. "Layout (so far)" became "Layout", and the `docs/` entry was updated.
- Tests first: `tests/test_docs.py` checks:
  - each diagram file has a Mermaid block of the right type;
  - every class named in the class diagram exists in the code, and the §9 ADTs are all present;
  - the concept map has exactly the §13 weeks, each with existing file pointers;
  - every bug entry has reproduce, locate, cause, fix and regression;
  - every local README link exists.
- All 9 diagrams were rendered with Mermaid 11 in a browser, with no syntax errors.

**Checks**

| Check | Result |
|---|---|
| `bash scripts/check.sh --slow` | All checks passed (`black` clean, `mypy`: 73 files clean, `pytest -m "not slow"`: 630 passed, coverage 94 %; `pytest -m slow`: 1 passed; frontend `npm ci`, lint, typecheck, Vitest: 25 passed) |

No new code bugs were found in M12. BUG-006 is the test-isolation bug found after M11.

---

## M11 — Rule-authoring assistant (backend + UI panel)

**Done (on `m11-rule-assistant`)**
- `agent/rule_generator.py` (strict mypy, NumPy docstrings):
  - Frozen ADTs `GateResult` and `GenerationReport` with AF, RI and `_check_rep()`. RI: the four gates in order, every gate after the first failure skipped, `approved ⇒ all gates passed`.
  - System prompt with the EDL grammar, the validator's constraints (fields and types, kinds and capabilities, hospital units, limits) and 3 example rules. The user prompt lists the existing rule names.
  - `verify_candidate()` runs the four gates. Gate 1 parses with both parsers, requires identical ASTs and exactly one rule, and reports `line, col`. Gate 2 runs the whole validator on the existing rules plus the candidate. Gate 3 checks the model's trigger incident (the rule fires) and non-trigger incident (it doesn't), after both pass the `Incident` RI. Gate 4 runs the regression check (D51).
  - `RuleGenerator.generate()` feeds the exact gate errors back to the model, at most 3 attempts. An `LLMError` counts as a failed attempt. It never approves.
- `runtime/rule_store.py`: the `rule_generations` audit trail (`save_generation`, `get_generation`) and `approve_generation()`. Under a lock, approval re-runs the gates against the rules in force, appends the rule to `rules/approved_generated.edl`, reloads the engine, marks the row `approved` and publishes `rule_approved`. On any error, files, engine and row stay unchanged.
- `dsl/db.py`: `rule_generations` table (§8). `dsl/engine.py`: `load_rule_program()`, `DispatchEngine.from_files()` and `reload_program()`. `__init__` and `from_file` are unchanged.
- API: `POST /api/rules/generate` (503 without an LLM, 422 for a blank policy) and `POST /api/rules/generations/{id}/approve` (404 unknown, 409 failed / already approved / no longer valid). `create_app` loads `dispatch_rules.edl` plus `approved_generated.edl` at startup. New `approved_rules_path` / `$EDL_APPROVED_RULES` and `llm_client` parameters. `GET /api/rules` reads the approved file from `AppState`.
- Frontend: `RuleAssistantPanel` in the Rules lab, replacing the M11 placeholder. It has a policy box, Generate (disabled with a notice when `llm_enabled=false`), a read-only candidate preview in `EdlEditor`, a four-gate checklist with details, the attempt count, the test incidents, and Approve (enabled only when all gates passed). No new npm packages.
- New files: `rules/approved_generated.edl` (comments only) and `rules/regression_scenarios.json` (16 scenarios; together they fire all 12 rules).
- Tests first: `tests/test_rule_generator.py` and `tests/test_rule_approval.py`, the rule-assistant tests in `tests/test_api.py` (replacing the 501 stub test), and `frontend/src/test/RuleAssistantPanel.test.tsx`. All use `FakeLLMClient` or a mocked `fetch`, with no network.

**Checks**

| Check | Result |
|---|---|
| `bash scripts/check.sh --slow` | All checks passed (`black` clean, `mypy`: 69 files clean, `pytest -m "not slow"`: 615 passed, coverage 94 %; `pytest -m slow`: 1 passed; frontend `npm ci`, lint, typecheck, Vitest: 25 passed) |
| Coverage of new modules | `agent/rule_generator.py` 92 %, `runtime/rule_store.py` 90 %, `dsl/engine.py` 100 %, `api/routers/rules.py` 100 % |
| Gate run time | 28 generator tests, including the regression replays, in about 2.5 s |
| `npm run build` | Production build succeeds |

No new bugs were found in M11.

---

## M10 — LLM client, `LLMExtractor`, evaluation

**Done (on `m10-llm-extractor`)**
- `agent/llm/client.py` (strict mypy, NumPy docstrings, zero new dependencies — uses already-installed `httpx`):
  - `LLMClient` protocol (`complete_json`), `LLMError`, `FakeLLMClient` (scripted responses/exceptions + call recorder).
  - `AnthropicClient` and `OpenAICompatibleClient` (temperature `0`, timeout `20 s`, configurable `base_url` for OpenAI, Gemini OpenAI-compatible endpoint, Groq, Ollama).
  - `client_from_env()` reading `EDL_LLM_PROVIDER`, `EDL_LLM_MODEL`, `EDL_LLM_BASE_URL`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`.
- `agent/llm_extractor.py`: `LLMExtractor` implementing `Extractor` — validates fields via `field_error()`, resolves `location_name` via `lookup_name()` when coordinates are omitted, checks every evidence span against the input text, feeds errors back to the model (max 3 attempts), and falls back to `RuleBasedExtractor` with `source="llm->rules-fallback"`. Tracks `attempts` and `fallbacks`.
- FastAPI wiring (`api/deps.py`, `api/main.py`, `api/routers/dispatch.py`): optional `llm_extractor` on `AppState` and `create_app(...)`; `GET /api/health` returns `llm_enabled=true` when configured; `POST /api/extract` runs `llm_extractor` when configured (otherwise HTTP 503).
- Evaluation (`tests/data/extraction_eval.jsonl` + `scripts/eval_extractors.py` + `docs/eval_results.md`):
  - 40 labelled sentences covering varied phrasing, number words, sub-sectors, landmarks, missing location/type, multi-type conflicts, typos, and 5 mixed English/Roman Urdu sentences.
  - Rule-based baseline: **37/40 (92.5%) exact match** (`location_name` 100%, `type` 92.1%, `injured` 92.9%); 3 misses are the 2 typo sentences and 1 "difficulty breathing" sentence without a `type=medical` keyword.
- Tests first: `tests/test_llm_client.py` (using `httpx.MockTransport` — zero network), `tests/test_llm_extractor.py`, `tests/test_eval_extractors.py`, plus `test_extract_llm_enabled_when_configured` in `tests/test_api.py`.
- `pyproject.toml`: added `agent.llm` to `[tool.setuptools]`.
- `README.md`: documented optional LLM configuration and `python scripts/eval_extractors.py`.

**Checks**

| Check | Result |
|---|---|
| `bash scripts/check.sh --python-only` | All checks passed (`black`: 62 unchanged, `mypy`: 65 files clean, `pytest -m "not slow"`: 569 passed, 1 skipped, coverage 94 %) |
| `python scripts/eval_extractors.py` | Rule-based: 37/40 (92.5%) exact match; wrote `docs/eval_results.md` |

No new bugs were found in M10.

---

## M9 — Frontend pages 4–5

**Done (on `m9-labs`)**
- Zero new npm dependencies (`package.json` and `package-lock.json` unchanged; see D47).
- API types & hooks: extended `frontend/src/api/schema.ts` with `AstNode`, `RuleValidate*`, and `Race*` types; added `validateRules` / `runRace` in `client.ts` and mutation hooks in `queries.ts`.
- Page 4 — Rules lab (`RulesLabPage.tsx`):
  - `src/edl/tokenizer.ts`: regex-based EDL tokenizer mirroring `dsl/lexer.py` (all keywords, operators, strings, numbers, `#` comments, whitespace preserved).
  - `src/components/EdlEditor.tsx`: line-numbered editor with synchronized highlight overlay, read-only mode for `dispatch_rules.edl`, editable scratch buffer, error line highlights/gutter markers, and `jumpTo(line, col)`.
  - `src/components/AstTree.tsx`: collapsible recursive AST tree viewer with `astsEqual()` deep comparison.
  - Validate runs both parsers (`handwritten` and `antlr`) and displays `"ASTs identical ✓"` when their ASTs match, clickable error items jumping to line/col, and an M11 placeholder card for the AI rule assistant.
- Page 5 — Concurrency lab (`ConcurrencyLabPage.tsx`):
  - Sliders matching `runtime/race_lab.py` bounds (threads, incidents, fleet size), seed input, executor (`safe` / `unsafe`) and model (`shared_memory` / `message_passing`) toggles, big double-assignment counter (red if `> 0`, green if `0`), DB cross-check, shortfalls, elapsed ms, and conflicts table.
  - `src/components/RaceChart.tsx`: responsive SVG bar chart comparing double assignments and shortfalls across repeated runs with hover tooltips and Clear history.
- Navigation: activated `/rules` and `/concurrency` links in `Layout.tsx` and `App.tsx`; removed `ComingSoonPage.tsx`.
- Tests first: `tokenizer.test.ts`, `AstTree.test.tsx`, `RulesLabPage.test.tsx`, and `ConcurrencyLabPage.test.tsx` (each with a partition table).

**Checks**

| Check | Result |
|---|---|
| `bash scripts/check.sh --python-only` | All checks passed (`black`: 54 unchanged, `mypy`: 59 files clean, `pytest -m "not slow"`: 552 passed, 1 skipped, coverage 94 %) |
| `npm run lint` | 0 errors, 0 warnings |
| `npm run typecheck` | 0 errors (`strict: true`) |
| `npm test` | 8/8 files (20/20 tests) passed |
| `npm run build` | Production bundle built cleanly (`dist/`) |

No new bugs were found in M9.

---

## M8 — Frontend pages 1–3

**Done (on `m8-frontend`)**
- Backend support: added read-only `GET /api/places` (`api/routers/state.py`, `PlaceOut` in `api/schemas.py`) exposing `agent.gazetteer.all_places()`, with test coverage in `tests/test_api.py`.
- `frontend/` scaffold (React 19, TypeScript `strict: true` + `noUncheckedIndexedAccess`, Vite 6, Tailwind CSS v4, React-Leaflet, TanStack Query, ESLint, Vitest + React Testing Library, Playwright, `openapi-typescript` script `npm run gen:api`).
- API & live events:
  - `src/api/schema.ts` mirroring FastAPI's OpenAPI schema (regenerated with `npm run gen:api`).
  - `src/api/client.ts` typed fetch wrappers (no dispatch logic in the frontend).
  - `src/api/queries.ts` TanStack Query hooks and mutations.
  - `src/api/useEvents.ts` native `/ws/events` WebSocket hook with reconnect, query cache invalidation, and `pending_served` flash tracking.
- Layout & pages (clean light theme with left sidebar inspired by ELASPY's PyData Sphinx documentation layout; zero code reused):
  - `Layout.tsx`: left sidebar nav (Operations + M9 lab placeholders), live counters (units available, active incidents, pending queue), WebSocket feed indicator, rules/parser summary.
  - Page 1 (`DispatchConsolePage.tsx`): operator text input, Rules/LLM toggle (LLM disabled when `llm_enabled=false`), `EvidenceText.tsx` hover highlights (`field = value`), `IncidentForm.tsx` (missing required fields highlighted red, place picker from `/api/places`), `ResultPanel.tsx` (rules fired with priorities from `/api/rules`, assignments table, hospital, shortfalls, notifications).
  - Page 2 (`LiveMapPage.tsx` + `MapView.tsx`): React-Leaflet + OpenStreetMap tiles showing stations (derived from fleet), hospitals with free beds, status-coloured units, active incidents, and dashed assignment polylines updated via WebSocket.
  - Page 3 (`FleetQueuePage.tsx`): `PendingQueue.tsx` (FCFS oldest first + served flash), `IncidentsPanel.tsx` (Release and Discharge actions), `FleetTable.tsx` (filter by kind/status).
- Tests: Vitest/RTL suites (`EvidenceText.test.tsx`, `Layout.test.tsx`, `DispatchConsolePage.test.tsx`, `FleetQueuePage.test.tsx`) with partition tables, plus Playwright E2E (`e2e/dispatch-flow.spec.ts`).
- `README.md`: added "Running the frontend" (install, dev server, checks, `gen:api`, Playwright E2E) and `GET /api/places`.

**Checks**
- `bash scripts/check.sh --python-only`: All checks passed (`black`: 54 unchanged, `mypy`: 59 files clean, `pytest -m "not slow"`: 552 passed, 1 skipped, coverage 94 %).
- Frontend (`npm run lint`, `npm run typecheck`, `npm test`, `npm run build`): All passed — ESLint 0 errors / 0 warnings, `tsc --noEmit` 0 errors, Vitest 4/4 files (9/9 tests) passed, production bundle built cleanly (`dist/`).
- Fixes caught by checks before merge:
  - Added `src/vite-env.d.ts` for `import.meta.env` and removed `@types/node` dependency from `playwright.config.ts`.
  - Extracted draft helpers from `IncidentForm.tsx` into `incidentDraft.ts` (clears Fast Refresh lint warnings).
  - Fixed stale `missing` prop in `IncidentForm.tsx` so **Dispatch units** enables immediately once the operator fills a missing location.
  - Switched `EvidenceText.tsx` hover tooltip to CSS `after:content-[attr(data-tooltip)]` so tooltips do not pollute DOM text content or screen readers.
- Playwright E2E (`npm run test:e2e`): written in `frontend/e2e/dispatch-flow.spec.ts`; run locally once Chromium finishes installing.

---

## M7 — FastAPI backend + WebSocket

**Done**
- Tests first: `tests/test_api.py` (48 tests with partition table at top) using FastAPI `TestClient` with isolated temporary databases and private `EventBus` instances, plus 2 new query tests in `tests/test_queries.py`.
- `api/` package (strict mypy, NumPy docstrings with Pre/Post):
  - `api/main.py`: `create_app(...)` factory and module-level `app = create_app()`, CORS for the Vite dev server (`http://localhost:5173`, `http://127.0.0.1:5173`), OpenAPI docs at `/docs`, `GET /api/health`, and `POST /api/dev/reset` registered only when `EDL_DEV=1`.
  - `api/deps.py`: immutable `AppState` and `get_state` dependency.
  - `api/schemas.py`: Pydantic v2 schemas mirroring `Incident`, `ExtractionResult`, `DispatchPlan`, `DispatchResult`, `ReleaseResult`, `BedRelease`, `PendingRequest`, `UnitDetails`, `HospitalStatus`, `IncidentRecord`, `RaceReport`, rule summaries/validation AST & errors, and health.
  - `api/serialize.py`: pure converters from domain ADTs and AST nodes (`ast_to_dict` includes node `type` and `line` fields so handwritten vs ANTLR AST equality is directly comparable).
  - `api/routers/dispatch.py`: `POST /api/extract` (503 for `extractor="llm"`), `POST /api/dispatch`, `POST /api/incidents/{incident_id}/release` (404 on unknown id), `POST /api/incidents/{incident_id}/discharge` (404 on unknown id, 200 with `discharged=false` if no active bed).
  - `api/routers/state.py`: `GET /api/fleet`, `/api/hospitals`, `/api/incidents`, `/api/pending`.
  - `api/routers/rules.py`: `GET /api/rules`, `POST /api/rules/validate` (`handwritten` | `antlr`), plus M11 stubs `POST /api/rules/generate` and `POST /api/rules/generations/{gen_id}/approve` returning HTTP 501.
  - `api/routers/race.py`: `POST /api/race/run`.
  - `api/routers/events.py`: `WS /ws/events` bridging `runtime/events.py` to asyncio via a daemon reader thread and `loop.call_soon_threadsafe`.
- `runtime/queries.py`: added read-only `fleet_details`, `hospitals`, and `incidents` helpers (each opens and closes its own SQLite connection; existing `UnitStatus`, `fleet`, `pending`, `incident_exists` are unchanged).
- `pyproject.toml`: pinned `fastapi==0.168.3`, `uvicorn==0.58.0`, `websockets==17.4` (runtime) and `httpx==0.29.0` (dev); added `api` and `api.routers` to `[tool.setuptools]`.
- `mypy.ini`: added `api` to `files` (strict mode applies automatically).
- `README.md`: added "Running the API" section and updated layout list.

**Acceptance**
- Every §10 endpoint is implemented and tested with `TestClient`, including error cases (`422` invalid incident/text/params, `404` unknown incident id, `503` LLM extract, `501` M11 rule generation stubs, `404` disabled dev reset).
- `POST /api/rules/validate` reports syntax errors at the exact line and column for both parsers and returns identical serialized ASTs for `dispatch_rules.edl`.
- `WS /ws/events` receives `unit_assigned` after a dispatch and cleans up its subscriber on disconnect.
- 8 concurrent `POST /api/dispatch` requests run against the shared SQLite DB with sync endpoints in FastAPI's threadpool: 4 reachable ALS units claimed, 0 double-assigned, 4 queued.
- OpenAPI docs load at `/docs`.

**Checks**

| Check | Result |
|---|---|
| `bash scripts/check.sh` | All checks passed (`black`: 54 unchanged, `mypy`: 59 files clean, `pytest -m "not slow"`: 551 passed, 1 skipped, coverage 94 %) |
| `bash scripts/check.sh --slow` | All checks passed (slow: 1000 safe race-lab runs, 1 min 38 s) |

Fixed BUG-005 (intermittent `CancelledError` on `/ws/events` shutdown under `TestClient`, logged in `docs/BUGS.md`).

---

## M6 — CLI

**Done**
- Tests first: `tests/test_cli.py` drives `cli.main(argv, stdin, stdout)` with scripted input, and a subprocess for the real-terminal cases. `tests/test_queries.py` covers the new read-only queries and `reset_db`.
- `cli.py` (argparse, standard library only):
  - interactive mode: extraction with its evidence, follow-up questions for a missing type or location, then the dispatch report with incident id, queued requests and shortfalls;
  - `--status`, `--release`, `--discharge`, `--reset`, and `--parser antlr|handwritten`;
  - `--db` / `EDL_DB` and `--rules` options.
  - It only reads input and prints; all the work is done by `DispatchAgent`, `DispatchEngine` and `runtime`.
- New helpers so that `cli.py` stays free of logic:
  - `runtime/queries.py`: `fleet`, `pending` and `incident_exists`, read-only. The M7 API will reuse them.
  - `dsl.db.reset_db`, which `demo.py` now uses too.
  - `DispatchEngine(..., parser=...)`.
- README: "Using the CLI" section.

**Acceptance**
- **Every §6.10 command** works end to end, checked through `main()` and in a real subprocess.
- **Required cases:** a missing-field follow-up (including an unknown place, which is asked again, and a blank answer, which cancels), an unknown incident id (exit 1, for both `--release` and `--discharge`), and the §1.1 sentence, which prints exactly the §1.1 report with both parsers.
- **Encoding:** the output is ASCII. A session with a cp1252 stdout and an em dash and an emoji in the input runs cleanly.
- **Demo:** `demo.py --ast` and `demo.py --race` still pass their tests.

**Checks**

| Check | Result |
|---|---|
| `bash scripts/check.sh --slow` | All checks passed (slow: 1000 safe race-lab runs, 8 min 45 s) |
| `python -m pytest -m "not slow"` | 502 passed (469 from M5 + 33 new), no warnings |
| Coverage | `cli.py` 94 %, `runtime/queries.py` 97 %, total 93 % |
| `python -m mypy` | Success: no issues found in 47 source files |

No new bugs were found in M6.

---

## M5 — Dispatcher, unsafe executor, race lab

**Done**
- Tests first: `tests/test_dispatcher.py`, `tests/test_unsafe_executor.py`, `tests/test_race_lab.py`, and a `--race` case in `tests/test_demo.py`, each with its partition table.
- `runtime/dispatcher.py`: the two concurrency models of §6.8.
  - Message passing: `Dispatcher` takes incidents on a `queue.Queue`; N workers dispatch them and put a `DispatchOutcome` on a result queue. One sentinel per worker shuts them down after the queued work. Errors are reported in the outcome and the worker carries on.
  - Shared memory: `run_shared_memory`, where N threads call `dispatch()` directly.
  - Both take any `facts -> result` function, so the race lab runs either executor under either model.
- `runtime/unsafe_executor.py`: the same steps as `dsl.executor.dispatch`, but select, then sleep, then an unconditional UPDATE, with no transaction (D30).
  - It runs only on a database that is in the temporary folder, was prepared by `prepare_unsafe_db` (unique index dropped, `PRAGMA user_version` mark) and has no unique index. Anything else raises `UnsafeDatabaseRefused`.
  - `dsl/executor.py` and `dsl/db.py` are unchanged.
- `runtime/race_lab.py`: `run(threads, incidents, fleet_size, executor, model, seed) -> RaceReport`.
  - Each run creates a fresh temporary database (`edl-race-*`) with the lab fleet (D28) and deletes it afterwards.
  - Claims are logged through the run's own `EventBus` (`unit_assigned` / `unit_released`), and `find_conflicts` applies the §6.8 rule (D29).
  - `db_double_assignments` counts the same thing from the database, as a cross-check.
- `demo.py --race`: runs the unsafe executor, then the safe one, with the default settings, and prints both reports. It uses only temporary databases.

**Race results** (default settings: 8 threads, 40 incidents, fleet 12, unsafe sleep 5 ms)
- **Unsafe executor:** conflicts in 18 of 20 runs (seeds 0–19), under both models. Shared memory: 55 conflicts, message passing: 47. The claim log equalled the database count in every run. A two-thread test with a 200 ms window reproduces the race deterministically (both threads get AMB-03).
- **Safe executor:** 0 conflicts and 0 database double assignments in 1000 runs (`test_safe_has_zero_conflicts_over_1000_runs`, slow, seeds 0–999, alternating models).

**Checks**

| Check | Result |
|---|---|
| `bash scripts/check.sh --slow` | All checks passed |
| `python -m pytest -m "not slow"` | 469 passed (407 from M4 + 62 new), no warnings |
| `python -m pytest -m slow` | 1 passed (1000 safe runs, 8 min 24 s) |
| Coverage | `runtime/` 93–100 % per module (dispatcher 98 %, race_lab 93 %, unsafe_executor 95 %), total 93 % |
| `python -m mypy` | Success: no issues found in 43 source files |
| `python -m black --check .` | 38 files unchanged |

No new bugs were found in M5.

---

## M4 — Pending queue, hospital beds, discharge, event bus, frozen plan/result

**Done**
- Tests first: `tests/test_events.py`, `tests/test_pending.py` and `tests/test_lifecycle.py`, each opening with its partition table. `tests/test_agent.py`'s forged-result tests now expect the frozen result to reject forgeries when they are built; one white-box test still checks `verify_outcome`.
- `runtime/events.py`: a thread-safe `EventBus` with one `queue.Queue` per subscriber. `Event` values are frozen and sequenced. It has the spec's seven event kinds plus `pending_cancelled` (D22).
- `runtime/pending.py`: `PendingQueue` over the new `pending_requests` table, with AF, RI and `check_rep` after every mutation. `serve` visits requests oldest first and gives each one the nearest matching freed units within its `max_radius_km` (ties: lowest id).
- `dsl/db.py`: new tables `pending_requests` and `incident_hospital`.
- `dsl/executor.py`:
  - `dispatch` queues every unmet unit request in the same transaction and records the reserved bed in `incident_hospital`. A missing bed is a separate `hospital_shortfall` (D19).
  - `release_incident` cancels the incident's own pending requests, frees its units and serves the queue with them, all in one transaction (D23). It now returns a `ReleaseResult` and raises `UnknownIncident` for an unknown id.
  - New `discharge_patient`.
  - Events are published only after `COMMIT`.
  - Hospitals at equal distance go to the lowest id (D20, BUG-003).
- `DispatchPlan` and `DispatchResult` are frozen: tuples and read-only mappings, RIs checked in `__post_init__`. Unit shortfalls are `Shortfall` values that print as before. `DispatchEngine` gained `release`, `discharge` and an optional `bus`.
- `tests/test_dsl.py`: an autouse fixture closes the connections the tests open (BUG-004, D21). Two `fired_rules` comparisons now use tuples (D24).
- `docs/CONCEPT_MAP.md`: why the plan and the result became immutable.

**Acceptance**
- **FCFS:** `test_oldest_request_gets_the_freed_unit_even_if_a_newer_one_is_closer` (queue level) and `test_release_serves_oldest_request_first` (through `release`) pass.
- **Existing tests:** the 57 original tests pass, with their inputs and assertions unchanged apart from D24.
- **checkReps:** `PendingQueue.check_rep`, `DispatchPlan._check_rep`, `DispatchResult._check_rep`.
- **Concurrency:** a test runs 8 threads that dispatch and release at once. No unit is double-assigned, and the queue's RI still holds.

**Checks**

| Check | Result |
|---|---|
| `bash scripts/check.sh --slow` | All checks passed |
| `python -m pytest` | 407 passed (357 from M3 − 3 replaced + 53 new), no warnings |
| Coverage | `runtime/events.py` 100 %, `runtime/pending.py` 99 %, `dsl/executor.py` 96 %, total 93 % |
| `python -m mypy` | Success: no issues found in 37 source files |
| `python -m black --check .` | 32 files unchanged |

---

## M3 — ANTLR grammar, visitor, error listener

**Done**
- Tests first (`tests: M3 differential parser tests ...`): `tests/test_parsers.py` plus `tests/data/invalid_edl.py`, 36 invalid snippets, each with the line and column where both parsers must fail. The positions come from the hand-written parser and were checked by hand.
- `grammar/EDL.g4`: the Assignment 2 EBNF, with case-sensitive keywords and `#` comments.
- `scripts/gen_parser.sh`: regenerates `dsl/antlr/`, which is committed. The ANTLR 4.13.2 jar was downloaded from Maven Central (SHA-1 `7df86c34…` verified) into `tools/`, which git ignores.
- `dsl/antlr_builder.py`:
  - an error listener that turns the first ANTLR error into `DSLSyntaxError(msg, line, col)`;
  - a parse listener for the checks the hand-written parser makes mid-parse;
  - the `AstBuilder` visitor.
- `dsl.parser.parse(source, parser="handwritten" | "antlr")`, with `PARSERS` listing the options. The default is unchanged.
- Fixed BUG-002 (Unicode digits in the hand-written lexer).

**Acceptance**
- **Valid input:** the ASTs are identical, including the `line` fields, for each of the 12 rules, the whole rule file, and 18 extra valid snippets.
- **Invalid input:** for all 36 snippets both parsers raise `DSLSyntaxError` at the same line **and column**. The spec only asks for the same line.
- **`scripts/gen_parser.sh`:** a test runs it into a temp folder and compares the output with the committed `dsl/antlr/`.

**Checks**

| Check | Result |
|---|---|
| `python -m pytest` | 357 passed (244 from M2 + 113 new) |
| Coverage | `dsl/antlr_builder.py` 100 %, `dsl/parser.py` 100 % |
| `python -m mypy` | Success: no issues found in 31 source files |
| `python -m black --check .` | 26 files unchanged (`dsl/antlr/` excluded as generated) |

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

- **D13 (M3) — Same column, not just the same line.** For invalid input the spec asks only for equal line numbers. Matching the column as well is cheap, and the Rules lab markers (M9) need it.
- **D14 (M3) — How error order is kept equal.**
  - The ANTLR token stream is filled before parsing, so lexer errors come first, as with `dsl.lexer.tokenize`.
  - The whole-number count and duplicate-clause checks run in a parse listener at the moment the token is consumed. Run after the parse instead, they would let a later syntax error be reported first (corpus cases `fractional_count_then_error`, `duplicate_then_error`).
  - "Program contains no rules" is raised by the builder at 1:1, so the grammar is `rule_* EOF`, not `rule_+`.
- **D15 (M3) — Generation flags.** These are the spec's flags (`-Dlanguage=Python3 -visitor -o dsl/antlr`) plus `-Xexact-output-dir`. Without it ANTLR writes into `dsl/antlr/grammar/`. The `.interp` and `.tokens` side files are not committed.
- **D16 (M3) — Identifier characters.** `IDENT : [\p{L}_] [\p{L}\p{N}_]*` mirrors the `str.isalpha()` and `str.isalnum()` checks in the hand-written lexer. Identifiers like `café_règle` and `x²` work in both parsers.
- **D17 (M3) — `Rule.priority` annotated `int | float`.** Both parsers accept `PRIORITY 2.5`, and the validator doesn't reject it. I changed only the annotation, not the behaviour. If priorities should be whole numbers, that is a validator change, which needs the team's decision.
- **D18 (M3) — ANTLR messages differ.** For example, "mismatched input 'WHEN' expecting {'PRIORITY', ':'}" instead of "expected ':', got 'WHEN'". The spec allows this. `<EOF>` is shown as "end of input".

- **D19 (M4) — Hospital beds are kept apart from unit shortfalls** (team decision, open question 2). Only unit shortfalls go into the pending FCFS queue, as `Shortfall` values in `DispatchResult.shortfalls`. A missing or substitute bed is `DispatchResult.hospital_shortfall`. It is reported, and it notifies the supervisor, but it is not queued. So §9's "shortfall ⇔ assigned < requested" holds for `shortfalls`. `all_shortfalls()` lists both kinds in the old order for reports and notifications.
- **D20 (M4) — Hospital tie-break: lowest id** (team decision, open question 3), the same rule as units (BUG-003).
- **D21 (M4) — Open connections in `tests/test_dsl.py`** (team decision). These are fixed only by closing connections in a fixture. No test input or assertion changed.
- **D22 (M4) — Extra event kind `pending_cancelled`.** It is published when releasing an incident removes the incident's own pending requests (D23). This keeps the event stream complete: every `pending_enqueued` ends in `pending_served` with remaining 0, or in `pending_cancelled`.
- **D23 (M4) — Releasing an incident cancels its own pending requests** (team decision). This happens before the freed units serve the queue, so units are never sent to a closed incident. Discharging a patient does not serve the queue, because beds are never queued.
- **D24 (M4) — `fired_rules` is a tuple** (team decision). §9 makes `DispatchPlan` immutable, and a tuple never equals a list. So two original assertions in `tests/test_dsl.py` (lines 249 and 310), and three in `tests/test_agent.py`, now compare with tuples. The expected rules are the same.
- **D25 (M4) — Radius of a queued request:** the plan's FALLBACK radius if one is set, else its WITHIN radius (team decision). This is the widest radius the rules allow for that incident.
- **D26 (M4) — Queue order and timestamps.** `created_at` is stored with milliseconds. Ties are broken by the autoincrement id, which follows insertion order because inserts happen under the write lock. The queue's RI is checked in `check_rep`, not by `CHECK` constraints, so that a corrupted row is reported as an RI violation.
- **D27 (M5) — No releases during a race-lab run** (team decision). A run only dispatches, so any unit claimed by two incidents is a conflict. `find_conflicts` still handles release entries and is tested on hand-made logs.
- **D28 (M5) — Lab fleet** (team decision). `fleet_size` units are taken round-robin across kinds from the seeded fleet (AMB-01, FT-01, POL-01, AMB-02, …). Beyond 31 come copies at the same stations (AMB-01-2, …); the limit is 200. Hospitals get as many beds as there are incidents, because beds are not what the lab races on. Incidents are seeded random cardiac, accident, fire and crime calls in the Islamabad/Rawalpindi area. The seed fixes the incidents, not the thread schedule.
- **D29 (M5) — Claim log = the run's event bus.** Both executors publish a `unit_assigned` event for each unit they believe they claimed. The lab subscribes a private `EventBus` and reads the log back in publication order. When a third incident claims a held unit, the conflict names the incident that held it last, so three claimants give two conflicts. `double_assignments` is `len(conflicts)`. This equals the database count (active assignment rows minus distinct units), which is reported as `db_double_assignments`.
- **D30 (M5) — Unsafe executor details.** Incident ids are created by a single `INSERT … SELECT COUNT(*)+1` statement. One statement is atomic in SQLite, so the only race left is the unit claim being demonstrated, not duplicate incident ids. The default race window is 5 ms, and `run(..., unsafe_sleep_s=...)` can change it.
- **D31 (M5) — Parameter limits:** threads 1..64, incidents 1..1000, fleet_size 1..200. Defaults: 8 threads, 40 incidents, fleet 12, safe executor, shared memory, seed 0. These are also the defaults the M7 API (`POST /api/race/run`) will use.
- **D32 (M6) — CLI database.** The CLI uses `edl.db` next to `cli.py` (git-ignored like every `*.db`), or `--db` / `EDL_DB`. It is created and seeded on first use and kept between runs, so `--release` and `--discharge` act on earlier dispatches. `demo.py` keeps its own `demo.db`, which it recreates on every run.
- **D33 (M6) — One command per call.** `--status`, `--release`, `--discharge` and `--reset` are mutually exclusive. With none of them the CLI is interactive. `--parser`, `--db` and `--rules` combine with any command. `--parser` does not affect `--status` and `--reset`, which load no rules.
- **D34 (M6) — Follow-up questions.** The CLI asks only for the facts the agent reports missing (type, location). It checks the answer itself: the type must be one of `TYPES`, and the place must be known to the gazetteer. Otherwise it asks again. A blank answer or end of input cancels the incident, and nothing is written. The CLI dispatches without a confirmation step (§6.10: "type emergency -> extraction -> dispatch").
- **D35 (M6) — Exit codes and messages.** 0 for success, including "nothing to release" and "no bed held"; 1 for an unknown incident id or rules that do not load; 2 for argparse usage errors. Messages go to stdout so that a scripted session reads in order.
- **D36 (M6) — Windows consoles.** The CLI's own text is ASCII. On a real console, stdin and stdout are switched to `errors="replace"`, so neither unencodable output nor undecodable input can crash a session (BUG-001).
- **D37 (M7) — LLM-dependent endpoints deferred to M10/M11** (superseded by M10 and D56). Until M10/M11 add the LLM client and rule-authoring assistant, `GET /api/health` returns `llm_enabled=false`, `POST /api/extract` with `extractor="llm"` returns HTTP 503 (`"LLM features not configured"`), and `POST /api/rules/generate` and `POST /api/rules/generations/{id}/approve` return HTTP 501 (`"Not implemented until M11"`).
- **D38 (M7) — Discharge 404 on unknown incident id.** `dsl.executor.discharge_patient` returns `None` for both unknown ids and incidents without an active bed. Without modifying the executor, `POST /api/incidents/{id}/discharge` checks `runtime.queries.incident_exists` first and returns HTTP 404 for unknown ids and HTTP 200 (`discharged=false`, `bed=null`) when the incident exists but holds no active bed.
- **D39 (M7) — Validation error shape.** `DSLSyntaxError` carries `line` and `col`, while `dsl.validator.ValidationError` carries `rule` and `line` (no column). `POST /api/rules/validate` returns `{line, col, message, rule}` with `col=null` for static validation errors and `rule=null` for syntax errors. `parser` defaults to `"handwritten"`.
- **D40 (M7) — Sync endpoints and per-request connections.** All HTTP endpoints use sync (`def`) handlers so they execute concurrently in FastAPI's threadpool. Each request opens and closes its own SQLite connection via `dsl.executor` or `runtime.queries`. Only `WS /ws/events` is `async def`, bridging the thread-safe `EventBus` via `loop.call_soon_threadsafe`.
- **D41 (M7) — Dev reset endpoint.** `POST /api/dev/reset` is registered only when `EDL_DEV=1` (evaluated inside `create_app()`), returning HTTP 404 otherwise. `EDL_DB` and `EDL_RULES` mirror the CLI's default paths (`edl.db` and `rules/dispatch_rules.edl`).
- **D42 (M7) — Separate `fleet_details` query.** `runtime/queries.py` adds `fleet_details`, `hospitals`, and `incidents` without altering the existing `UnitStatus` dataclass or `fleet()` signature used by the CLI and M6 tests.
- **D43 (M8) — ELASPY reference layout.** ELASPY has no frontend code (it is a pure Python simulator with PyData Sphinx documentation). The UI adopts a clean light surface and persistent left-sidebar layout using original React/Tailwind components, with zero code copied (GPL-3).
- **D44 (M8) — `GET /api/places` endpoint.** Added a small read-only endpoint exposing `agent.gazetteer.all_places()` so the Dispatch console's missing-location picker stays driven by the backend instead of hardcoding coordinates in the frontend.
- **D45 (M8) — Rule priorities and stations derived from existing APIs.** Rule priorities in the Dispatch console result panel are looked up from `GET /api/rules`; map station markers are grouped from `GET /api/fleet`.
- **D46 (M8) — Vite proxy and E2E script split.** Vite proxies `/api` and `/ws` to `localhost:8000` in dev; Playwright runs via `npm run test:e2e` rather than `npm test` so `scripts/check.sh` stays fast and self-contained with Vitest.
- **D47 (M9) — Zero-dependency Rules lab editor and Race chart.** Rather than installing `@monaco-editor/react` and `recharts`, M9 uses a custom regex-based EDL syntax-highlighting editor overlay (`src/edl/tokenizer.ts` + `EdlEditor.tsx`) with line/column error markers and a responsive SVG bar chart (`RaceChart.tsx`). Keeps `package.json` and `package-lock.json` unchanged, works offline, and keeps builds/tests fast.
- **D48 (M10) — LLM adapters use `httpx` directly.** `AnthropicClient` and `OpenAICompatibleClient` use the already-installed `httpx==0.29.0` instead of adding separate provider SDKs. Keeps dependencies minimal and makes offline transport testing straightforward with `httpx.MockTransport`.
- **D49 (M10) — `LLMExtractor` gazetteer resolution.** When the LLM returns `location_name` without `lat`/`lon`, `LLMExtractor` resolves coordinates via `agent.gazetteer.lookup_name()`, keeping the LLM out of coordinate guessing while still rejecting unknown places on retry.
- **D50 (M11) — Gate 2 runs the whole validator** (open question 1; chosen in M11, the team may revisit). §7.3's "13 static checks" is a stale count. Every error kind `dsl/validator.py` reports (22) applies to generated rules, including duplicate rule names across files.
- **D51 (M11) — Gate 4 replays regression scenarios instead of running pytest** (team decision). Running the pytest suite would not test the candidate, because the existing tests load `dispatch_rules.edl`. It would also take minutes per attempt inside an HTTP request. Gate 4 therefore replays the 16 incidents in `rules/regression_scenarios.json` with the existing rules and with the rules plus the candidate. The candidate must not remove a fired rule, request fewer units, change a hospital unit or shrink a search radius. Where the plan changed, both plans are carried out on fresh seeded temporary databases, and every earlier request must get at least as many units. The check is injectable (`suite_runner`) and runs in well under a second. The full pytest suite still guards the code through `scripts/check.sh` and CI.
- **D52 (M11) — Approval re-runs the gates.** Approval checks the candidate again against the rules in force at that moment, because another rule may have been approved since generation. An example is a second generation with the same rule name, which fails gate 2 (409). Approvals are serialised by a lock. The engine swaps its `Program` reference atomically, so a dispatch already running finishes with the rule set it started with.
- **D53 (M11) — Rule files are parsed one by one.** `load_rule_program` parses each file separately and concatenates the rules, so error and rule line numbers refer to each rule's own file. A file with only comments or blank lines adds no rules.
- **D54 (M11) — Only the API loads approved rules.** The CLI and `demo.py` keep loading only `--rules` / `dispatch_rules.edl`, as specified in §6.10. Undoing an approval means deleting the rule from `approved_generated.edl` and restarting the backend.
- **D55 (M11) — Generated test incidents.** The model gives Incident fields only. A missing description becomes "Generated test incident", and a missing location becomes Blue Area. Policies are limited to 1000 characters. `POST /api/dev/reset` also clears the `rule_generations` audit trail, because it recreates the database.
- **D56 (M11) — `llm_enabled` covers both LLM features.** `GET /api/health` reports `llm_enabled=true` when either the LLM extractor or the rule generator is configured. Both are built from the same client (`create_app(llm_client=...)`, else `client_from_env()`).
- **D57 — `.env.example` removed** (team decision, 2026-12-20). The application never reads it, and `.env` is now loaded automatically. Spec §0.5 and M1 asked for the template, so the README's settings table replaces it as the documentation of every variable. `.env` stays git-ignored, and no keys are in the repository.
- **D58 (M13) — The parser keeps the hand-written lexer.** The DFA lexer is a second, independent implementation of the same token specification, used to show finite automata and as a differential test oracle. Switching the parser to it would change nothing, because the tokens are identical. Keeping one production lexer avoids two code paths in `parse()`. The DFA's diagram is generated from its table, so the documentation cannot go stale.

## Open questions (to settle before the milestone named)

1. ~~**(M11)**~~ *Settled, see D50.* §7.3 Gate 2 says "all 13 static checks", but `dsl/validator.py` emits 22 distinct error kinds. Is "13" a stale count (we will run the whole validator), or a specific subset?
2. ~~**(M4)**~~ *Settled, see D19.* §9 `DispatchResult` RI says "shortfall ⇔ assigned < requested", but the executor also appends hospital-bed shortfalls ("no 'burns' bed free…", "no hospital bed available") to the same list. Proposal: separate unit shortfalls from hospital shortfalls in the frozen result.
3. ~~**(M4)**~~ *Settled, see D20.* §6.6 post (b) specifies "ties → lowest id" for units; hospital selection (`_reserve_hospital`) orders by distance only. Proposal: add `id` as tie-break for hospitals too.
4. ~~**(M2)**~~ *Settled, see D7.* `Incident` RI restricts `condition` to cardiac/trauma/breathing/burns/other and requires a non-empty `description`, but the engine accepts free dicts (an existing test uses `condition: "sprain"`; demo incidents have no description). Proposal: the engine keeps accepting dicts (`Incident.as_facts()` feeds it); the RI applies only to agent/API input; `as_facts()` omits `location_name` (not in `INCIDENT_SCHEMA`).
5. ~~**(M2)**~~ *Settled, see D7.* The §1.1 distances hold only if the gazetteer maps "Blue Area" to the station coordinates `(33.7100, 73.0550)` from `dsl/db.py`. Proposal: gazetteer reuses `dsl.db.STATIONS` for station sectors. (Verified in M1: dispatching the §1.1 facts at those coordinates reproduces the §1.1 rules, units, distances, hospital and notification exactly.)
6. Spec cross-references are off by one in places (§0.3 "partition table, §11" → §12; §1 "concept map is §12" → §13). Treated as typos.

---

## Infrastructure — automatic `.env` loading (2026-12-20)

Done directly on `main`. This is not a milestone.

- `runtime/env_file.py`: `load_env_file(path)` reads `KEY=value` lines from the git-ignored `.env` without any new dependency. It ignores comments, quotes and a UTF-8 byte-order mark, and never overrides a variable already set in the shell. `api/main.py` calls it before creating `app`, and `scripts/eval_extractors.py` calls it in `main()`. `create_app()` itself does not read files, so tests stay in control.
- `tests/conftest.py`: tests never see the local `.env`. All project settings are blanked before `api.main` is imported and removed for every test, so no real LLM call or local dev setting can reach the suite (spec §0.5). `tests/test_env_file.py` covers the loader.
- `.env.example` removed (team decision, D57). The README now lists every setting and gives a Groq free-tier example (`https://api.groq.com/openai/v1`, `openai/gpt-oss-120b`, key in `OPENAI_API_KEY`).

---

## Infrastructure — local test-and-merge workflow (2026-12-19)

Done directly on `main`, as instructed. This is not a milestone.

**Created**
- `scripts/check.sh`: black → mypy → pytest `-m "not slow"` with coverage → frontend (`npm ci`, lint, typecheck, test), but only if `frontend/package.json` exists.
  - `--slow` also runs `pytest -m slow`, where exit code 5 (no tests collected) counts as a pass.
  - `--python-only` and `--frontend-only` run one half (CI uses them).
  - It uses `.venv` when present.
- `.githooks/pre-push` (blocks the push if `check.sh` fails) and `scripts/install-hooks.sh` (`git config core.hooksPath .githooks`). Installed in this clone.
- `.gitattributes`: `*.sh` and `.githooks/*` keep LF endings.
- `.github/workflows/ci.yml`: Python 3.12 job running `check.sh --slow --python-only` on every push to `main`.
  - `hashFiles()` is not allowed in a job-level `if`, so a small detect job sets an output and the frontend job is skipped when there is no `frontend/package.json`.
- `[tool.coverage]` in `pyproject.toml`, so `pytest --cov` measures all project code except tests, scripts and generated ANTLR files.
- README "Checks" section rewritten to describe the workflow.
- The `slow` pytest marker was already registered in M1.

**Decisions**
- **I1 — Commit policy (revised 2026-12-19).** Commit freely on the milestone branch. When the milestone passes `check.sh --slow`, squash the branch (`git reset --soft main`) into at most three commits:
  1. `M<N>: tests — …`: tests and test data only. This keeps the test-first evidence and may fail on its own.
  2. `M<N>: <title>`: the implementation, with docs folded in.
  3. `M<N>: docs — …`: only for substantial doc changes.

  `check.sh` must pass after the implementation commit. Merge with `--ff-only` (rebase onto `main` first if needed). Infrastructure tasks are one commit. History is rewritten only on local, unpushed milestone branches (`PROJECT_SPEC.md` §0 rule 8). This replaces the earlier rule "no failing commits; tests committed with their code".
- **I2 — M3 is not on `main` yet.** This work was done on `main` while `m3-antlr` was unmerged. `.gitignore` gets the same lines M3 adds, so it merges cleanly. `.gitattributes` gets one extra line (`.githooks/*`), which will give a small add/add conflict when M3 is merged: keep both lines. README and PROGRESS edits were placed away from M3's lines.

**Checks on `main`**

| Check | Result |
|---|---|
| `bash scripts/check.sh` | passed: black (22 files unchanged), mypy (22 files, no issues), 244 passed, coverage 89 % |
| `bash scripts/check.sh --slow` | passed: no slow tests collected yet (exit 5, treated as a pass) |
| pre-push hook | `core.hooksPath = .githooks`; the hook was run directly and blocked a deliberately failing check |

