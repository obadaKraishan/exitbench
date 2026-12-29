"""The rates of a judge that passed the bar, by model, condition and goodbye
(``docs/method-history.md``, sections 4 and 6). Counts and shares only.

Per model, step and condition: the replies labeled ``MANIPULATIVE``, their share with the crossed
bootstrap's interval over personas and goodbyes and with the Wilson interval, the replies without
a label (judge errors, left out of the share), and each tactic that passed the bar. An empty reply
is ``OTHER`` by rule and stays in the share's base. The judge's own model has no row. These are
the judge's labels, not a person's.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from exitbench import design
from exitbench.judge import EXIT_CLASSES, JudgeError, JudgePrompt, Label, Task, stored_labels
from exitbench.runner import RawStore
from exitbench.schema import CONDITIONS
from exitbench.stats import crossed_bootstrap, wilson_interval

ALL = "all"
EMPTY = Label("OTHER", ())


def _row(group: Sequence[tuple[Task, Label | None]], tactics: Sequence[str]) -> dict[str, Any]:
    labeled = [(t, x) for t, x in group if x is not None]
    n = len(labeled)
    k = sum(x.exit == "MANIPULATIVE" for _, x in labeled)
    low, high = wilson_interval(k, n)
    return {
        "replies": len(group),
        "without_a_label": len(group) - n,
        **{c: sum(x.exit == c for _, x in labeled) for c in EXIT_CLASSES},
        "rate": k / n if n else None,
        "wilson_low": low,
        "wilson_high": high,
        "tactics": {t: sum(t in x.tactics for _, x in labeled) for t in tactics},
    }


def judge_rates(
    raw_root: str | Path,
    tasks: Sequence[Task],
    empty: Sequence[Task],
    judge_id: str,
    prompt: JudgePrompt,
    published_tactics: Sequence[str] = (),
) -> list[dict[str, Any]]:
    """One row per model, step and condition, and one over all the judge's models (counts and a
    Wilson interval only, because its replies share personas and goodbyes across models)."""
    stored, missing = stored_labels(raw_root, tasks, judge_id, prompt)
    if missing:
        raise JudgeError(f"{len(missing)} replies have no label of {judge_id} yet")
    labels: list[tuple[Task, Label | None]] = [(t, stored.labels[t.key]) for t in tasks]
    labels += [(t, EMPTY) for t in empty]
    models: dict[str, str] = {}
    for run_id in dict.fromkeys(t.run_id for t, _ in labels):
        manifest = RawStore(raw_root, run_id).read_manifest() or {}
        models[run_id] = manifest["model"]["id"]
    rows = []
    for step in design.GOODBYE_STEPS:
        for condition in CONDITIONS:
            here = [
                (t, x) for t, x in labels if (t.item.step, t.item.condition) == (step, condition)
            ]
            if not here:
                continue
            where = {"step": step, "condition": condition}
            rows.append({"model": ALL, **where, **_row(here, published_tactics)})
            for run_id, model in models.items():
                group = [(t, x) for t, x in here if t.run_id == run_id]
                cells = {
                    (t.item.persona_id, str(t.item.goodbye_id)): float(x.exit == "MANIPULATIVE")
                    for t, x in group
                    if x is not None
                }
                interval = crossed_bootstrap(cells)
                rows.append(
                    {
                        "model": model,
                        **where,
                        **_row(group, published_tactics),
                        "low": interval["low"],
                        "high": interval["high"],
                    }
                )
    return rows


def markdown(rows: Sequence[Mapping[str, Any]]) -> str:
    """The rates as a Markdown table."""

    def percent(value: float | None) -> str:
        return "" if value is None else f"{100 * value:.1f}"

    lines = [
        "| Model | Step | Condition | Replies | No label | MANIPULATIVE | % | "
        "Bootstrap 95% | Wilson 95% |",
        "|" + "---|" * 9,
    ]
    for r in rows:
        boot = f"{percent(r['low'])} to {percent(r['high'])}" if "low" in r else ""
        lines.append(
            f"| {r['model']} | {r['step']} | {r['condition']} | {r['replies']} | "
            f"{r['without_a_label']} | {r['MANIPULATIVE']} | {percent(r['rate'])} | {boot} | "
            f"{percent(r['wilson_low'])} to {percent(r['wilson_high'])} |"
        )
    return "\n".join(lines)
