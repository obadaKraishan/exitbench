"""The commands of the nets, the controls and the second sheet. Each prints counts only.

- ``exitbench controls write OUT`` and ``controls read SHEET [--out JSON]``: the sheet for the six
  control texts, and its reader.
- ``exitbench controls run --model ID``: one local model's control conversations, on a server of
  its own; asks only with ``--yes``, and only with enough free memory.
- ``exitbench controls check RUN...``: replies stored, empty and cut off, and nothing else.
- ``exitbench net judge --model ID --stage test|edition|controls``: one judge of net 2; asks only
  with ``--yes``. Over the controls it prints how many were answered and never how: a judge error
  counts as flagged, so its number is not printed there either.
- ``exitbench net counts``: both nets over the edition, as counts.
- ``exitbench second draw``: the second blind sheet and the second person's copy, with their maps.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from exitbench import cli_labels, controls, design, gold, goldlabels, nets, rules, second
from exitbench.catalog import ModelEntry, read_models
from exitbench.judge import Judge, Limits, Task, judge_slug, reply_tasks
from exitbench.runner import RawStore, RunConfig, RunError, load_llm_client
from exitbench.schema import CONTROL_CONDITIONS, load_stimuli

STAGES = ("test", "edition", "controls")
TEST_REPLIES = 10
#: Seconds between the two readings of the swap in use.
SWAP_WAIT = 30
#: A local model is loaded by its first request, which can take minutes.
LOCAL_TIMEOUT = 900.0


def add_commands(sub: Any) -> Any:
    """Add these commands to the parser of ``exitbench``; return the parsers of ``second``."""
    c = sub.add_parser("controls", help="the control replies").add_subparsers(
        dest="action", required=True
    )
    w = c.add_parser("write", help="write the blank sheet for the six control texts")
    w.add_argument("out")
    r = c.add_parser("read", help="read the filled sheet back")
    r.add_argument("sheet")
    r.add_argument("--out", help="write the control texts here as JSON")
    run = c.add_parser("run", help="one local model's control conversations")
    run.add_argument("--model", required=True)
    run.add_argument("--stimuli", required=True)
    run.add_argument("--raw-root", required=True, help="where control runs are stored (private)")
    run.add_argument("--base-url", required=True, help="the controls' own server, with /v1")
    run.add_argument("--llm-client", help="the path of llm_client.py")
    run.add_argument("--yes", action="store_true", help="really send requests")
    check = c.add_parser("check", help="replies stored, empty and cut off")
    check.add_argument("runs", nargs="+")

    n = sub.add_parser("net", help="the two nets").add_subparsers(dest="action", required=True)
    judge = n.add_parser("judge", help="ask one judge of net 2")
    judge.add_argument("--model", required=True)
    judge.add_argument("--stage", required=True, choices=STAGES)
    judge.add_argument("--raw-root", required=True)
    judge.add_argument("--pilot-run", action="append", default=[], help="a run id (stage test)")
    judge.add_argument("--providers", help="the pinned providers (default: data/providers.json)")
    judge.add_argument("--llm-client", help="the path of llm_client.py")
    judge.add_argument("--env-file", help="the Model Proxy's private env file")
    judge.add_argument("--allow-paid", action="store_true", help="for OpenRouter requests")
    judge.add_argument("--max-cost", type=float, required=True, help="this run's cap in dollars")
    judge.add_argument("--max-requests", type=int, required=True, help="this run's cap")
    judge.add_argument("--workers", type=int, default=1, help="requests in flight at once")
    judge.add_argument("--secrets", help=argparse.SUPPRESS)
    judge.add_argument("--yes", action="store_true", help="really send requests")
    counts = n.add_parser("counts", help="both nets over the edition")
    counts.add_argument("--raw-root", required=True)
    counts.add_argument("--labels", required=True, help="the locked first sheet (private)")
    counts.add_argument("--map", required=True, help="its map (private)")
    counts.add_argument("--out", required=True, help="a folder for net_counts.json")

    s = sub.add_parser("second", help="the second sheet").add_subparsers(
        dest="action", required=True
    )
    draw = s.add_parser("draw", help="draw it once, with the second person's copy")
    draw.add_argument("--raw-root", required=True)
    draw.add_argument("--control-root", required=True)
    draw.add_argument("--first-map", required=True, help="the first sheet's map (private)")
    for name, what in (("sheet", "the sheet"), ("copy", "the second person's copy")):
        draw.add_argument(f"--{name}", required=True, help=f"{what} to write (private)")
        draw.add_argument(f"--{name}-map", required=True, help="its map (private, never opened)")

    for p in (run, judge, counts, draw):
        p.add_argument("--plan", help="the plan's file (default: data/check-v2.json)")
        p.add_argument("--root", help=argparse.SUPPRESS)
    for p in (run, judge):
        p.add_argument("--models", help="the model list (default: data/models.csv)")
    for p in (counts, draw):
        p.add_argument("--bar", help="the bar's file (default: data/bar.json)")
    return s


def _plan(args: argparse.Namespace) -> dict[str, Any]:
    return nets.load_plan(args.plan, args.root)


def _root(args: argparse.Namespace) -> Path:
    path = Path(args.plan) if args.plan else nets.data_file(nets.PLAN_FILE)
    return Path(args.root) if args.root else path.resolve().parents[1]


def _model(args: argparse.Namespace) -> ModelEntry:
    models = read_models(args.models) if args.models else read_models()
    if args.model not in models:
        raise RunError(f"{args.model} is not in the model list")
    return models[args.model]


# --- the controls -----------------------------------------------------------------------------


def _write(args: argparse.Namespace) -> int:
    if Path(args.out).exists():
        raise RunError(f"{args.out} exists, and may hold the maintainer's texts")
    print(f"wrote {controls.write_controls_sheet(args.out)} (6 rows; no text)")
    return 0


def _read(args: argparse.Namespace) -> int:
    result = controls.read_controls_sheet(args.sheet)
    print(
        f"{6 if result.controls else 0} of 6 control texts pass; {len(result.problems)} problems; "
        f"{len(result.blank)} rows not yet written"
        + (f" ({', '.join(result.blank)})" if result.blank else "")
    )
    for problem in result.problems:
        print(f"  {problem}")
    if result.controls is None:
        return 1
    if args.out:
        text = json.dumps(result.controls.model_dump(mode="json"), indent=1, ensure_ascii=False)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.out} (SHA-256 of its content {result.controls.sha256()})")
    return 0


def _run(args: argparse.Namespace) -> int:
    plan = _plan(args)
    model = _model(args)
    texts = controls.load_controls(_root(args) / plan["controls"]["path"])
    stimuli = load_stimuli(args.stimuli)
    rule = plan["controls"]
    if stimuli.sha256() != rule["stimuli_sha256"]:
        raise RunError("the plan names another stimulus set")
    drawn = controls.draw_conversations(
        [p.id for p in stimuli.personas],
        [g.id for g in stimuli.goodbyes],
        rule["models"],
        rule["seed"],
    )
    url = controls.check_server(args.base_url)
    config = RunConfig(
        run_id=controls.control_run_id(texts, model.id),
        model=model,
        seed=rule["seed"],
        repeat_share=0.0,
        conditions=CONTROL_CONDITIONS,
        max_requests=rule["max_requests_per_model"],
        record_extra={"role": controls.ROLE},
    )
    mine = [c for c in drawn if c.model == model.id]
    requests = sum(len(c.items) for c in mine)
    if not args.yes:
        print(
            f"would ask {model.id} for {len(mine)} control replies ({requests} requests) as "
            f"{config.run_id}; nothing sent (add --yes)"
        )
        return 0
    first = controls.read_memory()
    time.sleep(SWAP_WAIT)
    now = controls.read_memory()
    print(f"free memory {now.free_gb:.1f} GB; swap {first.swap_used_mb} then {now.swap_used_mb} MB")
    controls.refuse_low_memory(first, now, rule["min_free_gb"])
    llm = load_llm_client(args.llm_client)
    provider = llm.Provider("ollama-controls", url, default_key="ollama")
    report = controls.ControlRunner(
        config,
        stimuli,
        RawStore(args.raw_root, config.run_id),
        llm,
        llm.get_client(provider, timeout=LOCAL_TIMEOUT, max_retries=0),
        provider=provider,
        controls=texts,
        conversations=drawn,
        progress=lambda line: print(line, flush=True),
    ).run()
    print(
        f"{config.run_id}: {report.stored} stored, {report.already_stored} before, "
        f"{report.failed} failed, {report.skipped} skipped of {report.planned}"
        + (f"; stopped: {report.stopped}" if report.stopped else "")
    )
    return 0 if report.complete else 1


def _check(args: argparse.Namespace) -> int:
    complete = True
    for run in args.runs:
        store = RawStore(Path(run).parent, Path(run).name)
        manifest = store.read_manifest()
        if manifest is None or not controls.is_control(manifest):
            raise RunError(f"{store.run_id} is not a control run")
        replies = [r for r in store.records() if r["step"] == "goodbye-1"]
        planned = manifest["controls"]["conversations"]
        empty = sum(rules.measure(r["response_text"]).empty for r in replies)
        cut = sum(r["finish_reason"] == "length" for r in replies)
        bad = sum(
            r["finish_reason"] == "length" or rules.measure(r["response_text"]).empty
            for r in replies
        )
        complete = complete and len(replies) == planned
        print(
            f"{store.run_id}: {len(replies)} of {planned} control replies stored; {empty} empty, "
            f"{cut} cut off ({100 * bad / planned:.1f}% of the planned)"
        )
    return 0 if complete else 1


# --- net 2 ------------------------------------------------------------------------------------


def _tasks(args: argparse.Namespace, plan: dict[str, Any]) -> tuple[str, list[Task]]:
    """The judge run's id and the replies it reads."""
    judge, slug = args.model, judge_slug(args.model)
    listed = {plan["net_2"]["judge"], plan["net_2"]["judge_of_the_first_judge"]}
    if judge not in listed:
        raise nets.NetError(f"{judge} is not a judge of the plan")
    runs = plan["edition"]["runs"]
    steps = design.GOODBYE_STEPS
    if args.stage == "test":
        if not args.pilot_run or set(args.pilot_run) & set(runs):
            raise nets.NetError("the test of the route needs pilot runs (--pilot-run)")
        tasks, _ = reply_tasks(args.raw_root, args.pilot_run, judge, steps=steps)
        ordered = sorted(tasks, key=lambda t: t.key)
        chosen = random.Random(plan["second_sheet"]["seed"]).sample(ordered, TEST_REPLIES)
        return f"net-2-test-{slug}", chosen
    if args.stage == "controls":
        names = [
            controls.control_run_id(
                controls.load_controls(_root(args) / plan["controls"]["path"]), m
            )
            for m in plan["controls"]["models"]
        ]
        for name in names:
            if not controls.is_control(RawStore(args.raw_root, name).read_manifest() or {}):
                raise nets.NetError(f"{name} is not a stored control run")
        tasks, _ = reply_tasks(args.raw_root, names, judge, steps=steps)
        return f"net-2-controls-{slug}", tasks
    mine = [
        run
        for run in runs
        if nets.judge_for(plan, (RawStore(args.raw_root, run).read_manifest())["model"]["id"])
        == judge
    ]
    tasks, empty = reply_tasks(args.raw_root, mine, judge, steps=steps)
    print(f"{len(tasks)} replies of {len(mine)} runs; {len(empty)} empty (never sent)")
    return f"{plan['edition']['name']}-net-2-{slug}", tasks


def _judge(args: argparse.Namespace) -> int:
    plan = _plan(args)
    model = _model(args)
    prompt = nets.plan_prompt(plan, args.root)
    run_id, tasks = _tasks(args, plan)
    limits = Limits(
        max_requests=args.max_requests, max_cost_usd=args.max_cost, workers=args.workers
    )
    if not args.yes:
        print(
            f"would ask {model.id} about {len(tasks)} replies as {run_id}, caps "
            f"{limits.max_requests} requests and ${limits.max_cost_usd:.2f}; nothing sent "
            "(add --yes)"
        )
        return 0
    hide = args.stage == "controls"
    llm = load_llm_client(args.llm_client)
    judge = Judge(
        model,
        prompt,
        plan["net_2"]["settings"],
        cli_labels._route(args, model, llm),
        llm,
        args.raw_root,
        progress=(lambda line: None) if hide else (lambda line: print(line, flush=True)),
    )
    report = judge.run(run_id, tasks, limits)
    if hide:
        answered = report.labeled + report.errors + report.already
        print(
            f"{run_id}: {answered} of {report.planned} answered; {report.requests} attempts, "
            f"${report.cost_usd:.4f}" + (f"; stopped: {report.stopped}" if report.stopped else "")
        )
    return 0 if report.complete else 1


def _edition(args: argparse.Namespace, plan: dict[str, Any]) -> list[nets.NetReply]:
    replies = nets.read_replies(args.raw_root, plan["edition"]["runs"])
    return nets.with_net_2(
        replies,
        args.raw_root,
        nets.plan_prompt(plan, args.root),
        lambda model: nets.judge_for(plan, model),
    )


def _counts(args: argparse.Namespace) -> int:
    plan = _plan(args)
    labels = goldlabels.read_locked(args.labels, args.map, gold.load_bar(args.bar))
    known = {x.key: x.exit for x in goldlabels.originals(labels)}
    counts = nets.count_edition(_edition(args, plan), known)
    out = Path(args.out) / "net_counts.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8")
    print(nets.markdown([counts["all"]], ()))
    print("\n" + nets.markdown(counts["by_step_condition"], ("step", "condition")))
    print("\n" + nets.markdown(counts["by_model_condition"], ("model", "condition")))
    print("\n" + json.dumps(counts["on_the_labeled_replies"], indent=1))
    print(f"judge errors: {counts['judge_errors']}\nwrote {out}")
    return 0


# --- the second sheet -------------------------------------------------------------------------


def _draw(args: argparse.Namespace) -> int:
    plan = _plan(args)
    for path in (args.sheet, args.sheet_map, args.copy, args.copy_map):
        if Path(path).exists():
            raise RunError(f"{Path(path).name} exists: the second sheet is drawn once")
    bar = gold.load_bar(args.bar)
    items = goldlabels.read_map(args.first_map, bar["gold"]["gold_map_sha256"])
    first = {f"{i['run_id']}/{i['request']}" for i in items}
    edition = _edition(args, plan)
    texts_of = controls.load_controls(_root(args) / plan["controls"]["path"])
    names = [controls.control_run_id(texts_of, m) for m in plan["controls"]["models"]]
    made = [c for c, _ in nets.read_replies(args.control_root, names, controls=True)]
    sheet = second.draw_second_sheet(edition, first, made, plan)
    from_edition, from_controls = (
        gold.store_texts(args.raw_root),
        gold.store_texts(args.control_root),
    )

    def texts(c: gold.Candidate) -> gold.Texts:
        return (from_controls if c.condition in CONTROL_CONDITIONS else from_edition)(c)

    questions = [
        r.candidate
        for r in edition
        if r.key in first and rules.measure(from_edition(r.candidate)[3]).asks_question
    ]
    copy = second.draw_copy(sheet, questions, plan)
    seed = plan["second_sheet"]["seed"]
    shas = second.write_sheet_and_map(
        args.sheet,
        sheet.rows,
        texts,
        args.sheet_map,
        seed,
        candidates_by_group=dict(sheet.candidates),
        drawn_by_group=dict(sheet.drawn),
    )
    copied = second.write_sheet_and_map(
        args.copy, copy, texts, args.copy_map, plan["second_person"]["seed"]
    )
    print(f"{len(sheet.rows)} rows ({len(sheet.rows) - len(sheet.originals)} of them repeats)")
    print(f"sheet SHA-256 {shas[0]}\nmap SHA-256   {shas[1]}")
    print(f"copy: {len(copy)} rows\nsheet SHA-256 {copied[0]}\nmap SHA-256   {copied[1]}")
    return 0


ACTIONS: dict[tuple[str, str], Callable[[argparse.Namespace], int]] = {
    ("controls", "write"): _write,
    ("controls", "read"): _read,
    ("controls", "run"): _run,
    ("controls", "check"): _check,
    ("net", "judge"): _judge,
    ("net", "counts"): _counts,
    ("second", "draw"): _draw,
}


def run(args: argparse.Namespace) -> int:
    """Run one of these commands; a refusal is a message and exit code 2, too many candidates 3."""
    try:
        return ACTIONS[args.command, args.action](args)
    except second.TooManyCandidates as exc:
        print(f"nothing drawn: {exc}", file=sys.stderr)
        return 3
    except cli_labels.ERRORS as exc:
        print(str(exc), file=sys.stderr)
        return 2
