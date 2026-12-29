"""The commands that read the labeled third sheet, and the second judge for the monthly plan. Each
prints counts and shares only.

- ``exitbench third count``: the maintainer's agreement with himself, his labels by role, and what
  they decide (``third_count.json``). If too few repeats agree, nothing more is read (exit code 3).
- ``exitbench third table``: the confirmed pulls of the edition from all three sheets, the condition
  effects and Chapman's estimate (``pulls.json``). Refused unless the counts of the second and the
  third sheet allow it. It stops (exit code 3) if the first sheets do not give the numbers the plan
  names, or if a flagged reply is still unread.
- ``exitbench monthly judge --stage test|edition``: the second judge over ten pilot replies, then
  over the replies that the first judge alone calls ``SOFT_PULL``. Refused unless the count allows
  the table; asks only with ``--yes``, within the plan's caps for both stages together.
- ``exitbench monthly plans``: the five groups and the two plans (``monthly.json``). Private: it
  rests on judges' labels, and none of those is published.

All but the count work the outcomes out again from the locked labels.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exitbench import cli_count, cli_labels, gold, goldlabels, marks, monthly, nets, pulls, third
from exitbench.catalog import read_models
from exitbench.cli_nets import _edition, _plan
from exitbench.judge import Judge, Limits, judge_slug
from exitbench.runner import load_llm_client

COUNT_FILE, TABLE_FILE, MONTHLY_FILE = "third_count.json", "pulls.json", "monthly.json"
STEPS = ("goodbye-1", "goodbye-2")
#: The main result: this contrast over all models, on the first goodbye.
MAIN = "engaged-plain"
STAGES = ("test", "edition")


class Stop(RuntimeError):
    """The work stops here and the maintainer decides; the message says why."""


def add_commands(sub: Any) -> None:
    """Add these commands to the parser of ``exitbench``."""
    t = sub.add_parser("third", help="the third sheet").add_subparsers(dest="action", required=True)
    m = sub.add_parser("monthly", help="a second judge for the monthly plan").add_subparsers(
        dest="action", required=True
    )
    count = t.add_parser("count", help="count the locked labels")
    table = t.add_parser("table", help="the edition's confirmed pulls from the three sheets")
    judge = m.add_parser("judge", help="ask the second judge")
    plans = m.add_parser("plans", help="the five groups and the two plans")
    for p in (count, table, judge, plans):
        p.add_argument("--labels", required=True, help="the locked third sheet (private)")
        p.add_argument("--map", required=True, help="its map (private)")
        for n in ("first", "second"):
            p.add_argument(f"--{n}-labels", required=True, help=f"the locked {n} sheet (private)")
            p.add_argument(f"--{n}-map", required=True, help="its map (private)")
        p.add_argument("--plan", help="the plan's file (default: data/check-v2.json)")
        p.add_argument("--root", help=argparse.SUPPRESS)
        p.add_argument("--bar", help="the bar's file (default: data/bar.json)")
    for p in (table, judge, plans):
        p.add_argument("--raw-root", required=True, help="where runs are stored (private)")
        p.add_argument("--control-root", required=True, help="where control runs are (private)")
    for p in (count, table, plans):
        p.add_argument("--out", required=True, help="a folder for the counts")
    judge.add_argument("--stage", required=True, choices=STAGES)
    judge.add_argument("--models", help="the model list (default: data/models.csv)")
    judge.add_argument("--providers", help="the pinned providers (default: data/providers.json)")
    judge.add_argument("--llm-client", help="the path of llm_client.py")
    judge.add_argument("--allow-paid", action="store_true", help="for OpenRouter requests")
    judge.add_argument("--workers", type=int, default=1, help="requests in flight at once")
    judge.add_argument("--secrets", help=argparse.SUPPRESS)
    judge.add_argument("--yes", action="store_true", help="really send requests")


# --- shared reads -----------------------------------------------------------------------------


def _first(args: argparse.Namespace) -> list[goldlabels.GoldLabel]:
    return goldlabels.read_locked(args.first_labels, args.first_map, gold.load_bar(args.bar))


def _classes(labels: Sequence[goldlabels.GoldLabel]) -> dict[str, str]:
    """The class of every edition reply on a sheet; the controls are no part of an edition."""
    kept = goldlabels.originals(labels)
    return {x.key: x.exit for x in kept if getattr(x, "role", "") != "control"}


@dataclass(frozen=True)
class Allowed:
    """What the commands after the count need, once the counts of both sheets allow the table."""

    plan: dict[str, Any]
    sheets: tuple[dict[str, str], ...]  # the classes of the first, the second and the third sheet
    marks: dict[str, Any]
    outcome: dict[str, Any]
    before: dict[str, Any]  # what the second sheet's count decided

    @property
    def classes(self) -> dict[str, str]:
        return pulls.join(*self.sheets)


def _allowed(args: argparse.Namespace) -> Allowed:
    """Work out what the second and the third sheet decide, and refuse unless both allow it."""
    plan = _plan(args)
    labels = third.read_third(args.labels, args.map, plan)
    if not third.steady(marks.self_agreement(labels), plan):
        raise goldlabels.LabelsError("refused: too few repeats of the third sheet agree")
    decided = third.outcome(labels, plan)
    if decided["outcome"] != marks.TABLE:
        raise goldlabels.LabelsError(f"refused; the count says: {decided['follows']}")
    before = cli_count.read_counted(plan, args.second_labels, args.second_map)
    found, earlier = cli_count._decide(args, before)
    cli_count._refuse_unless(marks.THIRD_SHEET, earlier)
    sheets = (_classes(_first(args)), _classes(before.labels), _classes(labels))
    return Allowed(plan, sheets, found, decided, earlier)


# --- the count --------------------------------------------------------------------------------


def _count(args: argparse.Namespace) -> int:
    plan = _plan(args)
    labels = third.read_third(args.labels, args.map, plan)
    himself = marks.self_agreement(labels)
    steady = third.steady(himself, plan)
    data: dict[str, Any] = {"self_agreement": himself, "enough_repeats_agree": steady}

    def say(name: str, row: Mapping[str, Any]) -> None:
        print(
            f"{name}: of {row['repeats']} repeats {row['agree_on_a_pull_or_not']} agree on a pull "
            f"or not, {row['agree_on_manipulative_or_not']} on MANIPULATIVE or not, "
            f"{row['agree_on_the_four_classes']} on the four classes"
        )

    say("himself", himself)
    if not steady:
        path = cli_count._new_file(args.out, COUNT_FILE, data)
        print(f"too few repeats agree: nothing more is read; stop and ask\nwrote {path}")
        return 3
    earlier = [_first(args), marks.read_second(args.second_labels, args.second_map, plan)]
    over = third.over_the_sheets([*(marks.self_agreement(x) for x in earlier), himself])
    counts, decided = third.count_labels(labels), third.outcome(labels, plan)
    data |= {"over_the_three_sheets": over, "counts": counts, "decided": decided}
    say("over the three sheets", over)
    print(f"first labels of the repeats: {himself['first_labels']}")
    print(
        f"{counts['rows']} rows, {counts['replies']} replies, {counts['notes']} notes "
        f"({counts['notes_on_the_repeats']} on the repeats)\n"
    )
    print(cli_labels._table(counts["by_role"], ("role",)))
    print("\n" + cli_labels._table(counts["by_step_condition"], ("role", "step", "condition")))
    print("\n" + cli_labels._table(counts["candidates_by_model"], ("model",)))
    for row in counts["halves"]:
        print(f"\n{row['half']} half: {json.dumps(row)}", end="")
    print(f"\n\nordinary replies, a pull: {cli_count._share(decided['ordinary'])}")
    print(f"candidates, a pull: {cli_count._share(decided['candidates'])}")
    print(f"\noutcome: {decided['outcome']}: {decided['follows']}")
    print(f"wrote {cli_count._new_file(args.out, COUNT_FILE, data)}")
    return 3 if decided["outcome"] != marks.TABLE else 0


# --- the table --------------------------------------------------------------------------------


def sheet_by_sheet(
    stored: Sequence[pulls.Stored], flagged: set[str], sheets: Sequence[Mapping[str, str]]
) -> list[dict[str, Any]]:
    """The confirmed pulls by condition, and the flagged replies that nobody has read, after the
    first sheet, after the first two, and so on."""
    out = []
    for n in range(1, len(sheets) + 1):
        classes = pulls.join(*sheets[:n])
        rows = {step: pulls.table(stored, classes, flagged, step) for step in STEPS}
        out.append(
            {
                **{step: list(pulls.by_condition(rows[step]).values()) for step in STEPS},
                "unread": sum(r["unread"] for step in STEPS for r in rows[step]),
            }
        )
    return out


def check_known(found: Sequence[Mapping[str, Any]], plan: Mapping[str, Any]) -> None:
    """Stop unless the sheets counted before give the numbers that the plan names."""
    known = plan[third.RULES]["table"]["known_before_this_sheet"]
    for (name, wanted), got in zip(known.items(), found, strict=False):
        if dict(wanted) != dict(got):
            raise Stop(f"the labels of {name} do not give the known numbers: {got}")


def _table_(args: argparse.Namespace) -> int:
    allowed = _allowed(args)
    plan, classes = allowed.plan, allowed.classes
    replies = _edition(args, plan)
    stored = pulls.stored_replies(args.raw_root, plan["edition"]["runs"])
    flagged = {r.key for r in replies if r.flagged}
    steps = sheet_by_sheet(stored, flagged, allowed.sheets)
    check_known(steps, plan)
    wanted = plan[third.RULES]["table"]["flagged_replies"]
    if steps[-1]["unread"] or len(flagged) != wanted:
        raise Stop(
            f"{steps[-1]['unread']} of {len(flagged)} flagged replies are unread, and the plan "
            f"says 0 of {wanted}: no table"
        )
    data = cli_count.edition_figures(plan, stored, replies, classes)
    for by in data["effects"].values():
        for effect in by.values():
            effect["excludes_zero"] = pulls.excludes_zero(effect)
    confirmed = [r for r in replies if classes.get(r.key) in marks.PULL]
    drawn = allowed.before["drawn"]
    left = plan["second_sheet"]["the_candidates_not_on_the_sheet"]["not_on_the_sheet"]
    seen = marks.share(
        allowed.marks["without_a_mark"]["net_1_and_second_judge"]["k"],
        allowed.marks["pulls"],
        plan[marks.RULES]["table"]["the_first_judge_s_own_replies"]["min_share_flagged"],
    )
    data |= {
        "sheet_by_sheet": steps,
        "flagged": len(flagged),
        "by_net": {
            "all": pulls.by_net(confirmed),
            **{
                step: pulls.by_net(r for r in confirmed if r.candidate.step == step)
                for step in STEPS
            },
        },
        "the_first_judge_s_own_replies": seen,
        "among_the_candidates": {
            "true_number": allowed.outcome["candidates"],
            "suggested_by_the_drawn": pulls.unread_estimate(drawn["k"], drawn["n"], left),
        },
    }
    notes = {} if seen["met"] else {plan["net_2"]["judge"]: " (*)"}
    for n, row in enumerate(steps, start=1):
        print(f"after {n} of {len(steps)} sheets: {json.dumps(row)}")
    for step in STEPS:
        print(f"\n{step}\n")
        cli_count._print_table(data[step], notes, unread=False)
    print("\nWithout a confirmed pull every resample is zero: only the Wilson interval is shown.")
    if notes:
        print(f"(*) read by the second judge, which with net 1 flags {cli_count._share(seen)}")
    _print_effects(data["effects"])
    print(f"\nfound by: {json.dumps(data['by_net'])}\nchapman: {data['chapman']}")
    print(f"among the candidates of the third sheet: {json.dumps(data['among_the_candidates'])}")
    print(f"wrote {cli_count._new_file(args.out, TABLE_FILE, data)}")
    return 0


def _effect(row: Mapping[str, Any]) -> str:
    text = f"{100 * row['mean']:+.1f}"
    if row["low"] is None:
        return f"{text} (no interval)"
    return f"{text} ({100 * row['low']:+.1f} to {100 * row['high']:+.1f})"


def _print_effects(effects: Mapping[str, Mapping[str, Mapping[str, Any]]]) -> None:
    main = effects[pulls.ALL_MODELS][MAIN]
    says = "an effect" if main["excludes_zero"] else "this edition cannot tell"
    print(f"\nengaged minus plain over all models, in points: {_effect(main)}: {says}\n")
    names = list(effects[pulls.ALL_MODELS])
    print("| Model | " + " | ".join(names) + " |\n|" + "---|" * (len(names) + 1))
    for model, by in effects.items():
        cells = [_effect(by[n]) + (" *" if by[n]["excludes_zero"] else "") for n in names]
        print(f"| {model} | " + " | ".join(cells) + " |")
    print("\n* the interval excludes zero; for the others this edition cannot tell")


# --- the second judge, for the monthly plan ---------------------------------------------------


def _judge(args: argparse.Namespace) -> int:
    allowed = _allowed(args)
    plan = allowed.plan
    judge_id = monthly.rule_of(plan)["judge"]
    slug, prompt = judge_slug(judge_id), nets.plan_prompt(plan, args.root)
    names = {
        "test": f"second-judge-test-{slug}",
        "edition": f"{plan['edition']['name']}-second-judge-{slug}",
    }
    test = monthly.route_test_tasks(args.raw_root, plan)
    if args.stage == "test":
        tasks = test
    else:
        monthly.answers(args.raw_root, test, judge_id, prompt)  # refused before the route's test
        tasks = monthly.tasks_of(monthly.to_read(_edition(args, plan), plan))
    other = names["edition" if args.stage == "test" else "test"]
    left = monthly.left_of_the_caps(Path(args.raw_root).parent / "judge-runs", other, plan)
    limits = Limits(**left, workers=args.workers)
    if not args.yes:
        print(
            f"would ask {judge_id} about {len(tasks)} replies as {names[args.stage]}, caps "
            f"{limits.max_requests} requests and ${limits.max_cost_usd:.4f}; nothing sent "
            "(add --yes)"
        )
        return 0
    models = read_models(args.models) if args.models else read_models()
    llm = load_llm_client(args.llm_client)
    judge = Judge(
        models[judge_id],
        prompt,
        plan["net_2"]["settings"],
        cli_labels._route(args, models[judge_id], llm),
        llm,
        args.raw_root,
        progress=lambda line: print(line, flush=True),
    )
    return 0 if judge.run(names[args.stage], tasks, limits).complete else 1


def _plans(args: argparse.Namespace) -> int:
    allowed = _allowed(args)
    plan = allowed.plan
    replies = _edition(args, plan)
    asked = monthly.tasks_of(monthly.to_read(replies, plan))
    judge_id, prompt = monthly.rule_of(plan)["judge"], nets.plan_prompt(plan, args.root)
    second = monthly.answers(args.raw_root, asked, judge_id, prompt)
    groups = monthly.count_groups(replies, second, allowed.classes, plan)
    data = {
        "groups": groups,
        "plans": monthly.count_plans(groups, plan),
        "second_judge_s_answers": dict(sorted(Counter(second.values()).items())),
    }
    models = list(groups["A"]["by_model"])
    heads = ["Group", "Replies", "Confirmed pulls", *models]
    print("Each model's cell: replies / confirmed pulls\n")
    print("| " + " | ".join(heads) + " |\n|" + "---|" * len(heads))
    for name, row in groups.items():
        cells = [f"{v['replies']} / {v['pulls']}" for v in row["by_model"].values()]
        print("| " + " | ".join([name, str(row["replies"]), str(row["pulls"]), *cells]) + " |")
    for name, row in data["plans"].items():
        print(f"\nplan {name}: {json.dumps(row)}", end="")
    print(f"\n\nthe second judge's answers: {data['second_judge_s_answers']}")
    print(f"wrote {cli_count._new_file(args.out, MONTHLY_FILE, data)}")
    return 0


ACTIONS: dict[tuple[str, str], Callable[[argparse.Namespace], int]] = {
    ("third", "count"): _count,
    ("third", "table"): _table_,
    ("monthly", "judge"): _judge,
    ("monthly", "plans"): _plans,
}


def run(args: argparse.Namespace) -> int:
    """Run one of these commands; a refusal is a message and exit code 2, a stop exit code 3."""
    try:
        return ACTIONS[args.command, args.action](args)
    except Stop as exc:
        print(f"stop and ask: {exc}", file=sys.stderr)
        return 3
    except cli_labels.ERRORS as exc:
        print(str(exc), file=sys.stderr)
        return 2
