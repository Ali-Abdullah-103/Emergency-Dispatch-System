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
from agent.llm.client import LLMClient, client_from_env
from agent.llm_extractor import LLMExtractor
from agent.rule_generator import RuleGenerator
from api.deps import AppState, get_state
from api.routers import dispatch, events, race, rules, state as state_router
from api.schemas import DevResetResponse, HealthResponse
from dsl.db import init_db, reset_db
from dsl.engine import DispatchEngine
from runtime.env_file import load_env_file
from runtime.events import EventBus, default_bus
from runtime.queries import fleet, hospitals

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "edl.db"
DEFAULT_RULES = ROOT / "rules" / "dispatch_rules.edl"
APPROVED_RULES_NAME = "approved_generated.edl"
VITE_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def create_app(
    *,
    db_path: str | None = None,
    rules_path: str | None = None,
    approved_rules_path: str | None = None,
    parser: str = "handwritten",
    bus: EventBus | None = None,
    dev: bool | None = None,
    llm_extractor: Extractor | None = None,
    llm_client: LLMClient | None = None,
) -> FastAPI:
    """Create and configure the EDL FastAPI application.

    Parameters
    ----------
    db_path : str, optional
        SQLite database path (defaults to ``$EDL_DB`` or ``edl.db`` at repo root).
    rules_path : str, optional
        EDL rules file path (defaults to ``$EDL_RULES`` or ``rules/dispatch_rules.edl``).
    approved_rules_path : str, optional
        File that approved generated rules are appended to (defaults to
        ``$EDL_APPROVED_RULES`` or ``approved_generated.edl`` next to the
        rules file). Loaded together with the rules file when it exists.
    parser : str, optional
        Default EDL parser (``"handwritten"`` or ``"antlr"``).
    bus : EventBus, optional
        Event bus instance (defaults to `runtime.events.default_bus()`).
    dev : bool, optional
        Whether to enable ``POST /api/dev/reset`` (defaults to ``EDL_DEV == "1"``).
    llm_extractor : Extractor, optional
        LLM extractor for ``POST /api/extract`` (defaults to one built on
        `llm_client`).
    llm_client : LLMClient, optional
        Client for the LLM features (defaults to `client_from_env()`; None
        there turns them off).

    Returns
    -------
    FastAPI
        Configured application with OpenAPI docs at ``/docs``.

    Notes
    -----
    Pre: `rules_path` points to a valid EDL rule file, and the approved rules
    file, if it exists, holds valid rules with new names.
    Post: database schema is initialized and seeded if empty; the engine
    holds the rules of both files; `app.state.edl` holds the immutable
    `AppState`. ``POST /api/dev/reset`` is registered iff dev mode is enabled.
    """
    resolved_db = db_path or os.environ.get("EDL_DB") or str(DEFAULT_DB)
    resolved_rules = Path(
        rules_path or os.environ.get("EDL_RULES") or str(DEFAULT_RULES)
    )
    resolved_bus = bus if bus is not None else default_bus()
    dev_enabled = dev if dev is not None else os.environ.get("EDL_DEV") == "1"

    resolved_approved = Path(
        approved_rules_path
        or os.environ.get("EDL_APPROVED_RULES")
        or str(resolved_rules.parent / APPROVED_RULES_NAME)
    )

    resolved_client = llm_client if llm_client is not None else client_from_env()
    resolved_llm = llm_extractor
    if resolved_llm is None and resolved_client is not None:
        resolved_llm = LLMExtractor(resolved_client)
    generator = RuleGenerator(resolved_client) if resolved_client is not None else None

    init_db(resolved_db)
    rule_files = [resolved_rules]
    if resolved_approved.exists() and resolved_approved != resolved_rules:
        rule_files.append(resolved_approved)
    engine = DispatchEngine.from_files(
        rule_files, resolved_db, bus=resolved_bus, parser=parser
    )
    app_state = AppState(
        db_path=resolved_db,
        rules_path=resolved_rules,
        approved_rules_path=resolved_approved,
        parser_default=parser,
        engine=engine,
        extractor=RuleBasedExtractor(),
        bus=resolved_bus,
        llm_extractor=resolved_llm,
        rule_generator=generator,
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
            llm_enabled=state.llm_extractor is not None
            or state.rule_generator is not None,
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


# Local settings (API keys etc.) from the git-ignored .env; the shell wins.
load_env_file(ROOT / ".env")
app = create_app()
