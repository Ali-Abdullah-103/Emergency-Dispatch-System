"""Read-only fleet, hospital, incident, and pending-queue endpoints (spec §10)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from agent.gazetteer import all_places
from api.deps import AppState, get_state
from api.schemas import (
    HospitalOut,
    IncidentRecordOut,
    PendingRequestOut,
    PlaceOut,
    UnitOut,
)
from api.serialize import (
    hospital_to_schema,
    incident_record_to_schema,
    pending_to_schema,
    unit_to_schema,
)
from runtime.queries import fleet_details, hospitals, incidents, pending

router = APIRouter(prefix="/api", tags=["state"])


@router.get("/fleet", response_model=list[UnitOut])
def get_fleet(state: AppState = Depends(get_state)) -> list[UnitOut]:
    """Return all fleet units in seed order with coordinates and status.

    Notes
    -----
    Pre: database initialized. Post: database unchanged; connection closed.
    """
    return [unit_to_schema(u) for u in fleet_details(state.db_path)]


@router.get("/hospitals", response_model=list[HospitalOut])
def get_hospitals(state: AppState = Depends(get_state)) -> list[HospitalOut]:
    """Return all hospitals in seed order with current free-bed counts.

    Notes
    -----
    Pre: database initialized. Post: database unchanged; connection closed.
    """
    return [hospital_to_schema(h) for h in hospitals(state.db_path)]


@router.get("/incidents", response_model=list[IncidentRecordOut])
def get_incidents(state: AppState = Depends(get_state)) -> list[IncidentRecordOut]:
    """Return all dispatched incidents with active units and hospital booking.

    Notes
    -----
    Pre: database initialized. Post: database unchanged; connection closed.
    """
    return [incident_record_to_schema(inc) for inc in incidents(state.db_path)]


@router.get("/pending", response_model=list[PendingRequestOut])
def get_pending(state: AppState = Depends(get_state)) -> list[PendingRequestOut]:
    """Return waiting unit requests in FCFS order (oldest first).

    Notes
    -----
    Pre: database initialized. Post: database unchanged; connection closed.
    """
    return [pending_to_schema(req) for req in pending(state.db_path)]


@router.get("/places", response_model=list[PlaceOut])
def get_places() -> list[PlaceOut]:
    """Return all distinct gazetteer places (sectors and named landmarks).

    Notes
    -----
    Pre: none. Post: returns a fresh sorted list; no database access.
    """
    return [
        PlaceOut(name=p.name, lat=p.lat, lon=p.lon)
        for p in sorted(all_places(), key=lambda place: place.name)
    ]
