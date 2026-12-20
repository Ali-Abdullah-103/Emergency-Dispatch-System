"""Shared application state and FastAPI dependency helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import Request

from agent.extractor import Extractor
from dsl.engine import DispatchEngine
from runtime.events import EventBus


@dataclass(frozen=True)
class AppState:
    """Immutable references shared by request handlers.

    AF: the API operates against database `db_path`, rule file `rules_path`,
        validated `engine`, default parser `parser_default`, `extractor`, and
        thread-safe event `bus`.
    RI: `engine.db_path == db_path` and `engine.bus is bus`.
    """

    db_path: str
    rules_path: Path
    parser_default: str
    engine: DispatchEngine
    extractor: Extractor
    bus: EventBus
    llm_extractor: Extractor | None = None


def get_state(request: Request) -> AppState:
    """Return the AppState stored on the running FastAPI application.

    Notes
    -----
    Pre: request belongs to an app created by `api.main.create_app`.
    Post: returns the immutable `AppState` instance without mutating state.
    """
    state: AppState = request.app.state.edl
    return state
