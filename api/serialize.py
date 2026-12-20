"""Pure serialization helpers from domain ADTs and AST nodes to API schemas."""

from __future__ import annotations

from agent.extractor import ExtractionResult
from agent.incident import Incident
from api.schemas import (
    AssignmentOut,
    BedReleaseOut,
    DispatchPlanOut,
    DispatchResultOut,
    EvidenceOut,
    HospitalOut,
    HospitalReservationOut,
    IncidentHospitalOut,
    IncidentOut,
    IncidentRecordOut,
    PendingRequestOut,
    PlanRequestOut,
    RaceConflictOut,
    RaceReportOut,
    ReleaseResultOut,
    RuleSummaryOut,
    ServedRequestOut,
    ShortfallOut,
    UnitOut,
)
from dsl.ast_nodes import (
    And,
    Compare,
    Dispatch,
    Field,
    Literal,
    Matches,
    Not,
    Or,
    Program,
    ResourceRequest,
    Route,
    Rule,
)
from dsl.executor import BedRelease, DispatchResult, ReleaseResult
from runtime.pending import PendingRequest, ServedRequest
from runtime.queries import HospitalStatus, IncidentRecord, UnitDetails
from runtime.race_lab import RaceReport


def incident_to_schema(incident: Incident) -> IncidentOut:
    """Convert an `Incident` ADT to its API output schema.

    Notes
    -----
    Pre: `incident` satisfies its rep invariant.
    Post: every field matches `incident` verbatim.
    """
    return IncidentOut(
        type=incident.type,
        description=incident.description,
        lat=incident.lat,
        lon=incident.lon,
        location_name=incident.location_name,
        injured=incident.injured,
        floors=incident.floors,
        building=incident.building,
        condition=incident.condition,
        severity=incident.severity,
        armed=incident.armed,
        hazmat=incident.hazmat,
        trapped=incident.trapped,
    )


def extraction_evidence_to_schema(result: ExtractionResult) -> list[EvidenceOut]:
    """Convert extraction evidence spans into API schema objects.

    Notes
    -----
    Pre: none. Post: preserves order of `result.evidence`.
    """
    return [
        EvidenceOut(
            field=ev.field,
            value=ev.value,
            start=ev.start,
            end=ev.end,
            text=ev.text,
        )
        for ev in result.evidence
    ]


def pending_to_schema(req: PendingRequest) -> PendingRequestOut:
    """Convert a `PendingRequest` ADT into its API schema.

    Notes
    -----
    Pre: none. Post: preserves all queue fields.
    """
    return PendingRequestOut(
        id=req.id,
        incident_id=req.incident_id,
        kind=req.kind,
        capability=req.capability,
        count_remaining=req.count_remaining,
        lat=req.lat,
        lon=req.lon,
        max_radius_km=req.max_radius_km,
        created_at=req.created_at,
    )


def served_to_schema(req: ServedRequest) -> ServedRequestOut:
    """Convert a `ServedRequest` ADT into its API schema.

    Notes
    -----
    Pre: none. Post: preserves all served-request fields.
    """
    return ServedRequestOut(
        request_id=req.request_id,
        incident_id=req.incident_id,
        resource_id=req.resource_id,
        kind=req.kind,
        capability=req.capability,
        distance_km=req.distance_km,
        remaining=req.remaining,
    )


def dispatch_result_to_schema(result: DispatchResult) -> DispatchResultOut:
    """Convert a `DispatchResult` ADT into its API schema.

    Notes
    -----
    Pre: `result` satisfies its rep invariant.
    Post: preserves plan, assignments, hospital booking, shortfalls, queue
    entries, escalation flag, and notifications.
    """
    plan = result.plan
    plan_out = DispatchPlanOut(
        fired_rules=list(plan.fired_rules),
        requests=[
            PlanRequestOut(kind=kind, capability=cap, count=count)
            for (kind, cap), count in plan.requests.items()
        ],
        radius_km=plan.radius_km,
        fallback_km=plan.fallback_km,
        route_needed=plan.route_needed,
        hospital_unit=plan.hospital_unit,
        notify=list(plan.notify),
    )
    hosp_out: HospitalReservationOut | None = None
    if result.hospital is not None:
        hosp_out = HospitalReservationOut(
            id=str(result.hospital["id"]),
            name=str(result.hospital["name"]),
            distance_km=float(str(result.hospital["distance_km"])),
            unit=str(result.hospital["unit"]),
        )
    return DispatchResultOut(
        incident_id=result.incident_id,
        plan=plan_out,
        assignments=[
            AssignmentOut(
                resource_id=a.resource_id,
                kind=a.kind,
                capability=a.capability,
                station=a.station,
                distance_km=a.distance_km,
            )
            for a in result.assignments
        ],
        hospital=hosp_out,
        shortfalls=[
            ShortfallOut(
                kind=s.kind,
                capability=s.capability,
                requested=s.requested,
                assigned=s.assigned,
                missing=s.missing,
                text=str(s),
            )
            for s in result.shortfalls
        ],
        hospital_shortfall=result.hospital_shortfall,
        queued=[pending_to_schema(q) for q in result.queued],
        escalated=result.escalated,
        notifications=list(result.notifications),
    )


def release_result_to_schema(result: ReleaseResult) -> ReleaseResultOut:
    """Convert a `ReleaseResult` ADT into its API schema.

    Notes
    -----
    Pre: `result` satisfies its rep invariant.
    Post: preserves released unit ids, served requests, and cancelled requests.
    """
    return ReleaseResultOut(
        incident_id=result.incident_id,
        released=list(result.released),
        served=[served_to_schema(s) for s in result.served],
        cancelled=[pending_to_schema(c) for c in result.cancelled],
    )


def bed_release_to_schema(bed: BedRelease) -> BedReleaseOut:
    """Convert a `BedRelease` ADT into its API schema.

    Notes
    -----
    Pre: none. Post: preserves incident id, hospital id, and unit.
    """
    return BedReleaseOut(
        incident_id=bed.incident_id,
        hospital_id=bed.hospital_id,
        unit=bed.unit,
    )


def unit_to_schema(unit: UnitDetails) -> UnitOut:
    """Convert a `UnitDetails` query row into its API schema.

    Notes
    -----
    Pre: none. Post: capabilities are returned as a list without commas.
    """
    return UnitOut(
        id=unit.id,
        kind=unit.kind,
        capabilities=list(unit.capabilities),
        station=unit.station,
        lat=unit.lat,
        lon=unit.lon,
        status=unit.status,
        incident_id=unit.incident_id,
    )


def hospital_to_schema(hospital: HospitalStatus) -> HospitalOut:
    """Convert a `HospitalStatus` query row into its API schema.

    Notes
    -----
    Pre: none. Post: units are returned as a list without commas.
    """
    return HospitalOut(
        id=hospital.id,
        name=hospital.name,
        units=list(hospital.units),
        lat=hospital.lat,
        lon=hospital.lon,
        beds_available=hospital.beds_available,
    )


def incident_record_to_schema(record: IncidentRecord) -> IncidentRecordOut:
    """Convert an `IncidentRecord` query row into its API schema.

    Notes
    -----
    Pre: none. Post: copies payload into a plain dict for JSON output.
    """
    hosp_out: IncidentHospitalOut | None = None
    if record.hospital is not None:
        hosp_out = IncidentHospitalOut(
            hospital_id=record.hospital.hospital_id,
            unit=record.hospital.unit,
            discharged=record.hospital.discharged,
        )
    return IncidentRecordOut(
        id=record.id,
        payload=dict(record.payload),
        created_at=record.created_at,
        assigned_units=list(record.assigned_units),
        hospital=hosp_out,
    )


def race_report_to_schema(report: RaceReport) -> RaceReportOut:
    """Convert a `RaceReport` ADT into its API schema.

    Notes
    -----
    Pre: `report` satisfies its rep invariant.
    Post: preserves counts, conflicts, elapsed time, and errors.
    """
    return RaceReportOut(
        threads=report.threads,
        incidents=report.incidents,
        fleet_size=report.fleet_size,
        executor=report.executor,
        model=report.model,
        seed=report.seed,
        double_assignments=report.double_assignments,
        db_double_assignments=report.db_double_assignments,
        conflicts=[
            RaceConflictOut(unit=unit, incident_a=a, incident_b=b)
            for unit, a, b in report.conflicts
        ],
        shortfalls=report.shortfalls,
        elapsed_ms=report.elapsed_ms,
        errors=list(report.errors),
    )


def rule_summary(rule: Rule) -> RuleSummaryOut:
    """Build a compact summary schema for a parsed EDL rule.

    Notes
    -----
    Pre: none. Post: reflects top-level clauses of `rule` without mutation.
    """
    return RuleSummaryOut(
        name=rule.name,
        priority=rule.priority,
        line=rule.line,
        has_dispatch=rule.dispatch is not None,
        within_km=rule.within_km,
        fallback_km=rule.fallback_km,
        route_unit=rule.route.unit if rule.route is not None else None,
        has_route=rule.route is not None,
        notify=list(rule.notify),
    )


def ast_to_dict(node: object) -> dict[str, object]:
    """Convert any EDL AST node recursively into a JSON-serializable dict.

    Notes
    -----
    Pre: `node` is an AST node from `dsl.ast_nodes`.
    Post: every dict includes a `"type"` key naming the node class; comparing
    the dicts produced by two parsers checks full AST equality including lines.
    """
    if isinstance(node, Program):
        return {
            "type": "Program",
            "rules": [ast_to_dict(r) for r in node.rules],
        }
    if isinstance(node, Rule):
        return {
            "type": "Rule",
            "name": node.name,
            "priority": node.priority,
            "line": node.line,
            "condition": ast_to_dict(node.condition),
            "dispatch": ast_to_dict(node.dispatch) if node.dispatch else None,
            "within_km": node.within_km,
            "route": ast_to_dict(node.route) if node.route else None,
            "fallback_km": node.fallback_km,
            "notify": list(node.notify),
        }
    if isinstance(node, Dispatch):
        return {
            "type": "Dispatch",
            "requests": [ast_to_dict(r) for r in node.requests],
        }
    if isinstance(node, ResourceRequest):
        return {
            "type": "ResourceRequest",
            "count": node.count,
            "kind": node.kind,
            "capability": node.capability,
        }
    if isinstance(node, Route):
        return {"type": "Route", "unit": node.unit}
    if isinstance(node, (And, Or)):
        return {
            "type": type(node).__name__,
            "left": ast_to_dict(node.left),
            "right": ast_to_dict(node.right),
        }
    if isinstance(node, Not):
        return {"type": "Not", "operand": ast_to_dict(node.operand)}
    if isinstance(node, Compare):
        return {
            "type": "Compare",
            "op": node.op,
            "left": ast_to_dict(node.left),
            "right": ast_to_dict(node.right),
        }
    if isinstance(node, Matches):
        return {
            "type": "Matches",
            "target": ast_to_dict(node.target),
            "pattern": node.pattern,
        }
    if isinstance(node, Field):
        return {"type": "Field", "path": list(node.path), "line": node.line}
    if isinstance(node, Literal):
        return {"type": "Literal", "value": node.value}
    raise TypeError(f"unsupported AST node {type(node).__name__}")
