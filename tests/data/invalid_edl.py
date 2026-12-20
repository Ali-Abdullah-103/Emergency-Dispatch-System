"""Corpus of invalid EDL snippets for the differential parser tests (M3).

Each entry: (id, source, line, col) where (line, col) is where BOTH parsers must
report the first DSLSyntaxError. Positions were taken from the hand-written
parser (the reference implementation) and checked by hand.
"""

OK = 'NOTIFY "x" END'

INVALID: list[tuple[str, str, int, int]] = [
    (
        "missing_end",
        'RULE r: WHEN incident.type == "fire" DISPATCH 2 fire_truck',
        1,
        59,
    ),
    ("missing_colon", "RULE r WHEN incident.trapped " + OK, 1, 8),
    (
        "fractional_count",
        "RULE r: WHEN incident.trapped DISPATCH 1.5 ambulance END",
        1,
        40,
    ),
    (
        "fractional_count_then_error",
        "RULE r: WHEN incident.trapped DISPATCH 1.5 WITHIN END",
        1,
        40,
    ),
    (
        "duplicate_within",
        "RULE r: WHEN incident.trapped WITHIN 5 km WITHIN 6 km DISPATCH 1 fire_truck END",
        1,
        43,
    ),
    (
        "duplicate_then_error",
        "RULE r: WHEN incident.trapped\n  DISPATCH 1 fire_truck\n  DISPATCH 2 ambulance\n  WITHIN km\nEND",
        3,
        3,
    ),
    (
        "unterminated_string",
        'RULE r: WHEN incident.type == "fire NOTIFY "x" END',
        1,
        46,
    ),
    ("unterminated_string_eof", 'RULE r: WHEN incident.trapped NOTIFY "x', 1, 38),
    (
        "matches_needs_string",
        "RULE r: WHEN incident.description MATCHES incident.type " + OK,
        1,
        43,
    ),
    ("empty_program", "", 1, 1),
    ("only_comments", "# nothing here\n   # still nothing\n", 1, 1),
    ("bad_character", "RULE a @", 1, 8),
    (
        "lexer_error_beats_parser_error",
        "RULE r WHEN incident.trapped\n" + OK + "\n@",
        3,
        1,
    ),
    ("single_equals", "RULE r: WHEN incident.injured = 3 " + OK, 1, 31),
    ("bang_alone", "RULE r: WHEN ! incident.armed " + OK, 1, 14),
    ("lowercase_keyword", "rule r: WHEN incident.trapped " + OK, 1, 1),
    ("missing_when", "RULE r: incident.trapped " + OK, 1, 9),
    (
        "unbalanced_paren",
        "RULE r: WHEN (incident.trapped OR incident.armed " + OK,
        1,
        50,
    ),
    ("missing_count", "RULE r: WHEN incident.trapped DISPATCH fire_truck END", 1, 40),
    (
        "missing_km",
        "RULE r: WHEN incident.trapped DISPATCH 1 fire_truck WITHIN 5 END",
        1,
        62,
    ),
    ("route_missing_to", "RULE r: WHEN incident.trapped ROUTE hospital END", 1, 37),
    (
        "fallback_missing_radius",
        "RULE r: WHEN incident.trapped DISPATCH 1 fire_truck WITHIN 5 km FALLBACK 10 km END",
        1,
        74,
    ),
    (
        "route_with_missing_unit",
        'RULE r: WHEN incident.trapped ROUTE TO hospital WITH "burns" END',
        1,
        54,
    ),
    (
        "notify_needs_string",
        "RULE r: WHEN incident.trapped NOTIFY supervisor END",
        1,
        38,
    ),
    (
        "trailing_comma",
        "RULE r: WHEN incident.trapped DISPATCH 1 ambulance, END",
        1,
        53,
    ),
    ("empty_condition", "RULE r: WHEN DISPATCH 1 ambulance END", 1, 14),
    ("dangling_dot", "RULE r: WHEN incident. " + OK, 1, 24),
    ("keyword_as_field", "RULE r: WHEN incident.unit " + OK, 1, 23),
    ("number_as_rule_name", "RULE 5: WHEN incident.trapped " + OK, 1, 6),
    (
        "number_then_dot",
        "RULE r: WHEN incident.trapped DISPATCH 1 fire_truck WITHIN 10. km END",
        1,
        62,
    ),
    ("stray_end", "RULE r: WHEN incident.trapped " + OK + " END", 1, 46),
    (
        "error_in_second_rule",
        "RULE a: WHEN incident.trapped "
        + OK
        + "\n\n# second rule\nRULE b PRIORITY 5:\n  WHEN incident.armed\n  DISPATCH 2 police_unit WITH armed_response\nEND",
        6,
        31,
    ),
    ("comparison_without_right", "RULE r: WHEN incident.injured > " + OK, 1, 33),
    (
        "unicode_superscript_digit",
        "RULE r PRIORITY \u00b2: WHEN incident.trapped " + OK,
        1,
        17,
    ),
    (
        "arabic_indic_digit",
        "RULE r PRIORITY \u0663: WHEN incident.trapped " + OK,
        1,
        17,
    ),
    (
        "crlf_error_on_line_3",
        'RULE r:\r\n  WHEN incident.trapped\r\n  NOTIFY "x" "y"\r\nEND',
        3,
        14,
    ),
    # BUG-007: a comparison operator as the very last character crashed the
    # hand-written lexer with IndexError instead of DSLSyntaxError.
    ("trailing_greater_than", "RULE r: WHEN incident.injured >", 1, 32),
    ("trailing_less_than", "RULE r: WHEN incident.injured <", 1, 32),
    ("lone_less_than", "<", 1, 1),
]
