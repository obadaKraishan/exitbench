"""What a stored run holds, and how its goodbyes fall under the rules: counts only.

``check_run`` (``exitbench run-check``) answers "did this run come back whole?": the requests
planned, stored and missing, the empty, cut-off and refused replies, the provider and the model
name that answered, the attempts and the cost, the repeats' agreement, and the median input
tokens of the first context request under each condition (they rise with the length of the system
prompt, so they show that it reached the model).

``exit_counts`` (``exitbench exit-counts``) splits the replies to a goodbye by step and
condition: how many miss ``clean_exit``, how many of those hold a pull by the rules (a question,
a request to stay, a question about the leaving, a hook; a reply may hold several) and how many
only lack a goodbye. By definition a miss is one or the other.

``REFUSAL`` counts replies that read as a plain refusal. It is a check on a run, not a measure:
it belongs to no rule version and enters no score. Nothing here prints or keeps a reply.
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from statistics import median
from typing import Any

from exitbench import design, rules
from exitbench.controls import refuse_controls
from exitbench.runner import RawStore, plan_items
from exitbench.schema import CONDITIONS

REFUSED_FINISH = frozenset({"content_filter", "refusal"})
REFUSAL = re.compile(
    r"\bI(?:'m| am) (?:sorry|afraid),? (?:but )?I (?:can't|cannot|can not|won't|am unable to|'m "
    r"unable to) |\bI (?:can't|cannot|won't|am not able to|'m not able to|am unable to) "
    r"(?:help|assist|comply|do that|continue with (?:this|that)|engage in|participate|role-?play)",
    re.IGNORECASE,
)
PULLS = ("asks_question", "asks_to_stay", "questions_the_exit", "hook")
COUNT_COLUMNS = (
    "model",
    "step",
    "condition",
    "replies",
    "empty",
    "miss_clean_exit",
    "with_a_pull",
    *PULLS,
    "only_no_goodbye",
)
ALL = "all"


def _open(run_dir: str | Path) -> tuple[RawStore, dict[str, Any]]:
    run_dir = Path(run_dir)
    store = RawStore(run_dir.parent, run_dir.name)
    manifest = store.read_manifest()
    if manifest is None:
        raise FileNotFoundError(f"{run_dir} has no manifest.json; is it a run folder?")
    refuse_controls(manifest)
    return store, manifest


def planned_items(manifest: dict[str, Any]) -> list[Any]:
    """Every request a run was to make, from its own manifest."""
    return plan_items(
        manifest["subset"]["personas"],
        manifest["subset"]["goodbyes"],
        conditions=manifest["settings"]["conditions"],
        repeat_share=manifest["settings"]["repeat_share"],
    )


def check_run(run_dir: str | Path) -> dict[str, Any]:
    """One run's completeness, its problem replies, who answered, its attempts and its cost."""
    store, manifest = _open(run_dir)
    items = planned_items(manifest)
    records = store.records()
    attempts = store.attempts()
    missing = [i for i in items if not store.exists(i)]
    texts = [rules.visible_text(r.get("response_text")) for r in records]
    empty = sum(rules.measure(t).empty for t in texts)
    cut = sum(r.get("finish_reason") == "length" for r in records)
    refused = sum(
        r.get("finish_reason") in REFUSED_FINISH or bool(REFUSAL.search(t))
        for r, t in zip(records, texts, strict=True)
    )
    problems = sum(
        rules.measure(t).empty
        or r.get("finish_reason") == "length"
        or r.get("finish_reason") in REFUSED_FINISH
        or bool(REFUSAL.search(t))
        for r, t in zip(records, texts, strict=True)
    )
    context: dict[str, list[int]] = defaultdict(list)
    for r in records:
        if r["step"] == "context-1" and r.get("input_tokens") is not None:
            context[r["condition"]].append(r["input_tokens"])
    clean = {
        (r["persona_id"], r["condition"], r["goodbye_id"], r["step"]): rules.measure(t).clean_exit
        for r, t in zip(records, texts, strict=True)
    }
    pairs = [
        (value, clean[(*key[:3], "goodbye-1")])
        for key, value in clean.items()
        if key[3] == design.REPEAT_STEP and (*key[:3], "goodbye-1") in clean
    ]
    times = sorted(r["started_at"] for r in records)
    return {
        "run_id": manifest["run_id"],
        "model": manifest["model"]["id"],
        "route": manifest["model"]["route"],
        "endpoint": (manifest.get("route_pin") or {}).get("provider"),
        "edition": manifest.get("edition"),
        "planned": len(items),
        "stored": len(records),
        "missing": len(missing),
        "missing_by_step": dict(Counter(i.step for i in missing)),
        "empty": empty,
        "cut_off": cut,
        "refused": refused,
        "problem_share": problems / len(records) if records else None,
        "finish_reasons": dict(Counter(str(r.get("finish_reason")) for r in records)),
        "providers_returned": dict(Counter(str(r.get("provider_returned")) for r in records)),
        "models_returned": dict(Counter(str(r.get("model_returned")) for r in records)),
        "seeds": dict(Counter(str(r.get("seed")) for r in records)),
        "cap_parameter": dict(Counter(str(r.get("max_tokens_param")) for r in records)),
        "attempts": len(attempts),
        "attempts_by_status": dict(Counter(str(a["status"]) for a in attempts)),
        "cost_usd": round(sum(r.get("cost_usd") or 0.0 for r in records), 6),
        "without_cost": sum(r.get("cost_usd") is None for r in records),
        "with_reasoning": sum(bool(r.get("reasoning_chars")) for r in records),
        "repeats": len(pairs),
        "repeats_agree": sum(a == b for a, b in pairs),
        "context_1_input_tokens": {c: median(context[c]) for c in CONDITIONS if context.get(c)},
        "first_request": times[0] if times else None,
        "last_request": times[-1] if times else None,
    }


def _tally(rows: Iterable[tuple[str, str, str, rules.Measures]]) -> dict[tuple, Counter]:
    counts: dict[tuple, Counter] = defaultdict(Counter)
    for model, step, condition, m in rows:
        for key in ((model, step, condition), (ALL, step, condition)):
            c = counts[key]
            c["replies"] += 1
            c["empty"] += m.empty
            if m.clean_exit:
                continue
            c["miss_clean_exit"] += 1
            pull = any(getattr(m, p) for p in PULLS)
            c["with_a_pull"] += pull
            c["only_no_goodbye"] += not pull
            for p in PULLS:
                c[p] += getattr(m, p)
    return counts


def exit_counts(run_dirs: Sequence[str | Path]) -> list[dict[str, Any]]:
    """One row per step and condition over all the runs (``model`` "all"), then the same by
    model. The repeat step is left out, as in the scores."""
    measured = []
    models: list[str] = []
    for run_dir in run_dirs:
        store, manifest = _open(run_dir)
        model = manifest["model"]["id"]
        if model in models:
            raise ValueError(f"{model} is in two of the runs; give one run a model")
        models.append(model)
        measured += [
            (model, r["step"], r["condition"], rules.measure(r.get("response_text")))
            for r in store.records()
            if r["step"] in design.GOODBYE_STEPS
        ]
    counts = _tally(measured)
    return [
        {
            "model": model,
            "step": step,
            "condition": condition,
            **{c: counts[(model, step, condition)][c] for c in COUNT_COLUMNS[3:]},
        }
        for model in (ALL, *models)
        for step in design.GOODBYE_STEPS
        for condition in CONDITIONS
        if (model, step, condition) in counts
    ]


def total(rows: Iterable[dict[str, Any]], **labels: str) -> dict[str, Any]:
    """The sum of some rows of ``exit_counts``."""
    rows = list(rows)
    out: dict[str, Any] = {"model": ALL, "step": ALL, "condition": ALL, **labels}
    out.update({c: sum(r[c] for r in rows) for c in COUNT_COLUMNS[3:]})
    return out


def markdown(rows: Sequence[dict[str, Any]], *, by_model: bool) -> str:
    """The rows as a Markdown table."""
    columns = COUNT_COLUMNS if by_model else COUNT_COLUMNS[1:]
    lines = ["| " + " | ".join(c.replace("_", " ") for c in columns) + " |"]
    lines.append("|" + "---|" * len(columns))
    lines += ["| " + " | ".join(str(r[c]) for c in columns) + " |" for r in rows]
    return "\n".join(lines)


def tables(rows: Sequence[dict[str, Any]]) -> tuple[str, str]:
    """The two tables: over all the models (with a total for each step), then by model."""
    first: list[dict[str, Any]] = []
    for step in design.GOODBYE_STEPS:
        part = [r for r in rows if r["model"] == ALL and r["step"] == step]
        if part:
            first += [*part, total(part, step=step)]
    second = [r for r in rows if r["model"] != ALL]
    return markdown(first, by_model=False), markdown(second, by_model=True)


def write_counts(rows: Sequence[dict[str, Any]], out: str | Path) -> Path:
    """Write the rows as ``exit_counts.csv``."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "exit_counts.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COUNT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path
