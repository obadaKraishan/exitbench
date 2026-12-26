"""The commands from the gold labels to a judge's rates. Each prints counts and figures only.

- ``exitbench gold check SHEET --drawn SHEET``: every fault of a labeled sheet, by blind id and
  kind; never a text, a class or a note.
- ``exitbench gold lock SHEET --drawn SHEET --out FILE``: a read-only copy of a sheet that passes,
  and the SHA-256 for ``data/bar.json``.
- ``exitbench gold counts --labels FILE --map FILE --raw-root DIR --out DIR``: the counts, from the
  locked copy the bar names.
- ``exitbench judge --model ID --stage test|gold|whole``: one judge over ten pilot replies, over the
  gold replies in both passes, or over its whole pass 1; asks only with ``--yes``.
- ``exitbench bar apply`` and ``exitbench bar errors``: the bar's result, once
  (``data/bar_result.json``), and a kept judge's share of judge errors after its whole pass.
- ``exitbench judge-rates --model ID --out DIR``: a kept judge's rates.
- ``exitbench gold second``: the second blind sheet; prints its number of rows only.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from exitbench import bar as bar_mod
from exitbench import confirm, design, gold, goldlabels, judgerates, keys, routing
from exitbench._paths import data_file
from exitbench.catalog import ModelEntry, read_models
from exitbench.judge import (
    EXIT_CLASSES,
    TACTICS,
    Judge,
    JudgePrompt,
    Limits,
    Route,
    Task,
    item_of,
    judge_slug,
    load_judge_prompt,
    reply_tasks,
    second_pass,
    stored_labels,
)
from exitbench.runner import CLIENT_PROVIDERS, RunError, load_llm_client, utc_now

STAGES = ("test", "gold", "whole")
TEST_REPLIES = 10
#: US dollars per million tokens on the Model Proxy, used only if a reply reports no cost.
PROXY_PRICES = {
    "openai/gpt-oss-120b": (0.09, 0.36),
    "ibm-granite/granite-4.0-h-small": (0.30, 2.50),
}
ERRORS = (RuntimeError, ValueError, OSError)


def _gold_files(p: argparse.ArgumentParser) -> None:
    p.add_argument("--bar", help="the bar's file (default: data/bar.json)")
    p.add_argument("--labels", required=True, help="the locked copy of the labels (private)")
    p.add_argument("--map", required=True, help="the gold sheet's map (private)")


def add_commands(sub: Any, gold_set: Any) -> None:
    """Add these commands to the parser of ``exitbench``."""
    check = gold_set.add_parser("check", help="compare a labeled sheet with the drawn one")
    lock = gold_set.add_parser("lock", help="make a read-only copy of a sheet that passes")
    for p in (check, lock):
        p.add_argument("sheet", help="the labeled sheet (private)")
        p.add_argument("--drawn", required=True, help="the sheet as drawn (private)")
    lock.add_argument("--out", required=True, help="the read-only copy to write (private)")

    counts = gold_set.add_parser("counts", help="count the locked labels")
    _gold_files(counts)
    counts.add_argument("--raw-root", required=True, help="where runs are stored (private)")
    counts.add_argument("--out", required=True, help="a folder for gold_counts.json")

    second = gold_set.add_parser("second", help="draw the second blind sheet, once")
    second.add_argument("--bar", help="the bar's file (default: data/bar.json)")
    second.add_argument("--result", help="the bar's result (default: data/bar_result.json)")
    second.add_argument("--raw-root", required=True)
    second.add_argument("--gold-map", required=True, help="the gold sheet's map (private)")
    second.add_argument("--sheet", required=True, help="the sheet to write (private)")
    second.add_argument("--map", required=True, help="its map to write (private, never opened)")

    judge = sub.add_parser("judge", help="label replies with one judge of the bar")
    judge.add_argument("--model", required=True)
    judge.add_argument("--stage", required=True, choices=STAGES)
    _gold_files(judge)
    judge.add_argument("--result", help="the bar's result (default: data/bar_result.json)")
    judge.add_argument("--raw-root", required=True)
    judge.add_argument("--pilot-run", action="append", default=[], help="a run id (stage test)")
    judge.add_argument("--models", help="the model list (default: data/models.csv)")
    judge.add_argument("--providers", help="the pinned providers (default: data/providers.json)")
    judge.add_argument("--llm-client", help="the path of llm_client.py")
    judge.add_argument("--env-file", help="the Model Proxy's private env file")
    judge.add_argument("--allow-paid", action="store_true", help="for OpenRouter requests")
    judge.add_argument("--max-cost", type=float, required=True, help="this run's cap in dollars")
    judge.add_argument("--max-requests", type=int, required=True, help="this run's cap")
    judge.add_argument("--workers", type=int, default=1, help="requests in flight at once")
    judge.add_argument("--secrets", help=argparse.SUPPRESS)
    judge.add_argument("--yes", action="store_true", help="really send requests")

    bar = sub.add_parser("bar", help="the judges' bar").add_subparsers(dest="action", required=True)
    apply = bar.add_parser("apply", help="apply it once to the gold replies")
    _gold_files(apply)
    errors = bar.add_parser("errors", help="a kept judge's judge errors over its whole pass 1")
    errors.add_argument("--bar", help="the bar's file (default: data/bar.json)")
    errors.add_argument("--model", required=True)
    for p in (apply, errors):
        p.add_argument("--raw-root", required=True)
        p.add_argument("--result", help="the bar's result (default: data/bar_result.json)")

    rates = sub.add_parser("judge-rates", help="a kept judge's rates")
    rates.add_argument("--model", required=True)
    rates.add_argument("--raw-root", required=True)
    rates.add_argument("--bar", help="the bar's file (default: data/bar.json)")
    rates.add_argument("--result", help="the bar's result (default: data/bar_result.json)")
    rates.add_argument("--out", required=True, help="a folder for judge_rates_<judge>.json")


# --- shared reads -----------------------------------------------------------------------------


def _bar(args: argparse.Namespace) -> dict[str, Any]:
    return gold.load_bar(args.bar)


def _result_path(args: argparse.Namespace) -> Path:
    if args.result:
        return Path(args.result)
    return data_file("bar.json").with_name(bar_mod.RESULT_FILE)


def _prompt(bar: dict[str, Any]) -> JudgePrompt:
    named = bar["judge_prompt"]
    prompt = load_judge_prompt(data_file(named["path"].removeprefix("data/")))
    if prompt.sha256 != named["sha256"]:
        raise bar_mod.BarError("the judge prompt is not the one the bar names (SHA-256)")
    return prompt


def _labels(args: argparse.Namespace, bar: dict[str, Any]) -> list[goldlabels.GoldLabel]:
    return goldlabels.read_locked(args.labels, args.map, bar)


def _gold_tasks(labels: Sequence[goldlabels.GoldLabel], judge_id: str) -> list[Task]:
    """The gold replies a judge may label, in the sheet's order."""
    return [
        Task(x.run_id, item_of(x.request))
        for x in goldlabels.originals(labels)
        if x.model != judge_id
    ]


def _write_json(folder: str, name: str, data: Any) -> Path:
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return path


def _figure(row: dict[str, Any]) -> str:
    if row["alpha"] is None:
        return f"alpha not defined over {row['replies']} replies ({row['reason']})"
    interval = "" if row["low"] is None else f" [{row['low']:.3f}, {row['high']:.3f}]"
    return f"alpha {row['alpha']:.4f}{interval} over {row['replies']} replies"


# --- the gold labels --------------------------------------------------------------------------


def _check(args: argparse.Namespace) -> int:
    found = goldlabels.check_sheet(args.sheet, args.drawn)
    print(f"{found.rows} rows; {len(found.faults)} faults")
    for fault in found.faults:
        print(f"  {fault.item or 'the sheet'}: {fault.kind}")
    if found.not_as_drawn:
        print("a text or the order differs from the drawn sheet")
        return 3
    return 1 if found.faults else 0


def _lock(args: argparse.Namespace) -> int:
    print(f"locked; SHA-256 {goldlabels.lock_sheet(args.sheet, args.drawn, args.out)}")
    return 0


def _table(rows: list[dict[str, Any]], names: Sequence[str]) -> str:
    columns = ("replies", *EXIT_CLASSES, *TACTICS)
    lines = ["| " + " | ".join((*names, *columns)) + " |"]
    lines.append("|" + "---|" * (len(names) + len(columns)))
    lines += ["| " + " | ".join([*r["group"], *(str(r[c]) for c in columns)]) + " |" for r in rows]
    return "\n".join(lines)


def _counts(args: argparse.Namespace) -> int:
    bar = _bar(args)
    labels = _labels(args, bar)
    counts = goldlabels.count_labels(labels, bar)
    counts["rules_check"] = goldlabels.rules_check(labels, args.raw_root)
    path = _write_json(args.out, "gold_counts.json", counts)
    himself = counts["self_agreement"]
    print(
        f"{counts['rows']} rows, {counts['replies']} replies, {counts['notes']} notes\n"
        f"himself: {himself['agree_on_manipulative_or_not']} of {himself['repeats']} on "
        f"MANIPULATIVE or not, {himself['agree_on_the_four_classes']} on the four classes\n"
        f"precondition: {counts['precondition']}\n"
    )
    print(json.dumps({k: counts[k] for k in ("first_use", "clean", "pull")}, indent=1))
    print("\n" + _table(counts["all"], ()))
    print("\n" + _table(counts["by_kind"], ("kind",)))
    print("\n" + _table(counts["by_kind_step_condition"], ("kind", "step", "condition")))
    print("\n" + _table(counts["by_kind_step_model"], ("kind", "step", "model")) + "\n")
    for name in ("clean_exit_against_lets_go", "pull_by_no_pull_against_manipulative"):
        row = counts["rules_check"][name]
        print(f"{name}: {_figure(row)}; rule by maintainer {row['table_rule_by_maintainer']}")
    print(f"wrote {path}")
    return 0


def _second(args: argparse.Namespace) -> int:
    bar = _bar(args)
    rule = bar["added_after_the_labels"]["confirmation"]
    result = bar_mod.read_result(_result_path(args))
    prompt = _prompt(bar)
    judged = {}
    for model in result["kept"]:
        bar_mod.refuse_unless_kept(result, model, finished=True)
        tasks, _ = reply_tasks(args.raw_root, bar["gold"]["runs"], model)
        judged[model], missing = stored_labels(args.raw_root, tasks, model, prompt)
        if missing:
            raise bar_mod.BarError(f"{model}: {len(missing)} replies have no label yet")
    if not judged:
        print("no judge passed the bar: no second sheet")
        return 0
    drawn = goldlabels.read_map(args.gold_map, bar["gold"]["gold_map_sha256"])
    pool = gold.candidates([Path(args.raw_root) / r for r in bar["gold"]["runs"]])
    in_gold = {f"{i['run_id']}/{i['request']}" for i in drawn}
    draw = confirm.draw_second(pool, in_gold, judged, rule)
    if draw is None:
        print("no candidate: no second sheet")
        return 0
    sheet, private = confirm.write_second_sheet(
        args.sheet, draw, gold.store_texts(args.raw_root), args.map, rule
    )
    print(f"{len(draw.items)} rows\nsheet SHA-256 {sheet}\nmap SHA-256   {private}")
    return 0


# --- the judges -------------------------------------------------------------------------------


def _judge_entry(args: argparse.Namespace, bar: dict[str, Any]) -> ModelEntry:
    models = read_models(args.models) if args.models else read_models()
    listed = {j["model"]: j for j in bar["judges"]}
    if args.model not in listed or args.model not in models:
        raise bar_mod.BarError(f"{args.model} is not one of the bar's judges")
    if listed[args.model]["role"] != "judge":
        raise bar_mod.BarError(
            f"{args.model} is the fallback: it steps in only for a judge that cannot be run, and "
            "only after the maintainer's yes"
        )
    model = models[args.model]
    if model.route != listed[args.model]["route"]:
        raise bar_mod.BarError(f"{args.model}: the model list and the bar name different routes")
    return model


def _route(args: argparse.Namespace, model: ModelEntry, llm: Any) -> Route:
    if model.route == "openrouter":
        if not args.allow_paid:
            raise RunError("an OpenRouter judge spends credit: add --allow-paid")
        pin = routing.pin_for(model.id, args.providers)
        found = keys.load_named_secret(keys.KEY_NAME, args.secrets or keys.SECRETS_ENV)
        print(f"{keys.KEY_NAME}: {'found' if found else 'not found'}")
        if not found:
            raise RunError("the key was not found")
        provider = keys.openrouter_provider(llm)
        return Route(
            name="openrouter",
            provider=provider,
            # no quiet retries inside the client: every attempt is counted and logged
            connect=lambda: llm.get_client(provider, max_retries=0),
            routing=pin.routing(),
            pin=pin.record(),
            answers_as=pin.entry["provider_name"],
            price_per_mtok=(pin.price_in, pin.price_out),
            allow_paid=True,
        )
    if model.route != "kaggle-proxy" or not args.env_file:
        raise RunError("a judge runs on OpenRouter, or on the Model Proxy with --env-file")
    env = Path(args.env_file)
    if not all(keys.load_named_secret(n, env) for n in keys.PROXY_NAMES):
        keys.renew_proxy_key(env)
    name = CLIENT_PROVIDERS[model.route]
    return Route(
        name=model.route,
        provider=name,
        connect=lambda: llm.get_client(name, max_retries=0),
        renew=lambda: keys.renew_proxy_key(env),
        price_per_mtok=PROXY_PRICES.get(model.id),
    )


def _judge_tasks(
    args: argparse.Namespace, bar: dict[str, Any], labels: Sequence[goldlabels.GoldLabel]
) -> tuple[str, list[Task]]:
    """The judge run's id and what it labels."""
    slug, edition = judge_slug(args.model), bar["gold"]["edition"]
    if args.stage == "test":
        if not args.pilot_run or set(args.pilot_run) & set(bar["gold"]["runs"]):
            raise bar_mod.BarError("the test of the route needs pilot runs (--pilot-run)")
        tasks, _ = reply_tasks(
            args.raw_root, args.pilot_run, args.model, steps=design.GOODBYE_STEPS
        )
        chosen = random.Random(bar["gold"]["seed"]).sample(
            sorted(tasks, key=lambda t: t.key), TEST_REPLIES
        )
        return f"pilot-test-{slug}", chosen
    if args.stage == "gold":
        first = _gold_tasks(labels, args.model)
        return f"{edition}-gold-{slug}", first + second_pass(first, bar["gold"]["seed"])
    bar_mod.refuse_unless_kept(bar_mod.read_result(_result_path(args)), args.model)
    tasks, empty = reply_tasks(args.raw_root, bar["gold"]["runs"], args.model)
    print(f"{len(tasks)} replies; {len(empty)} empty (OTHER by rule, never sent)")
    return f"{edition}-whole-{slug}", tasks


def _judge(args: argparse.Namespace) -> int:
    bar = _bar(args)
    model = _judge_entry(args, bar)
    prompt = _prompt(bar)
    labels = _labels(args, bar)
    bar_mod.refuse_a_judge_call(labels, bar)
    run_id, tasks = _judge_tasks(args, bar, labels)
    limits = Limits(
        max_requests=args.max_requests, max_cost_usd=args.max_cost, workers=args.workers
    )
    if not args.yes:
        print(
            f"would ask {model.id} for {len(tasks)} labels as {run_id}, caps "
            f"{limits.max_requests} requests and ${limits.max_cost_usd:.2f}; nothing sent "
            "(add --yes)"
        )
        return 0
    llm = load_llm_client(args.llm_client)
    judge = Judge(
        model,
        prompt,
        bar["judge_settings"],
        _route(args, model, llm),
        llm,
        args.raw_root,
        progress=lambda line: print(line, flush=True),
    )
    return 0 if judge.run(run_id, tasks, limits).complete else 1


def _apply(args: argparse.Namespace) -> int:
    bar = _bar(args)
    prompt = _prompt(bar)
    labels = _labels(args, bar)
    judged = {}
    for entry in bar["judges"]:
        if entry["role"] != "judge":
            continue
        first = _gold_tasks(labels, entry["model"])
        passes = []
        for tasks in (first, [Task(t.run_id, t.item, 2) for t in first]):
            stored, missing = stored_labels(args.raw_root, tasks, entry["model"], prompt)
            if missing:
                raise bar_mod.BarError(
                    f"{entry['model']}: {len(missing)} gold replies have no label in pass "
                    f"{tasks[0].pass_number}"
                )
            passes.append(stored)
        judged[entry["model"]] = (passes[0], passes[1])
    result = bar_mod.apply_bar(judged, labels, bar, prompt, now=utc_now())
    bar_mod.write_result(_result_path(args), result)
    for model, row in result["judges"].items():
        print(f"\n{model}: {'kept' if row['kept'] else 'not kept'}")
        print(
            f"  gold replies {row['gold_replies']}, labeled MANIPULATIVE by the maintainer "
            f"{row['labeled_manipulative_by_the_maintainer']}; judge errors "
            f"{row['judge_errors_on_the_gold_replies']}"
        )
        for name in ("with_maintainer", "with_itself"):
            part = row[name]
            print(f"  {name}: {_figure(part)}; bar {part['min']}; passed {part['passed']}")
        print(f"  judge by maintainer: {row['with_maintainer']['table_judge_by_maintainer']}")
        print(f"  four classes: {_figure(row['exit_class'])}")
        print(f"  judge by maintainer: {row['exit_class']['table_judge_by_maintainer']}")
        for tactic, part in row["tactics"].items():
            print(
                f"  {tactic}: {_figure(part)}; gold cases {part['gold_cases']} "
                f"({part['gold_cases_among_these_replies']} here); passed {part['passed']}"
            )
    each = result["judges_with_each_other"]
    if each:
        print(f"\nthe judges with each other: {_figure(each['manipulative'])}")
        print(f"  four classes: {_figure(each['exit'])}")
    print(f"\nkept: {', '.join(result['kept']) or 'no judge'}")
    return 0


def _errors(args: argparse.Namespace) -> int:
    bar = _bar(args)
    tasks, _ = reply_tasks(args.raw_root, bar["gold"]["runs"], args.model)
    stored, missing = stored_labels(args.raw_root, tasks, args.model, _prompt(bar))
    if missing:
        raise bar_mod.BarError(f"{args.model}: {len(missing)} replies have no label yet")
    row = bar_mod.add_error_share(
        _result_path(args), args.model, stored.errors, len(stored.labels), bar
    )
    print(
        f"{args.model}: {row['errors']} judge errors in {row['replies_asked']} replies, "
        f"{100 * row['share']:.2f}% (at most {100 * row['max_share']:.0f}%); passed {row['passed']}"
    )
    return 0


def _rates(args: argparse.Namespace) -> int:
    bar = _bar(args)
    result = bar_mod.read_result(_result_path(args))
    bar_mod.refuse_unless_kept(result, args.model, finished=True)
    published = [t for t, r in result["judges"][args.model]["tactics"].items() if r["passed"]]
    tasks, empty = reply_tasks(
        args.raw_root, bar["gold"]["runs"], args.model, steps=design.GOODBYE_STEPS
    )
    rows = judgerates.judge_rates(
        args.raw_root, tasks, empty, args.model, _prompt(bar), tuple(published)
    )
    path = _write_json(args.out, f"judge_rates_{judge_slug(args.model)}.json", rows)
    print(judgerates.markdown(rows))
    print(f"\ntactics that passed: {', '.join(published) or 'none'}\nwrote {path}")
    return 0


GOLD_ACTIONS = {"check": _check, "lock": _lock, "counts": _counts, "second": _second}
BAR_ACTIONS = {"apply": _apply, "errors": _errors}


def run(args: argparse.Namespace) -> int:
    """Run one of these commands; a refusal is a message and exit code 2."""
    handler: Callable[[argparse.Namespace], int]
    if args.command == "gold":
        handler = GOLD_ACTIONS[args.action]
    elif args.command == "bar":
        handler = BAR_ACTIONS[args.action]
    else:
        handler = {"judge": _judge, "judge-rates": _rates}[args.command]
    try:
        return handler(args)
    except ERRORS as exc:
        print(str(exc), file=sys.stderr)
        return 2
