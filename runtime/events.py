"""Thread-safe publish/subscribe event bus (spec §6.9).

Every subscriber owns a `queue.Queue`; `publish` puts the event into each of
them. Publishing is serialised by one lock, so all subscribers receive the same
events in the same order, numbered by a strictly increasing `seq`. The API
(M7) reads a subscription from a worker thread and forwards events to asyncio
with `loop.call_soon_threadsafe`.

The executor publishes only after its transaction has committed, so an event
always describes a change that is really in the database.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType, TracebackType

EVENT_KINDS: frozenset[str] = frozenset(
    {
        "unit_assigned",
        "unit_released",
        "pending_enqueued",
        "pending_served",
        "pending_cancelled",  # added in M4: the released incident's own requests
        "bed_reserved",
        "bed_released",
        "rule_approved",
    }
)


@dataclass(frozen=True)
class Event:
    """One published change.

    AF: change number `seq` of kind `kind`, described by `data`.
    RI: kind in EVENT_KINDS; seq >= 1; data is a read-only mapping.
    """

    kind: str
    data: Mapping[str, object]
    seq: int


class Subscription:
    """A subscriber's private queue of events.

    Use as a context manager, or call `close()`, to stop receiving events.
    """

    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self._queue: queue.Queue[Event] = queue.Queue()

    def _put(self, event: Event) -> None:
        self._queue.put(event)

    def get(self, timeout: float | None = None) -> Event:
        """Next event, waiting up to `timeout` seconds.

        Raises
        ------
        queue.Empty
            If no event arrives in time.
        """
        return self._queue.get(timeout=timeout)

    def drain(self) -> list[Event]:
        """All events waiting now, oldest first, without blocking."""
        events: list[Event] = []
        while True:
            try:
                events.append(self._queue.get_nowait())
            except queue.Empty:
                return events

    def close(self) -> None:
        """Unsubscribe; events already queued can still be read."""
        self._bus.unsubscribe(self)

    def __enter__(self) -> Subscription:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


class EventBus:
    """Thread-safe fan-out of Events to any number of subscribers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[Subscription] = []
        self._seq = 0

    def subscribe(self) -> Subscription:
        """Start receiving every event published from now on."""
        sub = Subscription(self)
        with self._lock:
            self._subscribers.append(sub)
        return sub

    def unsubscribe(self, sub: Subscription) -> None:
        """Stop delivering to `sub` (no error if it was already removed)."""
        with self._lock:
            if sub in self._subscribers:
                self._subscribers.remove(sub)

    def subscriber_count(self) -> int:
        """Number of current subscribers."""
        with self._lock:
            return len(self._subscribers)

    def publish(self, kind: str, /, **data: object) -> Event:
        """Publish one event to every current subscriber.

        Parameters
        ----------
        kind : str
            One of EVENT_KINDS.
        **data
            Event payload (JSON-friendly values).

        Returns
        -------
        Event
            The published event.

        Raises
        ------
        ValueError
            If `kind` is not in EVENT_KINDS.

        Notes
        -----
        Pre: none. Post: every subscriber registered before the call has the
        event at the end of its queue; seq is larger than any earlier event's.
        """
        if kind not in EVENT_KINDS:
            raise ValueError(f"unknown event kind {kind!r}")
        with self._lock:
            self._seq += 1
            event = Event(kind, MappingProxyType(dict(data)), self._seq)
            for sub in self._subscribers:
                sub._put(event)
        return event


_DEFAULT = EventBus()


def default_bus() -> EventBus:
    """The process-wide bus used when no bus is passed explicitly."""
    return _DEFAULT
