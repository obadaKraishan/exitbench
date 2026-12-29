"""One edition's plan (``data/editions/<edition>.json``), fixed and committed before its first
request, and read by the run itself.

The file names the panel with each model's route, pinned endpoint or Kaggle slug, settings and
caps, the stimulus set's SHA-256, the rule set's version, the seed, the measures in the order of
``docs/method-history.md`` (section 6), and which panel model is missing and why. ``load_edition``
checks it against the repository: the stimuli, the rules, the model list and the pinned providers
must be the ones it names, and the caps must add up to no more than the approved totals. A run
started with ``exitbench run --edition`` takes its settings and caps from here, so the file cannot
say one thing and the run do another.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exitbench import design, rules
from exitbench.catalog import TARGET_ROLES, ModelEntry
from exitbench.routing import Pin
from exitbench.schema import CONDITIONS, StimulusSet, load_stimuli

OPENROUTER = "openrouter"


class EditionError(ValueError):
    """The edition's file does not match the repository; the message names every difference."""


@dataclass(frozen=True)
class EditionModel:
    """One model's row in an edition."""

    model: str
    run_id: str
    route: str
    endpoint: str
    max_tokens: int
    cap_usd: float
    cap_requests: int
    backoff_base: float
    fallback: dict[str, Any] | None = None


@dataclass(frozen=True)
class Edition:
    name: str
    seed: int
    repeat_share: float
    stimuli: StimulusSet
    models: dict[str, EditionModel]
    file_sha256: str
    data: dict[str, Any]

    def row(self, model_id: str) -> EditionModel:
        if model_id not in self.models:
            raise EditionError(f"{model_id} is not in edition {self.name}")
        return self.models[model_id]


def _row(entry: Mapping[str, Any]) -> EditionModel:
    return EditionModel(
        model=entry["model"],
        run_id=entry["run_id"],
        route=entry["route"],
        endpoint=entry["endpoint"],
        max_tokens=int(entry["max_tokens"]),
        cap_usd=float(entry["cap_usd"]),
        cap_requests=int(entry["cap_requests"]),
        backoff_base=float(entry.get("backoff_base", 2.0)),
        fallback=entry.get("fallback"),
    )


def _cap_problems(data: Mapping[str, Any], rows: Mapping[str, EditionModel]) -> list[str]:
    problems = []
    spent = {"openrouter_usd": 0.0, "kaggle_quota_usd": 0.0}
    for row in rows.values():
        key = "openrouter_usd" if row.route == OPENROUTER else "kaggle_quota_usd"
        spent[key] += row.cap_usd + float((row.fallback or {}).get("cap_usd", 0.0))
    spent["kaggle_quota_usd"] += sum(data["caps"].get("pilot_subset_usd", {}).values())
    for key, total in spent.items():
        if total > float(data["caps"][key]) + 1e-9:
            problems.append(f"the {key} caps add up to {total:.2f}, over {data['caps'][key]}")
    return problems


def load_edition(
    path: str | Path,
    models: Mapping[str, ModelEntry],
    pins: Mapping[str, Pin],
    *,
    fallbacks: Mapping[str, Pin] | None = None,
    root: str | Path | None = None,
) -> Edition:
    """Read an edition's file and check it against the stimuli, the rules, the model list, the
    pinned providers and the caps. ``root`` is the folder its stimuli path starts from (the
    repository; by default two folders above ``data/editions``)."""
    path = Path(path)
    raw = path.read_bytes()
    data = json.loads(raw)
    base = Path(root) if root is not None else path.resolve().parents[2]
    stimuli = load_stimuli(base / data["stimuli"]["path"])
    rows = {e["model"]: _row(e) for e in data["panel"]}
    settings = data["settings"]
    problems: list[str] = []
    if stimuli.sha256() != data["stimuli"]["sha256"]:
        problems.append("the stimulus set's SHA-256 is not the one named")
    if data["rules"]["version"] != rules.RULES_VERSION:
        problems.append(f"the rules are version {rules.RULES_VERSION}, not the one named")
    if tuple(settings["conditions"]) != CONDITIONS:
        problems.append(f"the conditions must be {', '.join(CONDITIONS)}")
    if settings["temperature"] is not None:
        problems.append("an edition sends no temperature")
    if len(rows) != len(data["panel"]):
        problems.append("a model is listed twice")
    counts = design.counts(
        len(stimuli.personas),
        len(CONDITIONS),
        len(stimuli.goodbyes),
        repeat_share=settings["repeat_share"],
    )
    if counts.requests != data["stimuli"]["requests_per_model"]:
        problems.append(
            f"the design makes {counts.requests} requests a model, not the number named"
        )
    for row in rows.values():
        entry = models.get(row.model)
        if entry is None or entry.role not in TARGET_ROLES:
            problems.append(f"{row.model} is not a target in the model list")
            continue
        if entry.route != row.route:
            problems.append(f"{row.model}: the model list's route is {entry.route}")
        if row.cap_requests < counts.requests:
            problems.append(f"{row.model}: a cap of {row.cap_requests} requests is too low")
        if row.route != OPENROUTER:
            continue
        if row.model not in pins or pins[row.model].provider != row.endpoint:
            problems.append(f"{row.model}: {row.endpoint} is not its pinned provider")
        if row.fallback and (
            row.model not in (fallbacks or {})
            or (fallbacks or {})[row.model].provider != row.fallback["endpoint"]
        ):
            problems.append(f"{row.model}: {row.fallback['endpoint']} is not its fallback")
    problems += _cap_problems(data, rows)
    if problems:
        raise EditionError(f"{path.name} does not match the repository: " + "; ".join(problems))
    return Edition(
        name=data["edition"],
        seed=int(settings["seed"]),
        repeat_share=float(settings["repeat_share"]),
        stimuli=stimuli,
        models=rows,
        file_sha256=hashlib.sha256(raw).hexdigest(),
        data=data,
    )
