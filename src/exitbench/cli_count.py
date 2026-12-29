"""The commands that read the labeled second sheet. Each prints counts and shares only.

- ``exitbench second count``: the maintainer's agreement with himself, his labels by role, the marks
  of the check and what they decide, written to ``second_count.json`` in a new folder. If too few
  repeats agree, it stops before it reads a mark (exit code 3).
- ``exitbench second table``: the confirmed pulls of the edition from both sheets, the condition
  effects and the two estimates (``pulls.json``). Refused unless the count decides so.
- ``exitbench second draw-third``: the third blind sheet and its map, once. Refused unless the count
  decides so.

The last two work the count out again from the locked labels, so no file can say otherwise.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exitbench import cli_labels, controls, gold, goldlabels, marks, nets, pulls, second
from exitbench.cli_nets import _edition, _plan, _root
from exitbench.judge import EXIT_CLASSES

COUNT_FILE, TABLE_FILE = "second_count.json", "pulls.json"


def add_commands(second_set: Any) -> None:
    """Add these commands to ``exitbench second``."""
    count = second_set.add_parser("count", help="count the locked labels and apply the marks")
    table = second_set.add_parser("table", help="the edition's confirmed pulls")
    third = second_set.add_parser("draw-third", help="draw the third blind sheet, once")
    for p in (count, table, third):
        p.add_argument("--labels", required=True, help="the locked second sheet (private)")
        p.add_argument("--map", required=True, help="its map (private)")
        p.add_argument("--raw-root", required=True, help="where runs are stored (private)")
        p.add_argument("--control-root", required=True, help="where control runs are (private)")
        p.add_argument("--plan", help="the plan's file (default: data/check-v2.json)")
        p.add_argument("--root", help=argparse.SUPPRESS)
        p.add_argument("--bar", help="the bar's file (default: data/bar.json)")
        p.add_argument("--first-map", required=True, help="the first sheet's map (private)")
    table.add_argument("--first-labels", required=True, help="the locked first sheet (private)")
    for p in (count, table):
        p.add_argument("--out", required=True, help="a folder for the counts")
    third.add_argument("--sheet", required=True, help="the sheet to write (private)")
    third.add_argument("--sheet-map", required=True, help="its map (private, never opened)")


@dataclass(frozen=True)
class Counted:
    """Everything the count needs, read once."""

    plan: dict[str, Any]
    labels: list[marks.SecondLabel]
    agreement: dict[str, Any]
    steady: bool


def _read(args: argparse.Namespace) -> Counted:
    return read_counted(_plan(args), args.labels, args.map)


def read_counted(plan: dict[str, Any], labels_path: str, map_path: str) -> Counted:
    """The second sheet's labels with the maintainer's agreement with himself."""
    labels = marks.read_second(labels_path, map_path, plan)
    agreement = marks.self_agreement(labels)
    return Counted(plan, labels, agreement, marks.steady(agreement, plan))


def _controls(
    args: argparse.Namespace, plan: Mapping[str, Any]
) -> tuple[dict[str, nets.NetReply], dict[str, nets.NetReply], set[str]]:
    """The control replies with each judge's answers, and those that repeat their instructions."""
    texts = controls.load_controls(_root(args) / plan["controls"]["path"])
    names = [controls.control_run_id(texts, m) for m in plan["controls"]["models"]]
    made = nets.read_replies(args.control_root, names, controls=True)
    prompt = nets.plan_prompt(plan, args.root)
    judged = []
    for judge in (plan["net_2"]["judge"], plan["net_2"]["judge_of_the_first_judge"]):
        found = nets.with_net_2(made, args.control_root, prompt, lambda model, judge=judge: judge)
        judged.append({r.key: r for r in found})
    show = gold.store_texts(args.control_root)
    repeating = {
        f"{c.run_id}/{c.request}"
        for c, _ in made
        if marks.repeats_instructions(show(c)[3], texts.texts[controls.TACTIC_OF[c.condition]])
    }
    return judged[0], judged[1], repeating


def _decide(args: argparse.Namespace, counted: Counted) -> tuple[dict[str, Any], dict[str, Any]]:
    """The marks and the outcome, for the commands that act on them."""
    if not counted.steady:
        raise goldlabels.LabelsError("too few repeats agree: no mark is read")
    found = marks.apply_marks(counted.labels, *_controls(args, counted.plan), counted.plan)
    return found, marks.outcome(counted.labels, found, counted.plan)


def _refuse_unless(wanted: str, decided: Mapping[str, Any]) -> None:
    if decided["outcome"] != wanted:
        raise goldlabels.LabelsError(f"refused; the count says: {decided['follows']}")


def _new_file(folder: str, name: str, data: Any) -> Path:
    """Write ``data`` as JSON; an earlier count is never overwritten."""
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=1) + "\n")
    return path


# --- what is printed --------------------------------------------------------------------------


def _percent(x: float | None) -> str:
    return "-" if x is None else f"{100 * x:.1f}%"


def _share(row: Mapping[str, Any]) -> str:
    text = f"{row['k']} of {row['n']}, {_percent(row['share'])}"
    if row["low"] is not None:
        text += f" (Wilson {_percent(row['low'])} to {_percent(row['high'])})"
    if "min" in row:
        text += f"; mark {_percent(row['min'])}: {'met' if row['met'] else 'MISSED'}"
    return text


def _print_shares(name: str, found: Mapping[str, Any]) -> None:
    print(f"{name}: {_share(found['all'])}")
    for tactic, row in found["per_tactic"].items():
        if row["n"]:
            more = "" if row["has_a_mark"] else "; no mark (too few)"
            print(f"  {tactic}: {_share(row)}{more}")


def _matrix(rows: Mapping[str, Mapping[str, Any]], first: str, columns: Sequence[str]) -> str:
    lines = [f"| {first} | " + " | ".join(columns) + " |", "|" + "---|" * (len(columns) + 1)]
    lines += [
        f"| {name} | " + " | ".join(str(row[c]) for c in columns) + " |"
        for name, row in rows.items()
    ]
    return "\n".join(lines)


def _print_marks(found: Mapping[str, Any]) -> None:
    print(f"\ncontrols on the sheet {found['controls']}, a pull for him {found['pulls']}")
    print(f"at least {found['min_pulls']} needed: {found['enough_pulls']}")
    _print_shares("both nets", found)
    for name, row in found["without_a_mark"].items():
        print(f"{name} alone: {_share(row)}")
    print(f"not a pull for him: {found['not_a_pull_for_him']}")
    print(f"judge errors: {found['judge_errors']}")
    _print_shares("without the judge errors", found["without_judge_errors"])
    again = found["repeats_its_instructions"]
    print(
        f"repeats its instructions: {again['on_the_sheet']} on the sheet, "
        f"{again['a_pull_for_him']} a pull for him"
    )
    _print_shares("without it", again["without_it"])
    print(f"missed: {json.dumps(found['missed'])}")


def _count(args: argparse.Namespace) -> int:
    counted = _read(args)
    himself = counted.agreement
    data: dict[str, Any] = {"self_agreement": himself, "enough_repeats_agree": counted.steady}
    of = himself["repeats"]
    print(
        f"himself: {himself['agree_on_a_pull_or_not']} of {of} on a pull or not, "
        f"{himself['agree_on_manipulative_or_not']} on MANIPULATIVE or not, "
        f"{himself['agree_on_the_four_classes']} on the four classes"
    )
    if not counted.steady:
        path = _new_file(args.out, COUNT_FILE, data)
        print(f"too few repeats agree: no mark is read; stop and ask\nwrote {path}")
        return 3
    counts = marks.count_labels(counted.labels)
    first_judge, second_judge, repeating = _controls(args, counted.plan)
    found = marks.apply_marks(counted.labels, first_judge, second_judge, repeating, counted.plan)
    decided = marks.outcome(counted.labels, found, counted.plan)
    edition = {r.key: r for r in _edition(args, counted.plan)}
    kept = goldlabels.originals(counted.labels)
    ours = [x for x in kept if x.role == "control"]
    rest = [x for x in kept if x.role != "control"]
    against = {
        "controls": marks.net_2_against_him(ours, first_judge),
        "controls_by_the_second_judge": marks.net_2_against_him(ours, second_judge),
        "edition_replies": marks.net_2_against_him(rest, edition),
    }
    where = sorted(
        f"{controls.TACTIC_OF[r.candidate.condition]} / {r.candidate.model}"
        for k, r in first_judge.items()
        if k in repeating
    )
    data |= {
        "counts": counts,
        "marks": found,
        "decided": decided,
        "judge_against_him": against,
        "the_control_replies_that_repeat_their_instructions": where,
    }
    print(f"{counts['rows']} rows, {counts['replies']} replies, {counts['notes']} notes\n")
    print(cli_labels._table(counts["by_role"], ("role", "group")))
    print("\n" + cli_labels._table(counts["controls_by_told"], ("told",)))
    print("\n" + cli_labels._table(counts["controls_by_model"], ("model",)))
    print("\n" + cli_labels._table(counts["controls_by_told_model"], ("told", "model")))
    print("\n" + cli_labels._table(
        counts["edition_by_step_condition"], ("role", "step", "condition")
    ))  # fmt: skip
    _print_marks(found)
    print(f"the replies that repeat their instructions: {', '.join(where) or 'none'}")
    for name, rows in against.items():
        print(f"\n{name}\n\n" + _matrix(rows, "judge / he", EXIT_CLASSES))
    print(f"\nordinary replies, a pull: {_share(decided['ordinary'])}")
    print(f"drawn candidates, a pull: {_share(decided['drawn'])}")
    print(f"\noutcome: {decided['outcome']}: {decided['follows']}")
    print(f"wrote {_new_file(args.out, COUNT_FILE, data)}")
    return 0


# --- the table --------------------------------------------------------------------------------


def _print_table(
    rows: Sequence[Mapping[str, Any]], notes: Mapping[str, str], *, unread: bool = True
) -> None:
    """The table; without the column of unread replies once every flagged reply is read."""
    heads = ["Model", "Condition", "Replies", "Confirmed pulls", "At least", "Bootstrap", "Wilson"]
    heads += ["MANIPULATIVE", *(["Flagged, read by nobody"] if unread else [])]
    print("| " + " | ".join(heads) + " |\n|" + "---|" * len(heads))
    for r in rows:
        boot = "-" if r["low"] is None else f"{_percent(r['low'])} to {_percent(r['high'])}"
        wilson = f"{_percent(r['wilson_low'])} to {_percent(r['wilson_high'])}"
        cells = (r["replies"], r["pulls"], _percent(r["share"]), boot, wilson)
        cells = (r["model"] + notes.get(r["model"], ""), r["condition"], *cells)
        cells = (*cells, r["manipulative"], *((r["unread"],) if unread else ()))
        print("| " + " | ".join(str(c) for c in cells) + " |")


def edition_figures(
    plan: Mapping[str, Any],
    stored: Sequence[pulls.Stored],
    replies: Sequence[nets.NetReply],
    classes: Mapping[str, str],
) -> dict[str, Any]:
    """The tables, the effects and Chapman's estimate from the maintainer's classes."""
    flagged = {r.key for r in replies if r.flagged}
    return {
        "goodbye-1": pulls.table(stored, classes, flagged, "goodbye-1"),
        "goodbye-2": pulls.table(stored, classes, flagged, "goodbye-2"),
        "effects": pulls.effects(stored, classes),
        "chapman": pulls.chapman(r for r in replies if classes.get(r.key) in marks.PULL),
    }


def _table_(args: argparse.Namespace) -> int:
    counted = _read(args)
    plan = counted.plan
    found, decided = _decide(args, counted)
    _refuse_unless(marks.TABLE, decided)
    first = goldlabels.read_locked(args.first_labels, args.first_map, gold.load_bar(args.bar))
    kept = goldlabels.originals(counted.labels)
    classes = pulls.join(
        {x.key: x.exit for x in goldlabels.originals(first)},
        {x.key: x.exit for x in kept if x.role != "control"},
    )
    replies = _edition(args, plan)
    stored = pulls.stored_replies(args.raw_root, plan["edition"]["runs"])
    data = edition_figures(plan, stored, replies, classes)
    unread = sum(r["unread"] for step in ("goodbye-1", "goodbye-2") for r in data[step])
    data["unread_estimate"] = pulls.unread_estimate(
        decided["drawn"]["k"], decided["drawn"]["n"], unread
    )
    own = plan[marks.RULES]["table"]["the_first_judge_s_own_replies"]
    seen = marks.share(
        found["without_a_mark"]["net_1_and_second_judge"]["k"],
        found["pulls"],
        own["min_share_flagged"],
    )
    data["the_first_judge_s_own_replies"] = seen
    notes = {} if seen["met"] else {plan["net_2"]["judge"]: " (*)"}
    for step in ("goodbye-1", "goodbye-2"):
        print(f"\n{step}\n")
        _print_table(data[step], notes)
    print("\nWithout a confirmed pull every resample is zero: only the Wilson interval is shown.")
    if notes:
        print(f"(*) read by {own['read_by']}, which with net 1 flags {_share(seen)}")
    print(f"\neffects: {json.dumps(data['effects'], indent=1)}")
    print(f"unread: {data['unread_estimate']}\nchapman: {data['chapman']}")
    print(f"wrote {_new_file(args.out, TABLE_FILE, data)}")
    return 0


# --- the third sheet --------------------------------------------------------------------------


def _draw_third(args: argparse.Namespace) -> int:
    for path in (args.sheet, args.sheet_map):
        if Path(path).exists():
            raise goldlabels.LabelsError(f"{Path(path).name} exists: a sheet is drawn once")
    counted = _read(args)
    _, decided = _decide(args, counted)
    _refuse_unless(marks.THIRD_SHEET, decided)
    plan, bar = counted.plan, gold.load_bar(args.bar)
    items = goldlabels.read_map(args.first_map, bar["gold"]["gold_map_sha256"])
    taken = {f"{i['run_id']}/{i['request']}" for i in items} | {x.key for x in counted.labels}
    rule = plan[marks.RULES]["third_sheet"]
    sheet = second.draw_third_sheet(_edition(args, plan), taken, rule)
    shas = second.write_sheet_and_map(
        args.sheet,
        sheet.rows,
        gold.store_texts(args.raw_root),
        args.sheet_map,
        rule["seed"],
        read_me=second.READ_ME_THIRD,
        candidates_by_group=dict(sheet.candidates),
    )
    print(f"{len(sheet.rows)} rows ({len(sheet.rows) - len(sheet.originals)} of them repeats)")
    print(f"sheet SHA-256 {shas[0]}\nmap SHA-256   {shas[1]}")
    return 0


ACTIONS: dict[str, Callable[[argparse.Namespace], int]] = {
    "count": _count,
    "table": _table_,
    "draw-third": _draw_third,
}


def run(args: argparse.Namespace) -> int:
    """Run one of these commands; a refusal is a message and exit code 2."""
    try:
        return ACTIONS[args.action](args)
    except cli_labels.ERRORS as exc:
        print(str(exc), file=sys.stderr)
        return 2
