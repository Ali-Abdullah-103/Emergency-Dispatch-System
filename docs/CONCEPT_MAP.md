# Concept map

Course concepts and where the project shows them (PROJECT_SPEC.md §13). The full
table, with a file pointer for every row, is completed in M12. This file
already records the design notes the milestones are asked to keep.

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
