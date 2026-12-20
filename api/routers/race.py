"""Concurrency race-lab endpoint (spec §6.8, §10)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.schemas import RaceReportOut, RaceRunRequest
from api.serialize import race_report_to_schema
from runtime.race_lab import run as run_race_lab

router = APIRouter(prefix="/api/race", tags=["race"])


@router.post("/run", response_model=RaceReportOut)
def run_race(body: RaceRunRequest) -> RaceReportOut:
    """Run one safe or unsafe concurrency experiment on a temporary database.

    Raises
    ------
    HTTPException
        422 if any parameter violates `runtime.race_lab.run` bounds.

    Notes
    -----
    Pre: parameters within `race_lab` limits (enforced by Pydantic).
    Post: the main application database is untouched; the temporary database
    created for the experiment is deleted before returning.
    """
    try:
        report = run_race_lab(
            threads=body.threads,
            incidents=body.incidents,
            fleet_size=body.fleet_size,
            executor=body.executor,
            model=body.model,
            seed=body.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return race_report_to_schema(report)
