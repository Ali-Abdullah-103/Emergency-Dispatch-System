# Concurrency diagrams

The same `dispatch()` runs under two concurrency models (`runtime/dispatcher.py`),
and a deliberately unsafe executor (`runtime/unsafe_executor.py`) shows the
race that the safe executor prevents. The Concurrency lab page and
`python demo.py --race` run both.

## 1. Message passing: `Dispatcher`

The workers share no mutable Python objects. The two queues are the only
synchronisation, and plans and results are frozen, so handing them between
threads is safe. Shutdown queues one sentinel per worker behind the
submitted work, so every incident is handled before the workers stop.

```mermaid
sequenceDiagram
    participant P as Producer (caller)
    participant IN as inbox queue.Queue
    participant W1 as worker-1
    participant W2 as worker-2
    participant DB as SQLite (dispatch)
    participant OUT as result queue.Queue

    P->>IN: submit(incident A) ticket 1
    P->>IN: submit(incident B) ticket 2
    par worker-1
        W1->>IN: get()
        IN-->>W1: (1, A)
        W1->>DB: dispatch(A) in BEGIN IMMEDIATE
        DB-->>W1: DispatchResult A
        W1->>OUT: DispatchOutcome(1, A)
    and worker-2
        W2->>IN: get()
        IN-->>W2: (2, B)
        W2->>DB: dispatch(B) waits for the write lock
        DB-->>W2: DispatchResult B
        W2->>OUT: DispatchOutcome(2, B)
    end
    P->>IN: shutdown(): one SENTINEL per worker
    W1->>IN: get() returns SENTINEL, worker-1 stops
    W2->>IN: get() returns SENTINEL, worker-2 stops
    P->>OUT: drain_results()
```

In the shared-memory model (`run_shared_memory`), N threads call `dispatch()`
directly and append their outcomes to one list guarded by a `threading.Lock`.
The database is the shared state.

## 2. The race: unsafe executor vs safe executor

The unsafe executor reads, sleeps (to widen the race window) and then writes,
without a transaction and on a temporary database without the unique index.
Two threads can then read the same free unit and both claim it. The safe
executor closes the gap three times over: `BEGIN IMMEDIATE`, an `UPDATE`
that only succeeds while the unit is still available, and the partial unique
index `one_active_assignment`.

```mermaid
sequenceDiagram
    participant T1 as Thread 1 (incident A)
    participant T2 as Thread 2 (incident B)
    participant DB as SQLite

    rect rgb(255, 235, 235)
    Note over T1,DB: unsafe_dispatch (check, sleep, act)
    T1->>DB: SELECT nearest available ambulance
    DB-->>T1: AMB-03 is available
    T2->>DB: SELECT nearest available ambulance
    DB-->>T2: AMB-03 is available
    T1->>T1: sleep (race window)
    T2->>T2: sleep (race window)
    T1->>DB: assign AMB-03 to A
    T2->>DB: assign AMB-03 to B
    Note over T1,DB: AMB-03 is double-assigned. The race lab reports the conflict.
    end

    rect rgb(232, 245, 233)
    Note over T1,DB: safe dispatch (dsl/executor.py)
    T1->>DB: BEGIN IMMEDIATE (gets the write lock)
    T2->>DB: BEGIN IMMEDIATE (waits for the lock)
    T1->>DB: UPDATE resources SET status=assigned WHERE id=AMB-03 AND status=available
    DB-->>T1: 1 row changed
    T1->>DB: COMMIT
    DB-->>T2: lock granted
    T2->>DB: AMB-03 no longer available, take the next nearest unit
    T2->>DB: COMMIT
    Note over T1,DB: 0 double assignments (1000 seeded runs, tests/test_race_lab.py)
    end
```
