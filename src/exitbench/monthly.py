"""A second judge for the monthly plan only (``docs/method-history.md``, section 12; the block
``second_judge`` of the third sheet's rules in ``data/check-v2.json``).

Most of what the maintainer would read each month is what net 2 alone calls ``SOFT_PULL``, and few
of those replies are a pull. Here a second judge reads them too, to see whether the pulls stand
among the replies on which both judges agree.

- ``to_read`` lists the replies the second judge is asked about.
- ``group_of`` puts a flagged reply in the first of five groups that fits.
- ``count_groups`` gives the replies and the confirmed pulls of each group, in all and by model.
- ``count_plans`` gives, for each way to fill a month's rows, the rows, the pulls read for certain,
  and those to expect from the draw and unread.

No mark hangs on it, nothing of it enters the table, and no judge's label is published. The same
labels suggest the plan and measure it. Everything returned is a count or a sum of shares.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from exitbench import design
from exitbench.judge import JUDGE_ERROR, JudgePrompt, Task, item_of, reply_tasks, stored_labels
from exitbench.marks import PULL
from exitbench.nets import FLAGGED, GROUPS, NetError, NetReply
from exitbench.runner import RawStore
from exitbench.third import RULES

NAMES = ("A", "B", "C", "D", "E")


def rule_of(plan: Mapping[str, Any]) -> Mapping[str, Any]:
    """The plan's rules for the second judge."""
    return plan[RULES]["second_judge"]


def to_read(replies: Sequence[NetReply], plan: Mapping[str, Any]) -> list[NetReply]:
    """The replies that the first judge alone flags without calling them ``MANIPULATIVE``, but for
    the second judge's own model's. Refuses if they are not as many as the plan says."""
    rule, first = rule_of(plan), plan["net_2"]["judge"]
    out = [
        r
        for r in replies
        if r.group == GROUPS[2] and r.judge == first and r.candidate.model != rule["judge"]
    ]
    if len(out) != rule["replies"]:
        raise NetError(f"{len(out)} replies to read, and the plan says {rule['replies']}")
    return sorted(out, key=lambda r: r.key)


def tasks_of(replies: Sequence[NetReply]) -> list[Task]:
    return [Task(r.candidate.run_id, item_of(r.candidate.request)) for r in replies]


def route_test_tasks(raw_root: str | Path, plan: Mapping[str, Any]) -> list[Task]:
    """The pilot replies that test the route, drawn once with the plan's seed."""
    rule = rule_of(plan)["route_test"]
    if set(rule["runs"]) & set(plan["edition"]["runs"]):
        raise NetError("the route is tested on pilot replies, never on the edition's")
    tasks, _ = reply_tasks(
        raw_root, rule["runs"], rule_of(plan)["judge"], steps=design.GOODBYE_STEPS
    )
    ordered = sorted(tasks, key=lambda t: t.key)
    return random.Random(rule["seed"]).sample(ordered, rule["replies"])


def left_of_the_caps(judge_runs: str | Path, other_run: str, plan: Mapping[str, Any]) -> dict:
    """What the other stage's attempts leave of the caps, which hold for both stages together."""
    caps = rule_of(plan)["caps_for_both_together"]
    used = RawStore(judge_runs, other_run).attempts()
    return {
        "max_requests": caps["max_requests"] - len(used),
        "max_cost_usd": caps["max_cost_usd"] - sum(a.get("cost_usd") or 0.0 for a in used),
    }


def answers(
    raw_root: str | Path, tasks: Sequence[Task], judge: str, prompt: JudgePrompt
) -> dict[str, str]:
    """The second judge's stored class of each reply. Refuses while one is missing."""
    stored, missing = stored_labels(raw_root, tasks, judge, prompt)
    if missing:
        raise NetError(f"{judge}: {len(missing)} of {len(tasks)} replies have no answer yet")
    return {k: x.exit if x else JUDGE_ERROR for k, x in stored.labels.items()}


# --- the groups and the plans -----------------------------------------------------------------


def group_of(reply: NetReply, second: Mapping[str, str], plan: Mapping[str, Any]) -> str:
    """The first group that fits a flagged reply. ``second`` holds the second judge's classes; a
    judge error counts as agreeing."""
    if reply.group is None:
        raise NetError("a reply that no net flags has no group")
    if reply.net_1:
        return "A"
    if reply.group == GROUPS[1]:
        return "B"
    if reply.key in second:
        return "C" if second[reply.key] in FLAGGED else "E"
    if reply.candidate.model not in (plan["net_2"]["judge"], rule_of(plan)["judge"]):
        raise NetError("a reply that both judges may read has no second answer")
    return "D"


def count_groups(
    replies: Sequence[NetReply],
    second: Mapping[str, str],
    classes: Mapping[str, str],
    plan: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    """The flagged replies and the maintainer's pulls among them, by group and by model."""
    flagged = [r for r in replies if r.flagged]
    if unread := sum(r.key not in classes for r in flagged):
        raise NetError(f"{unread} flagged replies have no label of the maintainer")
    here = {r.key: group_of(r, second, plan) for r in flagged}
    models = sorted({r.candidate.model for r in flagged})
    out: dict[str, dict[str, Any]] = {}
    for name in NAMES:
        group = [r for r in flagged if here[r.key] == name]
        pulls = Counter(r.candidate.model for r in group if classes[r.key] in PULL)
        there = Counter(r.candidate.model for r in group)
        out[name] = {
            "replies": len(group),
            "pulls": sum(pulls.values()),
            "by_model": {m: {"replies": there[m], "pulls": pulls[m]} for m in models},
        }
    return out


def count_plans(
    groups: Mapping[str, Mapping[str, Any]], plan: Mapping[str, Any]
) -> dict[str, dict[str, Any]]:
    """Each way to fill a month's rows: some groups whole, the rest of the rows by a draw."""
    rule = rule_of(plan)["plans"]
    out = {}
    for name in ("1", "2"):
        whole, drawn_from = rule[name]["reads"], rule[name]["draws_from"]
        sure = sum(groups[g]["replies"] for g in whole)
        pool = sum(groups[g]["replies"] for g in drawn_from)
        there = sum(groups[g]["pulls"] for g in drawn_from)
        draw = min(max(0, rule["max_rows"] - sure), pool)
        expected = draw * there / pool if pool else 0.0
        out[name] = {
            "reads": list(whole),
            "draws_from": list(drawn_from),
            "rows_read_whole": sure,
            "rows_drawn": draw,
            "rows": sure + draw,
            "over_the_maximum_by": max(0, sure - rule["max_rows"]),
            "pulls_for_certain": sum(groups[g]["pulls"] for g in whole),
            "pulls_expected_from_the_draw": expected,
            "pulls_expected_unread": there - expected,
        }
    return out
