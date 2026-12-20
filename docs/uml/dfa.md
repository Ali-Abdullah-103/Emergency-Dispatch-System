# DFA lexer: state diagram

`dsl/dfa_lexer.py` recognises EDL tokens with a deterministic finite automaton.
The transition table is data (`TRANSITIONS`), and the diagram below is generated
from it by `to_mermaid()`. `tests/test_dfa_lexer.py` fails if they differ, so
after changing the table, regenerate the diagram with:

```bash
python -c "from dsl.dfa_lexer import to_mermaid; print(to_mermaid())"
```

```mermaid
stateDiagram-v2
    direction LR
    [*] --> START
    START --> WS: SPACE, NEWLINE
    START --> COMMENT: HASH
    START --> IDENT: LETTER
    START --> NUM: DIGIT
    START --> STR: QUOTE
    START --> LT: LT
    START --> GT: GT
    START --> EQ: EQ
    START --> BANG: BANG
    START --> PUNCT: DOT, PUNCT
    WS --> WS: SPACE, NEWLINE
    COMMENT --> COMMENT: any except NEWLINE
    IDENT --> IDENT: LETTER, DIGIT, ALNUM
    NUM --> NUM: DIGIT
    NUM --> NUM_DOT: DOT
    NUM_DOT --> FRAC: DIGIT
    FRAC --> FRAC: DIGIT
    STR --> STR: any except NEWLINE, QUOTE
    STR --> STR_END: QUOTE
    LT --> LE: EQ
    GT --> GE: EQ
    EQ --> EQ_EQ: EQ
    BANG --> NEQ: EQ
    WS --> [*]: skip
    COMMENT --> [*]: skip
    IDENT --> [*]: KEYWORD or IDENT
    NUM --> [*]: NUMBER
    FRAC --> [*]: NUMBER
    STR_END --> [*]: STRING
    LT --> [*]: OP
    LE --> [*]: OP
    GT --> [*]: OP
    GE --> [*]: OP
    EQ_EQ --> [*]: OP
    NEQ --> [*]: OP
    PUNCT --> [*]: PUNCT
```

An edge to `[*]` marks an accepting state and the token it produces. A state
with no outgoing edge for the next character's class is where the automaton
stops.

## Character classes

The automaton reads character classes, not characters (`char_class`):

| Class | Characters |
|---|---|
| `LETTER` | any letter (`str.isalpha`, so `é` too) or `_` |
| `DIGIT` | ASCII `0`–`9` only (BUG-002) |
| `ALNUM` | other letters-or-digits such as `²` and `٣`: allowed inside identifiers, never at the start |
| `SPACE` | space, tab, carriage return |
| `NEWLINE` | line feed |
| `HASH` | `#` |
| `QUOTE` | `"` |
| `DOT` | `.` |
| `PUNCT` | `:` `,` `(` `)` |
| `LT`, `GT`, `EQ`, `BANG` | `<`, `>`, `=`, `!` |
| `OTHER` | anything else, which no state accepts |

## Maximal munch

`tokenize` follows transitions from `START` as far as it can, then emits the
longest prefix that ended in an accepting state and starts again after it.

- `12.5`: `START → NUM → NUM_DOT → FRAC`, one NUMBER token.
- `12.x`: `START → NUM → NUM_DOT`, then `x` has no move. `NUM_DOT` is not
  accepting, so the lexer backs up to the last accepting state, `NUM`. That
  gives NUMBER `12`, then `.` (PUNCT) and `x` (IDENT).
- `<=`: `START → LT → LE` gives one OP. `<` followed by anything else stops in
  `LT`, which gives OP `<`.
- `=` or `!` alone stops in `EQ` or `BANG`, which are not accepting. No prefix
  was accepted, so the result is "unexpected character" at that character.
- An unclosed `"` stops in `STR` (on a newline or at the end of the input). The
  error for `STR` is "unterminated string" at the opening quote.

Identifiers and keywords share the `IDENT` state. A finished word is a KEYWORD
when it is in `dsl.lexer.KEYWORDS`, which keeps the automaton small: 18 states
instead of one chain of states per keyword.

## Same tokens as the hand-written lexer

The hand-written lexer (`dsl/lexer.py`) remains the one the parser uses. The
DFA lexer must agree with it exactly: the same tokens, values, value types,
lines and columns, or the same error at the same place. The tests check this on:
- both rule files;
- every valid and invalid parser test snippet;
- 2000 seeded random strings over the EDL alphabet.

This comparison found BUG-007 in the hand-written lexer (see `docs/BUGS.md`).
