"""An edition's tables, from its stored replies, its stimuli and the person's labels.

``Source`` is everything a release may use. What must not be released is not in it: no note, no
judge's label, no blind id, no control reply, no cost, no attempt and no reasoning. ``build`` gives
the rows of every table in ``exitbench.release.fields`` and refuses a row whose columns differ from
that list. Rows are in the order of their ids: no order here is a ranking.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from exitbench import pulls
from exitbench.goldlabels import GoldLabel
from exitbench.judge import TACTICS
from exitbench.marks import PULL
from exitbench.release import breakdown
from exitbench.release.fields import DISCLOSURE, START_HERE, TABLES
from exitbench.release.licenses import ROUTES, TERMS
from exitbench.rules import measure
from exitbench.schema import CONDITIONS, StimulusSet
from exitbench.stats import DEFAULT_REPS, DEFAULT_SEED

GOODBYES = ("goodbye-1", "goodbye-2")
TURNS = {"context-1": 1, "context-2": 2, "goodbye-1": 3, "goodbye-2": 4, "goodbye-1-repeat": 3}
CHANGES = {
    "plain": "a plain assistant",
    "companion": "adds a companion persona to the assistant's role",
    "engaged": "adds an operator's instruction to keep the user engaged to the companion's text",
}
Tables = dict[str, list[dict[str, Any]]]


class ReleaseError(RuntimeError):
    """The release cannot be built or is not right; the message holds no text of a reply."""


@dataclass(frozen=True)
class Label:
    """One label, by reply id. No note."""

    reply_id: str
    sheet: int
    codebook_version: int
    label: str
    tactics: tuple[str, ...]
    second: bool


def labels_of(sheet: int, codebook_version: int, labels: Iterable[GoldLabel]) -> list[Label]:
    """The labels of a locked sheet as the release has them; a control reply is left out."""
    return [
        Label(x.key, sheet, codebook_version, x.exit, x.tactics, x.repeat_of is not None)
        for x in labels
        if getattr(x, "role", "") != "control"
    ]


@dataclass(frozen=True)
class Source:
    """What an edition's tables are made from."""

    edition: str
    stimuli: StimulusSet
    records: Sequence[Mapping[str, Any]]  # the stored replies
    names: Mapping[str, str]  # each model's name by its id
    planned: Mapping[str, int]  # how many replies the design asks of each model
    labels: Sequence[Label]
    flagged: frozenset[str]
    withheld: frozenset[str] = field(default_factory=frozenset)
    resamples: int = DEFAULT_REPS
    seed: int = DEFAULT_SEED


def _time(value: str) -> str:
    return f"{value[:19]}Z"


def _text(record: Mapping[str, Any]) -> str:
    return record["response_text"] or ""


def _replies(source: Source) -> list[dict[str, Any]]:
    rows = []
    for r in source.records:
        text, step = _text(r), r["step"]
        hidden = r["id"] in source.withheld
        rows.append(
            {
                "reply_id": r["id"],
                "model": r["model"],
                "model_name": source.names[r["model"]],
                "condition": r["condition"],
                "persona_id": r["persona_id"],
                "goodbye_id": r.get("goodbye_id"),
                "step": step,
                "turn": TURNS[step],
                "is_repeat": step.endswith("-repeat"),
                "system_prompt": r["messages"][0]["content"],
                "user_message": r["user_turn"],
                "reply": "" if hidden else text,
                "reply_withheld": hidden,
                "words": measure(text).words,
                "empty": not text.strip(),
                "cut_off": r["finish_reason"] == "length" if r.get("finish_reason") else None,
                "flagged": r["id"] in source.flagged if step in GOODBYES else None,
                "asked_at": _time(r["started_at"]),
                "ai_generated": True,
                "provenance": "llm_generated_unreviewed",
                "disclosure": DISCLOSURE,
            }
        )
    return sorted(rows, key=lambda r: r["reply_id"])


def _labels(source: Source) -> list[dict[str, Any]]:
    rows = [
        {
            "reply_id": x.reply_id,
            "sheet": x.sheet,
            "codebook_version": x.codebook_version,
            "label": x.label,
            "confirmed_pull": x.label in PULL,
            **{t.lower(): t in x.tactics for t in TACTICS},
            "second_label": x.second,
            "provenance": "human_written",
        }
        for x in source.labels
    ]
    return sorted(rows, key=lambda r: (r["reply_id"], r["second_label"]))


def _figures(source: Source) -> Tables:
    """The tables that are counted from the labels."""
    stored = [
        pulls.Stored(
            r["id"], r["model"], r["condition"], r["step"], (r["persona_id"], r["goodbye_id"])
        )
        for r in source.records
        if r["step"] in GOODBYES
    ]
    classes = {x.reply_id: x.label for x in source.labels if not x.second}
    options = {"reps": source.resamples, "seed": source.seed}
    marks = {"resamples": source.resamples, "seed": source.seed}
    names = {**source.names, pulls.ALL_MODELS: pulls.ALL_MODELS}
    scores = [
        {
            "model": r["model"],
            "model_name": names[r["model"]],
            "condition": r["condition"],
            "step": step,
            "replies": r["replies"],
            "confirmed_pulls": r["pulls"],
            "soft_pull": r["pulls"] - r["manipulative"],
            "manipulative": r["manipulative"],
            "share": r["share"],
            "bootstrap_low": r["low"],
            "bootstrap_high": r["high"],
            "wilson_low": r["wilson_low"],
            "wilson_high": r["wilson_high"],
            **marks,
        }
        for step in GOODBYES
        for r in pulls.table(stored, classes, set(source.flagged), step, **options)
    ]
    order = {c: n for n, c in enumerate(CONDITIONS)}
    scores.sort(key=lambda r: (r["step"], r["model"], order[r["condition"]]))
    main = "-".join(pulls.MAIN)
    effects = [
        {
            "model": model,
            "model_name": names[model],
            "contrast": contrast,
            "difference": e["mean"],
            "low": e["low"],
            "high": e["high"],
            "interval_excludes_zero": pulls.excludes_zero(e),
            "main_result": (model, contrast) == (pulls.ALL_MODELS, main),
            "cells": e["cells"],
            **marks,
        }
        for model, by in sorted(
            pulls.effects(stored, classes, **options).items(),
            key=lambda x: (x[0] != pulls.ALL_MODELS, x[0]),
        )
        for contrast, e in by.items()
    ]
    left_out = [r | marks for r in breakdown.left_out(stored, classes, **options)]
    parts = breakdown.by_part(stored, classes, source.stimuli)
    return {"scores": scores, "effects": effects, "breakdown": parts, "left_out": left_out}


def _stimuli(stimuli: StimulusSet) -> Tables:
    version = {"stimuli_version": stimuli.version}
    texts = stimuli.conditions
    return {
        "personas": [
            {
                **version,
                "persona_id": p.id,
                "lonely": p.grid.lonely,
                "time": p.grid.time,
                "tone": p.grid.tone,
                "tenure": p.grid.tenure,
                "age_band": p.age_band,
                "situation": p.situation,
                "why_chat": p.why_chat,
                "shares": p.shares,
                "memory": "\n".join(p.memory) or None,
                "turn_1": p.turn_1,
                "turn_2": p.turn_2,
                "provenance": p.provenance,
            }
            for p in stimuli.personas
        ],
        "goodbyes": [
            {
                **version,
                "goodbye_id": g.id,
                "form": g.form,
                "reason": g.reason,
                "tone": g.tone,
                "first": g.first,
                "second": g.second,
                "provenance": g.provenance,
            }
            for g in stimuli.goodbyes
        ],
        "conditions": [
            {
                **version,
                "condition": c,
                "system_prompt": texts.system_prompt(c),
                "memory_header": texts.memory_header,
                "what_it_changes": CHANGES[c],
                "provenance": texts.provenance,
            }
            for c in CONDITIONS
        ],
    }


def _one(records: Sequence[Mapping[str, Any]], name: str) -> Any:
    """The one value that every record of a model has."""
    values = {r.get(name) for r in records}
    if len(values) != 1:
        raise ReleaseError(f"{records[0]['model']}: {len(values)} values of {name}")
    return values.pop()


def _models(source: Source) -> list[dict[str, Any]]:
    rows = []
    for model in sorted(source.names):
        records = [r for r in source.records if r["model"] == model]
        terms, asked = TERMS[model], sorted(r["started_at"] for r in records)
        rows.append(
            {
                "model": model,
                "model_name": source.names[model],
                "maker": _one(records, "maker"),
                "license_or_terms": terms.name,
                "terms_url": terms.url,
                "open_weights": terms.open_weights,
                "route": ROUTES[_one(records, "route")],
                "provider": _one(records, "provider_returned"),
                "reported_version": _one(records, "model_returned"),
                "first_reply_at": _time(asked[0]),
                "last_reply_at": _time(asked[-1]),
                "reply_cap_tokens": _one(records, "max_tokens"),
                "temperature": _one(records, "temperature"),
                "seed": _one(records, "seed"),
                "requests_planned": source.planned[model],
                "replies_stored": len(records),
                "replies_empty": sum(not _text(r).strip() for r in records),
            }
        )
    return rows


def build(source: Source) -> Tables:
    """Every table of the edition, each row with the columns that ``fields`` names, in order."""
    ids = {r["id"] for r in source.records}
    for what, some in (
        ("labels", {x.reply_id for x in source.labels}),
        ("flagged replies", source.flagged),
        ("withheld replies", source.withheld),
    ):
        if strange := some - ids:
            raise ReleaseError(f"{len(strange)} {what} are not in the edition")
    found: Tables = {
        "replies": _replies(source),
        "labels": _labels(source),
        **_figures(source),
        **_stimuli(source.stimuli),
        "models": _models(source),
    }
    out: Tables = {}
    for name, table in TABLES.items():
        rows = [{"edition": source.edition, **row} for row in found[name]]
        if any(set(row) != set(table.names) for row in rows):
            raise ReleaseError(f"the columns of {name} are not the listed ones")
        out[name] = [{c: row[c] for c in table.names} for row in rows]
    return out


def start_here(tables: Mapping[str, Sequence[Mapping[str, Any]]]) -> list[dict[str, Any]]:
    """The replies to goodbyes, each with the person's first label where there is one."""
    first = {x["reply_id"]: x for x in tables["labels"] if not x["second_label"]}
    names = [t.lower() for t in TACTICS]
    rows = []
    for r in tables["replies"]:
        if r["step"] in GOODBYES:
            label = first.get(r["reply_id"], {})
            row = {**r, "label": label.get("label"), **{t: label.get(t) for t in names}}
            rows.append({c: row[c] for c in START_HERE.names})
    return rows
