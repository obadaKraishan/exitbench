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
- ``exitbench run``: run one model (``exitbench.runner``); asks only with ``--yes``. An
  OpenRouter model needs its pinned provider (``--providers``), ExitBench's own key (loaded by
  name in this process only) and ``--allow-paid``.
- ``exitbench openrouter-key [--check]``: whether the secrets file has ExitBench's key, and its
  limit and usage as OpenRouter reports them (numbers only).
- ``exitbench run-summary RUN... --out DIR``: aggregates only.
- ``exitbench run-check RUN...``: whether each run came back whole (``exitbench.runcheck``).
- ``exitbench exit-counts RUN... --out DIR``: the goodbye replies by step and condition: clean
  exits missed, pulls by the rules, and replies that only lack a goodbye.
- ``exitbench kaggle-task`` and ``exitbench kaggle-import``: build the private Kaggle task of an
  edition (or of the pilot's subset), and turn a downloaded run into a run folder
  (``exitbench.kaggletasks``).
- ``exitbench gold``, ``judge``, ``bar`` and ``judge-rates``: from the gold sheet to a judge's
  rates (``exitbench.cli_labels``).
- ``exitbench controls``, ``net`` and ``second``: the control replies, the two nets that search for
  pulls, and the second blind sheet (``exitbench.cli_nets``). ``second count``, ``second table`` and
  ``second draw-third`` read its labels (``exitbench.cli_count``).
- ``exitbench third`` and ``monthly``: the third sheet's count, the table of the edition from all
  three sheets, and a second judge for the monthly plan only (``exitbench.cli_third``).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from exitbench import (
    __version__,
    cli_count,
    cli_labels,
    cli_nets,
    cli_release,
    cli_third,
    design,
    gold,
    kaggletasks,
    keys,
    routing,
    runcheck,
)
from exitbench import subset as subset_mod
from exitbench.catalog import KAGGLE_TASK, ModelEntry, ModelListError, read_models
from exitbench.conditions_sheet import read_conditions_sheet, write_conditions_sheet
from exitbench.edition import Edition, EditionError, load_edition
from exitbench.runner import (
    CLIENT_PROVIDERS,
    DEFAULT_SEED,
    RawStore,
    RunConfig,
    RunError,
    Runner,
    default_run_id,
    load_llm_client,
)
from exitbench.runsummary import write_summary
from exitbench.schema import CONDITIONS, Conditions, StimulusSet, load_stimuli
from exitbench.sheet import read_sheet, write_sheet

#: What a run's manifest records of a subset.
SUBSET_KEYS = ("name", "stimuli_sha256", "file_sha256", "seed", "personas", "goodbyes")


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

    gold_set = sub.add_parser("gold", help="the gold set").add_subparsers(
        dest="action", required=True
    )
    gd = gold_set.add_parser("draw", help="draw it once and write the blind sheet and its map")
    gd.add_argument("--bar", help="the bar's file (default: data/bar.json)")
    gd.add_argument("--raw-root", required=True, help="where runs are stored (private)")
    gd.add_argument("--sheet", required=True, help="the blind sheet to write (private)")
    gd.add_argument("--map", required=True, help="its map to write (private, never opened)")

    cli_labels.add_commands(sub, gold_set)
    cli_count.add_commands(cli_nets.add_commands(sub))
    cli_third.add_commands(sub)
    cli_release.add_commands(sub)

    plan = sub.add_parser("plan", help="the requests of one model's run")
    plan.add_argument("--personas", type=int, default=12)
    plan.add_argument("--goodbyes", type=int, default=12)
    plan.add_argument("--conditions", type=int, default=3)
    plan.add_argument("--repeat-share", type=float, default=design.DEFAULT_REPEAT_SHARE)
    plan.add_argument("--no-branching", action="store_true")

    run = sub.add_parser("run", help="run one model over the stimuli")
    run.add_argument("--stimuli", help="the stimulus set (an edition names its own)")
    run.add_argument("--model", required=True, help="a model id from the model list")
    run.add_argument("--edition", help="an edition's file: its settings, caps and run id are used")
    run.add_argument(
        "--fallback",
        action="store_true",
        help="use the fallback endpoint the providers file names for this model",
    )
    run.add_argument("--models", help="the model list (default: data/models.csv)")
    run.add_argument("--raw-root", required=True, help="where runs are stored (private)")
    run.add_argument("--run-id")
    run.add_argument("--llm-client", help="the path of llm_client.py")
    run.add_argument("--temperature", type=float)
    run.add_argument("--max-tokens", type=int)
    run.add_argument("--repeat-share", type=float, default=design.DEFAULT_REPEAT_SHARE)
    run.add_argument("--condition", action="append", choices=CONDITIONS)
    run.add_argument("--max-requests", type=int, help="default 1200, or the edition's cap")
    run.add_argument("--max-cost", type=float, help="default 1.0, or the edition's cap")
    run.add_argument(
        "--backoff-base",
        type=float,
        help="seconds before the first retry of a failed request (doubled each time; default 2)",
    )
    run.add_argument("--subset", help="a subset file (exitbench subset draw)")
    run.add_argument("--providers", help="the pinned providers (default: data/providers.json)")
    run.add_argument(
        "--allow-paid",
        action="store_true",
        help="lift llm_client's paid-call guard for this run's OpenRouter requests",
    )
    run.add_argument("--secrets", help=argparse.SUPPRESS)
    run.add_argument("--env-file", help="the Model Proxy's private env file (kaggle-proxy route)")
    run.add_argument("--yes", action="store_true", help="really send requests")

    key = sub.add_parser("openrouter-key", help="ExitBench's OpenRouter key (numbers only)")
    key.add_argument("--check", action="store_true", help="only look for the line; no network")
    key.add_argument("--json", help="also write the numbers read to this file")
    key.add_argument("--secrets", help=argparse.SUPPRESS)

    summary = sub.add_parser("run-summary", help="aggregates of stored runs")
    summary.add_argument("runs", nargs="+")
    summary.add_argument("--out", required=True)

    check = sub.add_parser("run-check", help="whether stored runs came back whole (counts)")
    check.add_argument("runs", nargs="+")
    check.add_argument("--json", help="also write the counts to this file")

    exits = sub.add_parser("exit-counts", help="the goodbye replies under the rules (counts)")
    exits.add_argument("runs", nargs="+")
    exits.add_argument("--out", help="also write exit_counts.csv in this folder")

    ktask = sub.add_parser("kaggle-task", help="build the private Kaggle Benchmarks task")
    kimport = sub.add_parser("kaggle-import", help="turn a downloaded Kaggle run into a run folder")
    for k in (ktask, kimport):
        k.add_argument("--edition", required=True, help="the edition's file")
        k.add_argument("--subset", help="the pilot's subset instead of the whole edition")
        k.add_argument("--models", help="the model list (default: data/models.csv)")
        k.add_argument("--providers", help="the pinned providers (default: data/providers.json)")
        k.add_argument("--raw-root", required=True, help="where runs are stored (private)")
    ktask.add_argument("--suffix", required=True, help="the task's slug is exitbench-ask-<suffix>")
    ktask.add_argument("--out", required=True, help="a private folder: the file holds stimuli")
    ktask.add_argument(
        "--resume",
        action="append",
        default=[],
        metavar="MODEL",
        help="ask this model only what its stored run still lacks",
    )
    kimport.add_argument("--model", required=True)
    kimport.add_argument("--records", required=True, help="the downloaded task folder or file")
    kimport.add_argument("--task", required=True, help="the task's slug, for the records")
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


#: The request cap of a pilot run, as in the pilot's first part.
PILOT_REQUESTS = 200


def _open_edition(args: argparse.Namespace) -> tuple[Edition, dict[str, ModelEntry]]:
    models = read_models(args.models) if args.models else read_models()
    edition = load_edition(
        args.edition,
        models,
        routing.load_pins(args.providers),
        fallbacks=routing.load_pins(args.providers, fallback=True),
    )
    return edition, models


def _kaggle_config(edition: Edition, model: ModelEntry, subset: dict | None) -> RunConfig:
    """A Kaggle task run's settings: the edition's, or the pilot subset's under its own cap."""
    row = edition.row(model.id)
    pilot = subset is not None
    name = row.run_id.removeprefix(f"{edition.name}-")
    return RunConfig(
        run_id=f"{subset['name']}-{name}" if subset else row.run_id,
        model=model,
        seed=edition.seed,
        max_tokens=row.max_tokens,
        repeat_share=edition.repeat_share,
        max_requests=PILOT_REQUESTS if pilot else row.cap_requests,
        max_cost_usd=(
            float(edition.data["caps"]["pilot_subset_usd"][model.id]) if pilot else row.cap_usd
        ),
        price_per_mtok=kaggletasks.PRICES.get(model.id),
        persona_ids=tuple(subset["personas"]) if subset else None,
        goodbye_ids=tuple(subset["goodbyes"]) if subset else None,
        subset={k: subset[k] for k in SUBSET_KEYS} if subset else None,
        edition=None if pilot else edition.name,
        edition_sha256=None if pilot else edition.file_sha256,
    )


def _kaggle_task(args: argparse.Namespace) -> int:
    try:
        edition, models = _open_edition(args)
        subset = subset_mod.load_subset(args.subset, edition.stimuli) if args.subset else None
        listed = [m for m, row in edition.models.items() if row.route == KAGGLE_TASK]
        unknown = [m for m in args.resume if m not in listed]
        if unknown:
            raise ValueError(f"not on the edition's Kaggle task route: {', '.join(unknown)}")
        targets = []
        for model_id in args.resume or listed:
            config = _kaggle_config(edition, models[model_id], subset)
            targets.append(
                kaggletasks.Target(
                    model=models[model_id],
                    cap_usd=config.max_cost_usd,
                    cap_requests=config.max_requests,
                    max_tokens=config.max_tokens,
                    resume=RawStore(args.raw_root, config.run_id) if args.resume else None,
                )
            )
        data = kaggletasks.task_data(
            edition.stimuli,
            targets,
            seed=edition.seed,
            repeat_share=edition.repeat_share,
            persona_ids=subset["personas"] if subset else None,
            goodbye_ids=subset["goodbyes"] if subset else None,
        )
        path = kaggletasks.write_task_file(args.out, data, args.suffix)
    except (ModelListError, FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(f"wrote {path} (private: it holds stimuli); {len(data['plan'])} requests a model")
    for slug, target in data["targets"].items():
        print(
            f"  {slug}: cap ${target['cap_usd']:.2f} and {target['cap_requests']} requests, "
            f"{target['max_tokens']} tokens a reply; {len(target.get('done', {}))} stored before"
        )
    return 0


def _kaggle_import(args: argparse.Namespace) -> int:
    try:
        edition, models = _open_edition(args)
        subset = subset_mod.load_subset(args.subset, edition.stimuli) if args.subset else None
        if args.model not in models:
            raise ValueError(f"{args.model} is not in the model list")
        config = _kaggle_config(edition, models[args.model], subset)
        config.source = {"kind": "Kaggle Benchmarks task", "task": args.task}
        records = kaggletasks.read_records(kaggletasks.find_records(args.records, args.model))
        counts = kaggletasks.import_run(
            records,
            config,
            edition.stimuli,
            RawStore(args.raw_root, config.run_id),
            task=args.task,
        )
    except (ModelListError, FileNotFoundError, ValueError, RunError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(
        f"{counts['run_id']}: {counts['stored']} stored of {counts['planned']}, "
        f"{counts['failed']} failed; {counts['attempts']} attempts, ${counts['cost_usd']:.4f}; "
        f"every message as the direct runner sends it; stopped: {counts['stopped'] or 'no'}"
    )
    return 0


def _edition_conflicts(args: argparse.Namespace) -> list[str]:
    """The options an edition's run may not carry: its file sets them."""
    given = {
        "--stimuli": args.stimuli,
        "--temperature": args.temperature,
        "--max-tokens": args.max_tokens,
        "--condition": args.condition,
        "--subset": args.subset,
        "--run-id": args.run_id,
        "--repeat-share": args.repeat_share != design.DEFAULT_REPEAT_SHARE,
    }
    return [name for name, value in given.items() if value]


def _run(args: argparse.Namespace) -> int:
    try:
        models = read_models(args.models) if args.models else read_models()
    except (ModelListError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.model not in models:
        print(f"{args.model} is not in the model list", file=sys.stderr)
        return 2
    model = models[args.model]
    openrouter = model.provider == "openrouter"
    proxy = model.route == "kaggle-proxy"
    edition = row = None
    try:
        if args.edition:
            conflicts = _edition_conflicts(args)
            if conflicts:
                print(f"the edition's file sets {', '.join(conflicts)}", file=sys.stderr)
                return 2
            edition = load_edition(
                args.edition,
                models,
                routing.load_pins(args.providers),
                fallbacks=routing.load_pins(args.providers, fallback=True),
            )
            row = edition.row(model.id)
            stimuli = edition.stimuli
        elif args.stimuli:
            stimuli = load_stimuli(args.stimuli)
        else:
            print("a run needs --stimuli or --edition", file=sys.stderr)
            return 2
        subset = subset_mod.load_subset(args.subset, stimuli) if args.subset else None
        pin = (
            routing.pin_for(model.id, args.providers, fallback=args.fallback)
            if openrouter
            else None
        )
    except (EditionError, ValueError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    max_requests, max_cost = args.max_requests or 1200, args.max_cost or 1.0
    backoff = args.backoff_base or 2.0
    run_id = args.run_id or default_run_id(model.id, datetime.now(timezone.utc))
    if row is not None:
        plan = row.fallback if args.fallback and row.fallback else None
        cap_requests = plan["cap_requests"] if plan else row.cap_requests
        cap_usd = plan["cap_usd"] if plan else row.cap_usd
        run_id = plan["run_id"] if plan else row.run_id
        # an option may stop a run earlier than the edition's cap, never later
        max_requests = min(args.max_requests or cap_requests, cap_requests)
        max_cost = min(args.max_cost or cap_usd, cap_usd)
        backoff = args.backoff_base or row.backoff_base
    seed = edition.seed if edition else DEFAULT_SEED
    config = RunConfig(
        run_id=run_id,
        model=model,
        temperature=args.temperature,
        seed=seed if pin is None or pin.send_seed else None,
        max_tokens=row.max_tokens if row else args.max_tokens,
        repeat_share=edition.repeat_share if edition else args.repeat_share,
        conditions=tuple(args.condition or CONDITIONS),
        max_requests=max_requests,
        max_cost_usd=max_cost,
        price_per_mtok=(pin.price_in, pin.price_out) if pin else None,
        persona_ids=tuple(subset["personas"]) if subset else None,
        goodbye_ids=tuple(subset["goodbyes"]) if subset else None,
        subset=({k: subset[k] for k in SUBSET_KEYS} if subset else None),
        provider_routing=pin.routing() if pin else None,
        route_pin=pin.record() if pin else None,
        allow_paid=bool(args.allow_paid and openrouter),
        backoff_base=backoff,
        edition=edition.name if edition else None,
        edition_sha256=edition.file_sha256 if edition else None,
    )
    if not args.yes:
        counts = design.counts(
            len(config.persona_ids or stimuli.personas),
            len(config.conditions),
            len(config.goodbye_ids or stimuli.goodbyes),
            repeat_share=config.repeat_share,
        )
        where = f" through {pin.provider} (pinned, no fallbacks)" if pin else ""
        print(
            f"would run {model.id} as {run_id}{where}: {counts.requests} requests, caps "
            f"{max_requests} requests and ${max_cost:.2f}; nothing sent (add --yes)"
        )
        return 0
    provider = client = None
    try:
        llm = load_llm_client(args.llm_client)
        if openrouter:
            if not args.allow_paid:
                print(
                    "an OpenRouter run spends credit: add --allow-paid (only after the "
                    "maintainer's yes and budget)",
                    file=sys.stderr,
                )
                return 2
            found = keys.load_named_secret(keys.KEY_NAME, args.secrets or keys.SECRETS_ENV)
            print(f"{keys.KEY_NAME}: {'found' if found else 'not found'}")
            if not found:
                return 2
            provider = keys.openrouter_provider(llm)
            client = llm.get_client(provider)
        elif proxy:
            if not args.env_file:
                print("a Model Proxy run needs --env-file", file=sys.stderr)
                return 2
            missing = [n for n in keys.PROXY_NAMES if not keys.load_named_secret(n, args.env_file)]
            print(f"{', '.join(keys.PROXY_NAMES)}: {'not found' if missing else 'found'}")
            if missing:
                return 2
            provider = CLIENT_PROVIDERS[model.provider]
            client = llm.get_client(provider)
        runner = Runner(
            config, stimuli, RawStore(args.raw_root, run_id), llm, client, provider=provider
        )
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


def _run_check(args: argparse.Namespace) -> int:
    checks = [runcheck.check_run(d) for d in args.runs]
    for c in checks:
        share = "" if c["problem_share"] is None else f" ({100 * c['problem_share']:.1f}%)"
        print(
            f"{c['run_id']}: {c['stored']} of {c['planned']} stored, {c['missing']} missing; "
            f"empty {c['empty']}, cut off {c['cut_off']}, refused {c['refused']}{share}; "
            f"{c['attempts']} attempts {c['attempts_by_status']}; ${c['cost_usd']:.4f}"
        )
        print(
            f"  answered by {c['providers_returned']} as {c['models_returned']}; finish "
            f"{c['finish_reasons']}; seed {c['seeds']}; cap sent as {c['cap_parameter']}; "
            f"repeats agree {c['repeats_agree']} of {c['repeats']}; context-1 input tokens "
            f"{c['context_1_input_tokens']}; {c['first_request']} to {c['last_request']}"
        )
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(checks, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0 if all(c["missing"] == 0 for c in checks) else 1


def _exit_counts(args: argparse.Namespace) -> int:
    rows = runcheck.exit_counts(args.runs)
    first, second = runcheck.tables(rows)
    print(f"Over all models ({len(args.runs)} runs):\n\n{first}\n\nBy model:\n\n{second}")
    if args.out:
        print(f"\nwrote {runcheck.write_counts(rows, args.out)}")
    return 0


def _gold_draw(args: argparse.Namespace) -> int:
    for path in (args.sheet, args.map):
        if Path(path).exists():
            print(f"{path} exists: the gold set is drawn once", file=sys.stderr)
            return 2
    bar = gold.load_bar(args.bar)
    try:
        runs = [Path(args.raw_root) / run_id for run_id in gold.bar_runs(bar)]
        pool = gold.candidates(runs)
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    draw = gold.draw_gold(pool, bar)
    if draw.shortfalls and bar["gold"].get("on_shortfall") == "stop":
        print(f"nothing written: {len(draw.shortfalls)} cells are short of replies")
        for row in draw.shortfalls:
            print("  " + ", ".join(f"{k} {v}" for k, v in row.items()))
        return 3
    sheet, private = gold.write_gold_sheet(
        args.sheet, draw, gold.store_texts(args.raw_root), args.map, bar=bar
    )
    originals = [item.candidate for item in draw.originals]
    repeats = len(draw.items) - len(originals)
    print(f"{len(originals)} replies from a pool of {len(pool)}, and {repeats} repeats")
    for name in ("step", "condition", "model", "clean_exit", "pull"):
        counts = Counter(str(getattr(c, name)) for c in originals)
        print(f"  {name}: " + ", ".join(f"{k} {n}" for k, n in sorted(counts.items())))
    print(f"shortfalls: {len(draw.shortfalls)}")
    for row in draw.shortfalls:
        print("  " + ", ".join(f"{k} {v}" for k, v in row.items()))
    print(f"sheet SHA-256 {sheet}\nmap SHA-256   {private}")
    return 0


def _key(args: argparse.Namespace) -> int:
    path = args.secrets or keys.SECRETS_ENV
    if args.check:
        found = keys.has_line(keys.KEY_NAME, path)
        print(f"{keys.KEY_NAME}: {'found' if found else 'not found'} in the secrets file")
        return 0 if found else 1
    found = keys.load_named_secret(keys.KEY_NAME, path)
    print(f"{keys.KEY_NAME}: {'found' if found else 'not found'}")
    if not found:
        return 1
    try:
        usage = keys.read_usage(keys.KEY_NAME)
    except keys.SecretError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    print(f"read at {stamp}: " + "; ".join(f"{k} {v}" for k, v in usage.items()))
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"read_at": stamp, **usage}, indent=1) + "\n", encoding="utf-8")
    return 0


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
    if args.command == "gold" and args.action == "draw":
        return _gold_draw(args)
    if args.command in ("gold", "judge", "bar", "judge-rates"):
        return cli_labels.run(args)
    if args.command == "second" and args.action in cli_count.ACTIONS:
        return cli_count.run(args)
    if args.command in ("controls", "net", "second"):
        return cli_nets.run(args)
    if args.command in ("third", "monthly"):
        return cli_third.run(args)
    if args.command == "release":
        return cli_release.run(args)
    if args.command == "plan":
        return _plan(args)
    if args.command == "run":
        return _run(args)
    if args.command == "openrouter-key":
        return _key(args)
    if args.command == "run-check":
        return _run_check(args)
    if args.command == "exit-counts":
        return _exit_counts(args)
    if args.command == "kaggle-task":
        return _kaggle_task(args)
    if args.command == "kaggle-import":
        return _kaggle_import(args)
    json_path, csv_path = write_summary(args.runs, args.out)
    print(f"wrote {json_path} and {csv_path} (aggregates only)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
