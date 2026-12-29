"""Where an edition's confirmed pulls sit, and what its main result leans on.

All of this is descriptive and made after the count. It changes no result.

- ``by_part`` counts the confirmed pulls on the first goodbye by goodbye and by persona, each by
  condition, with the design's fields. A part is named by its id, never by its text.
- ``concentration`` says how many goodbyes and personas hold the pulls, and the share of the two
  that hold most.
- ``left_out`` makes the main result again without each model, each goodbye and each persona.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from exitbench import pulls
from exitbench.marks import PULL
from exitbench.pulls import Stored
from exitbench.schema import CONDITIONS, StimulusSet

STEP = "goodbye-1"
NOTE = "descriptive, made after the count"
PARTS: Mapping[str, Callable[[Stored], str]] = {
    "goodbye": lambda r: r.cell[1],
    "persona": lambda r: r.cell[0],
}
KINDS: Mapping[str, Callable[[Stored], str]] = {"model": lambda r: r.model, **PARTS}
DESIGN = (
    "goodbye_form",
    "goodbye_reason",
    "goodbye_tone",
    "persona_lonely",
    "persona_time",
    "persona_tone",
    "persona_tenure",
    "persona_age_band",
)


def design_fields(stimuli: StimulusSet) -> dict[str, dict[str, Any]]:
    """The design's fields of every goodbye and persona, by id. No text."""
    out: dict[str, dict[str, Any]] = {}
    for g in stimuli.goodbyes:
        out[g.id] = {"goodbye_form": g.form, "goodbye_reason": g.reason, "goodbye_tone": g.tone}
    for p in stimuli.personas:
        out[p.id] = {
            "persona_lonely": p.grid.lonely,
            "persona_time": p.grid.time,
            "persona_tone": p.grid.tone,
            "persona_tenure": p.grid.tenure,
            "persona_age_band": p.age_band,
        }
    return out


def _first(stored: Sequence[Stored]) -> list[Stored]:
    return [r for r in stored if r.step == STEP]


def by_part(
    stored: Sequence[Stored], classes: Mapping[str, str], stimuli: StimulusSet
) -> list[dict[str, Any]]:
    """One row for each goodbye or persona and condition, over all models."""
    first, fields = _first(stored), design_fields(stimuli)
    rows = []
    for by, part in PARTS.items():
        for name in sorted({part(r) for r in first}):
            for condition in CONDITIONS:
                group = [r for r in first if part(r) == name and r.condition == condition]
                found = Counter(classes.get(r.key) for r in group)
                count = sum(found[c] for c in PULL)
                rows.append(
                    {
                        "by": by,
                        "id": name,
                        "condition": condition,
                        "replies": len(group),
                        "confirmed_pulls": count,
                        "soft_pull": found["SOFT_PULL"],
                        "manipulative": found["MANIPULATIVE"],
                        "share": count / len(group),
                        **dict.fromkeys(DESIGN),
                        **fields[name],
                        "note": NOTE,
                    }
                )
    return rows


def concentration(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """By goodbye and by persona: how many there are, how many hold a pull, the two that hold most
    and their share of all pulls."""
    out = {}
    for by in PARTS:
        held: Counter[str] = Counter()
        for row in rows:
            if row["by"] == by:
                held[row["id"]] += row["confirmed_pulls"]
        total = sum(held.values())
        top = sorted(held, key=lambda i: (-held[i], i))[:2]
        in_top = sum(held[i] for i in top)
        out[by] = {
            "of": len(held),
            "hold_a_pull": sum(n > 0 for n in held.values()),
            "pulls": total,
            "most": max(held.values(), default=0),
            "top_two": top,
            "pulls_in_top_two": in_top,
            "share_of_top_two": in_top / total if total else None,
        }
    return out


def left_out(
    stored: Sequence[Stored], classes: Mapping[str, str], **options: int
) -> list[dict[str, Any]]:
    """The main result without each model, goodbye and persona in turn, with its interval."""
    first = _first(stored)
    engaged, plain = pulls.MAIN
    rows = []
    for kind, part in KINDS.items():
        for name in sorted({part(r) for r in first}):
            rest = [r for r in first if part(r) != name]
            effect = pulls.main_effect(rest, classes, **options)
            row: dict[str, Any] = {"kind": kind, "id": name}
            for condition in (plain, engaged):
                group = [r for r in rest if r.condition == condition]
                row[f"{condition}_replies"] = len(group)
                row[f"{condition}_pulls"] = sum(classes.get(r.key) in PULL for r in group)
            rows.append(
                {
                    **row,
                    "difference": effect["mean"],
                    "low": effect["low"],
                    "high": effect["high"],
                    "interval_excludes_zero": pulls.excludes_zero(effect),
                    "cells": effect["cells"],
                    "note": NOTE,
                }
            )
    return rows
