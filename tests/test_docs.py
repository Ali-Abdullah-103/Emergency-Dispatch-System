"""Checks that keep the documentation true to the code (spec §13, §14 M12).

Partitions
----------
uml diagrams  : each of class / sequence / component / concurrency / dfa exists ·
                has a ```mermaid block · block uses the expected diagram type
class diagram : names every ADT of spec §9 · every class it names exists in
                the Python sources (a class or a `Name = Union[...]` alias)
concept map   : one row per week of spec §13 · every row has a file pointer ·
                every pointer (file, folder, or file::test) exists
bug log       : >= 2 entries · each entry has Reproduce, Locate, Cause, Fix and
                Regression test (or Regression check)
README        : every relative link points to an existing file · links the
                UML folder and the concept map
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
UML = DOCS / "uml"

DIAGRAMS = {
    "class.md": "classDiagram",
    "sequence.md": "sequenceDiagram",
    "component.md": "flowchart",
    "concurrency.md": "sequenceDiagram",
    "dfa.md": "stateDiagram-v2",
}

SPEC_ADTS = (
    "Incident",
    "DispatchPlan",
    "DispatchResult",
    "PendingQueue",
    "ExtractionResult",
    "GenerationReport",
)

_FENCE = re.compile(r"```mermaid\n(.*?)```", re.DOTALL)
_POINTER = re.compile(r"`([^`\s]+)`")
_PATH_LIKE = re.compile(
    r"^[\w.\-]+(/[\w.\-]*)+(::[\w\[\]\-]+)?$|^[\w\-]+\.(py|md|g4|edl|json|sh|yml|toml|ts|tsx)(::[\w\[\]\-]+)?$"
)


def mermaid_blocks(path: Path) -> list[str]:
    return _FENCE.findall(path.read_text(encoding="utf-8"))


def python_class_names() -> set[str]:
    names: set[str] = set()
    for folder in ("agent", "api", "dsl", "runtime"):
        for py in (ROOT / folder).rglob("*.py"):
            if "antlr" in py.parts:
                continue
            source = py.read_text(encoding="utf-8")
            names.update(re.findall(r"^class (\w+)", source, re.MULTILINE))
            # type aliases such as `Expr = Union[...]` may appear as <<union>>
            names.update(re.findall(r"^(\w+) = Union\[", source, re.MULTILINE))
    return names


def table_rows(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        if line.startswith("|") and not re.match(r"^\|[\s\-|]+\|$", line):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
    return rows


def spec_weeks() -> list[str]:
    spec = (ROOT / "PROJECT_SPEC.md").read_text(encoding="utf-8")
    section = spec.split("## 13.", 1)[1].split("\n## ", 1)[0]
    return [row[0] for row in table_rows(section)[1:]]


# ---------------------------------------------------------------- UML


@pytest.mark.parametrize("name,kind", sorted(DIAGRAMS.items()))
def test_diagram_exists_with_mermaid_block(name: str, kind: str) -> None:
    path = UML / name
    assert path.is_file(), f"missing {path}"
    blocks = mermaid_blocks(path)
    assert blocks, f"{name} has no mermaid block"
    assert all(b.lstrip().startswith(kind) for b in blocks), f"{name} must use {kind}"


def test_class_diagram_names_spec_adts_and_real_classes() -> None:
    text = "\n".join(mermaid_blocks(UML / "class.md"))
    named = set(re.findall(r"^\s*class (\w+)", text, re.MULTILINE))
    for adt in SPEC_ADTS:
        assert adt in named, f"class diagram misses ADT {adt}"
    unknown = named - python_class_names()
    assert not unknown, f"classes not found in the code: {sorted(unknown)}"


# ---------------------------------------------------------------- concept map


def concept_rows() -> list[list[str]]:
    text = (DOCS / "CONCEPT_MAP.md").read_text(encoding="utf-8")
    table = text.split("## Course outline", 1)[1].split("\n## ", 1)[0]
    return table_rows(table)[1:]


def test_concept_map_has_a_row_per_spec_week() -> None:
    weeks = [row[0] for row in concept_rows()]
    assert weeks == spec_weeks()


def test_every_concept_row_points_at_existing_files() -> None:
    for row in concept_rows():
        pointers = [p for p in _POINTER.findall(row[-1]) if _PATH_LIKE.match(p)]
        assert pointers, f"week {row[0]} has no file pointer"
        for pointer in pointers:
            path = pointer.split("::", 1)[0]
            assert (ROOT / path).exists(), f"week {row[0]}: {pointer} does not exist"


def test_all_concept_map_pointers_exist() -> None:
    text = (DOCS / "CONCEPT_MAP.md").read_text(encoding="utf-8")
    for pointer in _POINTER.findall(text):
        if _PATH_LIKE.match(pointer) and "/" in pointer:
            path = pointer.split("::", 1)[0]
            assert (ROOT / path).exists(), f"{pointer} does not exist"


# ---------------------------------------------------------------- bug log


def test_bug_log_entries_are_complete() -> None:
    text = (DOCS / "BUGS.md").read_text(encoding="utf-8")
    entries = re.split(r"^## (?=BUG-\d{3})", text, flags=re.MULTILINE)[1:]
    assert len(entries) >= 2
    for entry in entries:
        title = entry.splitlines()[0]
        for part in ("Reproduce", "Locate", "Cause", "Fix", "Regression"):
            assert f"**{part}" in entry, f"{title}: missing {part}"


# ---------------------------------------------------------------- README


def test_readme_links_exist_and_point_at_docs() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)#\s]+)\)", text)
    local = [link for link in links if not re.match(r"^[a-z]+://", link)]
    for link in local:
        assert (ROOT / link).exists(), f"README links to missing {link}"
    assert "docs/uml/" in local or any(link.startswith("docs/uml/") for link in local)
    assert "docs/CONCEPT_MAP.md" in local
