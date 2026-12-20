# Sequence diagrams

## 1. Dispatching an emergency from the web UI

The operator types a sentence on the Dispatch console. Extraction and dispatch
are two requests, so the operator can check and correct the facts in between.
Missing facts (type, location) are asked for before anything is written.

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant UI as React UI (Dispatch console)
    participant API as FastAPI (api/routers/dispatch.py)
    participant EX as Extractor (rule-based or LLM)
    participant EN as DispatchEngine
    participant IN as Interpreter (plan_for)
    participant XE as Executor (dispatch)
    participant DB as SQLite
    participant BUS as EventBus
    participant WS as WS /ws/events

    Op->>UI: types "Fire on the 14th floor ... Blue Area, 2 injured, one trapped"
    UI->>API: POST /api/extract {text, extractor}
    API->>EX: extract(text)
    EX-->>API: ExtractionResult (fields, evidence spans, missing)
    API-->>UI: fields + evidence + Incident or missing fields
    alt type or location missing
        UI-->>Op: highlights the missing fields
        Op->>UI: picks a place or type
    end
    Op->>UI: clicks Dispatch
    UI->>API: POST /api/dispatch {incident}
    API->>API: Incident.from_mapping (rep invariant, else 422)
    API->>EN: handle(incident.as_facts())
    EN->>IN: plan_for(program, facts)
    IN-->>EN: DispatchPlan (fired rules by priority, requests, radius, hospital unit)
    EN->>XE: dispatch(db, program, facts, bus)
    XE->>DB: BEGIN IMMEDIATE
    loop each (kind, capability) request
        XE->>DB: nearest available units within WITHIN, then FALLBACK
        XE->>DB: UPDATE resources SET status=assigned WHERE status=available
    end
    opt plan needs a hospital
        XE->>DB: reserve the nearest bed in the hospital unit
    end
    opt units missing
        XE->>DB: enqueue pending request (FCFS) and notify supervisor
    end
    XE->>DB: COMMIT
    XE->>BUS: publish unit_assigned, bed_reserved, pending_enqueued
    BUS-->>WS: events (after commit only)
    WS-->>UI: live update of map, fleet and queue
    XE-->>EN: DispatchResult (frozen, rep invariant checked)
    EN-->>API: DispatchResult
    API-->>UI: rules fired, assignments, hospital, notifications, shortfalls
```

Releasing an incident (`POST /api/incidents/{id}/release`) frees its units in
one transaction, cancels its own pending requests, and serves the pending
queue oldest first with the freed units (`PendingQueue.serve`).

## 2. The agent loop (CLI, `agent/agent.py`)

`cli.py` and `demo.py` use `DispatchAgent`, which runs the whole loop in one
call: perceive, verify input, decide, act, verify outcome.

```mermaid
sequenceDiagram
    actor Op as Operator
    participant CLI as cli.py
    participant AG as DispatchAgent
    participant EX as RuleBasedExtractor
    participant EN as DispatchEngine

    Op->>CLI: Car crash, three people injured
    CLI->>AG: handle(text)
    AG->>EX: perceive: extract(text)
    EX-->>AG: type=accident, injured=3, missing=(location)
    AG-->>CLI: AgentOutcome(missing=location), nothing written
    CLI->>Op: Location (place name or sector)?
    Op->>CLI: G-9
    CLI->>AG: handle(text, overrides location=G-9)
    AG->>AG: verify input: Incident.from_mapping (rep invariant)
    AG->>EN: decide and act: handle(incident.as_facts())
    EN-->>AG: DispatchResult
    AG->>AG: verify outcome: postconditions (OutcomeError on a bug)
    AG-->>CLI: AgentOutcome(incident, result)
    CLI->>Op: report: rules, units and distances, hospital, notify
```

## 3. AI rule assistant: generate, then a human approves

The LLM only returns text. The server checks it; only a person can approve it.

```mermaid
sequenceDiagram
    actor Op as Operator
    participant UI as Rules lab panel
    participant API as FastAPI (api/routers/rules.py)
    participant RG as RuleGenerator
    participant LLM as LLMClient (Groq, Anthropic, ...)
    participant ST as rule_store
    participant EN as DispatchEngine
    participant F as approved_generated.edl

    Op->>UI: policy text, Generate
    UI->>API: POST /api/rules/generate {policy}
    API->>RG: generate(policy, engine.program)
    loop at most 3 attempts
        RG->>LLM: complete_json(grammar + constraints + examples, policy + errors)
        LLM-->>RG: rule, trigger_incident, non_trigger_incident
        RG->>RG: gate 1 parse (both parsers), gate 2 validate, gate 3 trigger test, gate 4 regression scenarios
        Note over RG: stop when all four gates pass, else feed the exact errors back
    end
    RG-->>API: GenerationReport
    API->>ST: save_generation (status ready or failed)
    API-->>UI: candidate, gate checklist, attempts
    Op->>UI: Approve (enabled only if all gates passed)
    UI->>API: POST /api/rules/generations/{id}/approve
    API->>ST: approve_generation (under a lock)
    ST->>ST: re-run the four gates against the rules in force
    ST->>F: append the rule (dispatch_rules.edl is never written)
    ST->>EN: reload_program(both rule files)
    ST->>EN: bus.publish rule_approved
    ST-->>API: ApprovedRule
    API-->>UI: rule approved, rules loaded
```
