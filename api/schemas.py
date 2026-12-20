"""Pydantic schemas mirroring the domain ADTs (spec §9, §10)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from agent.incident import MAX_DESCRIPTION, Incident
from agent.rule_generator import MAX_POLICY
from runtime.race_lab import DEFAULTS, MAX_FLEET, MAX_INCIDENTS, MAX_THREADS


class EvidenceOut(BaseModel):
    """One highlighted span from the operator text."""

    field: str
    value: object
    start: int
    end: int
    text: str


class IncidentBase(BaseModel):
    """Fields of an Incident ADT, validated through Incident.from_mapping()."""

    model_config = ConfigDict(extra="forbid")

    type: str
    description: str
    lat: float
    lon: float
    location_name: str
    injured: int = 0
    floors: int | None = None
    building: str | None = None
    condition: str | None = None
    severity: str | None = None
    armed: bool = False
    hazmat: bool = False
    trapped: bool = False

    def to_incident(self) -> Incident:
        """Convert to a validated Incident ADT.

        Raises
        ------
        ValueError
            If the payload breaks Incident's rep invariant.

        Notes
        -----
        Pre: none. Post: returned Incident satisfies its rep invariant.
        """
        return Incident.from_mapping(self.model_dump())


class IncidentIn(IncidentBase):
    """Incident payload accepted by POST /api/dispatch."""


class IncidentOut(IncidentBase):
    """Serialized Incident ADT returned by the API."""


class ExtractRequest(BaseModel):
    """Request body for POST /api/extract."""

    text: str = Field(..., max_length=MAX_DESCRIPTION)
    extractor: Literal["rules", "llm"] = "rules"

    @field_validator("text")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must be non-blank")
        return value


class ExtractResponse(BaseModel):
    """Response body for POST /api/extract (ExtractionResult + optional Incident)."""

    fields: dict[str, object]
    missing: list[str]
    evidence: list[EvidenceOut]
    source: str
    incident: IncidentOut | None = None


class DispatchRequest(BaseModel):
    """Request body for POST /api/dispatch."""

    incident: IncidentIn


class PlanRequestOut(BaseModel):
    """One aggregated unit request inside a DispatchPlan."""

    kind: str
    capability: str | None = None
    count: int


class DispatchPlanOut(BaseModel):
    """Serialized DispatchPlan ADT."""

    fired_rules: list[str]
    requests: list[PlanRequestOut]
    radius_km: float
    fallback_km: float | None = None
    route_needed: bool
    hospital_unit: str | None = None
    notify: list[str]


class AssignmentOut(BaseModel):
    """One unit assigned to an incident."""

    resource_id: str
    kind: str
    capability: str | None = None
    station: str
    distance_km: float


class HospitalReservationOut(BaseModel):
    """Hospital bed reserved for a dispatched incident."""

    id: str
    name: str
    distance_km: float
    unit: str


class ShortfallOut(BaseModel):
    """An under-filled unit request."""

    kind: str
    capability: str | None = None
    requested: int
    assigned: int
    missing: int
    text: str


class PendingRequestOut(BaseModel):
    """One entry of the FCFS pending queue."""

    id: int
    incident_id: str
    kind: str
    capability: str | None = None
    count_remaining: int
    lat: float
    lon: float
    max_radius_km: float
    created_at: str


class ServedRequestOut(BaseModel):
    """One freed unit handed to a pending request during release."""

    request_id: int
    incident_id: str
    resource_id: str
    kind: str
    capability: str | None = None
    distance_km: float
    remaining: int


class DispatchResultOut(BaseModel):
    """Serialized DispatchResult ADT."""

    incident_id: str
    plan: DispatchPlanOut
    assignments: list[AssignmentOut]
    hospital: HospitalReservationOut | None = None
    shortfalls: list[ShortfallOut]
    hospital_shortfall: str | None = None
    queued: list[PendingRequestOut]
    escalated: bool
    notifications: list[str]


class ReleaseResultOut(BaseModel):
    """Response body for POST /api/incidents/{incident_id}/release."""

    incident_id: str
    released: list[str]
    served: list[ServedRequestOut]
    cancelled: list[PendingRequestOut]


class BedReleaseOut(BaseModel):
    """Details of a returned hospital bed."""

    incident_id: str
    hospital_id: str
    unit: str


class DischargeResultOut(BaseModel):
    """Response body for POST /api/incidents/{incident_id}/discharge."""

    incident_id: str
    discharged: bool
    bed: BedReleaseOut | None = None


class UnitOut(BaseModel):
    """One fleet unit with coordinates and live assignment status."""

    id: str
    kind: str
    capabilities: list[str]
    station: str
    lat: float
    lon: float
    status: str
    incident_id: str | None = None


class HospitalOut(BaseModel):
    """One hospital with specialist units and free-bed count."""

    id: str
    name: str
    units: list[str]
    lat: float
    lon: float
    beds_available: int


class PlaceOut(BaseModel):
    """One known gazetteer location (sector or named place)."""

    name: str
    lat: float
    lon: float


class IncidentHospitalOut(BaseModel):
    """Hospital booking status for a stored incident."""

    hospital_id: str
    unit: str
    discharged: bool


class IncidentRecordOut(BaseModel):
    """Stored incident returned by GET /api/incidents."""

    id: str
    payload: dict[str, object]
    created_at: str
    assigned_units: list[str]
    hospital: IncidentHospitalOut | None = None


class RuleSummaryOut(BaseModel):
    """Compact summary of one parsed EDL rule."""

    name: str
    priority: int | float
    line: int
    has_dispatch: bool
    within_km: float | None = None
    fallback_km: float | None = None
    route_unit: str | None = None
    has_route: bool
    notify: list[str]


class RuleFileOut(BaseModel):
    """One EDL rule file with its source text and parsed rule summaries."""

    name: str
    path: str
    readonly: bool
    source: str
    rules: list[RuleSummaryOut]


class RulesListResponse(BaseModel):
    """Response body for GET /api/rules."""

    files: list[RuleFileOut]


class RuleValidateRequest(BaseModel):
    """Request body for POST /api/rules/validate."""

    source: str
    parser: Literal["handwritten", "antlr"] = "handwritten"


class RuleErrorOut(BaseModel):
    """One syntax or static-validation error."""

    line: int
    col: int | None = None
    message: str
    rule: str | None = None


class RuleValidateResponse(BaseModel):
    """Response body for POST /api/rules/validate."""

    valid: bool
    parser: Literal["handwritten", "antlr"]
    errors: list[RuleErrorOut]
    ast: dict[str, object] | None = None


class RuleGenerateRequest(BaseModel):
    """Request body for POST /api/rules/generate."""

    policy: str = Field(min_length=1, max_length=MAX_POLICY)

    @field_validator("policy")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("policy must be non-blank")
        return value


class GateResultOut(BaseModel):
    """One verification gate of a rule generation."""

    gate: int
    name: Literal["parse", "validate", "trigger", "suite"]
    status: Literal["passed", "failed", "skipped"]
    detail: str


class GenerationReportOut(BaseModel):
    """Serialized GenerationReport ADT (spec §9) with its audit-trail id."""

    generation_id: int
    policy: str
    candidate: str
    rule_name: str | None = None
    trigger_incident: dict[str, object] | None = None
    non_trigger_incident: dict[str, object] | None = None
    gates: list[GateResultOut]
    attempts: int
    all_passed: bool
    approved: bool
    status: Literal["failed", "ready", "approved"]


class ApproveRuleResponse(BaseModel):
    """Response body for POST /api/rules/generations/{id}/approve."""

    generation_id: int
    rule_name: str
    file: str
    rules_loaded: int


class RaceRunRequest(BaseModel):
    """Request body for POST /api/race/run."""

    threads: int = Field(default=int(str(DEFAULTS["threads"])), ge=1, le=MAX_THREADS)
    incidents: int = Field(
        default=int(str(DEFAULTS["incidents"])), ge=1, le=MAX_INCIDENTS
    )
    fleet_size: int = Field(
        default=int(str(DEFAULTS["fleet_size"])), ge=1, le=MAX_FLEET
    )
    executor: Literal["safe", "unsafe"] = "safe"
    model: Literal["shared_memory", "message_passing"] = "shared_memory"
    seed: int = 0


class RaceConflictOut(BaseModel):
    """One double-claim conflict detected in the race lab."""

    unit: str
    incident_a: str
    incident_b: str


class RaceReportOut(BaseModel):
    """Serialized RaceReport ADT."""

    threads: int
    incidents: int
    fleet_size: int
    executor: str
    model: str
    seed: int
    double_assignments: int
    db_double_assignments: int
    conflicts: list[RaceConflictOut]
    shortfalls: int
    elapsed_ms: float
    errors: list[str]


class HealthResponse(BaseModel):
    """Response body for GET /api/health."""

    status: Literal["ok"] = "ok"
    llm_enabled: bool
    parser_default: str
    rules_loaded: int


class DevResetResponse(BaseModel):
    """Response body for POST /api/dev/reset."""

    status: Literal["reset"] = "reset"
    units: int
    hospitals: int
