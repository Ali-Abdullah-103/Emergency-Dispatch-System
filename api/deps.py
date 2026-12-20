"""Shared application state and FastAPI dependency helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import Request

from agent.extractor import Extractor
from agent.rule_generator import RuleGenerator
from dsl.engine import DispatchEngine
from runtime.events import EventBus


@dataclass(frozen=True)
class AppState:
    """Immutable references shared by request handlers.

    AF: the API operates against database `db_path`, the hand-written rule
        file `rules_path` plus the approved generated rules in
        `approved_rules_path`, validated `engine`, default parser
        `parser_default`, `extractor`, and thread-safe event `bus`. The LLM
        features are on iff `llm_extractor` / `rule_generator` are set.
    RI: `engine.db_path == db_path`, `engine.bus is bus`, and
        `approved_rules_path != rules_path`.
    """

    db_path: str
    rules_path: Path
    approved_rules_path: Path
    parser_default: str
    engine: DispatchEngine
    extractor: Extractor
    bus: EventBus
    llm_extractor: Extractor | None = None
    rule_generator: RuleGenerator | None = None


def get_state(request: Request) -> AppState:
    """Return the AppState stored on the running FastAPI application.

    Notes
    -----
    Pre: request belongs to an app created by `api.main.create_app`.
    Post: returns the immutable `AppState` instance without mutating state.
    """
    state: AppState = request.app.state.edl
    return state
