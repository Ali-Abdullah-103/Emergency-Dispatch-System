"""Tests for the Emergency Dispatch DSL: syntax, specs, semantics, safety."""

import os
import sqlite3
import threading
from pathlib import Path

import pytest

from dsl.lexer import tokenize, DSLSyntaxError
from dsl.parser import parse
from dsl.validator import validate
from dsl.interpreter import plan_for, eval_expr
from dsl.ast_nodes import And, Compare, Field, Literal, Matches, Not
from dsl import db as dsl_db
from dsl.db import init_db, connect
from dsl.engine import DispatchEngine, RuleSetInvalid
from dsl.executor import release_incident

RULES = Path(__file__).resolve().parent.parent / "rules" / "dispatch_rules.edl"
BLUE_AREA = {"lat": 33.7050, "lon": 73.0600}


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "test.db")
    init_db(path)
    return path


@pytest.fixture
def engine(db):
    return DispatchEngine.from_file(RULES, db)


@pytest.fixture(autouse=True)
def _close_connections(monkeypatch):
    """Close every connection a test opens with connect() once the test ends.

    Added in M4: several tests below open connections and never close them
    (ResourceWarning: unclosed database). The test bodies stay unchanged.
    """
    opened = []

    def tracked_connect(path):
        conn = dsl_db.connect(path)
        opened.append(conn)
        return conn

    monkeypatch.setitem(globals(), "connect", tracked_connect)
    yield
    for conn in opened:
        conn.close()


# ---------------- lexer ----------------


def test_lexer_tracks_positions_and_kinds():
    toks = tokenize('WHEN incident.floors > 10.5 # comment\n"x"')
    kinds = [(t.kind, t.value) for t in toks]
    assert kinds[:6] == [
        ("KEYWORD", "WHEN"),
        ("IDENT", "incident"),
        ("PUNCT", "."),
        ("IDENT", "floors"),
        ("OP", ">"),
        ("NUMBER", 10.5),
    ]
    assert toks[6].kind == "STRING" and toks[6].line == 2


def test_lexer_rejects_bad_character():
    with pytest.raises(DSLSyntaxError, match="unexpected character '@'"):
        tokenize("RULE a @")


def test_lexer_recognises_matches_keyword():
    toks = tokenize('incident.description MATCHES "gas|fuel"')
    assert [(t.kind, t.value) for t in toks[-3:-1]] == [
        ("KEYWORD", "MATCHES"),
        ("STRING", "gas|fuel"),
    ]


# ---------------- parser / AST ----------------


def test_parse_builds_expected_ast():
    prog = parse("""RULE r PRIORITY 5:
        WHEN incident.type == "fire" AND NOT incident.armed
        DISPATCH 2 fire_truck WITH "ladder"
        WITHIN 10 km
    END""")
    rule = prog.rules[0]
    assert rule.priority == 5
    assert rule.condition == And(
        Compare("==", Field(("incident", "type"), 2), Literal("fire")),
        Not(Field(("incident", "armed"), 2)),
    )
    req = rule.dispatch.requests[0]
    assert (req.count, req.kind, req.capability) == (2, "fire_truck", "ladder")
    assert rule.within_km == 10.0


def test_operator_precedence_and_binds_tighter_than_or():
    prog = parse(
        'RULE r: WHEN incident.hazmat OR incident.armed AND incident.trapped NOTIFY "x" END'
    )
    cond = prog.rules[0].condition
    assert type(cond).__name__ == "Or" and type(cond.right).__name__ == "And"


def test_parse_matches_builds_node_and_binds_like_a_comparison():
    prog = parse(
        'RULE r: WHEN incident.trapped OR incident.description MATCHES "gas|fuel" '
        'AND incident.type == "other" NOTIFY "x" END'
    )
    cond = prog.rules[0].condition
    assert type(cond).__name__ == "Or"
    assert cond.right.left == Matches(Field(("incident", "description"), 1), "gas|fuel")
    assert str(cond.right.left) == 'incident.description MATCHES "gas|fuel"'


def test_clauses_in_any_order():
    prog = parse(
        "RULE r: WHEN incident.trapped ROUTE TO hospital WITHIN 5 km "
        "DISPATCH 1 fire_truck END"
    )
    assert prog.rules[0].route is not None and prog.rules[0].within_km == 5.0


@pytest.mark.parametrize(
    "src, msg",
    [
        ('RULE r: WHEN incident.type == "fire" DISPATCH 2 fire_truck', "expected END"),
        ('RULE r WHEN incident.trapped NOTIFY "x" END', "expected ':'"),
        ("RULE r: WHEN incident.trapped DISPATCH 1.5 ambulance END", "whole number"),
        (
            "RULE r: WHEN incident.trapped WITHIN 5 km WITHIN 6 km DISPATCH 1 fire_truck END",
            "duplicate WITHIN",
        ),
        ('RULE r: WHEN incident.type == "fire NOTIFY "x" END', "unterminated string"),
        (
            'RULE r: WHEN incident.description MATCHES incident.type NOTIFY "x" END',
            "regex pattern string",
        ),
    ],
)
def test_syntax_errors_are_reported_with_location(src, msg):
    with pytest.raises(DSLSyntaxError, match=msg) as e:
        parse(src)
    assert "line" in str(e.value)


# ---------------- validator (specs) ----------------


def test_full_rule_file_is_valid_and_has_at_least_10_rules():
    prog = parse(RULES.read_text())
    assert validate(prog) == []
    assert len(prog.rules) >= 10


@pytest.mark.parametrize(
    "src, msg",
    [
        (
            "RULE r: WHEN incident.trapped DISPATCH 1 helicopter END",
            "unknown resource kind",
        ),
        (
            'RULE r: WHEN incident.trapped DISPATCH 1 ambulance WITH "ladder" END',
            "no capability 'ladder'",
        ),
        ('RULE r: WHEN incident.floors == "ten" NOTIFY "x" END', "type mismatch"),
        (
            'RULE r: WHEN incident.colour == "red" NOTIFY "x" END',
            "unknown incident field",
        ),
        (
            'RULE r: WHEN incident.type > "fire" NOTIFY "x" END',
            "operator '>' is not valid",
        ),
        ("RULE r: WHEN incident.trapped END", "no action"),
        ("RULE r: WHEN incident.trapped DISPATCH 50 ambulance END", "must be 1..10"),
        (
            "RULE r: WHEN incident.trapped DISPATCH 1 fire_truck WITHIN 20 km FALLBACK RADIUS 10 km END",
            "must be larger than WITHIN",
        ),
        (
            'RULE r: WHEN incident.trapped ROUTE TO hospital WITH unit "dental" END',
            "unknown hospital unit",
        ),
        (
            'RULE r: WHEN incident.floors MATCHES "10" NOTIFY "x" END',
            "MATCHES needs a string field",
        ),
        (
            'RULE r: WHEN incident.description MATCHES "(unclosed" NOTIFY "x" END',
            "invalid regular expression",
        ),
        (
            'RULE r: WHEN incident.description MATCHES "'
            + "a" * 201
            + '" NOTIFY "x" END',
            "longer than 200",
        ),
        (
            'RULE r: WHEN incident.trapped NOTIFY "a" END RULE r: WHEN incident.armed NOTIFY "b" END',
            "duplicate rule name",
        ),
    ],
)
def test_validator_rejects_bad_rules(src, msg):
    errors = validate(parse(src))
    assert any(msg in e.message for e in errors), errors


def test_engine_refuses_invalid_rule_set(db):
    with pytest.raises(RuleSetInvalid):
        DispatchEngine("RULE r: WHEN incident.trapped DISPATCH 1 tank END", db)


# ---------------- interpreter (semantics) ----------------


def test_missing_field_never_matches():
    expr = Compare(">", Field(("incident", "injured")), Literal(0))
    assert eval_expr(expr, {"type": "fire"}) is False


@pytest.mark.parametrize(
    "incident, expected_rules",
    [
        (
            {"type": "fire", "building": "residential", "injured": 0},
            ["fire_residential"],
        ),
        (
            {"type": "fire", "floors": 20, "injured": 2},
            ["burn_victims", "fire_highrise"],
        ),
        ({"type": "medical", "condition": "cardiac"}, ["cardiac_arrest"]),
        (
            {"type": "medical", "severity": "low", "condition": "sprain"},
            ["minor_medical"],
        ),
        ({"type": "accident", "injured": 4}, ["accident_major"]),
        ({"type": "accident", "injured": 1}, ["accident_minor"]),
        (
            {"type": "accident", "injured": 1, "trapped": True},
            ["trapped_persons", "accident_minor"],
        ),
        ({"type": "crime", "armed": True}, ["armed_crime"]),
        ({"type": "crime", "armed": False}, ["unarmed_crime"]),
        ({"type": "chemical"}, ["hazmat_spill"]),
        ({"type": "accident", "injured": 15}, ["mass_casualty", "accident_major"]),
        (
            {
                "type": "other",
                "description": "Caller reports a GAS leak in the basement",
            },
            ["hazmat_spill"],
        ),
    ],
)
def test_each_rule_fires_for_its_scenario(incident, expected_rules):
    prog = parse(RULES.read_text())
    assert plan_for(prog, incident).fired_rules == tuple(expected_rules)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Gas leak in the basement", True),  # plain match
        ("TOXIC SPILL on the highway", True),  # case-insensitive
        ("fuel is leaking everywhere", True),  # 'leak' inside 'leaking' still matches
        ("fuel tank is full", False),  # keyword present but no leak/spill after it
        ("smoke from the kitchen", False),  # no match
        (None, False),  # missing data never matches
        (42, False),  # non-string never matches
    ],
)
def test_matches_regex_semantics(text, expected):
    expr = Matches(
        Field(("incident", "description")),
        "(gas|chemical|toxic|fuel).{0,15}(leak|spill)",
    )
    incident = {} if text is None else {"description": text}
    assert eval_expr(expr, incident) is expected


def test_overlapping_rules_take_max_not_sum():
    prog = parse(RULES.read_text())
    plan = plan_for(prog, {"type": "accident", "injured": 15})
    # mass_casualty asks 4 ALS, accident_major asks 2 ALS -> 4, not 6
    assert plan.requests[("ambulance", "ALS")] == 4
    assert plan.radius_km == 12.0 and plan.fallback_km == 40.0
    assert plan.hospital_unit == "trauma"


def test_specialised_route_beats_generic():
    prog = parse(RULES.read_text())
    plan = plan_for(prog, {"type": "fire", "floors": 20, "injured": 3})
    assert plan.route_needed and plan.hospital_unit == "burns"


# ---------------- executor (database) ----------------


def test_dispatch_assigns_nearest_matching_units(engine, db):
    res = engine.handle({"type": "medical", "condition": "cardiac", **BLUE_AREA})
    assert [a.resource_id for a in res.assignments] == ["AMB-03"]  # nearest ALS
    assert res.hospital["name"] == "PIMS Islamabad"
    conn = connect(db)
    row = conn.execute(
        "SELECT status, incident_id FROM resources WHERE id='AMB-03'"
    ).fetchone()
    assert (row["status"], row["incident_id"]) == ("assigned", res.incident_id)


def test_regex_rule_dispatches_hazmat_truck_from_free_text(engine):
    res = engine.handle(
        {
            "type": "other",
            "description": "Strong smell of chemical spill near the depot",
            **BLUE_AREA,
        }
    )
    assert res.plan.fired_rules == ("hazmat_spill",)
    assert any(
        a.kind == "fire_truck" and a.capability == "hazmat" for a in res.assignments
    )


def test_assigned_unit_is_not_reused_and_release_frees_it(engine, db):
    first = engine.handle({"type": "medical", "condition": "cardiac", **BLUE_AREA})
    second = engine.handle({"type": "medical", "condition": "cardiac", **BLUE_AREA})
    assert first.assignments[0].resource_id != second.assignments[0].resource_id
    release_incident(db, first.incident_id)
    third = engine.handle({"type": "medical", "condition": "cardiac", **BLUE_AREA})
    assert third.assignments[0].resource_id == first.assignments[0].resource_id


def test_fallback_radius_and_shortfall_escalation(engine):
    # 5 ALS ambulances exist; ask for many via repeated mass-casualty calls
    results = [
        engine.handle({"type": "accident", "injured": 12, **BLUE_AREA})
        for _ in range(3)
    ]
    assert any(r.escalated for r in results)
    last = results[-1]
    assert last.shortfalls and any(
        n.startswith("supervisor") for n in last.notifications
    )


def test_database_rejects_second_active_assignment(db):
    conn = connect(db)
    conn.execute("INSERT INTO incidents (id, payload) VALUES ('A','{}'), ('B','{}')")
    conn.execute(
        "INSERT INTO assignments (incident_id, resource_id, distance_km) VALUES ('A','AMB-01',1)"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO assignments (incident_id, resource_id, distance_km) VALUES ('B','AMB-01',1)"
        )


def test_conditional_update_detects_lost_race(db):
    """Dispatcher A reads AMB-01 as available, B takes it first: A's update must change 0 rows."""
    a, b = connect(db), connect(db)
    seen = a.execute("SELECT status FROM resources WHERE id='AMB-01'").fetchone()[
        "status"
    ]
    assert seen == "available"
    b.execute(
        "UPDATE resources SET status='assigned', incident_id='B' "
        "WHERE id='AMB-01' AND status='available'"
    )
    cur = a.execute(
        "UPDATE resources SET status='assigned', incident_id='A' "
        "WHERE id='AMB-01' AND status='available'"
    )
    assert cur.rowcount == 0
    assert (
        a.execute("SELECT incident_id FROM resources WHERE id='AMB-01'").fetchone()[0]
        == "B"
    )


def test_concurrent_dispatch_never_double_assigns(engine, db):
    """40 simultaneous incidents compete for 31 units; check no unit is shared."""
    incidents = [{"type": "accident", "injured": 4, **BLUE_AREA} for _ in range(20)] + [
        {"type": "crime", "armed": True, **BLUE_AREA} for _ in range(20)
    ]
    results, errors = [], []
    barrier = threading.Barrier(len(incidents))

    def worker(inc):
        try:
            barrier.wait()  # release all threads at once
            results.append(engine.handle(inc))
        except Exception as e:  # pragma: no cover
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in incidents]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert len(results) == 40
    all_ids = [a.resource_id for r in results for a in r.assignments]
    assert len(all_ids) == len(set(all_ids)), "a resource was assigned twice"

    conn = connect(db)
    dupes = conn.execute(
        "SELECT resource_id, COUNT(*) c FROM assignments "
        "WHERE released=0 GROUP BY resource_id HAVING c > 1"
    ).fetchall()
    assert dupes == []
    assigned = conn.execute(
        "SELECT COUNT(*) FROM resources WHERE status='assigned'"
    ).fetchone()[0]
    assert assigned == len(all_ids)
