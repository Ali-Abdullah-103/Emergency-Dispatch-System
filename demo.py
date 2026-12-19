"""Command-line demo: parse the rule set, show the AST, dispatch sample incidents.

python demo.py           # dispatch the sample incidents
python demo.py --ast     # ... and print the AST of one rule
python demo.py --race    # concurrency demo: unsafe then safe executor
"""

import io
import os
import sys
from dsl.engine import DispatchEngine
from dsl.db import init_db
from dsl.ast_nodes import pretty
from runtime import race_lab

HERE = os.path.dirname(os.path.abspath(__file__))
# EDL_DEMO_DB lets tests use a throw-away database instead of ./demo.db
DB = os.environ.get("EDL_DEMO_DB", os.path.join(HERE, "demo.db"))
RULES = os.path.join(HERE, "rules", "dispatch_rules.edl")

SAMPLE_INCIDENTS = [
    {
        "type": "fire",
        "building": "residential",
        "floors": 3,
        "injured": 0,
        "lat": 33.7050,
        "lon": 73.0600,
    },  # Blue Area
    {
        "type": "fire",
        "building": "commercial",
        "floors": 14,
        "injured": 2,
        "lat": 33.7120,
        "lon": 73.0580,
    },  # high-rise, burns
    {
        "type": "medical",
        "condition": "cardiac",
        "severity": "high",
        "lat": 33.6950,
        "lon": 73.0450,
    },  # G-8 area
    {
        "type": "accident",
        "injured": 4,
        "trapped": True,
        "lat": 33.6200,
        "lon": 73.0700,
    },  # IJP road
    {"type": "crime", "armed": True, "lat": 33.6000, "lon": 73.0500},  # Saddar
    {"type": "chemical", "hazmat": True, "injured": 1, "lat": 33.6650, "lon": 73.0800},
    {
        "type": "accident",
        "injured": 12,
        "lat": 33.6900,
        "lon": 73.0500,
    },  # mass casualty
    {
        "type": "other",
        "description": "Strong smell, caller reports a GAS leak in the basement",
        "lat": 33.7000,
        "lon": 73.0550,
    },  # hazmat via MATCHES
]


def race_demo():
    """Run the race lab with the unsafe, then the safe executor (temp DBs only)."""
    print("Concurrency demo: the same seeded load, once per executor.\n")
    for executor in ("unsafe", "safe"):
        print(race_lab.run(executor=executor).summary(), "\n")


def main():
    # The AST tree uses box-drawing characters; a legacy code page such as
    # cp1252 (Windows, output piped to a file) cannot encode them (BUG-001).
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    if "--race" in sys.argv:
        race_demo()
        return
    if os.path.exists(DB):
        os.remove(DB)
    for ext in ("-wal", "-shm"):
        if os.path.exists(DB + ext):
            os.remove(DB + ext)
    init_db(DB)

    engine = DispatchEngine.from_file(RULES, DB)
    print(f"Loaded and validated {len(engine.program.rules)} rules.\n")

    if "--ast" in sys.argv:
        print("AST of rule 'cardiac_arrest':")
        rule = next(r for r in engine.program.rules if r.name == "cardiac_arrest")
        print(pretty(rule), "\n")

    for inc in SAMPLE_INCIDENTS:
        print(engine.handle(inc).summary(), "\n")


if __name__ == "__main__":
    main()
