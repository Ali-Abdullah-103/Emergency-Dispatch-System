# Concept map

Course concepts and where the project shows them (PROJECT_SPEC.md §13). Every
row points at files; `tests/test_docs.py` checks that each pointer exists. The
sections after the table record the design notes the milestones were asked to
keep.

## Course outline → project

| Week | Topic | Where |
|---|---|---|
| 1 | Design, modelling, UML | Class, sequence, component, concurrency and state diagrams in Mermaid: `docs/uml/class.md`, `docs/uml/sequence.md`, `docs/uml/component.md`, `docs/uml/concurrency.md`, `docs/uml/dfa.md`. Architecture as layered packages: `agent/`, `dsl/`, `runtime/`, `api/`, `frontend/`. |
| 2 | Static checking, test-first, black/white box, partitions | Static types: `mypy.ini` (strict for `agent/`, `runtime/`, `api/`), `frontend/tsconfig.json` (TypeScript strict). Every test file opens with a partition table, e.g. `tests/test_extractor.py`, `tests/test_rule_generator.py`. Black box from specs: `tests/test_api.py`, `tests/test_extractor.py`. White box from code: `tests/test_lifecycle.py` (executor branches: fallback, specialist full, hospital shortfall), `tests/test_rule_generator.py` (each gate's failure path). Test-first: every milestone has an `M<N>: tests — …` commit before its implementation. |
| 3 | Unit testing, code review, Git | pytest suite in `tests/` and Vitest components in `frontend/src/test/`. One definition of "checks pass": `scripts/check.sh`, enforced by `.githooks/pre-push` and `.github/workflows/ci.yml`. Branch-per-milestone, squash and fast-forward workflow: `README.md`. |
| 4 | Specs, pre/postconditions, declarative vs operational | NumPy docstrings with Pre/Post for every public function, e.g. `agent/agent.py` (`DispatchAgent.handle`), `dsl/executor.py` (`dispatch`), `runtime/rule_store.py` (`approve_generation`). Declarative: the rules in `rules/dispatch_rules.edl` say *what* to send. Operational: `dsl/executor.py` says *how* (transaction, nearest units, fallback radius). |
| 5 | Assertions, localising bugs | Rep-invariant checks `_check_rep` in `agent/incident.py`, `dsl/interpreter.py`, `dsl/executor.py`, `agent/rule_generator.py`. Postcondition checks: `agent/agent.py` (`verify_outcome`). Errors located precisely: `dsl/lexer.py` (`DSLSyntaxError` with line and column), `dsl/validator.py` (rule and line). |
| 6 | Mutability | Frozen AST (`dsl/ast_nodes.py`), `Incident` (`agent/incident.py`), `DispatchPlan` (`dsl/interpreter.py`), `DispatchResult` (`dsl/executor.py`), `GenerationReport` (`agent/rule_generator.py`). Why the shared plan had to become immutable: the section "Immutability" below. |
| 7 | Recursion | Recursive-descent parser `dsl/parser.py` (`parse_expr` → `parse_and` → `parse_not` → `parse_operand`). Recursive evaluation `eval_expr` in `dsl/interpreter.py`, recursive validator walk `_check_expr` in `dsl/validator.py`, recursive AST tree view `frontend/src/components/AstTree.tsx`. |
| 8 | Debugging | Bug log with reproduce → locate → cause → fix → regression test: `docs/BUGS.md`. Differential testing finds bugs: comparing two parsers found BUG-002, and comparing two lexers found BUG-007 (`tests/test_parsers.py`, `tests/test_dfa_lexer.py`). Race reproduction on purpose: `runtime/unsafe_executor.py`, `runtime/race_lab.py`. |
| 10–11 | ADTs, AF, RI | All six ADTs of spec §9 document their abstraction function and rep invariant: `agent/incident.py` (`Incident`), `agent/extractor.py` (`ExtractionResult`), `dsl/interpreter.py` (`DispatchPlan`), `dsl/executor.py` (`DispatchResult`), `runtime/pending.py` (`PendingQueue`), `agent/rule_generator.py` (`GenerationReport`). Overview with the RIs: `docs/uml/class.md`. |
| 12 | Recursive data types, regex, grammars | Recursive `Expr` type: `dsl/ast_nodes.py`. Regex in the language: `MATCHES` in `rules/dispatch_rules.edl` (rule `hazmat_spill`), checked by `dsl/validator.py`. Regex table of the extractor: `agent/extractor.py`. Regex-based editor highlighting: `frontend/src/edl/tokenizer.ts`. Grammar: `grammar/EDL.g4`, and the EBNF summary given to the LLM in `agent/rule_generator.py`. Finite automata: the table-driven DFA lexer `dsl/dfa_lexer.py` (maximal munch), with its state diagram generated from the transition table in `docs/uml/dfa.md`, checked against the hand-written lexer by `tests/test_dfa_lexer.py`. |
| 13 | Parser generators, ANTLR | Grammar `grammar/EDL.g4`, generated parser `dsl/antlr/`, generation script `scripts/gen_parser.sh`. |
| 14 | Parse tree → AST, error handling | Visitor from the ANTLR parse tree to the same AST, with an error listener raising `DSLSyntaxError(line, col)`: `dsl/antlr_builder.py`. Differential tests (both parsers, all rules plus an invalid-snippet corpus): `tests/test_parsers.py`. Error markers at line and column: `frontend/src/pages/RulesLabPage.tsx`. |
| 15 | Concurrency, two models, races | Message passing and shared memory: `runtime/dispatcher.py`. Race condition and its defences: `runtime/unsafe_executor.py`, `dsl/executor.py`, `dsl/db.py` (unique index). Experiments: `runtime/race_lab.py`, `frontend/src/pages/ConcurrencyLabPage.tsx`. Diagrams: `docs/uml/concurrency.md`. |
| 16 | Little languages, code as data, team VCS | EDL itself: `rules/dispatch_rules.edl`, run by `dsl/engine.py`. Rules are data: loaded from files, validated, reloaded live (`DispatchEngine.reload_program`), and generated from a policy (`agent/rule_generator.py`, `rules/approved_generated.edl`). Team version control: milestone commits and decisions in `PROGRESS.md`. |
| 17 | Presentation | Demo script: PROJECT_SPEC.md §15. Run instructions: `README.md`. Scripted command-line demo: `demo.py` (`--ast`, `--race`). Extractor evaluation table: `docs/eval_results.md`. |

## Immutability: why `DispatchPlan` and `DispatchResult` became frozen (M4)

Up to M3, `DispatchPlan` and `DispatchResult` were mutable dataclasses that held
lists and dicts. That was safe while one thread built a plan, used it and threw
it away. From M4 on, one plan and one result are shared:

- the dispatching thread builds them inside the transaction;
- the result is returned to the agent, then (M5–M7) to the dispatcher's worker
  threads, the API and the WebSocket event consumers;
- events refer to the same incident while other threads keep dispatching.

If any of these readers could change a shared plan, for example by adding a
request or shrinking the radius, the others would see a plan the interpreter
never produced. This mutation risk is a race condition that no lock in the
executor would catch. Making the values immutable removes the risk instead of
guarding it:

- `@dataclass(frozen=True)` forbids assigning a field;
- list fields became tuples and dict fields read-only `MappingProxyType`
  views, so nobody can change their contents either;
- the rep invariants (`DispatchPlan._check_rep`, `DispatchResult._check_rep`)
  run once, in `__post_init__`. A frozen value cannot change afterwards, so a
  value that was valid when it was built stays valid, and every thread can
  read it without locks.

`dataclasses.replace` still makes modified copies, and the copy is checked
again. That is how tests build invalid results on purpose
(`tests/test_lifecycle.py`). `DispatchAgent.verify_outcome` keeps its own
postcondition check as a second line of defence.

## M4 pointers

| Concept | Where |
|---|---|
| ADT with AF, RI and `check_rep` after every mutation | `runtime/pending.py` (`PendingQueue`) |
| Immutable ADTs, RI checked at construction | `dsl/interpreter.py` (`DispatchPlan`), `dsl/executor.py` (`DispatchResult`, `Shortfall`, `ReleaseResult`) |
| Thread-safe message passing (one queue per subscriber) | `runtime/events.py` |
| Atomic multi-table transactions, no events on rollback | `dsl/executor.py` (`dispatch`, `release_incident`, `discharge_patient`) |
| FCFS fairness (ELASPY reference model) | `runtime/pending.py` (`PendingQueue.serve`), `tests/test_pending.py` |

## Concurrency: two models and a race (M5)

The same dispatch function runs under two models (`runtime/dispatcher.py`):

- **Shared memory** (`run_shared_memory`): N threads call `dispatch()`
  directly. Their outcomes go into one list guarded by a lock, and the
  database is the shared state. The executor keeps it consistent with three
  layers: a write transaction (`BEGIN IMMEDIATE`), a conditional
  `UPDATE … WHERE status='available'`, and the partial unique index
  `one_active_assignment`.
- **Message passing** (`Dispatcher`): a producer puts `Incident`s on a
  `queue.Queue`, N workers `get()` them and put outcomes on a result queue,
  and one sentinel per worker shuts them down. The workers share no mutable
  Python objects. Plans and results are immutable (see above), so passing
  them between threads is safe.

`runtime/unsafe_executor.py` removes the transaction and the conditional
UPDATE (select, sleep, update) on a temporary database without the index.
Two threads then read the same free unit and both claim it.
`runtime/race_lab.py` makes this visible: every claim is logged on the run's
event bus, `find_conflicts` reports a unit claimed by a second incident while
the first still holds it, and the database count of double assignments
confirms the log.

| Concept | Where |
|---|---|
| Threads, message passing, sentinel shutdown | `runtime/dispatcher.py` (`Dispatcher`, `run_message_passing`) |
| Shared memory, lock around shared list | `runtime/dispatcher.py` (`run_shared_memory`) |
| Race condition (check-then-act), reproduced | `runtime/unsafe_executor.py`, `tests/test_unsafe_executor.py::test_two_threads_claim_the_same_unit` |
| Defences against the race | `dsl/executor.py` (transaction, conditional UPDATE), `dsl/db.py` (unique index) |
| Stress testing (many seeds) | `tests/test_race_lab.py` (`test_safe_has_zero_conflicts_over_1000_runs`, slow) |
| Defensive guard on a dangerous tool | `runtime/unsafe_executor.py` (`prepare_unsafe_db`, `_check_unsafe_db`) |

## Code as data: the AI rule assistant (M11)

EDL rules are data, so a program can write them too. The rule assistant
(`agent/rule_generator.py`) asks an LLM to turn a plain-English policy into one
rule, and never trusts the answer. Four gates reuse the course machinery:

1. both parsers must accept it and build identical ASTs (weeks 12–14);
2. the static validator must accept it together with the existing rules
   (weeks 4–5);
3. the interpreter must fire it on the model's trigger incident and not on
   the non-trigger one (a black-box test, week 2);
4. regression scenarios (`rules/regression_scenarios.json`) must keep
   everything the existing rules gave them (regression testing, week 3).

Errors go back to the model, at most 3 attempts. Only a person can approve. The
rule is then appended to `rules/approved_generated.edl` and the engine swaps
its immutable `Program` atomically, so a dispatch running in another thread
finishes with the rule set it started with (`runtime/rule_store.py`, week 15).
