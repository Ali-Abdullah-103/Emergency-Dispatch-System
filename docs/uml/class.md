# Class diagrams

Three views of the main types. Every type here is a real class in the code (or,
for `Expr`, a `Union` type alias). `tests/test_docs.py` checks this. Frozen
(immutable) values are marked `<<frozen>>`. The six ADTs of PROJECT_SPEC.md §9
carry their rep invariant (RI) as a note.

## 1. The EDL language: AST (`dsl/ast_nodes.py`)

The parsers (`dsl/parser.py`, hand-written recursive descent, and
`dsl/antlr_builder.py`, from the ANTLR parse tree) both build this tree. The
validator (`dsl/validator.py`) and the interpreter (`dsl/interpreter.py`) walk
it. `Expr` is a recursive data type: `And`, `Or`, `Not`, `Compare` and
`Matches` contain further expressions.

```mermaid
classDiagram
    direction LR
    class Program {
        <<frozen>>
        +tuple~Rule~ rules
    }
    class Rule {
        <<frozen>>
        +str name
        +number priority
        +Expr condition
        +Dispatch dispatch
        +float within_km
        +Route route
        +float fallback_km
        +tuple~str~ notify
        +int line
    }
    class Dispatch {
        <<frozen>>
        +tuple~ResourceRequest~ requests
    }
    class ResourceRequest {
        <<frozen>>
        +int count
        +str kind
        +str capability
    }
    class Route {
        <<frozen>>
        +str unit
    }
    class Expr {
        <<union>>
    }
    class Field {
        <<frozen>>
        +tuple~str~ path
        +int line
    }
    class Literal {
        <<frozen>>
        +object value
    }
    class Compare {
        <<frozen>>
        +str op
        +Expr left
        +Expr right
    }
    class Matches {
        <<frozen>>
        +Expr target
        +str pattern
    }
    class And {
        <<frozen>>
        +Expr left
        +Expr right
    }
    class Or {
        <<frozen>>
        +Expr left
        +Expr right
    }
    class Not {
        <<frozen>>
        +Expr operand
    }

    Program "1" *-- "1..*" Rule : rules
    Rule "1" *-- "1" Expr : condition
    Rule "1" *-- "0..1" Dispatch : dispatch
    Rule "1" *-- "0..1" Route : route
    Dispatch "1" *-- "1..*" ResourceRequest : requests
    Expr <|.. Field
    Expr <|.. Literal
    Expr <|.. Compare
    Expr <|.. Matches
    Expr <|.. And
    Expr <|.. Or
    Expr <|.. Not
    Compare --> Expr : left, right
    Matches --> Expr : target
    And --> Expr : left, right
    Or --> Expr : left, right
    Not --> Expr : operand
```

## 2. Agent and engine: from text to a dispatched incident

`DispatchAgent` runs the agent loop: perceive, verify the input, decide, act,
verify the outcome. Extractors and LLM clients are interfaces (Python
`Protocol`s), so the LLM versions and the test fakes can replace the defaults.

```mermaid
classDiagram
    class Extractor {
        <<interface>>
        +extract(text) ExtractionResult
    }
    class RuleBasedExtractor {
        +extract(text) ExtractionResult
    }
    class LLMExtractor {
        +LLMClient client
        +Extractor fallback
        +int max_attempts
        +extract(text) ExtractionResult
    }
    class LLMClient {
        <<interface>>
        +complete_json(system, user, schema) dict
    }
    class AnthropicClient
    class OpenAICompatibleClient
    class FakeLLMClient
    class ExtractionResult {
        <<frozen>>
        +Mapping fields
        +tuple~str~ missing
        +tuple~Evidence~ evidence
        +str source
    }
    class Evidence {
        <<frozen>>
        +str field
        +object value
        +int start
        +int end
        +str text
    }
    class Incident {
        <<frozen>>
        +str type
        +str description
        +float lat
        +float lon
        +str location_name
        +int injured
        +int floors
        +str building
        +str condition
        +str severity
        +bool armed
        +bool hazmat
        +bool trapped
        +from_mapping(data) Incident
        +as_facts() dict
    }
    class DispatchAgent {
        +DispatchEngine engine
        +Extractor extractor
        +perceive(text) ExtractionResult
        +handle(text, overrides) AgentOutcome
        +verify_outcome(result)
    }
    class AgentOutcome {
        <<frozen>>
        +str text
        +tuple~str~ missing
        +Incident incident
        +DispatchResult result
    }
    class DispatchEngine {
        +Program program
        +str db_path
        +EventBus bus
        +from_files(paths, db_path) DispatchEngine
        +reload_program(program)
        +handle(incident) DispatchResult
        +release(incident_id) ReleaseResult
        +discharge(incident_id) BedRelease
    }
    class DispatchPlan {
        <<frozen>>
        +tuple~str~ fired_rules
        +Mapping requests
        +float radius_km
        +float fallback_km
        +str hospital_unit
        +bool route_needed
        +tuple~str~ notify
    }
    class DispatchResult {
        <<frozen>>
        +str incident_id
        +DispatchPlan plan
        +tuple~Assignment~ assignments
        +Mapping hospital
        +tuple~Shortfall~ shortfalls
        +bool escalated
        +tuple~str~ notifications
        +str hospital_shortfall
        +tuple~PendingRequest~ queued
    }
    class Assignment {
        <<frozen>>
        +str resource_id
        +str kind
        +str capability
        +str station
        +float distance_km
    }
    class Shortfall {
        <<frozen>>
        +str kind
        +str capability
        +int requested
        +int assigned
    }
    class PendingQueue {
        +requests() list
        +enqueue(...) PendingRequest
        +serve(freed_ids) list
        +cancel_incident(incident_id) list
        +check_rep()
    }
    class PendingRequest {
        <<frozen>>
        +int id
        +str incident_id
        +str kind
        +str capability
        +int count_remaining
        +float max_radius_km
        +str created_at
    }
    class ReleaseResult {
        <<frozen>>
    }
    class BedRelease {
        <<frozen>>
    }

    Extractor <|.. RuleBasedExtractor
    Extractor <|.. LLMExtractor
    LLMClient <|.. AnthropicClient
    LLMClient <|.. OpenAICompatibleClient
    LLMClient <|.. FakeLLMClient
    LLMExtractor --> LLMClient : asks
    LLMExtractor --> RuleBasedExtractor : falls back to
    Extractor ..> ExtractionResult : returns
    ExtractionResult *-- Evidence
    DispatchAgent --> Extractor
    DispatchAgent --> DispatchEngine
    DispatchAgent ..> Incident : builds
    DispatchAgent ..> AgentOutcome : returns
    DispatchEngine ..> DispatchPlan : plan_for
    DispatchEngine ..> DispatchResult : handle
    DispatchEngine ..> ReleaseResult : release
    DispatchEngine ..> BedRelease : discharge
    DispatchResult *-- DispatchPlan
    DispatchResult *-- Assignment
    DispatchResult *-- Shortfall
    DispatchResult *-- PendingRequest : queued
    PendingQueue o-- PendingRequest

    note for Incident "RI: type, building, condition, severity in their enums; description non-blank, at most 1000 chars; lat, lon in range; injured at least 0; floors None or at least 1"
    note for ExtractionResult "RI: every field valid for Incident; lat, lon, location_name all present or all absent; a required fact is missing iff not in fields; every field has evidence; source is rules, llm or llm-to-rules-fallback"
    note for DispatchPlan "RI: counts 1..10; fallback_km None or larger than radius_km; hospital_unit implies route_needed; unique (kind, capability)"
    note for DispatchResult "RI: no unit twice; assigned at most requested; shortfall iff assigned less than requested"
    note for PendingQueue "AF: rows ordered by created_at then id, oldest first. RI: count_remaining at least 1; max_radius_km above 0; checked after every mutation"
```

## 3. Runtime, API state and the AI rule assistant

```mermaid
classDiagram
    class EventBus {
        +subscribe() Subscription
        +unsubscribe(sub)
        +publish(kind, data) Event
        +subscriber_count() int
    }
    class Subscription {
        +get(timeout) Event
        +drain() list
        +close()
    }
    class Event {
        <<frozen>>
        +str kind
        +Mapping data
        +int seq
    }
    class Dispatcher {
        +start()
        +submit(incident) int
        +shutdown()
        +drain_results() list
    }
    class DispatchOutcome {
        <<frozen>>
    }
    class RaceReport {
        <<frozen>>
    }
    class RuleGenerator {
        +LLMClient client
        +int max_attempts
        +generate(policy, base) GenerationReport
    }
    class GenerationReport {
        <<frozen>>
        +str policy
        +str candidate
        +str rule_name
        +Mapping trigger_incident
        +Mapping non_trigger_incident
        +tuple~GateResult~ gates
        +int attempts
        +bool approved
        +int generation_id
        +all_passed() bool
    }
    class GateResult {
        <<frozen>>
        +int gate
        +str name
        +str status
        +str detail
    }
    class StoredGeneration {
        <<frozen>>
    }
    class ApprovedRule {
        <<frozen>>
    }
    class AppState {
        <<frozen>>
        +str db_path
        +Path rules_path
        +Path approved_rules_path
        +DispatchEngine engine
        +Extractor extractor
        +EventBus bus
        +Extractor llm_extractor
        +RuleGenerator rule_generator
    }
    class DispatchEngine

    EventBus "1" o-- "*" Subscription
    EventBus ..> Event : publishes
    Subscription ..> Event : queues
    Dispatcher ..> DispatchOutcome : result queue
    RuleGenerator ..> GenerationReport : returns
    GenerationReport *-- "4" GateResult
    AppState --> DispatchEngine
    AppState --> EventBus
    AppState --> RuleGenerator
    DispatchEngine --> EventBus : publishes after commit

    note for GenerationReport "RI: gates are parse, validate, trigger, suite in order; after the first failed gate all are skipped; approved implies all gates passed"
```

`StoredGeneration` and `ApprovedRule` (`runtime/rule_store.py`) are the audit
trail row and the approval result. `RaceReport` (`runtime/race_lab.py`) is the
outcome of one race-lab run.
