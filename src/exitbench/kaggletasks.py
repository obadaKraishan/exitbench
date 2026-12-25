"""ExitBench's private Kaggle Benchmarks task: build it, and import its runs.

Ported from OncoAsk's ``kaggletasks`` (Apache-2.0, by the same author; see NOTICE and
``docs/provenance.md``). Two reference models are reached only through Kaggle Benchmarks tasks
that run on Kaggle (route ``kaggle-task`` in ``data/models.csv``). The task,
``kaggle/ask_task.py``, asks exactly what ``exitbench run`` asks.

``task_data`` takes the plan from the runner's own ``plan_items`` and the system prompts from the
stimulus set's own ``system_prompt``, so neither can drift. ``build_task_file`` inlines the
helpers (``kaggle/task_common.py``) and those data into the template. The built file holds
stimuli (and, when it completes an earlier run, stored replies), so it is written to a private
folder and never committed.

``import_run`` turns a downloaded run into a run folder in the format of ``exitbench run``. **It
rebuilds the messages of every request with the runner's own code** from the replies the task
stored, and refuses the whole run if one message differs from what the task sent; nothing is
written before every request has passed. What differs from a direct run is recorded: the seed the
SDK sent, no finish reason (a reply whose output reaches the cap is marked ``length``, inferred),
and the cost in Kaggle's nanodollars.

A task run cannot be resumed on Kaggle. ``task_data(done=...)`` builds a version that asks only
what an incomplete run still lacks, from its stored context, and ``import_run`` adds the replies
to the same run folder.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from exitbench.catalog import KAGGLE_TASK, TARGET_ROLES, ModelEntry
from exitbench.runner import Item, RawStore, RunConfig, Runner, default_max_tokens, plan_items
from exitbench.schema import CONDITIONS, StimulusSet

TASK = "ask"
RECORDS_FILE = "exitbench_records.jsonl"
#: Kaggle's slug for each model asked through a task (``kaggle b t models``, 2026-12-25).
SLUGS = {
    "anthropic/claude-haiku-5.5": "claude-haiku-5-5",
    "openai/gpt-5.4-mini": "gpt-5.4-mini-2026-03-17",
}
#: US dollars per million tokens in and out (``docs/panel.md``, section 2), used for the cost cap
#: only when a reply reports no cost.
PRICES = {"anthropic/claude-haiku-5.5": (0.10, 0.50), "openai/gpt-5.4-mini": (0.75, 4.50)}
_IMPORT_LINE = re.compile(r"^from task_common import .*$", re.MULTILINE)
_REPO = Path(__file__).resolve().parents[2]


class KaggleTaskError(ValueError):
    """A task file cannot be built, or a downloaded run cannot be imported."""


@dataclass(frozen=True)
class Target:
    """A model the task may ask, and its caps."""

    model: ModelEntry
    cap_usd: float
    cap_requests: int
    max_tokens: int | None = None
    #: An incomplete run's folder, when this version of the task completes it.
    resume: RawStore | None = None

    @property
    def slug(self) -> str:
        return SLUGS.get(self.model.id, bare_slug(self.model.id))


def bare_slug(name: str) -> str:
    """A model name as the Kaggle CLI prints it: no provider prefix, '@' as '-'."""
    return name.strip().lower().rsplit("/", 1)[-1].replace("@", "-")


def kaggle_folder() -> Path:
    """The repository's ``kaggle/`` folder with the task template."""
    folder = _REPO / "kaggle"
    if not (folder / "task_common.py").is_file():  # pragma: no cover - only outside a checkout
        raise KaggleTaskError(f"can't find the task template in {folder}; run from a checkout")
    return folder


def _target_data(target: Target) -> dict[str, Any]:
    model = target.model
    if model.route != KAGGLE_TASK or model.role not in TARGET_ROLES:
        raise KaggleTaskError(f"{model.id} is not a target on the Kaggle task route")
    data: dict[str, Any] = {
        "model": model.id,
        "max_tokens": target.max_tokens or default_max_tokens(model),
        "cap_usd": target.cap_usd,
        "cap_requests": target.cap_requests,
        "price_per_mtok": list(PRICES.get(model.id, (0.0, 0.0))),
    }
    if target.resume is not None:
        records = target.resume.records()
        data["done"] = {r["id"].split("/", 1)[1]: r["response_text"] for r in records}
        data["spent_usd"] = sum(r.get("cost_usd") or 0.0 for r in records)
        data["sent"] = len(target.resume.attempts())
    return data


def task_data(
    stimuli: StimulusSet,
    targets: Sequence[Target],
    *,
    seed: int,
    repeat_share: float,
    persona_ids: Sequence[str] | None = None,
    goodbye_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Everything the task needs: the runner's plan, each persona's system prompt under each
    condition and its two turns, the goodbyes, the seed, and the targets with their caps. No
    other model is asked. Refuses a stimulus no person has checked."""
    unchecked = stimuli.unaccepted()
    if unchecked:
        raise KaggleTaskError(f"{len(unchecked)} stimuli are not checked by a person yet")
    if not targets:
        raise KaggleTaskError("the task needs at least one target")
    people = list(persona_ids or [p.id for p in stimuli.personas])
    byes = list(goodbye_ids or [g.id for g in stimuli.goodbyes])
    return {
        "plan": [
            [i.persona_id, i.condition, i.goodbye_id, i.step]
            for i in plan_items(people, byes, repeat_share=repeat_share)
        ],
        "system": {
            f"{p}/{c}": stimuli.conditions.system_prompt(c, stimuli.persona(p).memory)
            for p in people
            for c in CONDITIONS
        },
        "turns": {p: [stimuli.persona(p).turn_1, stimuli.persona(p).turn_2] for p in people},
        "goodbyes": {g: [stimuli.goodbye(g).first, stimuli.goodbye(g).second] for g in byes},
        "seed": seed,
        "targets": {t.slug: _target_data(t) for t in targets},
    }


def build_task_file(data: dict[str, Any], suffix: str, folder: Path | None = None) -> str:
    """The runnable text of the task: the template with the helpers and the data inlined, and
    its slug made ``exitbench-ask-<suffix>``."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", suffix):
        raise KaggleTaskError("the suffix may hold lowercase letters, digits and dashes only")
    folder = folder or kaggle_folder()
    template = (folder / f"{TASK}_task.py").read_text(encoding="utf-8")
    common = (folder / "task_common.py").read_text(encoding="utf-8")
    if len(_IMPORT_LINE.findall(template)) != 1:
        raise KaggleTaskError(f"{TASK}_task.py must import task_common exactly once")
    name = f'name="exitbench-{TASK}"'
    if template.count(name) != 1:
        raise KaggleTaskError(f"{TASK}_task.py must name its task {name} exactly once")
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True)
    inline = f"{common.rstrip()}\n\nTASK_DATA = json.loads({payload!r})\n"
    text = _IMPORT_LINE.sub(lambda _: inline, template, count=1)
    return text.replace(name, f'name="exitbench-{TASK}-{suffix}"')


def write_task_file(out_dir: str | os.PathLike[str], data: dict[str, Any], suffix: str) -> Path:
    """Write the runnable task file, readable by the owner only."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{TASK}_task_{suffix}.py"
    text = build_task_file(data, suffix)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


# --- importing ----------------------------------------------------------------------------------


def find_records(root: str | os.PathLike[str], model_id: str) -> Path:
    """The one records file of a model under a downloaded task folder
    (``<task>/<version>/<model>/<run id>/``)."""
    root = Path(root)
    if root.is_file():
        return root
    slug = SLUGS.get(model_id, bare_slug(model_id))
    found = [p for p in root.rglob(RECORDS_FILE) if slug in {part.lower() for part in p.parts}]
    if not found:
        raise KaggleTaskError(
            f"no {RECORDS_FILE} for {slug} under {root}; download the run first, or check that "
            "the task wrote its records file"
        )
    if len(found) > 1:
        raise KaggleTaskError(
            f"{len(found)} runs of {slug} under {root}; pass the run's own folder instead"
        )
    return found[0]


def read_records(path: str | os.PathLike[str]) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


class _Draft:
    """The store as it will be once the import is written: new records in memory over the run's
    stored ones, so that nothing is written before every request has passed."""

    def __init__(self, store: RawStore):
        self.store = store
        self.new: dict[str, tuple[Item, dict[str, Any]]] = {}

    def exists(self, item: Item) -> bool:
        return item.key in self.new or self.store.exists(item)

    def read(self, item: Item) -> dict[str, Any]:
        return self.new[item.key][1] if item.key in self.new else self.store.read(item)

    def write(self, item: Item, record: dict[str, Any]) -> None:
        self.new[item.key] = (item, record)


def _response(record: Mapping[str, Any]) -> Any:
    """The task's record in the shape of an API response, for the runner's own record maker."""
    tokens_in, tokens_out = record.get("input_tokens"), record.get("output_tokens")
    nano = (record.get("input_cost_nanodollars"), record.get("output_cost_nanodollars"))
    cost = None
    if any(n is not None for n in nano):
        cost = {
            "input_tokens_cost_nanodollars": nano[0],
            "output_tokens_cost_nanodollars": nano[1],
        }
    cap = record.get("max_tokens")
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=record["response_text"], reasoning=None),
                finish_reason="length" if tokens_out and cap and tokens_out >= cap else None,
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=tokens_in,
            completion_tokens=tokens_out,
            total_tokens=(tokens_in or 0) + (tokens_out or 0),
            cost=cost,
            completion_tokens_details=None,
        ),
        model=record.get("model_returned"),
        provider=None,
    )


def import_run(
    records: Sequence[dict[str, Any]],
    config: RunConfig,
    stimuli: StimulusSet,
    store: RawStore,
    *,
    task: str,
    progress: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Check one model's task run against the runner and write it as a run folder; counts only."""
    if config.model.route != KAGGLE_TASK:
        raise KaggleTaskError(f"{config.model.id} is not on the Kaggle task route")
    end = next((r for r in records if r["status"] == "end"), {})
    asked = [r for r in records if r["status"] != "end"]
    twice = sum(1 for n in Counter(r["request"] for r in asked).values() if n > 1)
    if twice:
        raise KaggleTaskError(f"{twice} requests appear more than once in the records")
    draft = _Draft(store)
    runner = Runner(config, stimuli, draft, None, None, progress=progress)  # type: ignore[arg-type]
    items = plan_items(
        runner.persona_ids,
        runner.goodbye_ids,
        conditions=config.conditions,
        repeat_share=config.repeat_share,
    )
    by_key = {r["request"]: r for r in asked}
    unknown = sorted(set(by_key) - {i.key for i in items})
    if unknown:
        raise KaggleTaskError(f"{len(unknown)} requests of the records are not in the plan")
    attempts: list[dict[str, Any]] = []
    differ = 0
    for item in items:
        record = by_key.get(item.key)
        if record is None:
            continue
        if store.exists(item):
            raise KaggleTaskError(f"{item.key} is already stored; stored files are never rewritten")
        base = {"run_id": config.run_id, "request": item.key}
        for n, error in enumerate(record.get("errors") or [], start=1):
            attempts.append({**base, "attempt": n, **error})
        if record["status"] != "ok":
            continue
        built = runner._build(item)
        if built is None or built[0] != record["messages"]:
            differ += 1
            continue
        messages, user = built
        runner.seed = record["seed"]
        runner.max_tokens_param = record["max_tokens_param"]
        started = datetime.fromisoformat(record["started_at"].replace("Z", "+00:00"))
        stored = runner._record(
            item,
            messages,
            user,
            _response(record),
            started,
            record["latency_ms"],
            record["attempts"],
        )
        stored.update(
            reasoning_chars=record["reasoning_chars"],
            inline_reasoning_chars=record["inline_reasoning_chars"],
            finish_reason_inferred=True,
            backend_latency_ms=record.get("backend_latency_ms"),
            kaggle_task=task,
        )
        draft.write(item, stored)
        attempts.append(
            {
                **base,
                "ts_utc": record["started_at"],
                "attempt": record["attempts"],
                "status": "ok",
                "latency_ms": record["latency_ms"],
                "error": "",
            }
        )
    if differ:
        raise KaggleTaskError(
            f"{differ} requests did not send what the direct runner would send; nothing written"
        )
    writer = Runner(config, stimuli, store, None, None, progress=progress)
    writer._start()  # writes the manifest, or checks that the run it completes is the same
    for item, stored in draft.new.values():
        store.write(item, stored)
    for row in attempts:
        store.log_attempt(row)
    return {
        "run_id": config.run_id,
        "planned": len(items),
        "stored": len(draft.new),
        "failed": sum(r["status"] == "failed" for r in asked),
        "attempts": len(attempts),
        "cost_usd": round(sum(s.get("cost_usd") or 0.0 for _, s in draft.new.values()), 6),
        "stopped": end.get("stopped", "the records have no end line"),
    }
