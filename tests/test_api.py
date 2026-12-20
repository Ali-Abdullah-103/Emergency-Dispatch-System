"""Tests for the FastAPI backend and WebSocket events (api/, spec §10, §6.9).

Partitions
----------
extract       : §1.1 sentence (complete, incident returned, evidence spans) ·
                missing location · missing type · blank text (422) ·
                text > 1000 chars (422) · extractor='llm' (503) · unknown
                extractor (422)
dispatch      : valid §1.1 incident (assignments, hospital, notify) · shortfall
                queues pending request · invalid type (422) · negative injured
                (422) · missing required field (422) · invalid lat (422) ·
                floors < 1 (422) · blank description (422)
release       : frees units and serves pending queue FCFS · repeat release
                (nothing freed) · unknown incident id (404)
discharge     : returns reserved bed · repeat discharge (discharged=False) ·
                no-route incident (discharged=False) · unknown id (404)
read views    : GET /api/fleet (seed order, coords, assigned status) ·
                GET /api/hospitals (beds decrease on dispatch, increase on
                discharge) · GET /api/incidents (payload, assigned units,
                hospital record) · GET /api/pending (empty, FCFS order) ·
                GET /api/places (gazetteer entries incl. Blue Area & G-9)
rules         : GET /api/rules (source + rule summaries) · POST /api/rules/validate
                valid with handwritten & antlr (identical ASTs) · syntax error
                (exact line & col, both parsers) · operator at end of input
                (BUG-007, error not 500) · validator error (col=None,
                rule set) · unknown parser (422)
rule assistant: every app uses a temporary approved-rules file, so rules approved
                locally in rules/approved_generated.edl never change results ·
                generate without LLM (503) · blank policy (422) · generate with
                fake LLM (200, report persisted, status ready) · approve passing
                report (200, rule appended to the approved file only, engine
                reloaded so /api/dispatch fires it, GET /api/rules lists it,
                rule_approved event, health rules_loaded=13) · approve again
                (409) · approve failed report (409) · approve unknown id (404)
race          : safe default run (0 conflicts) · unsafe small run (valid report)
                · invalid bounds / executor / model (422)
health & docs : GET /api/health (llm_enabled=False, rules_loaded=12) ·
                GET /docs & /openapi.json · CORS header for localhost:5173
dev reset     : disabled when EDL_DEV!=1 (404) · enabled when EDL_DEV=1 (re-seeds)
websocket     : /ws/events receives unit_assigned after dispatch · clean close
concurrency   : 8 concurrent HTTP POST /api/dispatch requests never double-assign
                a unit
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from dsl.db import HOSPITALS, RESOURCES
from runtime.events import EventBus
from tests.test_agent import SPEC_SENTENCE

RULES = Path(__file__).resolve().parent.parent / "rules" / "dispatch_rules.edl"

BLUE_FIRE: dict[str, Any] = {
    "type": "fire",
    "description": SPEC_SENTENCE,
    "lat": 33.7100,
    "lon": 73.0550,
    "location_name": "Blue Area",
    "injured": 2,
    "floors": 14,
    "trapped": True,
}

CARDIAC: dict[str, Any] = {
    "type": "medical",
    "description": "Heart attack in Blue Area",
    "lat": 33.7100,
    "lon": 73.0550,
    "location_name": "Blue Area",
    "condition": "cardiac",
}

MINOR_NO_BED: dict[str, Any] = {
    "type": "crime",
    "description": "Minor theft reported in F-6",
    "lat": 33.7294,
    "lon": 73.0750,
    "location_name": "F-6",
}


def make_client(
    tmp_path: Path, *, dev: bool = False, bus: EventBus | None = None
) -> tuple[TestClient, str, EventBus]:
    db_path = str(tmp_path / "api.db")
    event_bus = bus or EventBus()
    app = create_app(
        db_path=db_path,
        rules_path=str(RULES),
        approved_rules_path=str(tmp_path / "approved_generated.edl"),
        bus=event_bus,
        dev=dev,
    )
    return TestClient(app), db_path, event_bus


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    c, _, _ = make_client(tmp_path)
    return c


# ---------------------------------------------------------------- health / docs / CORS


def test_health(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["llm_enabled"] is False
    assert body["parser_default"] == "handwritten"
    assert body["rules_loaded"] == 12


def test_openapi_docs_and_cors(client: TestClient) -> None:
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "text/html" in docs.headers["content-type"]

    spec = client.get("/openapi.json")
    assert spec.status_code == 200
    paths = spec.json()["paths"]
    for expected in (
        "/api/extract",
        "/api/dispatch",
        "/api/incidents/{incident_id}/release",
        "/api/incidents/{incident_id}/discharge",
        "/api/fleet",
        "/api/hospitals",
        "/api/incidents",
        "/api/pending",
        "/api/places",
        "/api/rules",
        "/api/rules/validate",
        "/api/rules/generate",
        "/api/rules/generations/{gen_id}/approve",
        "/api/race/run",
        "/api/health",
    ):
        assert expected in paths

    preflight = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.headers.get("access-control-allow-origin") == (
        "http://localhost:5173"
    )


# ---------------------------------------------------------------- /api/extract


def test_extract_spec_sentence(client: TestClient) -> None:
    resp = client.post("/api/extract", json={"text": SPEC_SENTENCE})
    assert resp.status_code == 200
    body = resp.json()
    assert body["source"] == "rules"
    assert body["missing"] == []
    assert body["fields"]["type"] == "fire"
    assert body["fields"]["floors"] == 14
    assert body["fields"]["injured"] == 2
    assert body["fields"]["trapped"] is True
    assert body["fields"]["location_name"] == "Blue Area"
    assert body["evidence"]
    inc = body["incident"]
    assert inc is not None
    assert inc["type"] == "fire"
    assert inc["floors"] == 14
    assert inc["location_name"] == "Blue Area"
    assert inc["description"] == SPEC_SENTENCE


def test_extract_missing_fields(client: TestClient) -> None:
    r1 = client.post("/api/extract", json={"text": "Car crash, 3 people injured"})
    assert r1.status_code == 200
    assert r1.json()["missing"] == ["location"]
    assert r1.json()["incident"] is None

    r2 = client.post("/api/extract", json={"text": "Something happened in Blue Area"})
    assert r2.status_code == 200
    assert r2.json()["missing"] == ["type"]
    assert r2.json()["incident"] is None


@pytest.mark.parametrize("bad_text", ["", "   ", "x" * 1001])
def test_extract_invalid_text_returns_422(client: TestClient, bad_text: str) -> None:
    resp = client.post("/api/extract", json={"text": bad_text})
    assert resp.status_code == 422


def test_extract_llm_returns_503(client: TestClient) -> None:
    resp = client.post("/api/extract", json={"text": SPEC_SENTENCE, "extractor": "llm"})
    assert resp.status_code == 503
    assert "LLM" in resp.json()["detail"]


def test_extract_llm_enabled_when_configured(tmp_path: Path) -> None:
    from agent.llm.client import FakeLLMClient
    from agent.llm_extractor import LLMExtractor

    fake = FakeLLMClient(
        [
            {
                "fields": {
                    "type": "fire",
                    "floors": 14,
                    "injured": 2,
                    "trapped": True,
                    "location_name": "Blue Area",
                },
                "evidence": [
                    {"field": "type", "value": "fire", "text": "Fire"},
                    {"field": "floors", "value": 14, "text": "14th floor"},
                    {"field": "location", "value": "Blue Area", "text": "Blue Area"},
                    {"field": "injured", "value": 2, "text": "2 people injured"},
                    {"field": "trapped", "value": True, "text": "trapped"},
                ],
            }
        ]
    )
    app = create_app(
        db_path=str(tmp_path / "llm.db"),
        rules_path=str(RULES),
        approved_rules_path=str(tmp_path / "approved_generated.edl"),
        bus=EventBus(),
        llm_extractor=LLMExtractor(fake),
    )
    c = TestClient(app)

    health = c.get("/api/health").json()
    assert health["llm_enabled"] is True

    resp = c.post("/api/extract", json={"text": SPEC_SENTENCE, "extractor": "llm"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["source"] == "llm"
    assert body["fields"]["type"] == "fire"
    assert body["incident"]["location_name"] == "Blue Area"


def test_extract_unknown_extractor_returns_422(client: TestClient) -> None:
    resp = client.post(
        "/api/extract", json={"text": SPEC_SENTENCE, "extractor": "magic"}
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------- /api/dispatch


def test_dispatch_spec_example(client: TestClient) -> None:
    resp = client.post("/api/dispatch", json={"incident": BLUE_FIRE})
    assert resp.status_code == 200
    body = resp.json()
    assert body["incident_id"] == "INC-0001"
    assert body["plan"]["fired_rules"] == [
        "burn_victims",
        "trapped_persons",
        "fire_highrise",
    ]
    ids = [a["resource_id"] for a in body["assignments"]]
    assert ids == ["AMB-03", "FT-01", "FT-02", "FT-09", "POL-02"]
    assert body["hospital"]["id"] == "H-PIMS"
    assert body["hospital"]["unit"] == "burns"
    assert body["shortfalls"] == []
    assert body["queued"] == []
    assert any(n.startswith("fire_chief:") for n in body["notifications"])


def test_dispatch_queues_shortfall(client: TestClient) -> None:
    # Exhaust ALS ambulances near Blue Area / F-6 / E-11 / Saddar / Bahria
    for _ in range(5):
        r = client.post("/api/dispatch", json={"incident": CARDIAC})
        assert r.status_code == 200
    sixth = client.post("/api/dispatch", json={"incident": CARDIAC})
    assert sixth.status_code == 200
    body = sixth.json()
    assert len(body["shortfalls"]) == 1
    assert len(body["queued"]) == 1
    assert body["queued"][0]["incident_id"] == body["incident_id"]
    assert body["queued"][0]["kind"] == "ambulance"
    assert body["queued"][0]["capability"] == "ALS"


@pytest.mark.parametrize(
    "patch",
    [
        {"type": "alien_invasion"},
        {"injured": -1},
        {"floors": 0},
        {"lat": 999.0},
        {"lon": -181.0},
        {"description": "   "},
        {"condition": "sprain"},
        {"severity": "apocalyptic"},
        {"building": "spaceship"},
    ],
)
def test_dispatch_invalid_incident_returns_422(
    client: TestClient, patch: dict[str, Any]
) -> None:
    bad = {**BLUE_FIRE, **patch}
    resp = client.post("/api/dispatch", json={"incident": bad})
    assert resp.status_code == 422


def test_dispatch_missing_required_field_returns_422(client: TestClient) -> None:
    bad = dict(BLUE_FIRE)
    del bad["lat"]
    resp = client.post("/api/dispatch", json={"incident": bad})
    assert resp.status_code == 422


# ---------------------------------------------------------------- release / discharge


def test_release_frees_units_and_serves_pending_fcfs(client: TestClient) -> None:
    ids = [
        client.post("/api/dispatch", json={"incident": CARDIAC}).json()["incident_id"]
        for _ in range(6)
    ]
    pending_before = client.get("/api/pending").json()
    assert [p["incident_id"] for p in pending_before] == [ids[4], ids[5]]

    rel = client.post(f"/api/incidents/{ids[0]}/release")
    assert rel.status_code == 200
    body = rel.json()
    assert body["incident_id"] == ids[0]
    assert "AMB-03" in body["released"]
    assert len(body["served"]) == 1
    assert body["served"][0]["incident_id"] == ids[4]
    assert body["served"][0]["resource_id"] == "AMB-03"

    # Releasing again frees nothing
    rel2 = client.post(f"/api/incidents/{ids[0]}/release")
    assert rel2.status_code == 200
    assert rel2.json()["released"] == []


def test_release_unknown_incident_returns_404(client: TestClient) -> None:
    resp = client.post("/api/incidents/INC-9999/release")
    assert resp.status_code == 404


def test_discharge_returns_bed_and_handles_repeat(client: TestClient) -> None:
    inc_id = client.post("/api/dispatch", json={"incident": BLUE_FIRE}).json()[
        "incident_id"
    ]
    hospitals_before = {
        h["id"]: h["beds_available"] for h in client.get("/api/hospitals").json()
    }

    dis = client.post(f"/api/incidents/{inc_id}/discharge")
    assert dis.status_code == 200
    assert dis.json()["discharged"] is True
    assert dis.json()["bed"]["hospital_id"] == "H-PIMS"
    assert dis.json()["bed"]["unit"] == "burns"

    hospitals_after = {
        h["id"]: h["beds_available"] for h in client.get("/api/hospitals").json()
    }
    assert hospitals_after["H-PIMS"] == hospitals_before["H-PIMS"] + 1

    repeat = client.post(f"/api/incidents/{inc_id}/discharge")
    assert repeat.status_code == 200
    assert repeat.json()["discharged"] is False
    assert repeat.json()["bed"] is None


def test_discharge_no_route_incident_returns_false(client: TestClient) -> None:
    inc_id = client.post("/api/dispatch", json={"incident": MINOR_NO_BED}).json()[
        "incident_id"
    ]
    dis = client.post(f"/api/incidents/{inc_id}/discharge")
    assert dis.status_code == 200
    assert dis.json()["discharged"] is False
    assert dis.json()["bed"] is None


def test_discharge_unknown_incident_returns_404(client: TestClient) -> None:
    resp = client.post("/api/incidents/INC-9999/discharge")
    assert resp.status_code == 404


# ---------------------------------------------------------------- GET read views


def test_read_views_fleet_hospitals_incidents_pending(client: TestClient) -> None:
    fleet0 = client.get("/api/fleet").json()
    assert len(fleet0) == len(RESOURCES)
    assert fleet0[0]["id"] == "AMB-01"
    assert "lat" in fleet0[0] and "lon" in fleet0[0]
    assert fleet0[0]["status"] == "available"

    hosp0 = client.get("/api/hospitals").json()
    assert len(hosp0) == len(HOSPITALS)
    pims_before = next(h["beds_available"] for h in hosp0 if h["id"] == "H-PIMS")

    assert client.get("/api/incidents").json() == []
    assert client.get("/api/pending").json() == []

    dispatched = client.post("/api/dispatch", json={"incident": BLUE_FIRE}).json()
    inc_id = dispatched["incident_id"]

    fleet1 = {u["id"]: u for u in client.get("/api/fleet").json()}
    assert fleet1["AMB-03"]["status"] == "assigned"
    assert fleet1["AMB-03"]["incident_id"] == inc_id

    hosp1 = {h["id"]: h for h in client.get("/api/hospitals").json()}
    assert hosp1["H-PIMS"]["beds_available"] == pims_before - 1

    incidents = client.get("/api/incidents").json()
    assert len(incidents) == 1
    assert incidents[0]["id"] == inc_id
    assert "AMB-03" in incidents[0]["assigned_units"]
    assert incidents[0]["hospital"]["hospital_id"] == "H-PIMS"
    assert incidents[0]["hospital"]["discharged"] is False


def test_get_places_returns_gazetteer_entries(client: TestClient) -> None:
    resp = client.get("/api/places")
    assert resp.status_code == 200
    places = {p["name"]: p for p in resp.json()}
    assert "Blue Area" in places
    assert "G-9" in places
    assert places["Blue Area"]["lat"] == pytest.approx(33.7100)
    assert places["Blue Area"]["lon"] == pytest.approx(73.0550)


# ---------------------------------------------------------------- /api/rules


def test_get_rules(client: TestClient) -> None:
    resp = client.get("/api/rules")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["files"]) >= 1
    main_file = body["files"][0]
    assert main_file["name"] == "dispatch_rules.edl"
    assert main_file["readonly"] is True
    assert "RULE burn_victims" in main_file["source"]
    assert len(main_file["rules"]) == 12


def test_validate_identical_asts_between_parsers(client: TestClient) -> None:
    source = client.get("/api/rules").json()["files"][0]["source"]
    hw = client.post(
        "/api/rules/validate", json={"source": source, "parser": "handwritten"}
    )
    an = client.post("/api/rules/validate", json={"source": source, "parser": "antlr"})
    assert hw.status_code == 200 and an.status_code == 200
    hw_body, an_body = hw.json(), an.json()
    assert hw_body["valid"] is True and hw_body["errors"] == []
    assert an_body["valid"] is True and an_body["errors"] == []
    assert hw_body["ast"] == an_body["ast"]
    assert hw_body["ast"]["type"] == "Program"
    assert len(hw_body["ast"]["rules"]) == 12


@pytest.mark.parametrize("parser", ["handwritten", "antlr"])
def test_validate_syntax_error_line_and_col(client: TestClient, parser: str) -> None:
    bad = 'RULE broken\n  WHEN incident.type == "fire"\n  NOTIFY "chief"\nEND\n'
    resp = client.post("/api/rules/validate", json={"source": bad, "parser": parser})
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is False
    assert body["ast"] is None
    assert len(body["errors"]) == 1
    err = body["errors"][0]
    assert err["line"] == 2
    assert err["col"] == 3
    assert err["rule"] is None
    assert err["message"]


@pytest.mark.parametrize("parser", ["handwritten", "antlr"])
def test_validate_operator_at_end_of_input_is_an_error_not_a_500(
    client: TestClient, parser: str
) -> None:
    # BUG-007: typing "... >" in the Rules lab returned HTTP 500 (handwritten).
    bad = "RULE r: WHEN incident.injured >"
    resp = client.post("/api/rules/validate", json={"source": bad, "parser": parser})
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is False
    assert (body["errors"][0]["line"], body["errors"][0]["col"]) == (1, 32)


def test_validate_semantic_error(client: TestClient) -> None:
    bad = (
        "RULE bad_cap:\n"
        '  WHEN incident.type == "fire"\n'
        '  DISPATCH 1 ambulance WITH "wings"\n'
        "END\n"
    )
    resp = client.post("/api/rules/validate", json={"source": bad})
    assert resp.status_code == 200
    body = resp.json()
    assert body["valid"] is False
    assert body["ast"] is not None
    assert len(body["errors"]) >= 1
    assert body["errors"][0]["rule"] == "bad_cap"
    assert body["errors"][0]["col"] is None
    assert body["errors"][0]["line"] == 1


def test_validate_unknown_parser_returns_422(client: TestClient) -> None:
    resp = client.post(
        "/api/rules/validate", json={"source": "", "parser": "recursive_magic"}
    )
    assert resp.status_code == 422


GEN_RULE = """RULE commercial_fire PRIORITY 65:
  WHEN incident.type == "fire" AND incident.building == "commercial"
       AND incident.floors >= 3
  DISPATCH 1 fire_truck WITH "ladder"
  WITHIN 15 km
  NOTIFY "fire_chief"
END
"""

GEN_RESPONSE: dict[str, object] = {
    "rule": GEN_RULE,
    "trigger_incident": {"type": "fire", "building": "commercial", "floors": 5},
    "non_trigger_incident": {"type": "fire", "building": "residential", "floors": 5},
}


def make_assistant_client(
    tmp_path: Path, responses: list[dict[str, object]], bus: EventBus | None = None
) -> tuple[TestClient, Path]:
    from agent.llm.client import FakeLLMClient

    approved = tmp_path / "approved_generated.edl"
    app = create_app(
        db_path=str(tmp_path / "assistant.db"),
        rules_path=str(RULES),
        approved_rules_path=str(approved),
        bus=bus or EventBus(),
        llm_client=FakeLLMClient(responses),
    )
    return TestClient(app), approved


def test_rules_generate_without_llm_returns_503(client: TestClient) -> None:
    resp = client.post("/api/rules/generate", json={"policy": "Send 2 trucks for fire"})
    assert resp.status_code == 503
    assert "LLM" in resp.json()["detail"]


def test_rules_approve_unknown_id_returns_404(client: TestClient) -> None:
    resp = client.post("/api/rules/generations/1/approve")
    assert resp.status_code == 404


def test_rules_generate_blank_policy_returns_422(tmp_path: Path) -> None:
    c, _ = make_assistant_client(tmp_path, [GEN_RESPONSE])
    assert c.post("/api/rules/generate", json={"policy": "   "}).status_code == 422


def test_rules_generate_and_approve_flow(tmp_path: Path) -> None:
    bus = EventBus()
    c, approved = make_assistant_client(tmp_path, [GEN_RESPONSE], bus=bus)
    rules_before = RULES.read_bytes()
    assert c.get("/api/health").json()["llm_enabled"] is True

    gen = c.post(
        "/api/rules/generate", json={"policy": "Ladder truck for tall shops on fire"}
    )
    assert gen.status_code == 200
    body = gen.json()
    assert body["status"] == "ready"
    assert body["all_passed"] is True
    assert body["approved"] is False
    assert body["attempts"] == 1
    assert body["rule_name"] == "commercial_fire"
    assert [g["name"] for g in body["gates"]] == [
        "parse",
        "validate",
        "trigger",
        "suite",
    ]
    assert all(g["status"] == "passed" for g in body["gates"])
    gen_id = body["generation_id"]
    assert isinstance(gen_id, int)

    with bus.subscribe() as sub:
        ok = c.post(f"/api/rules/generations/{gen_id}/approve")
        kinds = [e.kind for e in sub.drain()]
    assert ok.status_code == 200
    assert ok.json()["rule_name"] == "commercial_fire"
    assert ok.json()["rules_loaded"] == 13
    assert "rule_approved" in kinds

    assert RULES.read_bytes() == rules_before
    assert "RULE commercial_fire" in approved.read_text(encoding="utf-8")
    assert c.get("/api/health").json()["rules_loaded"] == 13

    files = c.get("/api/rules").json()["files"]
    assert [f["name"] for f in files] == [
        "dispatch_rules.edl",
        "approved_generated.edl",
    ]
    assert [r["name"] for r in files[1]["rules"]] == ["commercial_fire"]

    incident = {
        "type": "fire",
        "description": "Fire in a 5-storey office plaza",
        "lat": 33.7100,
        "lon": 73.0550,
        "location_name": "Blue Area",
        "building": "commercial",
        "floors": 5,
    }
    dispatched = c.post("/api/dispatch", json={"incident": incident})
    assert dispatched.status_code == 200
    assert "commercial_fire" in dispatched.json()["plan"]["fired_rules"]

    again = c.post(f"/api/rules/generations/{gen_id}/approve")
    assert again.status_code == 409


def test_rules_approve_failed_report_returns_409(tmp_path: Path) -> None:
    clash = dict(
        GEN_RESPONSE, rule=GEN_RULE.replace("commercial_fire", "fire_highrise")
    )
    c, approved = make_assistant_client(tmp_path, [clash, clash, clash])
    body = c.post("/api/rules/generate", json={"policy": "Ladder trucks"}).json()
    assert body["status"] == "failed"
    assert body["all_passed"] is False
    assert body["attempts"] == 3
    resp = c.post(f"/api/rules/generations/{body['generation_id']}/approve")
    assert resp.status_code == 409
    assert not approved.exists() or "RULE" not in approved.read_text(encoding="utf-8")


# ---------------------------------------------------------------- /api/race/run


def test_race_run_safe_and_unsafe(client: TestClient) -> None:
    safe = client.post(
        "/api/race/run",
        json={
            "threads": 4,
            "incidents": 12,
            "fleet_size": 8,
            "executor": "safe",
            "model": "shared_memory",
            "seed": 1,
        },
    )
    assert safe.status_code == 200
    body = safe.json()
    assert body["double_assignments"] == 0
    assert body["db_double_assignments"] == 0
    assert body["conflicts"] == []
    assert body["errors"] == []

    unsafe = client.post(
        "/api/race/run",
        json={
            "threads": 4,
            "incidents": 12,
            "fleet_size": 6,
            "executor": "unsafe",
            "model": "message_passing",
            "seed": 1,
        },
    )
    assert unsafe.status_code == 200
    assert unsafe.json()["executor"] == "unsafe"
    assert unsafe.json()["model"] == "message_passing"


@pytest.mark.parametrize(
    "payload",
    [
        {"threads": 0},
        {"threads": 65},
        {"incidents": 0},
        {"incidents": 1001},
        {"fleet_size": 0},
        {"fleet_size": 201},
        {"executor": "turbo"},
        {"model": "actors"},
    ],
)
def test_race_run_invalid_params_return_422(
    client: TestClient, payload: dict[str, Any]
) -> None:
    resp = client.post("/api/race/run", json=payload)
    assert resp.status_code == 422


# ---------------------------------------------------------------- /api/dev/reset


def test_dev_reset_disabled_by_default(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path, dev=False)
    resp = client.post("/api/dev/reset")
    assert resp.status_code == 404


def test_dev_reset_enabled_when_dev_flag_set(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path, dev=True)
    client.post("/api/dispatch", json={"incident": BLUE_FIRE})
    assert len(client.get("/api/incidents").json()) == 1

    reset = client.post("/api/dev/reset")
    assert reset.status_code == 200
    assert reset.json()["status"] == "reset"
    assert reset.json()["units"] == len(RESOURCES)
    assert client.get("/api/incidents").json() == []
    assert all(u["status"] == "available" for u in client.get("/api/fleet").json())


def test_dev_reset_reads_env_var(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EDL_DEV", "1")
    app = create_app(
        db_path=str(tmp_path / "env.db"),
        rules_path=str(RULES),
        approved_rules_path=str(tmp_path / "approved_generated.edl"),
    )
    client = TestClient(app)
    assert client.post("/api/dev/reset").status_code == 200


# ---------------------------------------------------------------- WS /ws/events


def test_websocket_receives_unit_assigned_after_dispatch(tmp_path: Path) -> None:
    client, _, bus = make_client(tmp_path)
    with client.websocket_connect("/ws/events") as ws:
        resp = client.post("/api/dispatch", json={"incident": BLUE_FIRE})
        assert resp.status_code == 200
        seen: list[dict[str, Any]] = []
        for _ in range(10):
            msg = ws.receive_json()
            seen.append(msg)
            if msg["kind"] == "unit_assigned":
                break
        assert any(
            m["kind"] == "unit_assigned"
            and m["data"]["incident_id"] == "INC-0001"
            and m["data"]["unit"] == "AMB-03"
            for m in seen
        )
    assert bus.subscriber_count() == 0


# ---------------------------------------------------------------- Concurrency


def test_concurrent_dispatches_never_double_assign(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path)

    def send_one(_: int) -> dict[str, Any]:
        resp = client.post("/api/dispatch", json={"incident": CARDIAC})
        assert resp.status_code == 200
        return cast(dict[str, Any], resp.json())

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(send_one, range(8)))

    claimed: list[str] = [a["resource_id"] for r in results for a in r["assignments"]]
    # No unit may be assigned to more than one concurrent incident
    assert len(claimed) == len(set(claimed))
    # 4 ALS ambulances are within cardiac_arrest's fallback radius of Blue Area
    # (AMB-12 at Bahria Town is beyond it)
    assert len(claimed) == 4
    # The remaining 4 incidents must have queued requests
    assert sum(len(r["queued"]) for r in results) == 4
