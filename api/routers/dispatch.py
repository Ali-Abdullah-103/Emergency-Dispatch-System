"""Extraction, dispatch, release, and discharge endpoints (spec §10)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from agent.incident import Incident
from api.deps import AppState, get_state
from api.schemas import (
    DischargeResultOut,
    DispatchRequest,
    DispatchResultOut,
    ExtractRequest,
    ExtractResponse,
    IncidentOut,
    ReleaseResultOut,
)
from api.serialize import (
    bed_release_to_schema,
    dispatch_result_to_schema,
    extraction_evidence_to_schema,
    incident_to_schema,
    release_result_to_schema,
)
from dsl.executor import UnknownIncident
from runtime.queries import incident_exists

router = APIRouter(prefix="/api", tags=["dispatch"])


@router.post("/extract", response_model=ExtractResponse)
def extract_incident(
    body: ExtractRequest, state: AppState = Depends(get_state)
) -> ExtractResponse:
    """Extract structured incident fields and evidence spans from operator text.

    Raises
    ------
    HTTPException
        503 when ``extractor == "llm"`` (LLM features are not configured yet);
        422 if the text breaks extractor preconditions.

    Notes
    -----
    Pre: body.text is non-blank and at most 1000 characters.
    Post: database is unchanged; ``incident`` is populated iff no required
    field is missing and the merged facts satisfy `Incident`'s rep invariant.
    """
    if body.extractor == "llm":
        if state.llm_extractor is None:
            raise HTTPException(
                status_code=503,
                detail="LLM features not configured",
            )
        active_extractor = state.llm_extractor
    else:
        active_extractor = state.extractor
    try:
        extraction = active_extractor.extract(body.text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    incident_out: IncidentOut | None = None
    if not extraction.missing:
        incident = Incident.from_mapping(
            {**extraction.fields, "description": body.text}
        )
        incident_out = incident_to_schema(incident)

    return ExtractResponse(
        fields=dict(extraction.fields),
        missing=list(extraction.missing),
        evidence=extraction_evidence_to_schema(extraction),
        source=extraction.source,
        incident=incident_out,
    )


@router.post("/dispatch", response_model=DispatchResultOut)
def dispatch_incident(
    body: DispatchRequest, state: AppState = Depends(get_state)
) -> DispatchResultOut:
    """Validate an incident and dispatch resources transactionally.

    Raises
    ------
    HTTPException
        422 if the incident violates `Incident`'s rep invariant.

    Notes
    -----
    Pre: body.incident provides all required Incident fields.
    Post: executed in FastAPI's threadpool using a dedicated DB connection
    inside `dsl.executor.dispatch`, preserving race-free guarantees; events
    are published only after commit.
    """
    try:
        incident = body.incident.to_incident()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result = state.engine.handle(incident.as_facts())
    return dispatch_result_to_schema(result)


@router.post("/incidents/{incident_id}/release", response_model=ReleaseResultOut)
def release_incident_units(
    incident_id: str, state: AppState = Depends(get_state)
) -> ReleaseResultOut:
    """Release an incident's units and serve pending requests FCFS.

    Raises
    ------
    HTTPException
        404 if no incident has ``incident_id``.

    Notes
    -----
    Pre: none.
    Post: in one transaction, cancels the incident's pending requests, frees
    its units, and serves waiting requests oldest first; opens and closes its
    own DB connection.
    """
    try:
        result = state.engine.release(incident_id)
    except UnknownIncident as exc:
        raise HTTPException(
            status_code=404, detail=f"unknown incident {incident_id!r}"
        ) from exc
    return release_result_to_schema(result)


@router.post("/incidents/{incident_id}/discharge", response_model=DischargeResultOut)
def discharge_incident_patient(
    incident_id: str, state: AppState = Depends(get_state)
) -> DischargeResultOut:
    """Return the hospital bed reserved for an incident, if still held.

    Raises
    ------
    HTTPException
        404 if no incident has ``incident_id``.

    Notes
    -----
    Pre: none.
    Post: if the incident holds an active bed, marks it discharged and
    increments the hospital's free beds; otherwise leaves state unchanged.
    """
    if not incident_exists(state.db_path, incident_id):
        raise HTTPException(status_code=404, detail=f"unknown incident {incident_id!r}")
    bed = state.engine.discharge(incident_id)
    if bed is None:
        return DischargeResultOut(incident_id=incident_id, discharged=False, bed=None)
    return DischargeResultOut(
        incident_id=incident_id,
        discharged=True,
        bed=bed_release_to_schema(bed),
    )
