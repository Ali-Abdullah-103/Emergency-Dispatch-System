"""Rule inspection, validation, and the AI rule assistant endpoints (spec §10, §7.3)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from api.deps import AppState, get_state
from api.schemas import (
    ApproveRuleResponse,
    GateResultOut,
    GenerationReportOut,
    RuleErrorOut,
    RuleFileOut,
    RuleGenerateRequest,
    RulesListResponse,
    RuleValidateRequest,
    RuleValidateResponse,
)
from api.serialize import ast_to_dict, rule_summary
from dsl.engine import load_rule_program
from dsl.lexer import DSLSyntaxError
from dsl.parser import parse
from dsl.validator import validate
from runtime.rule_store import (
    ApprovalConflict,
    GenerationNotFound,
    approve_generation,
    save_generation,
)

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
    approved_path = state.approved_rules_path
    if approved_path.exists() and approved_path != state.rules_path:
        approved_src = approved_path.read_text(encoding="utf-8")
        approved_rules = [
            rule_summary(r)
            for r in load_rule_program(
                [approved_path], parser=state.parser_default
            ).rules
        ]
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


@router.post("/generate", response_model=GenerationReportOut)
def generate_rule(
    body: RuleGenerateRequest, state: AppState = Depends(get_state)
) -> GenerationReportOut:
    """Generate a candidate rule from a plain-English policy and verify it.

    Raises
    ------
    HTTPException
        503 if no LLM provider is configured.

    Notes
    -----
    Pre: `body.policy` is non-blank (else 422).
    Post: the report, passing or not, is stored in the `rule_generations`
    audit trail (status ``ready`` iff all four gates passed); rules, files
    and engine are unchanged. Nothing is approved automatically.
    """
    generator = state.rule_generator
    if generator is None:
        raise HTTPException(
            status_code=503,
            detail="LLM features are disabled: no LLM provider is configured",
        )
    report = generator.generate(body.policy, state.engine.program)
    saved = save_generation(state.db_path, report)
    data = saved.to_dict()
    return GenerationReportOut(
        generation_id=int(data["generation_id"]),
        policy=saved.policy,
        candidate=saved.candidate,
        rule_name=saved.rule_name,
        trigger_incident=data["trigger_incident"],
        non_trigger_incident=data["non_trigger_incident"],
        gates=[GateResultOut(**g) for g in data["gates"]],
        attempts=saved.attempts,
        all_passed=saved.all_passed,
        approved=saved.approved,
        status=data["status"],
    )


@router.post("/generations/{gen_id}/approve", response_model=ApproveRuleResponse)
def approve_rule(
    gen_id: int, state: AppState = Depends(get_state)
) -> ApproveRuleResponse:
    """Approve a generated rule: append it to the approved file and reload.

    Raises
    ------
    HTTPException
        404 for an unknown generation; 409 if it is already approved, did not
        pass all four gates, or no longer passes them against the rules in
        force.

    Notes
    -----
    Pre: none.
    Post (200): the rule is appended to the approved rules file (the
    hand-written rule file is never written), the engine dispatches with it,
    the generation is ``approved`` and ``rule_approved`` was published.
    Post (error): nothing changed.
    """
    try:
        result = approve_generation(
            state.db_path,
            gen_id,
            engine=state.engine,
            base_rules_path=state.rules_path,
            approved_path=state.approved_rules_path,
            parser=state.parser_default,
        )
    except GenerationNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ApprovalConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ApproveRuleResponse(
        generation_id=result.generation_id,
        rule_name=result.rule_name,
        file=result.path.name,
        rules_loaded=result.rules_loaded,
    )
