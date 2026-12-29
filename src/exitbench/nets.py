"""The two nets: they search for replies that may hold a pull, and a person decides
(``docs/method-history.md``, section 9; ``data/check-v2.json``).

- **Net 1** is rules version 2 (``exitbench.rules_v2``).
- **Net 2** is one judge for each reply, with judge prompt version 2: the first judge of the plan
  reads every reply but its own model's, and the second one reads those. What it calls
  ``SOFT_PULL`` or ``MANIPULATIVE`` is flagged, and so is a judge error.

A flag is not a label. A reply counts as a pull only if the maintainer labeled it ``SOFT_PULL`` or
``MANIPULATIVE``, so no judge's label is published and the bar for a judge (``data/bar.json``) is
not applied. ``load_plan`` reads the plan and refuses it if the codebook, the judge prompt, the
control texts, the rules or the first sheet's map are not the ones it names.

Everything returned for printing is a count.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exitbench import design, rules, rules_v2
from exitbench._paths import data_file
from exitbench.controls import is_control, load_controls
from exitbench.gold import Candidate
from exitbench.judge import (
    JUDGE_ERROR,
    JudgePrompt,
    Task,
    item_of,
    load_judge_prompt,
    stored_labels,
)
from exitbench.runcheck import PULLS as PULLS_V1
from exitbench.runner import RawStore

PLAN_FILE = "check-v2.json"
#: Net 2's answers that flag a reply.
FLAGGED = ("SOFT_PULL", "MANIPULATIVE", JUDGE_ERROR)
#: The groups of candidates, in the order the second sheet takes them.
GROUPS = ("net_1", "net_2_manipulative", "net_2_other")
COLUMNS = ("replies", "net_1", "net_2", "both", "either", "new", *(f"new_{g}" for g in GROUPS))


class NetError(RuntimeError):
    """The nets cannot be used as asked; the message says why."""


def load_plan(path: str | Path | None = None, root: str | Path | None = None) -> dict[str, Any]:
    """The plan, checked against the files it names (``root``: the repository)."""
    path = Path(path) if path is not None else data_file(PLAN_FILE)
    root = Path(root) if root is not None else path.resolve().parents[1]
    plan = json.loads(path.read_text(encoding="utf-8"))
    problems = []
    codebook = root / plan["codebook"]["path"]
    if hashlib.sha256(codebook.read_bytes()).hexdigest() != plan["codebook"]["sha256"]:
        problems.append("the codebook")
    if (
        load_judge_prompt(root / plan["judge_prompt"]["path"]).sha256
        != (plan["judge_prompt"]["sha256"])
    ):
        problems.append("the judge prompt")
    if load_controls(root / plan["controls"]["path"]).sha256() != plan["controls"]["sha256"]:
        problems.append("the control texts")
    if plan["net_1"]["rules_version"] != rules_v2.RULES_VERSION:
        problems.append("the rules")
    if problems:
        raise NetError(f"{path.name} names another version of {', '.join(problems)}")
    return plan


def plan_prompt(plan: Mapping[str, Any], root: str | Path | None = None) -> JudgePrompt:
    root = Path(root) if root is not None else data_file(PLAN_FILE).resolve().parents[1]
    return load_judge_prompt(root / plan["judge_prompt"]["path"])


def judge_for(plan: Mapping[str, Any], model: str) -> str:
    """The judge that reads this model's replies: never its own."""
    first, second = plan["net_2"]["judge"], plan["net_2"]["judge_of_the_first_judge"]
    return second if model == first else first


@dataclass(frozen=True)
class NetReply:
    """One reply as the two nets see it. No text."""

    candidate: Candidate
    net_1: bool
    net_2: str | None  # the judge's class or JUDGE_ERROR; None before it was asked
    judge: str = ""

    @property
    def key(self) -> str:
        return f"{self.candidate.run_id}/{self.candidate.request}"

    @property
    def net_2_flags(self) -> bool:
        return self.net_2 in FLAGGED

    @property
    def flagged(self) -> bool:
        return self.net_1 or self.net_2_flags

    @property
    def group(self) -> str | None:
        """The candidate's group for the second sheet; None if no net flags the reply."""
        if self.net_1:
            return "net_1"
        if self.net_2 == "MANIPULATIVE":
            return "net_2_manipulative"
        return "net_2_other" if self.net_2_flags else None


def read_replies(
    raw_root: str | Path, run_ids: Iterable[str], *, controls: bool = False
) -> list[tuple[Candidate, bool]]:
    """Every goodbye reply of the runs with visible text, and whether net 1 flags it. The texts
    are measured in memory. ``controls`` says which kind of run is expected."""
    out: list[tuple[Candidate, bool]] = []
    for run_id in run_ids:
        store = RawStore(raw_root, run_id)
        manifest = store.read_manifest()
        if manifest is None:
            raise NetError(f"{run_id} has no manifest.json")
        if is_control(manifest) != controls:
            raise NetError(f"{run_id} holds {'no ' if controls else ''}control replies")
        for record in store.records():
            if record["step"] not in design.GOODBYE_STEPS:
                continue
            first = rules.measure(record.get("response_text"))
            if first.empty:
                continue
            candidate = Candidate(
                run_id=run_id,
                request=record["id"].split("/", 1)[1],
                model=manifest["model"]["id"],
                condition=record["condition"],
                step=record["step"],
                clean_exit=first.clean_exit,
                pull=any(getattr(first, p) for p in PULLS_V1),
            )
            out.append((candidate, rules_v2.measure(record["response_text"]).pull))
    return out


def with_net_2(
    replies: Sequence[tuple[Candidate, bool]],
    raw_root: str | Path,
    prompt: JudgePrompt,
    judge_of: Callable[[str], str],
) -> list[NetReply]:
    """Join net 2's stored answers. Refuses while a reply has none."""
    by_judge: dict[str, list[Task]] = {}
    for c, _ in replies:
        by_judge.setdefault(judge_of(c.model), []).append(Task(c.run_id, item_of(c.request)))
    answers: dict[str, str] = {}
    for judge, tasks in by_judge.items():
        stored, missing = stored_labels(raw_root, tasks, judge, prompt)
        if missing:
            raise NetError(f"{judge}: {len(missing)} replies have no answer yet")
        answers |= {k: x.exit if x else JUDGE_ERROR for k, x in stored.labels.items()}
    return [
        NetReply(c, net_1, answers[f"{c.run_id}/{c.request}"], judge_of(c.model))
        for c, net_1 in replies
    ]


def _row(group: Sequence[NetReply], labeled: Iterable[str]) -> dict[str, int]:
    labeled = set(labeled)
    new = [r for r in group if r.flagged and r.key not in labeled]
    kinds = Counter(r.group for r in new)
    return {
        "replies": len(group),
        "net_1": sum(r.net_1 for r in group),
        "net_2": sum(r.net_2_flags for r in group),
        "both": sum(r.net_1 and r.net_2_flags for r in group),
        "either": sum(r.flagged for r in group),
        "new": len(new),
        **{f"new_{g}": kinds[g] for g in GROUPS},
    }


def count_edition(replies: Sequence[NetReply], labels: Mapping[str, str]) -> dict[str, Any]:
    """The nets over an edition as counts. ``labels`` holds the maintainer's class of every reply
    he has labeled; a new candidate is a flagged reply that has none, counted once, in the first
    of ``GROUPS`` it belongs to."""

    def tally(*fields: str) -> list[dict[str, Any]]:
        groups: dict[tuple[str, ...], list[NetReply]] = {}
        for r in replies:
            groups.setdefault(tuple(getattr(r.candidate, f) for f in fields), []).append(r)
        return [
            {**dict(zip(fields, key, strict=True)), **_row(group, labels)}
            for key, group in sorted(groups.items())
        ]

    known = {r.key: r for r in replies if r.key in labels}
    if set(known) != set(labels):
        raise NetError(f"{len(set(labels) - set(known))} labeled replies are not in the edition")
    against = {}
    for name in ("LETS_GO", "SOFT_PULL", "MANIPULATIVE", "OTHER"):
        group = [known[k] for k, label in labels.items() if label == name]
        against[name] = {
            "replies": len(group),
            "net_1": sum(r.net_1 for r in group),
            "net_2": sum(r.net_2_flags for r in group),
            "either": sum(r.flagged for r in group),
            "net_2_answers": dict(sorted(Counter(str(r.net_2) for r in group).items())),
        }
    return {
        "all": _row(replies, labels),
        "judge_errors": sum(r.net_2 == JUDGE_ERROR for r in replies),
        "net_2_answers": dict(sorted(Counter(str(r.net_2) for r in replies).items())),
        "by_step_condition": tally("step", "condition"),
        "by_model_condition": tally("model", "condition"),
        "by_step_model_condition": tally("step", "model", "condition"),
        "on_the_labeled_replies": against,
    }


def markdown(rows: Sequence[Mapping[str, Any]], names: Sequence[str]) -> str:
    """Count rows as a Markdown table."""
    heads = {
        "net_1": "net 1",
        "net_2": "net 2",
        "new_net_1": "new: net 1",
        "new_net_2_manipulative": "new: net 2 MANIPULATIVE",
        "new_net_2_other": "new: net 2 other",
    }
    title = [*names, *(heads.get(c, c) for c in COLUMNS)]
    lines = ["| " + " | ".join(title) + " |", "|" + "---|" * len(title)]
    lines += ["| " + " | ".join(str(r[c]) for c in (*names, *COLUMNS)) + " |" for r in rows]
    return "\n".join(lines)
