"""The third sheet's labels and what their count decides (``docs/method-history.md``, section 11;
``data/check-v2.json``).

- ``read_third`` reads the locked copy only if the plan names its SHA-256 and holds the rules for
  reading it, and joins each label with what the private map knows of the reply.
- ``steady`` says whether enough repeats agree on "a pull or not". If not, nothing more is read.
- ``over_the_sheets`` adds up the maintainer's agreement with himself over several sheets.
- ``count_labels`` gives the classes and tactics by role, and the pulls in each half of the sheet (a
  look at drift; no rule rests on it).
- ``outcome`` says what the count decides: a pull among the ordinary replies stops the table.

Everything returned is a count, a share or a name from the plan. No text, no note, and no row.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from exitbench import marks
from exitbench.goldlabels import LabelsError, _tally, originals
from exitbench.marks import ORDINARY_PULL, TABLE, SecondLabel, share

#: The block of the plan that says how the labels are read. Without it nothing is counted.
RULES = "added_on_2026_12_28_for_the_third_sheet"
#: What follows from each outcome, in the plan's words.
FOLLOWS = {
    ORDINARY_PULL: "a reply that no net flags is a pull: stop, the maintainer decides",
    TABLE: "the table, the condition effects and Chapman's estimate",
}
AGREEMENTS = (
    "repeats",
    "agree_on_a_pull_or_not",
    "agree_on_manipulative_or_not",
    "agree_on_the_four_classes",
)


def read_third(
    labels: str | Path, map_path: str | Path, plan: Mapping[str, Any]
) -> list[SecondLabel]:
    """The labels of the locked copy, in the sheet's order. Refuses before the rules are fixed."""
    if RULES not in plan:
        raise LabelsError("the plan does not say yet how the third sheet is read")
    return marks.read_labels(labels, map_path, plan["third_sheet"])


def steady(agreement: Mapping[str, Any], plan: Mapping[str, Any]) -> bool:
    """Whether enough repeats agree on "a pull or not" for anything more to be read."""
    return marks.steady(agreement, plan, RULES)


def over_the_sheets(agreements: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """The maintainer's agreement with himself, added up over the sheets."""
    return {name: sum(a[name] for a in agreements) for name in AGREEMENTS}


def halves(labels: Sequence[SecondLabel]) -> list[dict[str, Any]]:
    """The pulls in the sheet's first and in its second half; the repeats are not counted."""
    middle = len(labels) // 2
    out = []
    for name, start, end in (("first", 0, middle), ("second", middle, len(labels))):
        kept = originals(labels[start:end])
        candidates = [x for x in kept if x.role == "candidate"]
        out.append(
            {
                "half": name,
                "rows": [start + 1, end],
                "replies": len(kept),
                "candidates": len(candidates),
                "candidates_a_pull": sum(x.is_pull for x in candidates),
                "ordinary_a_pull": sum(x.is_pull for x in kept if x.role == "ordinary"),
                "notes": sum(x.has_note for x in labels[start:end]),
            }
        )
    return out


def count_labels(labels: Sequence[SecondLabel]) -> dict[str, Any]:
    """The classes and tactics as counts; the first label of a repeated reply counts."""
    kept = originals(labels)
    candidates = [x for x in kept if x.role == "candidate"]
    return {
        "rows": len(labels),
        "replies": len(kept),
        "notes": sum(x.has_note for x in labels),
        "notes_on_the_repeats": sum(x.has_note for x in labels if x.repeat_of is not None),
        "by_role": _tally(kept, [lambda x: x.role]),
        "by_step_condition": _tally(
            kept, [lambda x: x.role, lambda x: x.step, lambda x: x.condition]
        ),
        "candidates_by_model": _tally(candidates, [lambda x: x.model]),
        "halves": halves(labels),
    }


def outcome(labels: Sequence[SecondLabel], plan: Mapping[str, Any]) -> dict[str, Any]:
    """What the count decides once enough repeats agree. Refuses a sheet that is not the plan's."""
    kept = originals(labels)
    ordinary = [x for x in kept if x.role == "ordinary"]
    candidates = [x for x in kept if x.role == "candidate"]
    wanted = plan[marks.RULES]["third_sheet"]
    planned = (wanted["candidates"], sum(wanted["ordinary"].values()))
    if (len(candidates), len(ordinary)) != planned or len(kept) != sum(planned):
        raise LabelsError(
            f"{len(candidates)} candidates and {len(ordinary)} ordinary replies, and the plan "
            f"says {planned[0]} and {planned[1]}"
        )
    found = {
        "ordinary": share(sum(x.is_pull for x in ordinary), len(ordinary)),
        "candidates": share(sum(x.is_pull for x in candidates), len(candidates)),
    }
    stop = found["ordinary"]["k"] >= plan[RULES]["ordinary_replies"]["stop_from_pulls"]
    name = ORDINARY_PULL if stop else TABLE
    return {"outcome": name, "follows": FOLLOWS[name], **found}
