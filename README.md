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
```

The demo recreates `demo.db` (SQLite) in the project folder on every run.

## Checks (definition of done, PROJECT_SPEC.md §0)

```
python -m pytest          # all tests
python -m mypy            # static types, configured by mypy.ini
python -m black --check . # formatting
```

`python -m pytest -m "not slow"` skips long-running tests; `python -m pytest --cov=dsl` reports coverage.

## Layout (so far)

- `rules/dispatch_rules.edl` — the 12 dispatch rules
- `dsl/lexer.py`, `dsl/parser.py` — syntax and grammar (hand-written recursive descent)
- `dsl/ast_nodes.py` — AST / data model
- `dsl/validator.py` — static checks ("specs") on the AST
- `dsl/interpreter.py` — evaluation → dispatch plan
- `dsl/executor.py`, `dsl/db.py` — transactional execution on SQLite
- `dsl/engine.py` — facade: load + validate rules, dispatch incidents
- `tests/` — pytest suite

Regex in rules: `WHEN incident.description MATCHES "(gas|chemical).{0,15}(leak|spill)"` does a case-insensitive regular-expression search of a text field (rule 11, `hazmat_spill`). The validator rejects `MATCHES` on non-text fields and invalid or over-long (> 200 chars) patterns.

## Reference model

ELASPY — github.com/NanneD/ELASPY (Dieleman & Jagtenberg, 2024). Used as a reference for behaviour only; no code is reused (GPL-3).
