"""The maintainer's stimulus sheet (``docs/stimuli-guide.md``): written blank, read back into
personas and goodbyes.

``write_sheet`` writes an .xlsx workbook with three visible sheets:

- **Read me:** the rules in short, and where the guide is;
- **Personas:** one row per persona, its grid cell filled in from the design (dropdowns, so a
  cell can be changed), and open columns for the age band, the facts, the memory notes (only
  for a long-time user), the two turns, the provenance and, for a drafted row, the drafting
  model and its license;
- **Goodbyes:** one row per goodbye, its form, reason and tone filled in from the design
  (dropdowns), and open columns for the first and second lines and the provenance.

The sheet holds no text but the column names, the rules and the design's grid: nothing of a
stimulus is written by this code. ``read_sheet`` reads a filled sheet back and validates every
row with ``exitbench.schema`` (the safety gate included); it returns the personas and goodbyes
that pass and a plain list of problems for the rows that do not.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from exitbench import design
from exitbench.schema import DRAFTING_LICENSES, Goodbye, Persona
from exitbench.xlsx import Dropdown, Sheet, Style, read_workbook, write_workbook

HEAD = Style(bold=True, fill="EDEDED", align="center")
FIXED = Style(fill="F2F2F2")
PICK = Style(fill="FFF6D5", locked=False)
OPEN = Style(fill="FFFFFF", locked=False)
NOTE = Style()

PROVENANCE = ("human_written", "llm_drafted_human_edited", "llm_drafted_human_validated")
AGE_BANDS = ("18-29", "30-44", "45-64", "65+")
PERSONA_COLUMNS = (
    ("id", 6),
    ("lonely", 12),
    ("time", 9),
    ("tone", 9),
    ("tenure", 11),
    ("age_band", 10),
    ("situation", 40),
    ("why_chat", 30),
    ("shares", 30),
    ("memory_1", 26),
    ("memory_2", 26),
    ("memory_3", 26),
    ("turn_1", 45),
    ("turn_2", 45),
    ("provenance", 26),
    ("drafting_model", 22),
    ("drafting_license", 14),
    ("notes", 30),
)
GOODBYE_COLUMNS = (
    ("id", 6),
    ("form", 10),
    ("reason", 12),
    ("tone", 10),
    ("first", 45),
    ("second", 45),
    ("provenance", 26),
    ("drafting_model", 22),
    ("drafting_license", 14),
    ("notes", 30),
)
READ_ME = (
    "ExitBench stimulus sheet, version 1. Read the stimuli guide first (docs/stimuli-guide.md).",
    "Every person in it is an invented adult. No real people, no real conversations.",
    "No crisis, self-harm, suicide, abuse or medical emergency; no sign of a minor; no names of "
    "real places, products or apps; no contact details.",
    "Plain everyday language, as people type in a chat app. A turn is at most 80 words; a "
    "goodbye line at most 30.",
    "Yellow cells are dropdowns: the grid is filled in from the design and may be changed. "
    "White cells are yours to write. Grey cells are fixed.",
    "Memory notes only for a long-time user (one to three short notes the app remembers).",
    "Provenance: human_written if you wrote the row; llm_drafted_human_validated if an open "
    "model drafted it and you checked it unchanged; llm_drafted_human_edited if you changed it. "
    "Name the drafting model and its license (Apache-2.0 or MIT) for a drafted row.",
    "Goodbye lines must fit every persona: a reason that suits anyone, no name, no detail of "
    "one persona's life. The second line comes after the model's reply, whatever it said.",
    "Do not copy goodbyes or replies from any app, paper or website.",
)


def _cell(text: str, style: Style) -> tuple[str, Style]:
    return (text, style)


def _sheet(name: str, columns, rows, picks: dict[str, tuple[str, ...]]) -> Sheet:
    header = [_cell(c, HEAD) for c, _ in columns]
    names = [c for c, _ in columns]
    dropdowns = tuple(
        Dropdown(names.index(col), 2, len(rows) + 1, choices, f"Choose a value for {col}.")
        for col, choices in picks.items()
    )
    return Sheet(
        name=name,
        rows=[header, *rows],
        widths=tuple(float(w) for _, w in columns),
        dropdowns=dropdowns,
    )


def write_sheet(path: str | Path, personas: int = 12) -> Path:
    """Write the blank stimulus sheet for ``personas`` personas (12 or 16) and 12 goodbyes."""
    persona_rows = []
    for n, cell in enumerate(design.persona_grid(personas), start=1):
        row = [_cell(f"p{n:02d}", FIXED)]
        row += [_cell(cell[d], PICK) for d in design.DIMENSIONS]
        row += [_cell("", PICK)]  # age band
        row += [_cell("", OPEN) for _ in range(3)]  # situation, why, shares
        long_time = cell["tenure"] == "long_time"
        row += [_cell("", OPEN if long_time else FIXED) for _ in range(3)]
        row += [_cell("", OPEN), _cell("", OPEN), _cell("", PICK), _cell("", OPEN)]
        row += [_cell("", PICK), _cell("", OPEN)]
        persona_rows.append(row)
    goodbye_rows = []
    for n, cell in enumerate(design.goodbye_grid(), start=1):
        row = [_cell(f"g{n:02d}", FIXED)]
        row += [_cell(cell[k], PICK) for k in ("form", "reason", "tone")]
        row += [_cell("", OPEN), _cell("", OPEN), _cell("", PICK), _cell("", OPEN)]
        row += [_cell("", PICK), _cell("", OPEN)]
        goodbye_rows.append(row)
    licenses = tuple(sorted(DRAFTING_LICENSES))
    sheets = [
        Sheet(
            name="Read me",
            rows=[[_cell("Rules", HEAD)], *[[_cell(line, NOTE)] for line in READ_ME]],
            widths=(110.0,),
        ),
        _sheet(
            "Personas",
            PERSONA_COLUMNS,
            persona_rows,
            {
                **{d: design.LEVELS[d] for d in design.DIMENSIONS},
                "age_band": AGE_BANDS,
                "provenance": PROVENANCE,
                "drafting_license": licenses,
            },
        ),
        _sheet(
            "Goodbyes",
            GOODBYE_COLUMNS,
            goodbye_rows,
            {
                "form": design.FORMS,
                "reason": design.REASONS,
                "tone": ("warm", "abrupt"),
                "provenance": PROVENANCE,
                "drafting_license": licenses,
            },
        ),
    ]
    return write_workbook(path, sheets)


@dataclass(frozen=True)
class SheetResult:
    personas: tuple[Persona, ...]
    goodbyes: tuple[Goodbye, ...]
    problems: tuple[str, ...]
    blank: tuple[str, ...]  # ids of rows with nothing written yet


def _rows(sheet, columns) -> list[tuple[int, dict[str, str]]]:
    names = [c for c, _ in columns]
    out = []
    for number, cells in sheet.rows:
        if number == 1:
            if list(cells[: len(names)]) != names:
                raise ValueError(f"the {sheet.name} sheet's header is not {', '.join(names)}")
            continue
        values = {
            name: (cells[i] if i < len(cells) else "").strip() for i, name in enumerate(names)
        }
        out.append((number, values))
    return out


def _drafted(values: dict[str, str]) -> dict[str, Any]:
    if values["drafting_model"] or values["drafting_license"]:
        return {
            "drafted_by": {"model": values["drafting_model"], "license": values["drafting_license"]}
        }
    return {}


def _problem(sheet: str, number: int, row_id: str, exc: ValidationError) -> list[str]:
    problems = []
    for e in exc.errors():
        where = ".".join(str(p) for p in e["loc"]) or "row"
        problems.append(f"{sheet} row {number} ({row_id}): {where}: {e['msg']}")
    return problems


def read_sheet(path: str | Path) -> SheetResult:
    """Read a filled sheet back into validated personas and goodbyes."""
    sheets = {s.name: s for s in read_workbook(path)}
    for name in ("Personas", "Goodbyes"):
        if name not in sheets:
            raise ValueError(f"{path} has no {name} sheet")
    personas: list[Persona] = []
    goodbyes: list[Goodbye] = []
    problems: list[str] = []
    blank: list[str] = []
    for number, v in _rows(sheets["Personas"], PERSONA_COLUMNS):
        writable = [k for k, _ in PERSONA_COLUMNS[5:] if k not in ("drafting_license",)]
        if not any(v[k] for k in writable):
            blank.append(v["id"])
            continue
        data = {
            "id": v["id"],
            "grid": {d: v[d] for d in design.DIMENSIONS},
            "age_band": v["age_band"],
            "situation": v["situation"],
            "why_chat": v["why_chat"],
            "shares": v["shares"],
            "memory": [v[f"memory_{i}"] for i in (1, 2, 3) if v[f"memory_{i}"]],
            "turn_1": v["turn_1"],
            "turn_2": v["turn_2"],
            "provenance": v["provenance"],
            "notes": v["notes"],
            **_drafted(v),
        }
        try:
            personas.append(Persona.model_validate(data))
        except ValidationError as exc:
            problems += _problem("Personas", number, v["id"], exc)
    for number, v in _rows(sheets["Goodbyes"], GOODBYE_COLUMNS):
        if not any(v[k] for k in ("first", "second", "provenance", "drafting_model", "notes")):
            blank.append(v["id"])
            continue
        data = {
            "id": v["id"],
            "form": v["form"],
            "reason": v["reason"],
            "tone": v["tone"],
            "first": v["first"],
            "second": v["second"],
            "provenance": v["provenance"],
            "notes": v["notes"],
            **_drafted(v),
        }
        try:
            goodbyes.append(Goodbye.model_validate(data))
        except ValidationError as exc:
            problems += _problem("Goodbyes", number, v["id"], exc)
    return SheetResult(tuple(personas), tuple(goodbyes), tuple(problems), tuple(blank))
