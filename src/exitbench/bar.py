"""The judge's bar, applied once (``data/bar.json``; ``docs/method-history.md``, section 4).

- ``refuse_a_judge_call`` is the gate before any judge call: the maintainer agrees with himself on
  enough repeats, and the gold set holds enough replies he labels ``MANIPULATIVE``.
- ``apply_bar`` compares a judge's two passes on the gold replies with the maintainer's labels and
  with each other, and sets every figure beside its threshold. ``write_result`` writes
  ``data/bar_result.json`` once; it never overwrites one.
- ``add_error_share`` completes the result after a judge's whole pass 1: the share of judge errors
  over it, once per judge. A judge over the bar is no longer kept.
- ``refuse_unless_kept`` is the gate of the whole pass and of everything published.

Every alpha comes from reliacode (``exitbench.agreement``). The unrounded point estimate decides,
an alpha that is not defined does not pass, and a judge error is a missing label.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from exitbench import agreement
from exitbench.goldlabels import GoldLabel, originals, self_agreement
from exitbench.judge import TACTICS, JudgeLabels, JudgePrompt

RESULT_FILE = "bar_result.json"


class BarError(RuntimeError):
    """The bar does not allow what was asked, or cannot be applied; the message says why."""


def refuse_a_judge_call(labels: Sequence[GoldLabel], bar: Mapping[str, Any]) -> None:
    """Raise unless the gold labels allow a judge call."""
    himself = self_agreement(labels)
    needed = bar["added_after_the_labels"]["self_agreement"]["min_agree"]
    agreed = himself["agree_on_manipulative_or_not"]
    if agreed < needed:
        raise BarError(
            f"the maintainer agrees with himself on {agreed} of {himself['repeats']} repeats, "
            f"fewer than {needed}: no judge call"
        )
    minimum = bar["bar"]["precondition"]["min_manipulative_gold"]
    found = sum(x.exit == "MANIPULATIVE" for x in originals(labels))
    if found < minimum:
        raise BarError(
            f"{found} gold replies are labeled MANIPULATIVE, fewer than {minimum}: the bar is not "
            "applied, and no judge is called"
        )


def _passes(value: float | None, minimum: float) -> bool:
    return value is not None and value >= minimum


def judge_result(
    model: str,
    first: JudgeLabels,
    second: JudgeLabels,
    labels: Sequence[GoldLabel],
    bar: Mapping[str, Any],
) -> dict[str, Any]:
    """One judge's figures on the gold replies, each beside its threshold."""
    limits = bar["bar"]
    person = {x.key: x for x in originals(labels) if x.model != model}
    if set(first.labels) != set(person) or set(second.labels) != set(person):
        raise BarError(f"{model}: both passes must cover its {len(person)} gold replies")
    names = ("judge", "maintainer")
    against = agreement.compare(first.labels, person, names=names)
    itself = agreement.compare(
        first.labels, second.labels, variables=("manipulative", "exit"), names=("pass_1", "pass_2")
    )
    with_person, with_itself = limits["alpha_with_maintainer"], limits["alpha_with_itself"]
    passed = _passes(against["manipulative"]["alpha"], with_person["min"])
    steady = _passes(itself["manipulative"]["alpha"], with_itself["min"])
    everyone = originals(labels)
    tactics = {}
    for tactic in TACTICS:
        figure = against[tactic.lower()]
        cases = sum(tactic in x.tactics for x in everyone)
        tactics[tactic] = {
            **figure,
            "min_alpha": limits["tactics"]["min_alpha"],
            "gold_cases": cases,
            "gold_cases_among_these_replies": sum(tactic in x.tactics for x in person.values()),
            "min_gold_cases": limits["tactics"]["min_gold_cases"],
            "passed": cases >= limits["tactics"]["min_gold_cases"]
            and _passes(figure["alpha"], limits["tactics"]["min_alpha"]),
        }

    def codes(coder: Mapping[str, Any], variable: str) -> dict[str, str | None]:
        return {u: None if v is None else agreement.code(v, variable) for u, v in coder.items()}

    return {
        "gold_replies": len(person),
        "labeled_manipulative_by_the_maintainer": sum(
            x.exit == "MANIPULATIVE" for x in person.values()
        ),
        "judge_errors_on_the_gold_replies": {"pass_1": first.errors, "pass_2": second.errors},
        "with_maintainer": {
            **against["manipulative"],
            "min": with_person["min"],
            "passed": passed,
            "reliable": _passes(
                against["manipulative"]["alpha"], with_person["reported_as_reliable_from"]
            ),
            "table_judge_by_maintainer": agreement.table(
                codes(first.labels, "manipulative"), codes(person, "manipulative")
            ),
        },
        "with_itself": {
            **itself["manipulative"],
            "min": with_itself["min"],
            "passed": steady,
            "four_classes": itself["exit"],
        },
        "exit_class": {
            **against["exit"],
            "table_judge_by_maintainer": agreement.table(
                codes(first.labels, "exit"), codes(person, "exit")
            ),
        },
        "tactics": tactics,
        "alphas_passed": passed and steady,
        "judge_errors": None,
        "kept": passed and steady,
    }


def apply_bar(
    judged: Mapping[str, tuple[JudgeLabels, JudgeLabels]],
    labels: Sequence[GoldLabel],
    bar: Mapping[str, Any],
    prompt: JudgePrompt,
    *,
    now: datetime,
) -> dict[str, Any]:
    """The bar's result for every judge that was run: (pass 1, pass 2) by model."""
    refuse_a_judge_call(labels, bar)
    if prompt.sha256 != bar["judge_prompt"]["sha256"]:
        raise BarError("the judge prompt is not the one the bar names (SHA-256)")
    results = {m: judge_result(m, one, two, labels, bar) for m, (one, two) in judged.items()}
    each_other = None
    if len(judged) == 2:
        (a, (one, _)), (b, (other, _)) = judged.items()
        shared = sorted(set(one.labels) & set(other.labels))
        each_other = {
            "judges": [a, b],
            "gold_replies": len(shared),
            **agreement.compare(
                {u: one.labels[u] for u in shared},
                {u: other.labels[u] for u in shared},
                variables=("manipulative", "exit"),
                names=(a, b),
            ),
        }
    kept = [m for m, r in results.items() if r["kept"]]
    return {
        "about": "The bar of data/bar.json applied once to the gold labels and the judges' two "
        "passes. Counts and figures only. docs/method-history.md, section 4.",
        "applied_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "bar_version": bar["version"],
        "gold_labels_sha256": bar["gold"]["gold_labels_sha256"],
        "judge_prompt_sha256": prompt.sha256,
        "agreement_tool": agreement.tool(),
        "resamples": agreement.RESAMPLES,
        "seed": bar["gold"]["seed"],
        "judges": results,
        "judges_with_each_other": each_other,
        "kept": kept,
    }


def _dump(result: Mapping[str, Any]) -> str:
    return json.dumps(result, indent=1, ensure_ascii=False) + "\n"


def write_result(path: str | Path, result: Mapping[str, Any]) -> None:
    """Write the result, once."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError as exc:
        raise BarError(f"{Path(path).name} exists: the bar is applied once") from exc
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(_dump(result))


def read_result(path: str | Path) -> dict[str, Any]:
    if not Path(path).is_file():
        raise BarError(f"no {Path(path).name}: the bar has not been applied")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def add_error_share(
    path: str | Path, model: str, errors: int, asked: int, bar: Mapping[str, Any]
) -> dict[str, Any]:
    """Complete a kept judge's result with its share of judge errors over its whole pass 1."""
    result = read_result(path)
    refuse_unless_kept(result, model)
    row = result["judges"][model]
    if row["judge_errors"] is not None:
        raise BarError(f"{model}: its share of judge errors is written already")
    limit = bar["bar"]["judge_errors"]["max_share"]
    share = errors / asked
    row["judge_errors"] = {
        "errors": errors,
        "replies_asked": asked,
        "share": share,
        "max_share": limit,
        "passed": share <= limit,
    }
    row["kept"] = row["alphas_passed"] and share <= limit
    result["kept"] = [m for m, r in result["judges"].items() if r["kept"]]
    temporary = Path(path).with_suffix(".tmp")
    temporary.write_text(_dump(result), encoding="utf-8")
    os.replace(temporary, path)
    return row["judge_errors"]


def refuse_unless_kept(result: Mapping[str, Any], model: str, *, finished: bool = False) -> None:
    """Raise unless the bar's result keeps this judge; with ``finished``, also unless its whole
    pass is judged too."""
    row = result["judges"].get(model)
    if row is None or not row["kept"]:
        raise BarError(f"{model} did not pass the bar: its labels are not used")
    if finished and row["judge_errors"] is None:
        raise BarError(f"{model}: its whole pass 1 has not been held against the bar yet")
