# EDL Emergency Dispatch Agent

SE314 Software Construction (SE-15-B) course project. An operator types an emergency in plain English; an agent turns it into a structured incident, the **EDL** rule engine decides what to send, and the executor assigns the nearest suitable units and hospital beds without ever assigning a unit to two incidents at once.

- Specification: [`PROJECT_SPEC.md`](PROJECT_SPEC.md) (single source of truth)
- Progress, decisions and open questions: [`PROGRESS.md`](PROGRESS.md)
- Bug log: [`docs/BUGS.md`](docs/BUGS.md)
- Course concepts → code (every week of the course outline): [`docs/CONCEPT_MAP.md`](docs/CONCEPT_MAP.md)
- UML diagrams (Mermaid; they render on GitHub): [class](docs/uml/class.md), [sequence](docs/uml/sequence.md), [component](docs/uml/component.md), [concurrency](docs/uml/concurrency.md), [DFA lexer states](docs/uml/dfa.md) in [`docs/uml/`](docs/uml/)
- Extractor evaluation: [`docs/eval_results.md`](docs/eval_results.md)

## Requirements

- Python ≥ 3.10 (developed on 3.14)
- Node ≥ 20 (frontend, from milestone M8)

## Setup

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

Optional: create a file named `.env` in the project folder for local settings. Only the LLM features (the LLM extractor and the AI rule assistant) need one. The backend and `scripts/eval_extractors.py` load `.env` automatically at startup, and variables already set in the shell take priority. `.env` is git-ignored, so keys never get committed. The test suite never reads it (`tests/conftest.py`).

| Variable | Meaning (empty = default / off) |
|---|---|
| `EDL_LLM_PROVIDER` | `anthropic` or `openai_compatible`; empty turns the LLM features off |
| `EDL_LLM_MODEL` | model name for that provider |
| `EDL_LLM_BASE_URL` | `openai_compatible` only: API root (OpenAI, Groq, Gemini, Ollama, ...) |
| `OPENAI_API_KEY` | key for any `openai_compatible` provider (also Groq or Gemini) |
| `ANTHROPIC_API_KEY` | key for `anthropic` |
| `EDL_DEV` | `1` enables `POST /api/dev/reset`; never in a shared deployment |
| `EDL_DB`, `EDL_RULES`, `EDL_APPROVED_RULES` | database, rule file, approved-rules file (defaults: `edl.db`, `rules/dispatch_rules.edl`, `rules/approved_generated.edl`) |

Free option, Groq: create a key at https://console.groq.com/keys and put this in `.env`:

```
EDL_LLM_PROVIDER=openai_compatible
EDL_LLM_BASE_URL=https://api.groq.com/openai/v1
EDL_LLM_MODEL=openai/gpt-oss-120b
OPENAI_API_KEY=<your Groq key>
EDL_DEV=1
```

## Run

```
python demo.py            # validate the 12 rules, dispatch sample incidents
python demo.py --ast      # same, and print the AST of rule 'cardiac_arrest'
python demo.py --race     # concurrency demo: unsafe executor (conflicts), then safe (0)
```

The demo recreates `demo.db` (SQLite) in the project folder on every run. `--race` uses only temporary databases.

Agent from Python:

```python
from agent.agent import DispatchAgent, format_report
from dsl.db import init_db
from dsl.engine import DispatchEngine

init_db("demo.db")
agent = DispatchAgent(DispatchEngine.from_file("rules/dispatch_rules.edl", "demo.db"))
print(format_report(agent.handle(
    "Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped")))
```

## Using the CLI

```
python cli.py                         # interactive: describe an emergency, get a dispatch
python cli.py --status                # fleet table, then pending requests (oldest first)
python cli.py --release INC-0003      # free the incident's units; they serve the queue FCFS
python cli.py --discharge INC-0003    # return the incident's hospital bed
python cli.py --reset                 # delete and re-seed the database
python cli.py --parser antlr          # use the ANTLR parser (default: handwritten)
```

The CLI keeps its state in `edl.db` next to `cli.py`, which is created and seeded on first use. Use `--db PATH` or the `EDL_DB` environment variable to choose another file, and `--rules PATH` for another rule file. `--parser`, `--db` and `--rules` work with every command; the commands themselves are used one at a time.

In interactive mode, type a description and press Enter. The CLI shows what it extracted and the words that support each fact, then dispatches:

```
> Car crash, three people injured
Extracted  : type=accident injured=3
Evidence   : type=accident  "crash"
             injured=3  "three people injured"
Missing    : location
Location (place name or sector, e.g. Blue Area or G-9/2): G-9
Incident ID: INC-0001
Incident   : type=accident injured=3 location=G-9 (33.6930, 73.0310)
Rules fired: accident_major
Assigned   : AMB-03 ambulance [ALS] Blue Area 2.9 km
             ...
Hospital   : PIMS Islamabad (trauma), 2.0 km
```

- If the type or the location is missing, the CLI asks for it. A blank answer cancels the incident.
- Unmet unit requests are listed as `Shortfall` and `Queued` lines. Releasing another incident serves them, oldest first.
- Type `quit` or `exit`, or press Ctrl+C, to leave.
- Exit codes: 0 for success, 1 for an error such as an unknown incident id, 2 for a usage error.

## Running the API

```bash
uvicorn api.main:app --reload
```

- Interactive OpenAPI documentation: http://localhost:8000/docs (schema at `/openapi.json`).
- WebSocket event stream: `ws://localhost:8000/ws/events` (forwards committed events from `runtime/events.py`).
- Default database: `$EDL_DB` if set, otherwise `edl.db` in the project root (created and seeded on startup, same default as the CLI).
- Default rule file: `$EDL_RULES` if set, otherwise `rules/dispatch_rules.edl`. Approved generated rules are loaded from `$EDL_APPROVED_RULES`, otherwise `approved_generated.edl` next to the rule file.
- Dev reset endpoint: set `EDL_DEV=1` to enable `POST /api/dev/reset` (disabled with HTTP 404 otherwise).
- CORS allows the Vite dev server (`http://localhost:5173`).
- LLM-backed extraction (optional): set `EDL_LLM_PROVIDER` (`anthropic` or `openai_compatible`), `EDL_LLM_MODEL`, optional `EDL_LLM_BASE_URL`, and the matching API key (`ANTHROPIC_API_KEY` or `OPENAI_API_KEY`) in `.env` (loaded at startup) or your shell. When configured, `GET /api/health` reports `llm_enabled: true` and `POST /api/extract` accepts `extractor="llm"`. Otherwise it returns HTTP 503. The same provider powers the AI rule assistant (below).
- Location lookup: `GET /api/places` returns the gazetteer places (sectors and named landmarks) used by the frontend location picker.

## AI rule assistant

In the Rules lab, describe a dispatch policy in plain English (for example *"For fires in commercial buildings with 3 or more floors, send a ladder truck and notify the fire chief"*) and click **Generate**. It needs an LLM provider (see above); without one the panel explains why it is disabled and `POST /api/rules/generate` returns HTTP 503.

The model proposes one EDL rule plus a triggering and a non-triggering test incident. The server checks the candidate through four gates and feeds any errors back to the model, at most 3 attempts:

1. **Parse**: both parsers (hand-written and ANTLR) accept it with identical ASTs, and it holds exactly one rule. Syntax errors report line and column.
2. **Validate**: the whole validator runs on the existing rules plus the candidate (unknown fields or capabilities, wrong types, bad regexes, a rule name already in use, ...).
3. **Trigger test**: the rule fires on the triggering incident and not on the non-triggering one.
4. **Regression suite**: every scenario in `rules/regression_scenarios.json` must keep what the existing rules gave it: the same rules still fire, no fewer units are requested, the hospital unit is unchanged, the search radius does not shrink, and where the plan changed, the executor, run on fresh seeded databases, still finds at least as many units.

Every generation, passing or not, is stored in the `rule_generations` table. **Approve** is enabled only when all four gates passed. Approving (`POST /api/rules/generations/{id}/approve`) runs the gates again against the rules in force, appends the rule to `rules/approved_generated.edl`, reloads the engine without a restart, marks the generation approved and publishes a `rule_approved` event. `rules/dispatch_rules.edl` is never edited. To undo an approval, delete the rule from `approved_generated.edl` and restart the backend.

## Evaluating extractors

```bash
python scripts/eval_extractors.py
```

Runs `RuleBasedExtractor` (and `LLMExtractor` if an LLM provider is configured via env vars) against the 40-sentence dataset in `tests/data/extraction_eval.jsonl` (including 5 mixed English/Roman Urdu sentences), prints per-field accuracy, exact-match rate, retry/fallback counts, and writes `docs/eval_results.md`.

## Running the frontend (React + TypeScript)

Requires **Node ≥ 20** and the FastAPI backend running on port `8000`.

```bash
cd frontend
npm install                   # first time only (creates/syncs package-lock.json)
npm run dev                   # starts Vite on http://localhost:5173
```

The Vite dev server proxies `/api` and `/ws` requests to `http://localhost:8000`, so start the API alongside it (set `EDL_DEV=1` if you want the reset endpoint enabled):

```bash
EDL_DEV=1 uvicorn api.main:app --reload
```

Frontend checks and utilities (run inside `frontend/`):

```bash
npm run lint                  # ESLint
npm run typecheck             # TypeScript strict check
npm test                      # Vitest + React Testing Library
npm run build                 # Production build (dist/)
npm run gen:api               # Regenerate src/api/schema.ts from http://localhost:8000/openapi.json
```

Playwright end-to-end test (install Chromium once first):

```bash
cd frontend
npx playwright install chromium
npm run test:e2e
```

Playwright starts `EDL_DEV=1 .venv/bin/uvicorn api.main:app --port 8000` and Vite automatically, resets the database, extracts and dispatches the §1.1 sentence, verifies `AMB-03` is assigned in the fleet table, releases the incident, and confirms `AMB-03` is available again.

## Regenerating the ANTLR parser

Only needed after editing `grammar/EDL.g4`. Needs Java and the ANTLR tool jar (not committed):

```bash
curl -fL -o tools/antlr-4.13.2-complete.jar https://repo1.maven.org/maven2/org/antlr/antlr4/4.13.2/antlr4-4.13.2-complete.jar
bash scripts/gen_parser.sh
```

A test checks that the committed `dsl/antlr/` equals freshly generated output (skipped without Java or the jar).

## Checks (definition of done, PROJECT_SPEC.md §0)

`scripts/check.sh` is the single definition of "the checks pass". It runs in Git Bash on Windows as well as on Linux and macOS, stops at the first failure, and exits non-zero:

```bash
bash scripts/check.sh            # black --check . -> mypy -> pytest -m "not slow" --cov -> frontend*
bash scripts/check.sh --slow     # ... and also pytest -m slow ("no slow tests" counts as a pass)
```

\* The frontend step (`npm ci`, `npm run lint`, `npm run typecheck`, `npm test` in `frontend/`) runs only once `frontend/package.json` exists. `--python-only` and `--frontend-only` run one half; CI uses them.

**Pre-push hook.** After cloning, run this once:

```bash
bash scripts/install-hooks.sh    # git config core.hooksPath .githooks
```

From then on `git push` runs `scripts/check.sh` first and is blocked if it fails.

**Workflow per milestone** (development rules: `PROJECT_SPEC.md` §0):

1. Create the branch `m<N>-<short-name>` from an up-to-date local `main`. Commit as often as you like while working.
2. Write the tests (with a partition table), then the code.
3. When the milestone is done, run `bash scripts/check.sh --slow` on the branch.
4. Squash the branch with `git reset --soft main` into 1–3 commits:
   - `M<N>: tests — <summary>` (tests only; may fail on its own),
   - `M<N>: <title>` (the implementation, with docs),
   - optionally `M<N>: docs — <summary>`.
5. `bash scripts/check.sh` must pass after the implementation commit.
6. Merge with `git merge --ff-only m<N>-<short-name>` (rebase onto `main` first if it moved). No merge commits. Run `bash scripts/check.sh` on `main`, then delete the branch.
7. If any check fails, nothing is merged.
8. History is rewritten only on local, unpushed milestone branches, never on `main` or anything pushed. Infrastructure tasks are one commit. Pushing is manual: `git push origin main`.

**CI (optional).** `.github/workflows/ci.yml` runs the same script on every push to `main`: Python 3.12 with `--slow --python-only`, plus a frontend job that is skipped while there is no `frontend/package.json`.

## Layout

- `rules/dispatch_rules.edl` — the 12 dispatch rules
- `dsl/lexer.py`, `dsl/parser.py` — syntax and grammar (hand-written recursive descent); `parse(source, parser="handwritten" | "antlr")`
- `dsl/dfa_lexer.py` — table-driven DFA lexer (maximal munch) that gives exactly the hand-written lexer's tokens; its state diagram is generated from the table (`docs/uml/dfa.md`)
- `grammar/EDL.g4` — the same grammar for ANTLR 4.13.2; `dsl/antlr/` is generated from it (committed, do not edit)
- `dsl/antlr_builder.py` — ANTLR parse tree → the same AST, errors as `DSLSyntaxError(line, col)`
- `dsl/ast_nodes.py` — AST / data model
- `dsl/validator.py` — static checks ("specs") on the AST
- `dsl/interpreter.py` — evaluation → dispatch plan
- `dsl/executor.py`, `dsl/db.py` — transactional execution on SQLite (dispatch, release serving the queue, discharge)
- `cli.py` — command-line interface (input and output only)
- `dsl/engine.py` — facade: load + validate rules (either parser), dispatch, release and discharge incidents
- `runtime/pending.py` — pending FCFS queue of unmet unit requests
- `runtime/events.py` — thread-safe event bus (one queue per subscriber)
- `runtime/queries.py` — read-only views: fleet, fleet coordinates, hospitals, incidents, pending requests, incident lookup
- `api/` — FastAPI backend (`main.py`, `deps.py`, `schemas.py`, `serialize.py`, `routers/`), REST endpoints (including `GET /api/places`) and `WS /ws/events`
- `frontend/` — React + TypeScript (strict) + Vite + Tailwind CSS UI: Dispatch console, Live map (React-Leaflet), Fleet & queue, Rules lab (EDL highlighter, line/col errors, handwritten vs ANTLR AST tree), Concurrency lab (SVG history chart, conflict table), Vitest tests, and Playwright E2E test
- `runtime/dispatcher.py` — the two concurrency models: message passing (`Dispatcher`, worker threads, sentinel shutdown) and shared memory
- `runtime/unsafe_executor.py` — deliberately racy executor; refuses any database but a prepared temporary one
- `runtime/race_lab.py` — runs safe/unsafe experiments on a temporary database, `RaceReport`
- `agent/incident.py` — `Incident` ADT (the facts the engine sees)
- `agent/gazetteer.py` — place names and sectors → coordinates
- `agent/extractor.py` — `RuleBasedExtractor`: plain English → incident fields + evidence spans
- `agent/agent.py` — the agent loop and the dispatch report
- `agent/llm/client.py` — `LLMClient` protocol, `AnthropicClient`, `OpenAICompatibleClient` (via `httpx`), `FakeLLMClient`
- `agent/llm_extractor.py` — `LLMExtractor` with schema validation, evidence-span checks, max 3 retries, and fallback to `RuleBasedExtractor`
- `agent/rule_generator.py` — AI rule assistant: `GenerationReport`/`GateResult` ADTs, the four gates, regression check, `RuleGenerator` (max 3 attempts)
- `runtime/env_file.py` — loads the git-ignored `.env` at startup (no extra dependency; the shell wins)
- `runtime/rule_store.py` — `rule_generations` audit trail and human approval (append, reload, `rule_approved` event)
- `rules/approved_generated.edl` — rules approved through the assistant; `rules/regression_scenarios.json` — gate 4 scenarios
- `scripts/eval_extractors.py` — 40-sentence extractor evaluation script (`tests/data/extraction_eval.jsonl` → `docs/eval_results.md`)
- `docs/` — `BUGS.md` (bug log), `CONCEPT_MAP.md` (course concepts → code), `eval_results.md` (extractor evaluation), `uml/` (class, sequence, component, concurrency and DFA state diagrams)
- `tests/` — pytest suite (each file starts with its partition table); `tests/test_docs.py` keeps the docs true to the code (diagram classes exist, concept-map pointers exist, README links work)
- `scripts/check.sh`, `scripts/install-hooks.sh`, `.githooks/pre-push`, `.github/workflows/ci.yml` — checks and merge workflow

Regex in rules: `WHEN incident.description MATCHES "(gas|chemical).{0,15}(leak|spill)"` does a case-insensitive regular-expression search of a text field (rule 11, `hazmat_spill`). The validator rejects `MATCHES` on non-text fields and invalid or over-long (> 200 chars) patterns.

## Reference model

ELASPY — github.com/NanneD/ELASPY (Dieleman & Jagtenberg, 2024). Used as a reference for behaviour only; no code is reused (GPL-3).
