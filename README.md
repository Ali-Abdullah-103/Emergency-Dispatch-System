# EDL Emergency Dispatch Agent

SE314 Software Construction (SE-15-B) course project. An operator types an emergency in plain English; an agent turns it into a structured incident, the **EDL** rule engine decides what to send, and the executor assigns the nearest suitable units and hospital beds without ever assigning a unit to two incidents at once.

- Specification: [`PROJECT_SPEC.md`](PROJECT_SPEC.md) (single source of truth)
- Progress, decisions and open questions: [`PROGRESS.md`](PROGRESS.md)
- Bug log: [`docs/BUGS.md`](docs/BUGS.md)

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

Optional: `copy .env.example .env` (or `cp`) and fill in an LLM provider. Nothing before milestone M10 needs it.

## Run

```
python demo.py            # validate the 12 rules, dispatch sample incidents
python demo.py --ast      # same, and print the AST of rule 'cardiac_arrest'
python demo.py --race     # concurrency demo: unsafe executor (conflicts), then safe (0)
```

The demo recreates `demo.db` (SQLite) in the project folder on every run.

Agent from Python (the CLI arrives in M6):

```python
from agent.agent import DispatchAgent, format_report
from dsl.db import init_db
from dsl.engine import DispatchEngine

init_db("demo.db")
agent = DispatchAgent(DispatchEngine.from_file("rules/dispatch_rules.edl", "demo.db"))
print(format_report(agent.handle(
    "Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped")))
```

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

## Layout (so far)

- `rules/dispatch_rules.edl` — the 12 dispatch rules
- `dsl/lexer.py`, `dsl/parser.py` — syntax and grammar (hand-written recursive descent); `parse(source, parser="handwritten" | "antlr")`
- `grammar/EDL.g4` — the same grammar for ANTLR 4.13.2; `dsl/antlr/` is generated from it (committed, do not edit)
- `dsl/antlr_builder.py` — ANTLR parse tree → the same AST, errors as `DSLSyntaxError(line, col)`
- `dsl/ast_nodes.py` — AST / data model
- `dsl/validator.py` — static checks ("specs") on the AST
- `dsl/interpreter.py` — evaluation → dispatch plan
- `dsl/executor.py`, `dsl/db.py` — transactional execution on SQLite (dispatch, release serving the queue, discharge)
- `dsl/engine.py` — facade: load + validate rules, dispatch, release and discharge incidents
- `runtime/pending.py` — pending FCFS queue of unmet unit requests
- `runtime/events.py` — thread-safe event bus (one queue per subscriber)
- `runtime/dispatcher.py` — the two concurrency models: message passing (`Dispatcher`, worker threads, sentinel shutdown) and shared memory
- `runtime/unsafe_executor.py` — deliberately racy executor; refuses any database but a prepared temporary one
- `runtime/race_lab.py` — runs safe/unsafe experiments on a temporary database, `RaceReport`
- `agent/incident.py` — `Incident` ADT (the facts the engine sees)
- `agent/gazetteer.py` — place names and sectors → coordinates
- `agent/extractor.py` — `RuleBasedExtractor`: plain English → incident fields + evidence spans
- `agent/agent.py` — the agent loop and the dispatch report
- `docs/` — `BUGS.md` (bug log), `CONCEPT_MAP.md` (course concepts → code)
- `tests/` — pytest suite (each file starts with its partition table)
- `scripts/check.sh`, `scripts/install-hooks.sh`, `.githooks/pre-push`, `.github/workflows/ci.yml` — checks and merge workflow

Regex in rules: `WHEN incident.description MATCHES "(gas|chemical).{0,15}(leak|spill)"` does a case-insensitive regular-expression search of a text field (rule 11, `hazmat_spill`). The validator rejects `MATCHES` on non-text fields and invalid or over-long (> 200 chars) patterns.

## Reference model

ELASPY — github.com/NanneD/ELASPY (Dieleman & Jagtenberg, 2024). Used as a reference for behaviour only; no code is reused (GPL-3).
