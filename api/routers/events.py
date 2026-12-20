"""WebSocket stream bridging the thread-safe EventBus to asyncio (spec §6.9)."""

from __future__ import annotations

import asyncio
import queue
import threading

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from api.deps import AppState
from runtime.events import Subscription

router = APIRouter(tags=["events"])


def _pump_events(
    sub: Subscription,
    stop: threading.Event,
    loop: asyncio.AbstractEventLoop,
    async_q: asyncio.Queue[dict[str, object]],
) -> None:
    while not stop.is_set():
        try:
            event = sub.get(timeout=0.1)
        except queue.Empty:
            continue
        payload: dict[str, object] = {
            "kind": event.kind,
            "seq": event.seq,
            "data": dict(event.data),
        }
        try:
            loop.call_soon_threadsafe(async_q.put_nowait, payload)
        except RuntimeError:
            # Event loop closed during shutdown.
            return


def _consume_task_result(task: asyncio.Task[object]) -> None:
    """Retrieve a cancelled task's outcome so asyncio logs no warning."""
    if not task.cancelled():
        task.exception()


@router.websocket("/ws/events")
async def stream_events(websocket: WebSocket) -> None:
    """Stream committed dispatch events as JSON objects until disconnect.

    Notes
    -----
    Pre: the app was created by `api.main.create_app`.
    Post: on disconnect or cancellation, the bridge thread stops and is joined
    and the EventBus subscription is closed so no subscribers or threads leak.
    """
    await websocket.accept()
    state: AppState = websocket.app.state.edl
    loop = asyncio.get_running_loop()
    async_q: asyncio.Queue[dict[str, object]] = asyncio.Queue()
    stop = threading.Event()
    sub = state.bus.subscribe()
    worker = threading.Thread(
        target=_pump_events,
        args=(sub, stop, loop, async_q),
        daemon=True,
        name="edl-ws-event-bridge",
    )
    worker.start()

    recv_task: asyncio.Task[object] = asyncio.create_task(websocket.receive())
    next_task: asyncio.Task[dict[str, object]] = asyncio.create_task(async_q.get())
    try:
        while True:
            done, _ = await asyncio.wait(
                {recv_task, next_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if recv_task in done:
                msg = recv_task.result()
                if isinstance(msg, dict) and msg.get("type") == "websocket.disconnect":
                    break
                recv_task = asyncio.create_task(websocket.receive())
            if next_task in done:
                payload = next_task.result()
                await websocket.send_json(payload)
                next_task = asyncio.create_task(async_q.get())
    except WebSocketDisconnect:
        pass
    finally:
        # Keep cleanup synchronous: awaiting inside finally can be interrupted
        # by cancellation before the bridge thread is joined.
        stop.set()
        sub.close()
        for task in (recv_task, next_task):
            if not task.done():
                task.add_done_callback(_consume_task_result)
                task.cancel()
        worker.join(timeout=1.0)
