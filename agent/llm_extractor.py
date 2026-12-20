"""LLM-backed incident extractor with validation, retry, and fallback (spec §7.2).

Flow per `extract(text)` call:
    1. Call `LLMClient.complete_json(...)` with the Incident field schema.
    2. Validate returned fields against `Incident`'s field rules, resolve
       `location_name` via the gazetteer when coordinates are omitted, verify
       every evidence span appears verbatim in `text`, and construct
       `ExtractionResult(..., source="llm")`.
    3. On any validation or client error, feed the error back to the model.
       After `max_attempts` (default 3) failures, fall back to
       `RuleBasedExtractor` with `source="llm->rules-fallback"`.
"""

from __future__ import annotations

from agent.extractor import (
    REQUIRED,
    Evidence,
    ExtractionResult,
    Extractor,
    RuleBasedExtractor,
    evidence_key,
)
from agent.gazetteer import lookup_name
from agent.incident import (
    BUILDINGS,
    CONDITIONS,
    MAX_DESCRIPTION,
    SEVERITIES,
    TYPES,
    field_error,
)
from agent.llm.client import LLMClient, LLMError

DEFAULT_MAX_ATTEMPTS = 3

EXTRACTION_SCHEMA: dict[str, object] = {
    "type": "object",
    "required": ["fields", "evidence"],
    "properties": {
        "fields": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": list(TYPES)},
                "location_name": {"type": "string"},
                "lat": {"type": "number"},
                "lon": {"type": "number"},
                "injured": {"type": "integer", "minimum": 0},
                "floors": {"type": "integer", "minimum": 1},
                "building": {"type": "string", "enum": list(BUILDINGS)},
                "condition": {"type": "string", "enum": list(CONDITIONS)},
                "severity": {"type": "string", "enum": list(SEVERITIES)},
                "armed": {"type": "boolean"},
                "hazmat": {"type": "boolean"},
                "trapped": {"type": "boolean"},
            },
        },
        "evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["field", "value", "text"],
                "properties": {
                    "field": {"type": "string"},
                    "value": {},
                    "text": {"type": "string"},
                },
            },
        },
    },
}

_SYSTEM_PROMPT = (
    "You extract structured emergency dispatch facts from operator text. "
    "Only include facts actually supported by the text. Omit unknown fields "
    "(do not guess type or location). For every extracted field, include an "
    "evidence entry whose 'text' is an exact substring of the operator text. "
    "Use field='location' in evidence for location_name/lat/lon. "
    "Canonicalize Islamabad/Rawalpindi sectors (e.g. 'G-9', 'G-9/2') and "
    "landmarks (e.g. 'Blue Area', 'Saddar RWP', 'Centaurus')."
)

_ALLOWED_FIELDS: frozenset[str] = frozenset(
    {
        "type",
        "location_name",
        "lat",
        "lon",
        "injured",
        "floors",
        "building",
        "condition",
        "severity",
        "armed",
        "hazmat",
        "trapped",
    }
)


def _find_span(text: str, snippet: str) -> tuple[int, int, str] | None:
    if not snippet:
        return None
    idx = text.find(snippet)
    if idx != -1:
        return idx, idx + len(snippet), text[idx : idx + len(snippet)]
    lower_idx = text.lower().find(snippet.lower())
    if lower_idx != -1:
        return (
            lower_idx,
            lower_idx + len(snippet),
            text[lower_idx : lower_idx + len(snippet)],
        )
    return None


def _build_result(text: str, payload: dict[str, object]) -> ExtractionResult:
    raw_fields = payload.get("fields")
    raw_evidence = payload.get("evidence")
    if not isinstance(raw_fields, dict):
        raise ValueError("response must contain an object 'fields'")
    if not isinstance(raw_evidence, list):
        raise ValueError("response must contain a list 'evidence'")

    fields: dict[str, object] = {}
    for name, value in raw_fields.items():
        if name not in _ALLOWED_FIELDS:
            raise ValueError(f"unknown field {name!r}")
        if value is None:
            continue
        err = field_error(name, value)
        if err is not None:
            raise ValueError(err)
        fields[name] = value

    # Resolve place name to coordinates via gazetteer if coords were omitted.
    if "location_name" in fields and ("lat" not in fields or "lon" not in fields):
        place = lookup_name(str(fields["location_name"]))
        if place is None:
            raise ValueError(
                f"unknown location {fields['location_name']!r}; provide valid place name or lat/lon"
            )
        fields["location_name"] = place.name
        fields["lat"] = place.lat
        fields["lon"] = place.lon

    evidence: list[Evidence] = []
    for item in raw_evidence:
        if not isinstance(item, dict):
            raise ValueError("each evidence item must be an object")
        field_name = item.get("field")
        span_text = item.get("text")
        if not isinstance(field_name, str) or not isinstance(span_text, str):
            raise ValueError("evidence items require string 'field' and 'text'")
        span = _find_span(text, span_text)
        if span is None:
            raise ValueError(
                f"evidence text {span_text!r} for field {field_name!r} not found in input"
            )
        start, end, exact_text = span
        evidence.append(
            Evidence(
                field=evidence_key(field_name),
                value=item.get("value"),
                start=start,
                end=end,
                text=exact_text,
            )
        )

    missing = tuple(
        req
        for req, present in (
            ("type", "type" in fields),
            (
                "location",
                "lat" in fields and "lon" in fields and "location_name" in fields,
            ),
        )
        if not present
    )
    if not set(missing) <= set(REQUIRED):
        raise ValueError(f"unexpected missing fields {missing!r}")

    return ExtractionResult(
        fields=fields,
        missing=missing,
        evidence=tuple(evidence),
        source="llm",
    )


class LLMExtractor:
    """Extractor backed by an `LLMClient`, with bounded retries and rule fallback."""

    def __init__(
        self,
        client: LLMClient,
        *,
        fallback: Extractor | None = None,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self.client = client
        self.fallback: Extractor = fallback or RuleBasedExtractor()
        self.max_attempts = max_attempts
        self.attempts = 0
        self.fallbacks = 0

    def extract(self, text: str) -> ExtractionResult:
        """Extract incident fields using the LLM, falling back to rules on failure.

        Parameters
        ----------
        text : str
            Operator emergency description.

        Returns
        -------
        ExtractionResult
            Valid result with ``source="llm"`` on success or
            ``source="llm->rules-fallback"`` after exhausting attempts.

        Raises
        ------
        ValueError
            If `text` is blank or longer than `MAX_DESCRIPTION` characters.

        Notes
        -----
        Pre: `text` is non-blank and at most 1000 characters.
        Post: returned `ExtractionResult` satisfies its rep invariant.
        """
        if not text.strip():
            raise ValueError("text must be non-empty")
        if len(text) > MAX_DESCRIPTION:
            raise ValueError(f"text longer than {MAX_DESCRIPTION} characters")

        last_error: str | None = None
        for attempt in range(1, self.max_attempts + 1):
            self.attempts += 1
            if last_error is None:
                user_prompt = f"Operator text:\n{text}"
            else:
                user_prompt = (
                    f"Operator text:\n{text}\n\n"
                    f"Your previous attempt ({attempt - 1}) was rejected with error:\n"
                    f"{last_error}\n"
                    "Fix the issue and return a valid JSON object."
                )
            try:
                raw = self.client.complete_json(
                    _SYSTEM_PROMPT, user_prompt, EXTRACTION_SCHEMA
                )
                return _build_result(text, raw)
            except (LLMError, ValueError) as exc:
                last_error = str(exc)

        self.fallbacks += 1
        rule_result = self.fallback.extract(text)
        return ExtractionResult(
            fields=rule_result.fields,
            missing=rule_result.missing,
            evidence=rule_result.evidence,
            source="llm->rules-fallback",
        )
