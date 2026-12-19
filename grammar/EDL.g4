/*
 * EDL - Emergency Dispatch Language, ANTLR 4 grammar.
 *
 * Expresses exactly the EBNF of Assignment 2 (also in the docstring of
 * dsl/parser.py). The hand-written parser is the reference: for valid input
 * dsl/antlr_builder.py must build an identical AST, and for invalid input
 * report the first error at the same line and column.
 *
 * Context-sensitive checks that the hand-written parser makes while parsing
 * (resource count is a whole number; each clause at most once, except
 * NOTIFY; at least one rule) are not context-free in a convenient way, so
 * dsl/antlr_builder.py makes them in a parse listener, at the same token.
 *
 * Keywords are case-sensitive: structure and logic keywords are upper case,
 * `true false km hospital unit` are lower case; `Rule` or `when` are plain
 * identifiers.
 *
 * Regenerate: scripts/gen_parser.sh
 */
grammar EDL;

// ---------------------------------------------------------------- parser

program     : rule_* EOF ;              // "no rules" is reported by the builder

rule_       : RULE IDENT (PRIORITY NUMBER)? ':' WHEN expr clause* END ;

clause      : dispatch | within | route | fallback | notify ;

dispatch    : DISPATCH request (',' request)* ;
request     : NUMBER IDENT (WITH STRING)? ;
within      : WITHIN NUMBER KM ;
route       : ROUTE TO HOSPITAL (WITH UNIT STRING)? ;
fallback    : FALLBACK RADIUS NUMBER KM ;
notify      : NOTIFY STRING ;

// precedence: NOT > AND > OR
expr        : andExpr (OR andExpr)* ;
andExpr     : notExpr (AND notExpr)* ;
notExpr     : NOT notExpr | comparison ;
comparison  : operand (COMPARE_OP operand | MATCHES STRING)? ;
operand     : field | NUMBER | STRING | TRUE | FALSE | '(' expr ')' ;
field       : IDENT ('.' IDENT)* ;

// ---------------------------------------------------------------- lexer
// Keywords come before IDENT: on equal length the first rule wins.

RULE        : 'RULE' ;
PRIORITY    : 'PRIORITY' ;
WHEN        : 'WHEN' ;
DISPATCH    : 'DISPATCH' ;
WITH        : 'WITH' ;
WITHIN      : 'WITHIN' ;
ROUTE       : 'ROUTE' ;
TO          : 'TO' ;
FALLBACK    : 'FALLBACK' ;
RADIUS      : 'RADIUS' ;
NOTIFY      : 'NOTIFY' ;
END         : 'END' ;
AND         : 'AND' ;
OR          : 'OR' ;
NOT         : 'NOT' ;
MATCHES     : 'MATCHES' ;
TRUE        : 'true' ;
FALSE       : 'false' ;
KM          : 'km' ;
HOSPITAL    : 'hospital' ;
UNIT        : 'unit' ;

COMPARE_OP  : '==' | '!=' | '>=' | '<=' | '>' | '<' ;

// Python's str.isalpha / str.isalnum, as used by the hand-written lexer.
IDENT       : [\p{L}_] [\p{L}\p{N}_]* ;

// ASCII digits only; "10." is NUMBER 10 followed by '.'.
NUMBER      : [0-9]+ ('.' [0-9]+)? ;

// No escapes; a string may not span lines.
STRING      : '"' ~["\n]* '"' ;

COMMENT     : '#' ~[\n]* -> skip ;
WS          : [ \t\r\n]+ -> skip ;
