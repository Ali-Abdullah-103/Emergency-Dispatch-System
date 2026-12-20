"""Rule inspection, validation, and M11 generator stub endpoints (spec §10)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from api.deps import AppState, get_state
from api.schemas import (
    RuleErrorOut,
    RuleFileOut,
    RuleGenerateRequest,
    RulesListResponse,
    RuleValidateRequest,
    RuleValidateResponse,
)
from api.serialize import ast_to_dict, rule_summary
from dsl.lexer import DSLSyntaxError
from dsl.parser import parse
from dsl.validator import validate

router = APIRouter(prefix="/api/rules", tags=["rules"])


def _syntax_message(exc: DSLSyntaxError) -> str:
    prefix = f"line {exc.line}, col {exc.col}: "
    text = str(exc)
    return text[len(prefix) :] if text.startswith(prefix) else text


@router.get("", response_model=RulesListResponse)
def get_rules(state: AppState = Depends(get_state)) -> RulesListResponse:
    """Return loaded EDL rule files with source text and parsed summaries.

    Notes
    -----
    Pre: `state.rules_path` exists and parses cleanly.
    Post: files and engine state are unchanged.
    """
    files: list[RuleFileOut] = []
    source = state.rules_path.read_text(encoding="utf-8")
    program = parse(source, parser=state.parser_default)
    files.append(
        RuleFileOut(
            name=state.rules_path.name,
            path=str(state.rules_path),
            readonly=True,
            source=source,
            rules=[rule_summary(r) for r in program.rules],
        )
    )
    approved_path = state.rules_path.parent / "approved_generated.edl"
    if approved_path.exists() and approved_path != state.rules_path:
        approved_src = approved_path.read_text(encoding="utf-8")
        approved_rules = (
            [
                rule_summary(r)
                for r in parse(approved_src, parser=state.parser_default).rules
            ]
            if approved_src.strip()
            else []
        )
        files.append(
            RuleFileOut(
                name=approved_path.name,
                path=str(approved_path),
                readonly=False,
                source=approved_src,
                rules=approved_rules,
            )
        )
    return RulesListResponse(files=files)


@router.post("/validate", response_model=RuleValidateResponse)
def validate_rules(body: RuleValidateRequest) -> RuleValidateResponse:
    """Parse and statically validate EDL rule source with the selected parser.

    Notes
    -----
    Pre: `body.parser` is ``"handwritten"`` or ``"antlr"``.
    Post: on syntax error returns ``valid=False``, ``ast=None``, and the error
    with exact 1-based ``line`` and ``col``; on parse success returns the
    serialized AST and any static validation errors (``col=None``).
    """
    try:
        program = parse(body.source, parser=body.parser)
    except DSLSyntaxError as exc:
        return RuleValidateResponse(
            valid=False,
            parser=body.parser,
            errors=[
                RuleErrorOut(
                    line=exc.line,
                    col=exc.col,
                    message=_syntax_message(exc),
                    rule=None,
                )
            ],
            ast=None,
        )

    errors = validate(program)
    return RuleValidateResponse(
        valid=len(errors) == 0,
        parser=body.parser,
        errors=[
            RuleErrorOut(
                line=err.line,
                col=None,
                message=err.message,
                rule=err.rule,
            )
            for err in errors
        ],
        ast=ast_to_dict(program),
    )


@router.post("/generate")
def generate_rule(body: RuleGenerateRequest) -> None:
    """Stub for AI rule generation (implemented in M11).

    Raises
    ------
    HTTPException
        Always raises 501.
    """
    del body
    raise HTTPException(status_code=501, detail="Not implemented until M11")


@router.post("/generations/{gen_id}/approve")
def approve_generation(gen_id: str) -> None:
    """Stub for approving a generated rule (implemented in M11).

    Raises
    ------
    HTTPException
        Always raises 501.
    """
    del gen_id
    raise HTTPException(status_code=501, detail="Not implemented until M11")
