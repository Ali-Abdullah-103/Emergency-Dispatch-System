"""The two concurrency models for dispatching incidents (spec §6.8).

Message passing (`Dispatcher`, `run_message_passing`)
    A producer puts Incidents on a `queue.Queue`; N worker threads `get()`
    them, call the dispatch function and put a `DispatchOutcome` on a result
    queue. Shutdown puts one sentinel per worker behind the queued work, so
    every submitted incident is handled before the workers stop. Workers share
    no mutable Python objects: the two queues are the only synchronisation
    points.

Shared memory (`run_shared_memory`)
    N threads call the dispatch function directly and append their outcomes
    to one list guarded by a lock. Correctness of the dispatch itself rests on
    the database: transaction, conditional UPDATE and the partial unique index
    (dsl/executor.py).

Both models take any dispatch function, `facts -> result`, so the race lab
can run the safe and the unsafe executor under either model.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from types import TracebackType
from typing import Generic, TypeVar

from agent.incident import Incident

R = TypeVar("R")
DispatchFn = Callable[[dict[str, object]], R]

_SENTINEL = object()


@dataclass(frozen=True)
class DispatchOutcome(Generic[R]):
    """What happened to one incident.

    AF: incident number `ticket` (submission order, from 0) was handled by
        thread `worker` and produced `result`, or failed with `error`.
    RI: exactly one of result and error is None; ticket >= 0.
    """

    ticket: int
    incident: Incident
    result: R | None
    error: BaseException | None
    worker: str

    def __post_init__(self) -> None:
        if (self.result is None) == (self.error is None):
            raise ValueError("an outcome has either a result or an error")
        if self.ticket < 0:
            raise ValueError("ticket must be >= 0")


def _handle(
    dispatch: DispatchFn[R], ticket: int, incident: Incident, worker: str
) -> DispatchOutcome[R]:
    try:
        return DispatchOutcome(
            ticket, incident, dispatch(incident.as_facts()), None, worker
        )
    except Exception as exc:  # reported in the outcome; the worker keeps going
        return DispatchOutcome(ticket, incident, None, exc, worker)


class Dispatcher(Generic[R]):
    """Message-passing dispatcher: incident queue -> N workers -> result queue.

    Use as a context manager (start on enter, shutdown on exit), or call
    `start()` and `shutdown()` yourself.
    """

    def __init__(self, dispatch: DispatchFn[R], workers: int = 4) -> None:
        """
        Parameters
        ----------
        dispatch : Callable[[dict[str, object]], R]
            Called by the workers with `Incident.as_facts()`; must be safe to
            call from several threads at once (DispatchEngine.handle is).
        workers : int
            Number of worker threads, >= 1.

        Raises
        ------
        ValueError
            If workers < 1.
        """
        if workers < 1:
            raise ValueError(f"workers must be >= 1, got {workers}")
        self._dispatch = dispatch
        self._n = workers
        self._inbox: queue.Queue[object] = queue.Queue()
        self._results: queue.Queue[DispatchOutcome[R]] = queue.Queue()
        self._threads: list[threading.Thread] = []
        self._lock = threading.Lock()  # guards _state and _next_ticket
        self._state = "new"
        self._next_ticket = 0

    def start(self) -> None:
        """Start the worker threads (no-op if already started)."""
        with self._lock:
            if self._state != "new":
                return
            self._state = "running"
            self._threads = [
                threading.Thread(
                    target=self._work, name=f"dispatch-worker-{i}", daemon=True
                )
                for i in range(self._n)
            ]
        for t in self._threads:
            t.start()

    def submit(self, incident: Incident) -> int:
        """Queue one incident for dispatch.

        Returns
        -------
        int
            Its ticket: 0 for the first incident submitted, then 1, 2, ...

        Raises
        ------
        RuntimeError
            If the dispatcher is not started or already shut down.
        """
        with self._lock:
            if self._state == "new":
                raise RuntimeError("dispatcher not started")
            if self._state == "stopped":
                raise RuntimeError("dispatcher is shut down")
            ticket = self._next_ticket
            self._next_ticket += 1
            self._inbox.put((ticket, incident))
        return ticket

    def shutdown(self) -> None:
        """Stop the workers after they have handled everything submitted.

        Notes
        -----
        Post: one sentinel per worker was queued behind the submitted
        incidents and every worker has exited; later calls are no-ops.
        """
        with self._lock:
            if self._state == "stopped":
                return
            was_running = self._state == "running"
            self._state = "stopped"
            if was_running:
                for _ in self._threads:
                    self._inbox.put(_SENTINEL)
        for t in self._threads:
            t.join()

    def drain_results(self) -> list[DispatchOutcome[R]]:
        """All outcomes waiting in the result queue, in completion order."""
        out: list[DispatchOutcome[R]] = []
        while True:
            try:
                out.append(self._results.get_nowait())
            except queue.Empty:
                return out

    def alive_workers(self) -> list[str]:
        """Names of the worker threads still running."""
        return [t.name for t in self._threads if t.is_alive()]

    def _work(self) -> None:
        name = threading.current_thread().name
        while True:
            item = self._inbox.get()
            if item is _SENTINEL:
                return
            assert isinstance(item, tuple)
            ticket, incident = item
            self._results.put(_handle(self._dispatch, ticket, incident, name))

    def __enter__(self) -> Dispatcher[R]:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.shutdown()


def run_message_passing(
    dispatch: DispatchFn[R], incidents: Sequence[Incident], workers: int
) -> list[DispatchOutcome[R]]:
    """Dispatch every incident through a `Dispatcher` with `workers` threads.

    Returns
    -------
    list[DispatchOutcome]
        One outcome per incident, sorted by ticket (= position in `incidents`).

    Raises
    ------
    ValueError
        If workers < 1.
    """
    with Dispatcher(dispatch, workers) as d:
        for incident in incidents:
            d.submit(incident)
    return sorted(d.drain_results(), key=lambda o: o.ticket)


def run_shared_memory(
    dispatch: DispatchFn[R], incidents: Sequence[Incident], threads: int
) -> list[DispatchOutcome[R]]:
    """Dispatch with `threads` threads calling `dispatch` directly.

    Thread i handles incidents i, i + threads, i + 2*threads, ...; all threads
    start together (barrier) to maximise overlap.

    Returns
    -------
    list[DispatchOutcome]
        One outcome per incident, sorted by ticket (= position in `incidents`).

    Raises
    ------
    ValueError
        If threads < 1.
    """
    if threads < 1:
        raise ValueError(f"threads must be >= 1, got {threads}")
    outcomes: list[DispatchOutcome[R]] = []
    lock = threading.Lock()
    barrier = threading.Barrier(threads)

    def worker(i: int) -> None:
        name = threading.current_thread().name
        barrier.wait()
        for ticket in range(i, len(incidents), threads):
            outcome = _handle(dispatch, ticket, incidents[ticket], name)
            with lock:
                outcomes.append(outcome)

    pool = [
        threading.Thread(target=worker, args=(i,), name=f"shared-worker-{i}")
        for i in range(threads)
    ]
    for t in pool:
        t.start()
    for t in pool:
        t.join()
    return sorted(outcomes, key=lambda o: o.ticket)
