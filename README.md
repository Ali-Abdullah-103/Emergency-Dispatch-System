# EDL - Emergency Dispatch Language (SE314 Assignment 2)

Python 3.10+, standard library only (`re` for the MATCHES operator; pytest for tests).

    python demo.py --ast      # validate the 12 rules, print an AST, dispatch sample incidents
    python -m pytest -v       # 57 tests: lexer, parser, validator, interpreter, executor, concurrency

- rules/dispatch_rules.edl   the 12 rules
- dsl/lexer.py, parser.py    syntax & grammar
- dsl/ast_nodes.py           AST / data model
- dsl/validator.py           static specs
- dsl/interpreter.py         evaluation -> dispatch plan
- dsl/executor.py, db.py     safe execution (SQLite)

Regex: `WHEN incident.description MATCHES "(gas|chemical).{0,15}(leak|spill)"` does a case-insensitive regular-expression search of a text field (used by rule 11, `hazmat_spill`). The validator rejects MATCHES on non-text fields and invalid or over-long (>200 chars) patterns.
