"""Evaluate RuleBasedExtractor (and optional LLMExtractor) on the 40-sentence set.

Run from the repository root:
    python scripts/eval_extractors.py

Reads ``tests/data/extraction_eval.jsonl``, computes per-field accuracy and
exact-match rate (plus LLM retry/fallback counts when a provider is configured),
prints the summary table, and writes ``docs/eval_results.md``.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.extractor import Extractor, RuleBasedExtractor
from agent.llm.client import client_from_env
from agent.llm_extractor import LLMExtractor
from runtime.env_file import load_env_file

DEFAULT_EVAL_PATH = ROOT / "tests" / "data" / "extraction_eval.jsonl"
DEFAULT_OUTPUT_PATH = ROOT / "docs" / "eval_results.md"

EVAL_FIELDS: tuple[str, ...] = (
    "type",
    "location_name",
    "injured",
    "floors",
    "building",
    "condition",
    "severity",
    "armed",
    "hazmat",
    "trapped",
)


@dataclass(frozen=True)
class EvalCase:
    """One labelled sentence from ``tests/data/extraction_eval.jsonl``."""

    id: int
    text: str
    expected: Mapping[str, object]
    missing: tuple[str, ...]
    tags: tuple[str, ...]


@dataclass(frozen=True)
class EvalMetrics:
    """Aggregated evaluation scores for one extractor."""

    name: str
    total: int
    exact_matches: int
    field_correct: Mapping[str, int]
    field_total: Mapping[str, int]
    retries: int = 0
    fallbacks: int = 0
    failures: tuple[str, ...] = ()

    @property
    def exact_match_rate(self) -> float:
        return self.exact_matches / self.total if self.total else 0.0

    @property
    def field_accuracy(self) -> dict[str, float]:
        return {
            field: (
                self.field_correct[field] / self.field_total[field]
                if self.field_total[field]
                else 0.0
            )
            for field in EVAL_FIELDS
        }


def load_eval_cases(path: Path = DEFAULT_EVAL_PATH) -> list[EvalCase]:
    """Load labelled evaluation cases from a JSONL file.

    Notes
    -----
    Pre: `path` exists and contains one JSON object per non-empty line.
    Post: returns cases in file order.
    """
    cases: list[EvalCase] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        raw = json.loads(stripped)
        cases.append(
            EvalCase(
                id=int(raw["id"]),
                text=str(raw["text"]),
                expected=dict(raw.get("expected", {})),
                missing=tuple(raw.get("missing", ())),
                tags=tuple(raw.get("tags", ())),
            )
        )
    return cases


def evaluate_extractor(
    extractor: Extractor,
    cases: Sequence[EvalCase],
    *,
    name: str,
) -> EvalMetrics:
    """Run `extractor` over `cases` and compute per-field and exact-match metrics.

    Notes
    -----
    Pre: none. Post: database is untouched; retries/fallbacks are recorded if
    `extractor` is an `LLMExtractor`.
    """
    field_correct: dict[str, int] = {f: 0 for f in EVAL_FIELDS}
    field_total: dict[str, int] = {f: 0 for f in EVAL_FIELDS}
    exact_matches = 0
    failures: list[str] = []

    start_attempts = extractor.attempts if isinstance(extractor, LLMExtractor) else 0
    start_fallbacks = extractor.fallbacks if isinstance(extractor, LLMExtractor) else 0

    for case in cases:
        result = extractor.extract(case.text)
        case_ok = sorted(result.missing) == sorted(case.missing)
        for field in EVAL_FIELDS:
            if field not in case.expected:
                continue
            field_total[field] += 1
            actual = result.fields.get(field)
            exp = case.expected[field]
            if actual == exp:
                field_correct[field] += 1
            else:
                case_ok = False
        if case_ok:
            exact_matches += 1
        else:
            failures.append(f"#{case.id}: {case.text!r}")

    if isinstance(extractor, LLMExtractor):
        total_attempts = extractor.attempts - start_attempts
        retries = max(0, total_attempts - len(cases))
        fallbacks = extractor.fallbacks - start_fallbacks
    else:
        retries = 0
        fallbacks = 0

    return EvalMetrics(
        name=name,
        total=len(cases),
        exact_matches=exact_matches,
        field_correct=field_correct,
        field_total=field_total,
        retries=retries,
        fallbacks=fallbacks,
        failures=tuple(failures),
    )


def render_markdown(results: Sequence[EvalMetrics]) -> str:
    """Render evaluation metrics as a Markdown comparison table.

    Notes
    -----
    Pre: `results` is non-empty. Post: returns UTF-8-safe Markdown text.
    """
    headers = ["Field", *(r.name for r in results)]
    lines = [
        "# Extractor Evaluation Results",
        "",
        "Dataset: `tests/data/extraction_eval.jsonl` "
        f"({results[0].total} sentences, including 5 mixed English/Roman Urdu).",
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---", *("---" for _ in results)]) + " |",
    ]
    for field in EVAL_FIELDS:
        cells = [field]
        for r in results:
            tot = r.field_total[field]
            cor = r.field_correct[field]
            pct = (cor / tot * 100.0) if tot else 0.0
            cells.append(f"{cor}/{tot} ({pct:.1f}%)")
        lines.append("| " + " | ".join(cells) + " |")

    exact_cells = ["**Exact match**"]
    for r in results:
        exact_cells.append(
            f"**{r.exact_matches}/{r.total} ({r.exact_match_rate * 100.0:.1f}%)**"
        )
    lines.append("| " + " | ".join(exact_cells) + " |")
    lines.append(
        "| " + " | ".join(["Retries", *(str(r.retries) for r in results)]) + " |"
    )
    lines.append(
        "| " + " | ".join(["Fallbacks", *(str(r.fallbacks) for r in results)]) + " |"
    )

    for r in results:
        if r.failures:
            lines.extend(["", f"## Misses — {r.name} ({len(r.failures)})", ""])
            for item in r.failures:
                lines.append(f"- {item}")

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    """Run offline rule-based eval, plus LLM eval when a provider is configured."""
    cases = load_eval_cases(DEFAULT_EVAL_PATH)
    results = [evaluate_extractor(RuleBasedExtractor(), cases, name="rule-based")]

    load_env_file(ROOT / ".env")
    llm_client = client_from_env()
    if llm_client is not None:
        llm_extractor = LLMExtractor(llm_client)
        results.append(evaluate_extractor(llm_extractor, cases, name="llm"))
    else:
        print("LLM provider not configured; skipping LLM evaluation.")

    markdown = render_markdown(results)
    DEFAULT_OUTPUT_PATH.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
