"""Database layer: schema, seed data and connection helper (SQLite).

The schema itself carries the last line of defence against double
assignment: a partial UNIQUE index allows at most one *active*
assignment per resource, whatever the application code does.
"""

import math
import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS resources (
    id           TEXT PRIMARY KEY,
    kind         TEXT NOT NULL CHECK (kind IN ('ambulance','fire_truck','police_unit')),
    capabilities TEXT NOT NULL,            -- stored as ',ALS,' for exact matching
    station      TEXT NOT NULL,
    lat          REAL NOT NULL,
    lon          REAL NOT NULL,
    status       TEXT NOT NULL DEFAULT 'available'
                 CHECK (status IN ('available','assigned','out_of_service')),
    incident_id  TEXT
);
CREATE TABLE IF NOT EXISTS hospitals (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    units          TEXT NOT NULL,          -- ',cardiac,burns,'
    lat            REAL NOT NULL,
    lon            REAL NOT NULL,
    beds_available INTEGER NOT NULL CHECK (beds_available >= 0)
);
CREATE TABLE IF NOT EXISTS incidents (
    id         TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS assignments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id TEXT NOT NULL REFERENCES incidents(id),
    resource_id TEXT NOT NULL REFERENCES resources(id),
    distance_km REAL NOT NULL,
    released    INTEGER NOT NULL DEFAULT 0,
    assigned_at TEXT NOT NULL DEFAULT (datetime('now'))
);
-- at most ONE active assignment per resource (database-level guarantee)
CREATE UNIQUE INDEX IF NOT EXISTS one_active_assignment
    ON assignments(resource_id) WHERE released = 0;
-- unmet unit requests, served first come, first served (runtime/pending.py);
-- the rep invariant (count_remaining >= 1, max_radius_km > 0) is checked there
CREATE TABLE IF NOT EXISTS pending_requests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id     TEXT NOT NULL REFERENCES incidents(id),
    kind            TEXT NOT NULL,
    capability      TEXT,                  -- NULL: any capability
    count_remaining INTEGER NOT NULL,
    lat             REAL NOT NULL,
    lon             REAL NOT NULL,
    max_radius_km   REAL NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now'))
);
-- the hospital bed reserved for an incident; discharge returns it
CREATE TABLE IF NOT EXISTS incident_hospital (
    incident_id TEXT PRIMARY KEY REFERENCES incidents(id),
    hospital_id TEXT NOT NULL REFERENCES hospitals(id),
    unit        TEXT NOT NULL,             -- specialist unit, or 'general'
    discharged  INTEGER NOT NULL DEFAULT 0 CHECK (discharged IN (0, 1))
);
CREATE TABLE IF NOT EXISTS notifications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id TEXT NOT NULL,
    target      TEXT NOT NULL,
    message     TEXT NOT NULL
);
-- audit trail of the AI rule assistant (spec §7.3, §8): every generation is
-- kept, whether or not its gates passed; only 'ready' rows may be approved
CREATE TABLE IF NOT EXISTS rule_generations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    policy      TEXT NOT NULL,
    candidate   TEXT NOT NULL,
    report_json TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('failed','ready','approved')),
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

# Stations (approximate Islamabad / Rawalpindi locations; illustrative data)
STATIONS = {
    "F-6": (33.7294, 73.0750),
    "Blue Area": (33.7100, 73.0550),
    "G-9": (33.6930, 73.0310),
    "E-11": (33.6980, 72.9800),
    "I-8": (33.6670, 73.0760),
    "Chak Shahzad": (33.6600, 73.1400),
    "Saddar RWP": (33.5970, 73.0480),
    "Bahria Town": (33.5300, 73.1150),
}

# (id, kind, capabilities, station)
RESOURCES = [
    ("AMB-01", "ambulance", "ALS", "F-6"),
    ("AMB-02", "ambulance", "BLS", "F-6"),
    ("AMB-03", "ambulance", "ALS", "Blue Area"),
    ("AMB-04", "ambulance", "BLS", "Blue Area"),
    ("AMB-05", "ambulance", "BLS", "G-9"),
    ("AMB-06", "ambulance", "ALS", "E-11"),
    ("AMB-07", "ambulance", "BLS", "I-8"),
    ("AMB-08", "ambulance", "BLS", "Chak Shahzad"),
    ("AMB-09", "ambulance", "ALS", "Saddar RWP"),
    ("AMB-10", "ambulance", "BLS", "Saddar RWP"),
    ("AMB-11", "ambulance", "BLS", "Bahria Town"),
    ("AMB-12", "ambulance", "ALS", "Bahria Town"),
    ("FT-01", "fire_truck", "ladder,rescue", "F-6"),
    ("FT-02", "fire_truck", "ladder", "Blue Area"),
    ("FT-03", "fire_truck", "hazmat", "I-8"),
    ("FT-04", "fire_truck", "rescue", "G-9"),
    ("FT-05", "fire_truck", "ladder", "Saddar RWP"),
    ("FT-06", "fire_truck", "hazmat", "Saddar RWP"),
    ("FT-07", "fire_truck", "rescue", "E-11"),
    ("FT-08", "fire_truck", "rescue", "Bahria Town"),
    ("FT-09", "fire_truck", "ladder", "Chak Shahzad"),
    ("POL-01", "police_unit", "patrol", "F-6"),
    ("POL-02", "police_unit", "patrol,traffic", "Blue Area"),
    ("POL-03", "police_unit", "armed_response", "Blue Area"),
    ("POL-04", "police_unit", "patrol", "G-9"),
    ("POL-05", "police_unit", "armed_response", "I-8"),
    ("POL-06", "police_unit", "traffic", "I-8"),
    ("POL-07", "police_unit", "patrol", "Saddar RWP"),
    ("POL-08", "police_unit", "armed_response", "Saddar RWP"),
    ("POL-09", "police_unit", "patrol,traffic", "Bahria Town"),
    ("POL-10", "police_unit", "patrol", "E-11"),
]

# (id, name, units, lat, lon, beds)
HOSPITALS = [
    ("H-PIMS", "PIMS Islamabad", "cardiac,burns,trauma,general", 33.7030, 73.0490, 12),
    ("H-POLY", "Federal Polyclinic", "trauma,general", 33.7180, 73.0780, 8),
    ("H-SHIFA", "Shifa International", "cardiac,general", 33.6800, 73.0670, 6),
    ("H-HFH", "Holy Family Hospital", "cardiac,general", 33.6400, 73.0750, 10),
    ("H-BBH", "Benazir Bhutto Hospital", "trauma,general", 33.6250, 73.0650, 9),
]


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def connect(path: str) -> sqlite3.Connection:
    """Open a connection in autocommit mode; transactions are explicit (BEGIN IMMEDIATE)."""
    conn = sqlite3.connect(
        path, timeout=30, isolation_level=None, check_same_thread=False
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.create_function("distance_km", 4, haversine_km, deterministic=True)
    return conn


def init_db(path: str, seed: bool = True) -> None:
    conn = connect(path)
    conn.executescript(SCHEMA)
    if seed and conn.execute("SELECT COUNT(*) FROM resources").fetchone()[0] == 0:
        conn.execute("BEGIN")
        for rid, kind, caps, station in RESOURCES:
            lat, lon = STATIONS[station]
            conn.execute(
                "INSERT INTO resources (id, kind, capabilities, station, lat, lon) "
                "VALUES (?,?,?,?,?,?)",
                (rid, kind, f",{caps},", station, lat, lon),
            )
        for hid, name, units, lat, lon, beds in HOSPITALS:
            conn.execute(
                "INSERT INTO hospitals VALUES (?,?,?,?,?,?)",
                (hid, name, f",{units},", lat, lon, beds),
            )
        conn.execute("COMMIT")
    conn.close()


def reset_db(path: str) -> None:
    """Delete the database (and its WAL side files) and create it freshly seeded.

    Pre: no connection to `path` is open. Post: the database holds exactly the
    seeded fleet and hospitals; no incidents, assignments or pending requests.
    """
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(path + suffix):
            os.remove(path + suffix)
    init_db(path)
