# Component diagram

The system in layers, top to bottom. Arrows point from the user of a component
to the component it uses. The frontend contains no dispatch logic: it only
calls the API. The LLM is boxed in: it sees text and returns JSON, and it never
touches the database or chooses units (PROJECT_SPEC.md §7).

```mermaid
flowchart TB
    subgraph clients[Clients]
        direction LR
        UI["frontend/<br/>React + TypeScript<br/>5 pages"]
        CLI["cli.py, demo.py"]
    end

    subgraph api["api/ (FastAPI)"]
        direction LR
        REST["routers/<br/>dispatch, state, rules, race"]
        WS["routers/events.py<br/>WS /ws/events"]
    end

    subgraph agent["agent/"]
        direction LR
        AG["agent.py<br/>DispatchAgent"]
        EXT["extractor.py, llm_extractor.py<br/>incident.py, gazetteer.py"]
        GEN["rule_generator.py<br/>4 gates"]
        LLMC["llm/client.py<br/>LLMClient"]
    end

    subgraph dsl["dsl/ (EDL engine)"]
        direction LR
        ENG["engine.py<br/>DispatchEngine"]
        FRONT["lexer.py, parser.py<br/>antlr_builder.py"]
        VA["validator.py"]
        IP["interpreter.py<br/>DispatchPlan"]
        XE["executor.py<br/>transactions"]
    end

    subgraph runtime["runtime/"]
        direction LR
        PQ["pending.py<br/>FCFS queue"]
        BUS["events.py<br/>EventBus"]
        CONC["dispatcher.py, race_lab.py<br/>unsafe_executor.py"]
        RS["rule_store.py<br/>audit + approval"]
        Q["queries.py"]
    end

    subgraph data[Data]
        direction LR
        RULES[("rules/*.edl<br/>regression_scenarios.json")]
        DB[("SQLite<br/>dsl/db.py")]
    end

    LLM(["LLM provider<br/>(optional)"])

    UI -- "HTTP JSON" --> REST
    UI -- "WebSocket" --> WS
    CLI --> AG
    REST --> EXT
    REST --> ENG
    REST --> GEN
    REST --> RS
    REST --> CONC
    REST --> Q
    WS --> BUS
    AG --> EXT
    AG --> ENG
    EXT --> LLMC
    GEN --> LLMC
    GEN --> FRONT
    GEN --> VA
    GEN --> IP
    LLMC -. "HTTPS, JSON only" .-> LLM
    ENG --> FRONT
    ENG --> VA
    ENG --> XE
    XE --> IP
    XE --> PQ
    XE --> BUS
    CONC --> XE
    RS --> ENG
    ENG --> RULES
    RS --> RULES
    XE --> DB
    PQ --> DB
    RS --> DB
    Q --> DB
```

| Component | Responsibility |
|---|---|
| `frontend/` | Dispatch console, Live map, Fleet and queue, Rules lab (with the AI rule assistant), Concurrency lab. Calls the API only. |
| `api/` | REST endpoints and the event WebSocket. `deps.py` holds the shared `AppState`, and `schemas.py` mirrors the ADTs. |
| `agent/` | Text to facts (rule-based or LLM extractor), the agent loop, and the rule generator. LLM access only through `LLMClient`. |
| `dsl/` | The EDL language: lexer, two parsers (hand-written and ANTLR from `grammar/EDL.g4`), AST, validator, interpreter, transactional executor, schema and seed. |
| `runtime/` | Pending FCFS queue, event bus, concurrency models and race lab, rule audit trail and approval, read views, `.env` loader. |
| `rules/` | `dispatch_rules.edl` (12 hand-written rules), `approved_generated.edl` (rules a person approved), gate 4 scenarios. |
