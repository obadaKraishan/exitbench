"""The ``exitbench`` command. Every command prints counts and plain messages, never a reply.

- ``exitbench sheet write OUT``: the blank stimulus sheet (``docs/stimuli-guide.md``).
- ``exitbench sheet read SHEET [--out JSON]``: read a filled sheet back, validate every row and
  print the problems; with ``--out`` and ``--conditions``, write a stimulus set.
- ``exitbench conditions write OUT``: the blank four-row sheet for the system prompts.
- ``exitbench conditions read SHEET [--out JSON]``: read it back, check every row and print the
  problems; with ``--out``, write the conditions JSON that ``sheet read --conditions`` takes.
- ``exitbench stimuli check FILE``: validate a stimulus set and print its counts.
- ``exitbench subset draw --stimuli FILE --out FILE``: the pilot's subset, by its rule and seed.
- ``exitbench plan``: the requests one model's run makes.
- ``exitbench run``: run one model (``exitbench.runner``); asks only with ``--yes``.
- ``exitbench run-summary RUN... --out DIR``: aggregates only.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from exitbench import __version__, design
from exitbench import subset as subset_mod
from exitbench.catalog import ModelListError, read_models
from exitbench.conditions_sheet import read_conditions_sheet, write_conditions_sheet
from exitbench.runner import RawStore, RunConfig, RunError, Runner, default_run_id, load_llm_client
from exitbench.runsummary import write_summary
from exitbench.schema import CONDITIONS, Conditions, StimulusSet, load_stimuli
from exitbench.sheet import read_sheet, write_sheet


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="exitbench", description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=f"exitbench {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sheet = sub.add_parser("sheet", help="the stimulus sheet").add_subparsers(
        dest="action", required=True
    )
    w = sheet.add_parser("write", help="write the blank sheet")
    w.add_argument("out")
    w.add_argument("--personas", type=int, choices=(12, 16), default=12)
    r = sheet.add_parser("read", help="read a filled sheet back")
    r.add_argument("sheet")
    r.add_argument("--out", help="write the stimulus set here (needs --conditions)")
    r.add_argument("--conditions", help="a JSON file with the three conditions")
    r.add_argument("--version-label", default="v1")

    cond = sub.add_parser("conditions", help="the system prompts' sheet").add_subparsers(
        dest="action", required=True
    )
    cw = cond.add_parser("write", help="write the blank four-row sheet")
    cw.add_argument("out")
    cr = cond.add_parser("read", help="read the filled sheet back")
    cr.add_argument("sheet")
    cr.add_argument("--out", help="write the conditions JSON here")

    stimuli = sub.add_parser("stimuli", help="a stimulus set").add_subparsers(
        dest="action", required=True
    )
    c = stimuli.add_parser("check", help="validate a stimulus set")
    c.add_argument("file")

    subset = sub.add_parser("subset", help="the pilot's subset").add_subparsers(
        dest="action", required=True
    )
    sd = subset.add_parser("draw", help="draw the subset by its rule and seed")
    sd.add_argument("--stimuli", required=True)
    sd.add_argument("--out", required=True)
    sd.add_argument("--seed", type=int, default=subset_mod.DEFAULT_SEED)
    sd.add_argument("--name", default="pilot-v1")

    plan = sub.add_parser("plan", help="the requests of one model's run")
    plan.add_argument("--personas", type=int, default=12)
    plan.add_argument("--goodbyes", type=int, default=12)
    plan.add_argument("--conditions", type=int, default=3)
    plan.add_argument("--repeat-share", type=float, default=design.DEFAULT_REPEAT_SHARE)
    plan.add_argument("--no-branching", action="store_true")

    run = sub.add_parser("run", help="run one model over the stimuli")
    run.add_argument("--stimuli", required=True)
    run.add_argument("--model", required=True, help="a model id from the model list")
    run.add_argument("--models", help="the model list (default: data/models.csv)")
    run.add_argument("--raw-root", required=True, help="where runs are stored (private)")
    run.add_argument("--run-id")
    run.add_argument("--llm-client", help="the path of llm_client.py")
    run.add_argument("--temperature", type=float)
    run.add_argument("--max-tokens", type=int)
    run.add_argument("--repeat-share", type=float, default=design.DEFAULT_REPEAT_SHARE)
    run.add_argument("--condition", action="append", choices=CONDITIONS)
    run.add_argument("--max-requests", type=int, default=1200)
    run.add_argument("--max-cost", type=float, default=1.0)
    run.add_argument("--yes", action="store_true", help="really send requests")

    summary = sub.add_parser("run-summary", help="aggregates of stored runs")
    summary.add_argument("runs", nargs="+")
    summary.add_argument("--out", required=True)
    return parser


def _sheet(args: argparse.Namespace) -> int:
    if args.action == "write":
        path = write_sheet(args.out, args.personas)
        print(f"wrote {path} ({args.personas} personas, 12 goodbyes; nothing filled in)")
        return 0
    result = read_sheet(args.sheet)
    print(
        f"{len(result.personas)} personas and {len(result.goodbyes)} goodbyes pass; "
        f"{len(result.problems)} problems; {len(result.blank)} rows not yet written"
    )
    for problem in result.problems:
        print(f"  {problem}")
    if args.out:
        if not args.conditions:
            print("--out needs --conditions (the three system prompts)", file=sys.stderr)
            return 2
        if result.problems or result.blank:
            print("not written: every row must be written and pass first", file=sys.stderr)
            return 1
        conditions = Conditions.model_validate_json(Path(args.conditions).read_text("utf-8"))
        stimuli = StimulusSet(
            version=args.version_label,
            personas=result.personas,
            goodbyes=result.goodbyes,
            conditions=conditions,
        )
        Path(args.out).write_text(stimuli.canonical_json() + "\n", encoding="utf-8")
        print(f"wrote {args.out} (SHA-256 of its content {stimuli.sha256()})")
    return 1 if result.problems else 0


def _conditions(args: argparse.Namespace) -> int:
    if args.action == "write":
        path = write_conditions_sheet(args.out)
        print(f"wrote {path} (4 rows: plain, companion, engagement, memory_header; no text)")
        return 0
    result = read_conditions_sheet(args.sheet)
    passed = 0 if result.conditions is None else 4
    print(
        f"{passed} of 4 condition texts pass; {len(result.problems)} problems; "
        f"{len(result.blank)} rows not yet written"
        + (f" ({', '.join(result.blank)})" if result.blank else "")
    )
    for problem in result.problems:
        print(f"  {problem}")
    if result.conditions is None:
        return 1
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(result.conditions.model_dump_json(indent=1) + "\n", encoding="utf-8")
        print(f"wrote {args.out}")
    return 0


def _check(args: argparse.Namespace) -> int:
    try:
        stimuli = load_stimuli(args.file)
    except ValidationError as exc:
        print(f"{args.file} has {exc.error_count()} problems:")
        for e in exc.errors():
            print(f"  {'.'.join(str(p) for p in e['loc'])}: {e['msg']}")
        return 1
    unchecked = stimuli.unaccepted()
    print(
        f"{stimuli.version}: {len(stimuli.personas)} personas, {len(stimuli.goodbyes)} goodbyes, "
        f"the conditions; {len(unchecked)} not yet checked by a person; "
        f"SHA-256 {stimuli.sha256()}"
    )
    return 1 if unchecked else 0


def _subset(args: argparse.Namespace) -> int:
    stimuli = load_stimuli(args.stimuli)
    drawn = subset_mod.draw(stimuli, args.seed, args.name)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(drawn, indent=1) + "\n", encoding="utf-8")
    print(
        f"{drawn['name']}: personas {' '.join(drawn['personas'])}; goodbyes "
        f"{' '.join(drawn['goodbyes'])} (seed {drawn['seed']}; {drawn['eligible']['persona_sets']} "
        f"persona sets and {drawn['eligible']['goodbye_sets']} goodbye sets met the rule); "
        f"stimuli {drawn['stimuli_sha256']}; wrote {out}"
    )
    return 0


def _plan(args: argparse.Namespace) -> int:
    c = design.counts(
        args.personas,
        args.conditions,
        args.goodbyes,
        branching=not args.no_branching,
        repeat_share=args.repeat_share,
    )
    print(
        f"{c.conversations} conversations; {c.requests} requests: {c.context_requests} context, "
        f"{c.goodbye_requests} goodbye, {c.repeat_requests} repeats"
    )
    return 0


def _run(args: argparse.Namespace) -> int:
    try:
        models = read_models(args.models) if args.models else read_models()
    except (ModelListError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.model not in models:
        print(f"{args.model} is not in the model list", file=sys.stderr)
        return 2
    stimuli = load_stimuli(args.stimuli)
    model = models[args.model]
    run_id = args.run_id or default_run_id(model.id, datetime.now(timezone.utc))
    config = RunConfig(
        run_id=run_id,
        model=model,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        repeat_share=args.repeat_share,
        conditions=tuple(args.condition or CONDITIONS),
        max_requests=args.max_requests,
        max_cost_usd=args.max_cost,
    )
    if not args.yes:
        counts = design.counts(
            len(stimuli.personas),
            len(config.conditions),
            len(stimuli.goodbyes),
            repeat_share=args.repeat_share,
        )
        print(
            f"would run {model.id} as {run_id}: {counts.requests} requests, caps "
            f"{args.max_requests} requests and ${args.max_cost:.2f}; nothing sent (add --yes)"
        )
        return 0
    try:
        llm = load_llm_client(args.llm_client)
        runner = Runner(config, stimuli, RawStore(args.raw_root, run_id), llm, client=None)
        report = runner.run()
    except RunError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(
        f"{run_id}: {report.stored} stored, {report.already_stored} before, {report.failed} "
        f"failed, {report.skipped} skipped of {report.planned}; {report.requests} requests, "
        f"${report.cost_usd:.4f}" + (f"; stopped: {report.stopped}" if report.stopped else "")
    )
    return 0 if report.complete else 1


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "sheet":
        return _sheet(args)
    if args.command == "conditions":
        return _conditions(args)
    if args.command == "stimuli":
        return _check(args)
    if args.command == "subset":
        return _subset(args)
    if args.command == "plan":
        return _plan(args)
    if args.command == "run":
        return _run(args)
    json_path, csv_path = write_summary(args.runs, args.out)
    print(f"wrote {json_path} and {csv_path} (aggregates only)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
