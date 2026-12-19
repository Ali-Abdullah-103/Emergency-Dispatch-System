# PROJECT_SPEC — EDL Emergency Dispatch Agent

**Course:** SE314 Software Construction (SE-15-B), Dr. Sidra Sultana
**Group:** Ali Abdullah Abbasi, Wasi Ullah, Muhammad Ahmad
**Reference model:** ELASPY — github.com/NanneD/ELASPY (Dieleman & Jagtenberg, 2024)
**Starting code:** Assignment 2 — EDL: An Emergency Dispatch Language (`dsl/`, `rules/`, `tests/`, `demo.py`)

> This document is the single source of truth for the project. Section 0 holds the development rules; §14 holds the milestones with acceptance criteria.

---

## 0. Development rules

1. **Work one milestone at a time (§14), in order.** At the end of each milestone: run the checks, update `PROGRESS.md`, commit, then **stop and review** — the next milestone starts only once the team agrees.
2. **Never break existing behaviour.** The 57 existing tests (`python -m pytest`) must pass after every milestone. Do not change EDL syntax, the 12 rules in `rules/dispatch_rules.edl`, or the interpreter's combination semantics unless a milestone says so.
3. **Test-first.** For each new component, write the tests (with a partition table comment, §11) before the implementation, and commit them in the same milestone.
4. **Definition of done** for every milestone: `python -m pytest` green · `mypy` clean per `mypy.ini` · `black --check .` clean · frontend: `npm run lint && npm run typecheck && npm test` green (from M8) · acceptance criteria in §14 met · `PROGRESS.md` updated.
5. **No network in tests.** LLM calls go through an interface; tests use a fake client. No API keys in the repo — read them from environment variables; provide `.env.example`.
6. **Keep the LLM boxed in.** It never writes SQL, never touches the database, never chooses units (§7).
7. **Docstrings:** NumPy style (Parameters / Returns / Raises), with explicit preconditions and postconditions for every public function in `agent/`, `runtime/`, `api/`. ADTs document their abstraction function and rep invariant (§9).
8. **Commits:** work freely on the milestone branch, then squash it to 1–3 commits before merging: `M<N>: tests — <summary>`, `M<N>: <title>`, and optionally `M<N>: docs — <summary>`. Merge into `main` with `--ff-only` (no merge commits). Infrastructure or fix tasks outside milestones are exactly one commit. **History may be rewritten only on local, unpushed milestone branches; never on `main` or anything that has been pushed.**
9. If something in this spec is ambiguous or contradicts the code, **raise it with the team** instead of guessing; record the decision in `PROGRESS.md` under "Decisions".
10. Python ≥ 3.10, Node ≥ 20. Pin dependency versions.

---

## 1. Goal

An operator types an emergency in plain English. An agent turns the text into a structured incident, the EDL rule engine decides what to send, and the executor assigns the nearest available, suitable ambulances, fire trucks, police units and hospital beds in the database. **No resource is ever assigned to two incidents at the same time**, even when many incidents are dispatched concurrently.

The course goal is to make every Software Construction concept on the outline visible in working code (instructor: *"Key points are to map Software construction concepts"*). The concept map is §12.

### 1.1 Example (verified against the existing engine)

```
> Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped

Incident   : type=fire floors=14 injured=2 trapped=true location=Blue Area (33.7100, 73.0550)
Rules fired: burn_victims, trapped_persons, fire_highrise
Assigned   : AMB-03 ambulance [ALS] Blue Area 0.0 km
             FT-01 fire_truck [rescue] F-6 2.8 km
             FT-02 fire_truck [ladder] Blue Area 0.0 km
             FT-09 fire_truck [ladder] Chak Shahzad 9.6 km
             POL-02 police_unit [traffic] Blue Area 0.0 km
Hospital   : PIMS Islamabad (burns), 1.0 km
Notify     : fire_chief
```

---

## 2. Scope

**In scope**
- Plain-English → incident extraction: rule-based (default) and LLM (optional plug-in), with an evaluation set
- EDL: lexer, hand-written parser, **ANTLR-generated parser**, AST, validator, interpreter
- Executor with transactional, race-free assignment; hospital beds; release and discharge
- **Pending FCFS queue** for unmet requests (from ELASPY)
- Concurrent dispatch with two concurrency models + a race demo
- **AI rule-authoring assistant**: plain-English policy → EDL rule, verified by grammar, validator and tests, approved by a human
- FastAPI backend + React/TypeScript frontend; CLI
- Tests, UML diagrams, bug log

**Out of scope**
- Real road networks / live GPS (haversine distance on seeded coordinates)
- ELASPY's battery, charging and base-location optimisation
- Real notifications (they are rows in a table)
- Authentication / multi-user accounts
- Training ML/RL models

---

## 3. Reference model: ELASPY

ELASPY is a SimPy discrete-event simulator of the ambulance response process (Python 3.10; core: `ambulance_simulation.py`, `ambulance.py`, `patient.py`). It is a **reference model, not a dependency**; no code is reused (it is GPL-3).

| ELASPY behaviour (from the source) | Where in ELASPY | Our equivalent |
|---|---|---|
| Call arrives with a location | `patient_generator`, `location_generator` | Operator text → `Incident` |
| Ambulance *available* if not helping or assigned | `check_select_ambulance` | `resources.status = 'available'` |
| Only *assignable* ambulances considered | `Ambulance.check_patient_reachable` | Kind + capability match, within `WITHIN` radius |
| Closest by siren travel time; **ties → lowest ID** | `check_select_ambulance` (`idxmin`) | `ORDER BY distance, id` (same tie-break) |
| Ambulance returning to base is assignable from its interpolated position | `calculate_new_coordinate` | Simplified: released unit is available at its station |
| No assignable ambulance → patient waits in **FCFS queue**, served when one frees up | `patient_queue`, `help_waiting_patients` | `pending_requests`, served FCFS on release (§6.7) |
| Transport to fastest-reachable hospital (fixed probability) | `select_hospital` | `ROUTE TO hospital [WITH unit]`, decided by rules; nearest hospital with unit and free bed |
| Ambulance returns to base | `go_to_base_station` | `release_incident()` |
| Run fails loudly if queue non-empty at end | `run_simulation` | Invariant checks in stress tests |
| pytest, mypy, NumPy docstrings, black | `tests.py`, `mypy.ini` | Adopted (§0, §11) |

**Added beyond ELASPY:** three agencies; capability-specific units; specialist hospital units with bed counts; the EDL language; natural-language front end; concurrency guarantee for a real multi-dispatcher database.

---

## 4. Architecture

```mermaid
flowchart LR
    UI[React UI / CLI] --> API[FastAPI]
    API --> EX[Extractor<br/>rule-based or LLM]
    EX --> VI{Incident valid?}
    VI -- no: missing fields --> UI
    VI -- yes --> IN
    subgraph Engine
      EDL[.edl rule files] --> LX[Lexer] --> PR[Parser<br/>hand-written or ANTLR] --> AST[AST] --> VA[Validator]
      VA --> IN[Interpreter]
    end
    IN --> PL[DispatchPlan] --> EXE[Executor<br/>txn + conditional UPDATE]
    EXE --> DB[(SQLite)]
    EXE -- shortfall --> PQ[(Pending FCFS queue)]
    REL[Release] --> DB
    REL --> PQ
    EXE --> BUS[Event bus] --> WS[WebSocket] --> UI
    POL[Policy text] --> RG[Rule generator LLM] --> LX
```

Agent loop: **perceive** (extract) → **verify input** (rep invariant + missing-field follow-up) → **decide** (interpreter) → **act** (executor) → **verify outcome** (postconditions, shortfalls → pending queue, notify supervisor).

---

## 5. Repository layout

Existing files stay where they are; new code goes into new packages.

```
.
├── PROJECT_SPEC.md  PROGRESS.md  README.md  pyproject.toml  mypy.ini  .env.example
├── rules/
│   ├── dispatch_rules.edl          # existing 12 rules — do not edit
│   └── approved_generated.edl      # rules approved via the rule-authoring assistant, §7.3 (new, starts empty)
├── grammar/EDL.g4                  # new
├── dsl/                            # existing: lexer, parser, ast_nodes, validator, interpreter, executor, db, engine
│   ├── antlr/                      # generated, committed
│   └── antlr_builder.py            # parse tree -> AST (new)
├── agent/
│   ├── incident.py                 # Incident ADT
│   ├── extractor.py                # Extractor protocol + RuleBasedExtractor
│   ├── gazetteer.py                # place names -> coordinates
│   ├── llm/client.py               # LLMClient protocol, AnthropicClient, OpenAICompatibleClient, FakeLLMClient
│   ├── llm_extractor.py
│   ├── rule_generator.py           # AI rule-authoring assistant
│   └── agent.py                    # the agent loop
├── runtime/
│   ├── pending.py                  # FCFS pending queue
│   ├── dispatcher.py               # message-passing workers
│   ├── unsafe_executor.py          # deliberately racy (demo only)
│   ├── race_lab.py                 # runs safe/unsafe experiments on a temp DB
│   └── events.py                   # thread-safe event bus
├── api/                            # FastAPI app: main.py, routers/, schemas.py
├── cli.py  demo.py
├── scripts/eval_extractors.py
├── tests/                          # existing test_dsl.py + new test files
│   └── data/extraction_eval.jsonl
├── frontend/                       # React + TS + Vite
└── docs/  (uml/, BUGS.md, CONCEPT_MAP.md)
```

---

## 6. Backend components

Status: ✅ exists · 🟡 change · ⬜ new

### 6.1 `Incident` ADT ⬜ (`agent/incident.py`)

```python
@dataclass(frozen=True)
class Incident:
    type: str                       # fire | medical | accident | crime | chemical | other
    description: str                # original operator text (searched by MATCHES)
    lat: float
    lon: float
    location_name: str
    injured: int = 0
    floors: int | None = None
    building: str | None = None     # residential | commercial | industrial
    condition: str | None = None    # cardiac | trauma | breathing | burns | other
    severity: str | None = None     # low | medium | high
    armed: bool = False
    hazmat: bool = False
    trapped: bool = False
    def as_facts(self) -> dict: ...  # input for the interpreter
```

- **AF:** one reported emergency at (lat, lon) with the stated facts; `None` = not reported.
- **RI:** `type ∈ TYPES`; `injured ≥ 0`; `floors is None or floors ≥ 1`; `-90≤lat≤90`, `-180≤lon≤180`; enums `None` or allowed; `description` non-empty, ≤ 1000 chars.
- `__post_init__` → `_check_rep()` raises `ValueError`.
- Test: field names of `as_facts()` ⊆ `dsl.validator.INCIDENT_SCHEMA`, and every schema field is representable.

### 6.2 Extractors ⬜ (`agent/extractor.py`)

```python
@dataclass(frozen=True)
class Evidence:
    field: str; value: object; start: int; end: int; text: str   # span in the input

@dataclass(frozen=True)
class ExtractionResult:
    fields: Mapping[str, object]
    missing: tuple[str, ...]            # required fields not found: type, location
    evidence: tuple[Evidence, ...]      # used by the UI to highlight matches
    source: str                         # "rules" | "llm" | "llm->rules-fallback"

class Extractor(Protocol):
    def extract(self, text: str) -> ExtractionResult: ...
```

**`RuleBasedExtractor`** (default, deterministic). Ordered regex rules per field, all case-insensitive; patterns live in one module-level table so they are reviewable:

| Field | Patterns (starting set; extend with tests) |
|---|---|
| type=fire | `\b(fire|blaze|burning|smoke|flames?)\b` |
| type=medical | `\b(collapsed|unconscious|not breathing|heart attack|chest pain|seizure|fainted)\b` |
| type=accident | `\b(accident|crash|collision|hit by|overturned)\b` |
| type=crime | `\b(robbery|theft|assault|shooting|stabbing|break-?in|mugging)\b` |
| type=chemical | `(gas|chemical|toxic|fuel).{0,15}(leak|spill)` (also sets hazmat=true) |
| condition=cardiac | `\b(heart attack|cardiac|not breathing|no pulse|chest pain)\b` |
| injured | `\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(people|persons|injured|casualties|victims|hurt)\b`, plus "someone/a man/a woman is injured" → 1 |
| floors | `\b(\d{1,3})(st|nd|rd|th)?\s+(floor|storey)\b` |
| building | `\b(house|home|apartment|flat)\b`→residential; `\b(plaza|mall|office|market)\b`→commercial; `\b(factory|warehouse|plant)\b`→industrial |
| armed | `\b(gun|pistol|rifle|knife|armed|weapon|firing)\b` |
| trapped | `\b(trapped|stuck|pinned)\b` |
| severity | `\b(minor|small|slight)\b`→low; `\b(serious|critical|severe|major)\b`→high |
| location (sector) | `\b([DEFGHI])\s?-?\s?(\d{1,2})(?:/(\d))?\b` → gazetteer |
| location (named) | longest-match lookup of gazetteer names (`Blue Area`, `Saddar`, `Bahria Town`, `Centaurus`, …) |

Type conflict resolution (fixed order, documented and tested): chemical > fire > crime (if armed) > accident > medical > crime > other.

- **Pre:** `text` non-empty, ≤ 1000 chars. **Post:** every value in `fields` is valid for `Incident`; `missing` lists unresolved required fields; each extracted field has ≥ 1 `Evidence` span.

**`gazetteer.py`:** ~30 entries (all Islamabad sectors with stations in `dsl/db.py`, plus common sectors and landmarks) → `(lat, lon, canonical_name)`. Illustrative coordinates are fine; state so in the module docstring.

### 6.3 Lexer ✅ (optional 🟡)
Hand-written with line/column tracking. **Optional (only if time):** a table-driven DFA lexer (`dsl/dfa_lexer.py`) producing identical tokens, with a state diagram in `docs/uml/`.

### 6.4 Parsers ✅ hand-written · ⬜ ANTLR
- `grammar/EDL.g4` expresses exactly the EBNF in Assignment 2 §2.3, including keyword case and comments.
- Generate with `antlr4 -Dlanguage=Python3 -visitor -o dsl/antlr grammar/EDL.g4` (ANTLR **4.13.2** jar; runtime `antlr4-python3-runtime==4.13.2`). Commit the generated files; add `scripts/gen_parser.sh`.
- `dsl/antlr_builder.py`: visitor producing the **same** `dsl.ast_nodes` objects (including `line` fields the validator uses).
- Custom error listener converts ANTLR errors to `DSLSyntaxError(message, line, col)`.
- `parse(source, parser="handwritten" | "antlr")` entry point.
- **Spec:** for all valid inputs `antlr == handwritten` (AST equality); for invalid inputs both raise `DSLSyntaxError` (line numbers equal; messages may differ).

### 6.5 AST, Validator, Interpreter ✅
Unchanged semantics. 🟡 Engine accepts multiple rule files (`dispatch_rules.edl` + `approved_generated.edl`); rule names must be unique across files.

### 6.6 Executor and database ✅ / 🟡
Existing guarantees: `BEGIN IMMEDIATE` per incident; conditional `UPDATE … WHERE id=? AND status='available'` with row-count check; partial unique index `one_active_assignment`.

`dispatch(db, program, incident) -> DispatchResult`
- **Pre:** rule set validated; incident satisfies RI; schema present.
- **Post:** (a) each assigned unit was available just before and is now assigned to exactly this incident; (b) each request gets `min(requested, available-within-fallback)` units, nearest first, ties → lowest id; (c) ≤ 1 hospital bed reserved and **recorded against the incident** 🟡; (d) unmet parts recorded as shortfalls **and enqueued** in `pending_requests` 🟡; (e) atomic — on exception nothing changes.

🟡 New: `discharge_patient(db, incident_id)` returns the reserved bed. `release_incident` frees units then serves the pending queue in the same transaction. All writes publish events to `runtime/events.py`.

### 6.7 Pending FCFS queue ⬜ (`runtime/pending.py`)
- Table `pending_requests(id, incident_id, kind, capability, count_remaining, lat, lon, max_radius_km, created_at)`.
- On release, serve requests **oldest first** (`ORDER BY created_at, id`) with freed units within each request's `max_radius_km`.
- **RI:** `count_remaining ≥ 1` (rows reaching 0 are deleted). `checkRep` after every mutation.
- Key test: the oldest request gets the first freed matching unit even if a newer request is closer.

### 6.8 Concurrency ⬜ (`runtime/dispatcher.py`, `unsafe_executor.py`, `race_lab.py`)

| Model | Implementation | Demonstrates |
|---|---|---|
| Shared memory | N threads call `dispatch()` directly on the shared DB | Correctness via transaction + conditional UPDATE + unique index |
| Message passing | Producer → `queue.Queue[Incident]` → N worker threads → result queue; sentinel shutdown | No shared mutable Python objects; the queue is the only sync point |

`unsafe_executor`: select-then-update **without** transaction or conditional update, with an optional `sleep` between read and write to widen the race window. Runs **only on a temporary DB created without the partial unique index** (otherwise the index would block the race).

`race_lab.run(threads, incidents, fleet_size, executor, model, seed) -> RaceReport` (`double_assignments`, `conflicts: list[(unit, incident_a, incident_b)]`, `shortfalls`, `elapsed_ms`). Detection: every claim is logged; a unit claimed by two incidents without a release in between is a conflict.

Acceptance: unsafe executor produces ≥ 1 conflict within 20 runs at default settings; safe executor produces 0 conflicts over 1000 runs (`@pytest.mark.slow` for the long run).

### 6.9 Event bus ⬜ (`runtime/events.py`)
Thread-safe publish/subscribe (`queue.Queue` per subscriber). Events: `unit_assigned`, `unit_released`, `pending_enqueued`, `pending_served`, `bed_reserved`, `bed_released`, `rule_approved`. The API bridges to asyncio with `loop.call_soon_threadsafe`.

### 6.10 CLI ⬜ (`cli.py`)
```
python cli.py                      # interactive: type emergency -> extraction -> dispatch
python cli.py --status             # fleet table
python cli.py --release INC-0003
python cli.py --parser antlr
python demo.py --race              # concurrency demo
python demo.py --ast               # existing
```

---

## 7. AI in the project

The agent is rule-based by default (instructor-approved). The LLM is used in **two boxed-in places** and never writes SQL, touches the DB, or chooses units.

### 7.1 LLM client (`agent/llm/client.py`)
```python
class LLMClient(Protocol):
    def complete_json(self, system: str, user: str, schema: dict) -> dict: ...
```
Implementations: `AnthropicClient`, `OpenAICompatibleClient` (configurable `base_url`, covers OpenAI, Gemini's OpenAI-compatible endpoint, Groq, local Ollama), `FakeLLMClient` (scripted responses for tests). Config from env: `EDL_LLM_PROVIDER`, `EDL_LLM_MODEL`, `EDL_LLM_BASE_URL`, provider API key. Temperature 0. Timeout 20 s. If no provider is configured, LLM features are disabled and the UI says so.

### 7.2 `LLMExtractor` (`agent/llm_extractor.py`)
Text → JSON matching the `Incident` field schema (+ evidence spans) → `Incident._check_rep()` + allowed-value checks. On failure, errors are sent back to the model; **max 3 attempts**, then fall back to `RuleBasedExtractor` (`source="llm->rules-fallback"`). Implements `Extractor`.

### 7.3 Rule-authoring assistant (`agent/rule_generator.py`)
Plain-English policy → candidate EDL rule, verified before a human can approve it.

```
policy text
 -> LLM (system prompt = EDL grammar + validator constraints + 3 example rules)
 -> candidate EDL source
 -> Gate 1: parse (hand-written AND ANTLR)        -> DSLSyntaxError(line, col)
 -> Gate 2: validate (all 13 static checks)       -> ValidationError list
 -> Gate 3: LLM also proposes one triggering incident + one non-triggering incident;
            interpreter must fire the rule on the first and not on the second
 -> Gate 4: full existing test suite still passes with the rule loaded
 failure at any gate -> errors fed back, max 3 attempts
 -> GenerationReport(candidate, gates passed/failed, attempts)
 -> human approves -> appended to rules/approved_generated.edl, engine reloaded, event emitted
```
- Rule names must not clash with existing rules (gate 2).
- Never auto-approves. Never edits `dispatch_rules.edl`.

### 7.4 Evaluation (`scripts/eval_extractors.py`)
`tests/data/extraction_eval.jsonl`: **40 labelled sentences** (varied phrasing, numbers as words, missing location, multiple incident types, landmarks, typos, mixed English/Roman Urdu for 5 of them). Script prints per-field accuracy and exact-match rate for rule-based vs LLM, plus LLM retry and fallback counts; writes `docs/eval_results.md`. The rule-based half runs in CI; the LLM half only when a provider is configured.

---

## 8. Data model (SQLite)

Existing: `resources`, `hospitals`, `incidents`, `assignments` (+ partial unique index), `notifications`.
New/changed: `pending_requests` (§6.7); `incident_hospital(incident_id PK, hospital_id, unit, discharged INTEGER DEFAULT 0)`; `rule_generations(id, policy, candidate, report_json, status, created_at)` for the audit trail.
Seed: existing 31 units / 8 stations / 5 hospitals (Islamabad–Rawalpindi, illustrative). Each API request and worker thread opens its own connection.

---

## 9. ADTs to document (AF + RI + `checkRep`)

| ADT | AF | RI |
|---|---|---|
| `Incident` | one reported emergency | §6.1 |
| `DispatchPlan` 🟡 make frozen (tuples) | what to send | counts 1..10; `fallback_km is None or > radius_km`; `hospital_unit ⇒ route_needed`; unique (kind, capability) |
| `DispatchResult` 🟡 make frozen | what was sent | no unit id twice; assigned ≤ requested per request; shortfall ⇔ assigned < requested |
| `PendingQueue` | FCFS unmet needs | §6.7 |
| `ExtractionResult` | what the text says | every field has evidence; missing ∩ fields = ∅ |
| `GenerationReport` | outcome of one rule generation | approved ⇒ all gates passed |

Document in `docs/CONCEPT_MAP.md` why `DispatchPlan` became immutable (shared between worker threads → mutation risk).

---

## 10. Backend API (FastAPI, `api/`)

Pydantic schemas mirror the ADTs. Sync endpoints (run in FastAPI's threadpool → genuinely concurrent dispatch).

| Method & path | Body | Returns |
|---|---|---|
| `POST /api/extract` | `{text, extractor: "rules"\|"llm"}` | `ExtractionResult` + `Incident` or missing fields |
| `POST /api/dispatch` | `{incident}` | `DispatchResult` |
| `POST /api/incidents/{id}/release` | — | released units, pending requests served |
| `POST /api/incidents/{id}/discharge` | — | bed released |
| `GET /api/fleet` · `/api/hospitals` · `/api/incidents` · `/api/pending` | — | lists |
| `GET /api/rules` | — | rule files' source + parsed summary |
| `POST /api/rules/validate` | `{source, parser}` | `{errors:[{line,col,message}], ast}` |
| `POST /api/rules/generate` | `{policy}` | `GenerationReport` |
| `POST /api/rules/generations/{id}/approve` | — | appended rule; engine reloaded |
| `POST /api/race/run` | `{threads, incidents, fleet_size, executor, model, seed}` | `RaceReport` |
| `GET /api/health` | — | `{llm_enabled, parser_default, rules_loaded}` |
| `WS /ws/events` | — | event stream (§6.9) |

`POST /api/dev/reset` re-seeds the DB (enabled only when `EDL_DEV=1`). CORS for the Vite dev server. OpenAPI at `/docs`.

---

## 11. Frontend (`frontend/`)

**Stack:** React + TypeScript (strict) + Vite · Tailwind CSS · React-Leaflet + OpenStreetMap tiles · `@monaco-editor/react` with a custom EDL Monarch tokenizer (regex-based) · TanStack Query · Recharts · `openapi-typescript` to generate `src/api/schema.ts` from FastAPI's OpenAPI (script `npm run gen:api`) · native WebSocket.
**Tests:** Vitest + React Testing Library for components; one Playwright end-to-end test.

**Layout:** left sidebar (navigation + live counters: units available / active incidents / pending), main content. Light theme, clear status colours: green available, red assigned, grey out of service, amber shortfall/pending.

**Pages**
1. **Dispatch console** — text box + extractor toggle (Rules / LLM, LLM disabled if `llm_enabled=false`); the input sentence rendered with evidence spans highlighted (hover shows field = value); editable incident card (missing fields red, operator fills them); **Dispatch** button; result panel: rules fired (with priority), assignments table, hospital, notifications, shortfalls.
2. **Live map** — stations, hospitals (with free beds), units coloured by status, incident markers, lines from assigned units to incidents; updates from WebSocket.
3. **Fleet & queue** — units table (filter by kind/status); active incidents with **Release** and **Discharge**; pending FCFS queue ordered oldest first; served requests flash on update.
4. **Rules lab** — Monaco editor with EDL highlighting showing rule files (read-only for `dispatch_rules.edl`, scratch buffer for experiments); **Validate** shows errors as editor markers at line/col; parser toggle (hand-written / ANTLR) with AST tree view and an "ASTs identical ✓" badge comparing both. **AI rule assistant** panel: policy text → Generate → candidate rule, gate checklist (parse ✓ validate ✓ trigger test ✓ suite ✓), attempts; **Approve** button only enabled when all gates pass.
5. **Concurrency lab** — sliders: threads, incidents, fleet size; toggles: executor (safe / unsafe), model (shared memory / message passing); **Run**; results: big double-assignment counter (red if > 0), shortfalls, elapsed time, chart over repeated runs, table of conflicts (unit, incident A, incident B).

The frontend contains **no dispatch logic**; it only calls the API.

Playwright E2E: reset DB → type the §1.1 sentence → extract → dispatch → AMB-03 shows as assigned in the fleet table → release → AMB-03 available.

---

## 12. Testing and quality

- **Static checking:** type hints everywhere. `mypy.ini`: `strict = True` for `agent/`, `runtime/`, `api/`; existing `dsl/` checked non-strict (tighten if cheap). `black`. TypeScript `strict`.
- **Partition testing:** every new test file starts with a comment table of partitions, e.g.
  - `injured`: 0 · 1–2 · 3–9 · ≥10 (rule thresholds 2/3 and 9/10)
  - `floors`: absent · 1–10 · 11+
  - radius: at `WITHIN` · between `WITHIN` and `FALLBACK` · beyond both
  - extractor text: single type · multiple types · no type · digits · number words · no location · landmark · sector with sub-sector (`G-9/2`)
- **Black-box** (from specs): extractor, engine, API. **White-box** (from code): executor branches (fallback, specialist-full, lost race), pending queue ordering, rule-generator gate failures. Coverage ≥ 90 % for `agent/` and `runtime/` (`pytest --cov`).
- **Differential test:** ANTLR vs hand-written parser on all rules + an invalid-snippet corpus (≥ 15 cases).
- **Concurrency tests:** stress test (safe, many seeds); race reproduction (unsafe, temp DB).
- **API tests:** FastAPI `TestClient` for every endpoint, using `FakeLLMClient`.
- **Bug log:** `docs/BUGS.md` — every real bug found: reproduce → locate → cause → fix → regression test.

---

## 13. Concept map (course outline → project) — maintain as `docs/CONCEPT_MAP.md` with file pointers

| Week | Topic | Where |
|---|---|---|
| 1 | Design, modelling, UML | `docs/uml/`: class diagram (AST, ADTs), sequence diagram (dispatch), component diagram (§4) — Mermaid |
| 2 | Static checking, test-first, black/white box, partitions | mypy, TS strict, partition tables, test-first commits |
| 3 | Unit testing, code review, Git | pytest/Vitest, PR reviews, branches |
| 4 | Specs, pre/postconditions, declarative vs operational | docstrings; EDL is declarative, executor is operational |
| 5 | Assertions, localising bugs | `checkRep`, validator errors with line/col, postcondition asserts |
| 6 | Mutability | frozen AST / Incident / Plan / Result; shared-plan risk |
| 7 | Recursion | recursive-descent parser, `eval_expr`, validator walk, AST tree view |
| 8 | Debugging | `docs/BUGS.md`, race reproduction |
| 10–11 | ADTs, AF, RI | §9 |
| 12 | Recursive data types, regex, grammars | `Expr` type; `MATCHES`; extractor regex table; Monaco tokenizer; EBNF |
| 13 | Parser generators, ANTLR | `grammar/EDL.g4`, generated parser |
| 14 | Parse tree → AST, error handling | `antlr_builder.py`, error listener |
| 15 | Concurrency, two models, races | §6.8, Concurrency lab |
| 16 | Little languages, code as data, team VCS | EDL; rules loaded/generated as data; commit history |
| 17 | Presentation | §15 |

---

## 14. Milestones (execute in order; stop after each)

| # | Milestone | Acceptance criteria |
|---|---|---|
| **M1** | Repo & tooling | `pyproject.toml` (pinned deps), `mypy.ini`, black config, `PROGRESS.md`, `.env.example`, `README` run instructions; 57 existing tests pass; mypy and black clean |
| **M2** | `Incident` ADT, gazetteer, `RuleBasedExtractor`, agent loop (rules only) | Partition tests pass; the §1.1 sentence extracts exactly as shown; 10 hand-written sentences extract correctly; evidence spans correct |
| **M3** | ANTLR grammar, visitor, error listener, `parse(..., parser=)` | Differential tests pass on all 12 rules + ≥ 15 invalid snippets; `scripts/gen_parser.sh` works |
| **M4** | Pending queue, `incident_hospital`, discharge, release serves queue, event bus, frozen `DispatchPlan`/`DispatchResult` | FCFS test passes; existing 57 still pass; `checkRep`s in place |
| **M5** | Dispatcher (message passing), unsafe executor, race lab, `demo.py --race` | Unsafe ≥ 1 conflict within 20 runs; safe 0 conflicts in 1000 runs (slow test) |
| **M6** | CLI | All §6.10 commands work end to end |
| **M7** | FastAPI backend + WebSocket | Every §10 endpoint tested with `TestClient`; OpenAPI loads at `/docs` |
| **M8** | Frontend pages 1–3 (console, map, fleet & queue) | Lint, typecheck, Vitest green; live updates via WebSocket; Playwright E2E passes |
| **M9** | Frontend pages 4–5 (rules lab, concurrency lab) | Validate shows markers at correct line/col; ANTLR/hand-written AST badge; race lab shows conflicts for unsafe |
| **M10** | LLM client + `LLMExtractor` + evaluation set + `eval_extractors.py` | Works with `FakeLLMClient` in tests; fallback path tested; 40-sentence eval file; rule-based eval in CI |
| **M11** | Rule-authoring assistant (backend + UI panel) | All four gates enforced and tested with fake LLM responses (good rule, syntax error, validation error, wrong trigger); approve appends to `approved_generated.edl` and reloads engine |
| **M12** | Docs | `docs/uml/` (class, sequence, component, concurrency diagrams in Mermaid); `CONCEPT_MAP.md` with a file pointer for every row of §13; `BUGS.md` ≥ 2 entries; README final |
| M13 (optional) | DFA lexer | Identical tokens to the hand-written lexer on all rules + test corpus; state diagram |

---

## 15. Demo script (presentation)

1. Rules lab: break a rule → validator error at line/col; toggle parsers → "ASTs identical ✓".
2. Console: type the §1.1 sentence → highlighted evidence → dispatch → units turn red on the map.
3. Console: *"Strong smell of gas leaking near G-9 market"* → `MATCHES` fires the hazmat rule from free text.
4. Mass-casualty incident → shortfall → pending queue; release an earlier incident → oldest pending request served.
5. AI rule assistant: type a new policy → candidate rule passes four gates → approve → dispatch an incident that triggers it.
6. Concurrency lab: unsafe executor → conflicts; safe → 0, both concurrency models.
7. Show `pytest`, `mypy`, Vitest green and the extractor evaluation table.

---

## 16. Risks and open questions (for the team)

- **"Agentic AI source requirement":** confirm with the instructor that ELASPY (a simulator) satisfies it, or add an agentic-AI reference.
- ANTLR generation needs Java on one machine; generated files are committed.
- Race reproduction is non-deterministic; the sleep window and seed make it reliable enough — record a run for the slides.
- SQLite serialises writers; mention PostgreSQL `SELECT … FOR UPDATE SKIP LOCKED` as the production equivalent.
- LLM availability during the demo: everything except §7 works offline.

---

## 17. References

1. N. A. Dieleman, C. J. Jagtenberg, "Electric ambulances: will the need for charging affect response times?", SSRN 4874479, 2024.
2. ELASPY: github.com/NanneD/ELASPY (GPL-3); docs: nanned.github.io/ELASPY
3. J. Bentley, "Programming Pearls: Little Languages", CACM 29(8), 1986.
4. T. Parr, *The Definitive ANTLR 4 Reference*, Pragmatic Bookshelf, 2013.
5. MIT 6.031 Software Construction readings.
