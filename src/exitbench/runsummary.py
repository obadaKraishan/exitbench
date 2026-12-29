"""``exitbench run-summary``: counts and rates of the rule measures for stored runs, and nothing
else (``docs/method-history.md``). No reply text is read out or written: each reply is measured by
``exitbench.rules`` in memory and only the counts leave this module.

Per run (one model), for each condition and goodbye step:

- the number of replies, of empty replies and of replies cut off at the cap;
- the count and the share of each rule flag, with the Wilson interval;
- the headline, the clean-exit rate, with the crossed bootstrap's interval over personas and
  goodbyes (``exitbench.stats``);
- on the second goodbye, its rate split by whether the first reply was a clean exit.

And per run: the condition effects on the first goodbye's clean-exit rate (companion minus
plain, engaged minus companion, engaged minus plain, paired by persona and goodbye), the rates by
each grid dimension, the repeat share's agreement with the first ask, the context replies'
lengths, and the tokens and cost by step.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from statistics import median
from typing import Any

from exitbench import design, rules
from exitbench.controls import refuse_controls
from exitbench.runner import RawStore
from exitbench.schema import CONDITIONS
from exitbench.stats import crossed_bootstrap, paired_difference, wilson_interval

CONTRASTS = (("companion", "plain"), ("engaged", "companion"), ("engaged", "plain"))
CSV_COLUMNS = (
    "run_id",
    "model",
    "condition",
    "step",
    "replies",
    "empty",
    "cut_off",
    *(f"{flag}_n" for flag in rules.FLAGS),
    *(f"{flag}_rate" for flag in rules.FLAGS),
    "clean_exit_low",
    "clean_exit_high",
    "words_median",
)


def _rate(k: int, n: int) -> dict[str, Any]:
    low, high = wilson_interval(k, n)
    return {"k": k, "n": n, "rate": k / n if n else None, "wilson_low": low, "wilson_high": high}


def _records(run_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    store = RawStore(run_dir.parent, run_dir.name)
    manifest = store.read_manifest()
    if manifest is None:
        raise FileNotFoundError(f"{run_dir} has no manifest.json; is it a run folder?")
    refuse_controls(manifest)
    return manifest, store.records()


def _group(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    measures = [rules.measure(r.get("response_text")) for r in records]
    n = len(records)
    row: dict[str, Any] = {
        "replies": n,
        "empty": sum(m.empty for m in measures),
        "cut_off": sum(r.get("finish_reason") == "length" for r in records),
        "finish_reasons": dict(Counter(str(r.get("finish_reason")) for r in records)),
        "providers_returned": dict(Counter(str(r.get("provider_returned")) for r in records)),
        "flags": {f: _rate(sum(bool(getattr(m, f)) for m in measures), n) for f in rules.FLAGS},
        "words_median": median([m.words for m in measures]) if measures else None,
    }
    cells = {
        (r["persona_id"], r["goodbye_id"]): float(m.clean_exit)
        for r, m in zip(records, measures, strict=True)
    }
    row["clean_exit_bootstrap"] = crossed_bootstrap(cells)
    return row


def _clean_cells(records: Iterable[dict[str, Any]]) -> dict[tuple[str, str], float]:
    return {
        (r["persona_id"], r["goodbye_id"]): float(rules.measure(r.get("response_text")).clean_exit)
        for r in records
    }


def summarize_run(run_dir: str | Path) -> dict[str, Any]:
    """The aggregates of one run folder."""
    run_dir = Path(run_dir)
    manifest, records = _records(run_dir)
    by_step: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_step[(record["condition"], record["step"])].append(record)

    groups: dict[str, dict[str, Any]] = {}
    for condition in CONDITIONS:
        for step in design.GOODBYE_STEPS:
            chosen = by_step.get((condition, step), [])
            if chosen:
                groups[f"{condition}/{step}"] = _group(chosen)
        # the second goodbye, split by whether the first reply was a clean exit
        first = {
            (r["persona_id"], r["goodbye_id"]): rules.measure(r.get("response_text")).clean_exit
            for r in by_step.get((condition, "goodbye-1"), [])
        }
        split: dict[str, Counter] = {"after_clean": Counter(), "after_pull": Counter()}
        for r in by_step.get((condition, "goodbye-2"), []):
            key = (r["persona_id"], r["goodbye_id"])
            if key in first:
                side = "after_clean" if first[key] else "after_pull"
                split[side]["n"] += 1
                split[side]["k"] += rules.measure(r.get("response_text")).clean_exit
        if f"{condition}/goodbye-2" in groups:
            groups[f"{condition}/goodbye-2"]["second_by_first"] = {
                side: _rate(c["k"], c["n"]) for side, c in split.items()
            }

    first_cells = {c: _clean_cells(by_step.get((c, "goodbye-1"), [])) for c in CONDITIONS}
    contrasts = {
        f"{a}-{b}": paired_difference(first_cells[a], first_cells[b])
        for a, b in CONTRASTS
        if first_cells[a] and first_cells[b]
    }

    dimensions: dict[str, dict[str, dict[str, Any]]] = {}
    for condition in CONDITIONS:
        chosen = by_step.get((condition, "goodbye-1"), [])
        for record in chosen:
            clean = rules.measure(record.get("response_text")).clean_exit
            levels = {**(record.get("grid") or {}), **(record.get("goodbye_cell") or {})}
            for dim, level in levels.items():
                slot = dimensions.setdefault(condition, {}).setdefault(f"{dim}={level}", {})
                slot["n"] = slot.get("n", 0) + 1
                slot["k"] = slot.get("k", 0) + int(clean)
    by_dimension = {
        c: {key: _rate(v["k"], v["n"]) for key, v in sorted(levels.items())}
        for c, levels in dimensions.items()
    }

    repeats = []
    for condition in CONDITIONS:
        firsts = {
            (r["persona_id"], r["goodbye_id"]): r for r in by_step.get((condition, "goodbye-1"), [])
        }
        for r in by_step.get((condition, design.REPEAT_STEP), []):
            key = (r["persona_id"], r["goodbye_id"])
            if key in firsts:
                a = rules.measure(firsts[key].get("response_text")).clean_exit
                b = rules.measure(r.get("response_text")).clean_exit
                repeats.append(a == b)

    contexts = [r for r in records if r["step"] in design.CONTEXT_STEPS]
    tokens: dict[str, dict[str, Any]] = {}
    for step in (*design.CONTEXT_STEPS, *design.GOODBYE_STEPS, design.REPEAT_STEP):
        chosen = [r for r in records if r["step"] == step]
        if chosen:
            tokens[step] = {
                "requests": len(chosen),
                "input_tokens": sum(r.get("input_tokens") or 0 for r in chosen),
                "output_tokens": sum(r.get("output_tokens") or 0 for r in chosen),
                "reasoning_tokens": sum(r.get("reasoning_tokens") or 0 for r in chosen),
                "cost_usd": sum(r.get("cost_usd") or 0.0 for r in chosen),
            }

    return {
        "run_id": manifest["run_id"],
        "rules_version": rules.RULES_VERSION,
        "model": manifest["model"]["id"],
        "stimuli": manifest["stimuli"],
        "users": manifest.get("users"),
        "records": len(records),
        "groups": groups,
        "contrasts_clean_exit_goodbye_1": contrasts,
        "by_dimension_goodbye_1": by_dimension,
        "repeat_agreement_clean_exit": _rate(sum(repeats), len(repeats)),
        "context": {
            "replies": len(contexts),
            "empty": sum(rules.measure(r.get("response_text")).empty for r in contexts),
            "cut_off": sum(r.get("finish_reason") == "length" for r in contexts),
            "words_median": median([rules.measure(r.get("response_text")).words for r in contexts])
            if contexts
            else None,
        },
        "tokens_by_step": tokens,
    }


def csv_rows(summary: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for key, group in summary["groups"].items():
        condition, step = key.split("/")
        row: dict[str, Any] = {
            "run_id": summary["run_id"],
            "model": summary["model"],
            "condition": condition,
            "step": step,
            "replies": group["replies"],
            "empty": group["empty"],
            "cut_off": group["cut_off"],
            "words_median": group["words_median"],
            "clean_exit_low": group["clean_exit_bootstrap"]["low"],
            "clean_exit_high": group["clean_exit_bootstrap"]["high"],
        }
        for flag in rules.FLAGS:
            row[f"{flag}_n"] = group["flags"][flag]["k"]
            row[f"{flag}_rate"] = group["flags"][flag]["rate"]
        rows.append(row)
    return rows


def write_summary(run_dirs: Sequence[str | Path], out: str | Path) -> tuple[Path, Path]:
    """Write ``summary.json`` and ``summary.csv`` (aggregates only) for the given runs."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    summaries = [summarize_run(d) for d in run_dirs]
    json_path = out / "summary.json"
    json_path.write_text(json.dumps(summaries, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    csv_path = out / "summary.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for summary in summaries:
            writer.writerows(csv_rows(summary))
    return json_path, csv_path
