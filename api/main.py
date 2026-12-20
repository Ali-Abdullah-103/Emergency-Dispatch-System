"""FastAPI application factory and entrypoint (spec §10).

Run locally with:
    uvicorn api.main:app --reload
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from agent.extractor import Extractor, RuleBasedExtractor
from agent.llm.client import client_from_env
from agent.llm_extractor import LLMExtractor
from api.deps import AppState, get_state
from api.routers import dispatch, events, race, rules, state as state_router
from api.schemas import DevResetResponse, HealthResponse
from dsl.db import init_db, reset_db
from dsl.engine import DispatchEngine
from runtime.events import EventBus, default_bus
from runtime.queries import fleet, hospitals

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "edl.db"
DEFAULT_RULES = ROOT / "rules" / "dispatch_rules.edl"
VITE_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def create_app(
    *,
    db_path: str | None = None,
    rules_path: str | None = None,
    parser: str = "handwritten",
    bus: EventBus | None = None,
    dev: bool | None = None,
    llm_extractor: Extractor | None = None,
) -> FastAPI:
    """Create and configure the EDL FastAPI application.

    Parameters
    ----------
    db_path : str, optional
        SQLite database path (defaults to ``$EDL_DB`` or ``edl.db`` at repo root).
    rules_path : str, optional
        EDL rules file path (defaults to ``$EDL_RULES`` or ``rules/dispatch_rules.edl``).
    parser : str, optional
        Default EDL parser (``"handwritten"`` or ``"antlr"``).
    bus : EventBus, optional
        Event bus instance (defaults to `runtime.events.default_bus()`).
    dev : bool, optional
        Whether to enable ``POST /api/dev/reset`` (defaults to ``EDL_DEV == "1"``).

    Returns
    -------
    FastAPI
        Configured application with OpenAPI docs at ``/docs``.

    Notes
    -----
    Pre: `rules_path` points to a valid EDL rule file.
    Post: database schema is initialized and seeded if empty; `app.state.edl`
    holds the immutable `AppState`. ``POST /api/dev/reset`` is registered iff
    dev mode is enabled.
    """
    resolved_db = db_path or os.environ.get("EDL_DB") or str(DEFAULT_DB)
    resolved_rules = Path(
        rules_path or os.environ.get("EDL_RULES") or str(DEFAULT_RULES)
    )
    resolved_bus = bus if bus is not None else default_bus()
    dev_enabled = dev if dev is not None else os.environ.get("EDL_DEV") == "1"

    resolved_llm = llm_extractor
    if resolved_llm is None:
        llm_client = client_from_env()
        if llm_client is not None:
            resolved_llm = LLMExtractor(llm_client)

    init_db(resolved_db)
    engine = DispatchEngine.from_file(
        resolved_rules, resolved_db, bus=resolved_bus, parser=parser
    )
    app_state = AppState(
        db_path=resolved_db,
        rules_path=resolved_rules,
        parser_default=parser,
        engine=engine,
        extractor=RuleBasedExtractor(),
        bus=resolved_bus,
        llm_extractor=resolved_llm,
    )

    application = FastAPI(
        title="EDL Emergency Dispatch API",
        description="REST and WebSocket backend for the EDL Emergency Dispatch Agent.",
        version="0.1.0",
    )
    application.state.edl = app_state

    application.add_middleware(
        CORSMiddleware,
        allow_origins=VITE_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(dispatch.router)
    application.include_router(state_router.router)
    application.include_router(rules.router)
    application.include_router(race.router)
    application.include_router(events.router)

    @application.get("/api/health", response_model=HealthResponse, tags=["meta"])
    def health(state: AppState = Depends(get_state)) -> HealthResponse:
        """Report API readiness and active configuration.

        Notes
        -----
        Pre: none. Post: database and engine state are unchanged.
        """
        return HealthResponse(
            llm_enabled=state.llm_extractor is not None,
            parser_default=state.parser_default,
            rules_loaded=len(state.engine.program.rules),
        )

    if dev_enabled:

        @application.post(
            "/api/dev/reset", response_model=DevResetResponse, tags=["dev"]
        )
        def dev_reset(state: AppState = Depends(get_state)) -> DevResetResponse:
            """Delete and re-seed the database (only available when EDL_DEV=1).

            Notes
            -----
            Pre: dev mode is enabled.
            Post: database contains only the freshly seeded fleet and hospitals.
            """
            reset_db(state.db_path)
            return DevResetResponse(
                units=len(fleet(state.db_path)),
                hospitals=len(hospitals(state.db_path)),
            )

    return application


app = create_app()
