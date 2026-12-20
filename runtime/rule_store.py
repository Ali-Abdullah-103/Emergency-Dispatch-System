"""Audit trail and human approval of generated rules (spec §7.3, §8).

Every `GenerationReport` is stored in the `rule_generations` table, whether or
not its gates passed. A human may approve a `ready` generation: the gates are
run again against the rules in force *now*, the rule is appended to
`approved_generated.edl` (never to `dispatch_rules.edl`), the engine reloads
both files, the row becomes `approved` and a `rule_approved` event is
published. Approvals are serialised by a process-wide lock.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from agent.rule_generator import GenerationReport, SuiteRunner, verify_candidate
from dsl.db import connect
from dsl.engine import DispatchEngine, RuleSetInvalid, load_rule_program
from dsl.lexer import DSLSyntaxError

_APPROVE_LOCK = threading.Lock()


class GenerationNotFound(LookupError):
    """No generation with this id exists."""


class ApprovalConflict(RuntimeError):
    """The generation cannot be approved (failed gates, already approved, or
    no longer valid against the rules in force)."""


@dataclass(frozen=True)
class StoredGeneration:
    """One row of the audit trail.

    AF: generation `generation_id` for `policy` produced `candidate`, now in
        state `status`; `report` is the stored GenerationReport as a dict.
    RI: status in {"failed", "ready", "approved"}.
    """

    generation_id: int
    policy: str
    candidate: str
    status: str
    report: dict[str, Any]
    created_at: str


@dataclass(frozen=True)
class ApprovedRule:
    """Result of approving a generation.

    AF: rule `rule_name` of generation `generation_id` was appended to `path`;
        the engine now holds `rules_loaded` rules.
    """

    generation_id: int
    rule_name: str
    path: Path
    rules_loaded: int


def save_generation(db_path: str, report: GenerationReport) -> GenerationReport:
    """Store `report` in the audit trail.

    Returns
    -------
    GenerationReport
        `report` with its new `generation_id`.

    Notes
    -----
    Pre: `report.generation_id is None`; the database was created by init_db.
    Post: one new row whose status is `report.status` and whose report_json
    equals the returned report's `to_dict()`.
    """
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "INSERT INTO rule_generations (policy, candidate, report_json, status) "
            "VALUES (?, ?, '{}', ?)",
            (report.policy, report.candidate, report.status),
        )
        gen_id = cur.lastrowid
        assert gen_id is not None
        saved = replace(report, generation_id=int(gen_id))
        conn.execute(
            "UPDATE rule_generations SET report_json = ? WHERE id = ?",
            (json.dumps(saved.to_dict()), gen_id),
        )
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    return saved


def get_generation(db_path: str, generation_id: int) -> StoredGeneration | None:
    """Return the audit-trail row `generation_id`, or None if there is none.

    Notes
    -----
    Pre: none. Post: the database is unchanged.
    """
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT id, policy, candidate, status, report_json, created_at "
            "FROM rule_generations WHERE id = ?",
            (generation_id,),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return StoredGeneration(
        generation_id=int(row["id"]),
        policy=str(row["policy"]),
        candidate=str(row["candidate"]),
        status=str(row["status"]),
        report=json.loads(row["report_json"]),
        created_at=str(row["created_at"]),
    )


def _set_status(db_path: str, report: GenerationReport) -> None:
    conn = connect(db_path)
    try:
        conn.execute(
            "UPDATE rule_generations SET status = ?, report_json = ? WHERE id = ?",
            (report.status, json.dumps(report.to_dict()), report.generation_id),
        )
    finally:
        conn.close()


def _append(path: Path, report: GenerationReport) -> None:
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    policy = " ".join(report.policy.split())
    block = (
        f"# generation {report.generation_id} (approved): {policy}\n"
        f"{report.candidate.strip()}\n"
    )
    separator = (
        ""
        if not old or old.endswith("\n\n")
        else ("\n" if old.endswith("\n") else "\n\n")
    )
    path.write_text(old + separator + block, encoding="utf-8")


def approve_generation(
    db_path: str,
    generation_id: int,
    *,
    engine: DispatchEngine,
    base_rules_path: Path,
    approved_path: Path,
    parser: str = "handwritten",
    suite_runner: SuiteRunner | None = None,
) -> ApprovedRule:
    """Approve a generated rule: append it, reload the engine, record it.

    Parameters
    ----------
    db_path : str
        Database holding the audit trail.
    generation_id : int
        Row to approve.
    engine : DispatchEngine
        Engine to reload; its bus receives the ``rule_approved`` event.
    base_rules_path : Path
        The hand-written rule file (read, never written).
    approved_path : Path
        File approved rules are appended to (created if missing).
    parser : str
        Parser used to reload the rule files.
    suite_runner : SuiteRunner, optional
        Gate 4 check for the re-run (default: regression scenarios).

    Returns
    -------
    ApprovedRule

    Raises
    ------
    GenerationNotFound
        If no generation has this id.
    ApprovalConflict
        If the generation is already approved, did not pass every gate, or
        no longer passes them against the rules in force.

    Notes
    -----
    Pre: the database was created by init_db; `engine` was loaded from
    `base_rules_path` and `approved_path`.
    Post (success): `approved_path` ends with the candidate; `base_rules_path`
    is unchanged; `engine.program` holds both files' rules; the row is
    `approved`; one ``rule_approved`` event was published.
    Post (error): files, engine and row are unchanged.
    """
    with _APPROVE_LOCK:
        stored = get_generation(db_path, generation_id)
        if stored is None:
            raise GenerationNotFound(f"no rule generation {generation_id}")
        if stored.status == "approved":
            raise ApprovalConflict(f"generation {generation_id} is already approved")
        if stored.status != "ready":
            raise ApprovalConflict(
                f"generation {generation_id} did not pass all four gates and cannot be approved"
            )
        report = GenerationReport.from_dict(stored.report)

        gates, name = verify_candidate(
            report.candidate,
            _plain(report.trigger_incident),
            _plain(report.non_trigger_incident),
            engine.program,
            suite_runner=suite_runner,
        )
        failed = [g for g in gates if g.status == "failed"]
        if failed or name is None:
            reasons = "; ".join(f"gate {g.gate} ({g.name}): {g.detail}" for g in failed)
            raise ApprovalConflict(
                f"generation {generation_id} no longer passes: {reasons}"
            )

        old_text = (
            approved_path.read_text(encoding="utf-8")
            if approved_path.exists()
            else None
        )
        _append(approved_path, report)
        try:
            engine.reload_program(
                load_rule_program([base_rules_path, approved_path], parser=parser)
            )
        except (RuleSetInvalid, DSLSyntaxError) as exc:
            if old_text is None:
                approved_path.unlink()
            else:
                approved_path.write_text(old_text, encoding="utf-8")
            raise ApprovalConflict(f"approved rules failed to load: {exc}") from exc

        approved = replace(report, approved=True)
        _set_status(db_path, approved)
        rules_loaded = len(engine.program.rules)
        engine.bus.publish(
            "rule_approved",
            generation_id=generation_id,
            rule=name,
            file=approved_path.name,
            rules_loaded=rules_loaded,
        )
        return ApprovedRule(generation_id, name, approved_path, rules_loaded)


def _plain(value: object) -> dict[str, object] | None:
    if value is None:
        return None
    assert hasattr(value, "items")
    return dict(value.items())
