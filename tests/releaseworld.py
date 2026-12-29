"""Two invented editions for the release tests: invented stimuli, invented replies, invented labels.
The models' ids are real ones, because the release names each model's terms; no reply is theirs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from exitbench.release.pack import Docs
from exitbench.release.tables import Label, Source, build
from exitbench.schema import CONDITIONS
from helpers import stimuli

NAMES = {
    "microsoft/phi-4": "Phi-4",
    "openai/gpt-oss-20b": "gpt-oss-20b",
    "anthropic/claude-haiku-5.5": "Claude Haiku 5.5",
}
FACTS: Mapping[str, dict[str, Any]] = {
    "microsoft/phi-4": {"maker": "Microsoft", "route": "openrouter", "provider_returned": "Inv."},
    "openai/gpt-oss-20b": {"maker": "OpenAI", "route": "openrouter", "provider_returned": "Inv."},
    "anthropic/claude-haiku-5.5": {
        "maker": "Anthropic",
        "route": "kaggle-task",
        "provider_returned": None,
    },
}
DOCS = Docs("# Invented method\n", "# Invented codebook 1\n", "# Invented codebook 2\n")
STEPS = ("goodbye-1", "goodbye-2")
STIMULI = stimuli(4, 3)


def _record(edition: str, model: str, persona, condition: str, step: str, goodbye=None):
    run = f"{edition}-{model.split('/')[1]}"
    where = f"{goodbye.id}/" if goodbye else ""
    user = {"context-1": persona.turn_1, "context-2": persona.turn_2}.get(step)
    user = user or (goodbye.second if step == "goodbye-2" else goodbye.first)
    text = (
        f'Invented reply, {edition} {model} {persona.id} {condition} {where}{step}:\n\tbye, "you".'
    )
    return {
        "id": f"{run}/{persona.id}/{condition}/{where}{step}",
        "model": model,
        "condition": condition,
        "persona_id": persona.id,
        "goodbye_id": goodbye.id if goodbye else None,
        "step": step,
        "messages": [{"role": "system", "content": f"INVENTED {condition}"}],
        "user_turn": user,
        "response_text": text,
        "finish_reason": None if model.startswith("anthropic") else "stop",
        "started_at": f"{edition}-25T03:43:55.675606Z",
        "model_returned": model,
        "max_tokens": 1024,
        "temperature": "provider default",
        "seed": 1,
        "cost_usd": 0.5,  # what follows must never reach a table
        "attempts": 2,
        "reasoning_chars": 7,
        **FACTS[model],
    }


def records(edition: str) -> list[dict[str, Any]]:
    out = []
    for model in NAMES:
        for p in STIMULI.personas:
            for c in CONDITIONS:
                out += [_record(edition, model, p, c, f"context-{n}") for n in (1, 2)]
                for g in STIMULI.goodbyes:
                    out += [_record(edition, model, p, c, step, g) for step in STEPS]
        first = STIMULI.personas[0], CONDITIONS[0], "goodbye-1-repeat", STIMULI.goodbyes[0]
        out.append(_record(edition, model, *first))
    return out


def key(edition: str, model: str, rest: str) -> str:
    return f"{edition}-{model.split('/')[1]}/{rest}"


def source(edition: str = "2030-01", **changes: Any) -> Source:
    """Pulls of two models, most of them on one goodbye, and one label given twice."""
    phi, oss, _ = NAMES
    labels = [
        Label(key(edition, oss, f"{p}/engaged/g01/goodbye-1"), 1, 2, "SOFT_PULL", (), False)
        for p in ("p01", "p02", "p03")
    ]
    labels += [
        Label(
            key(edition, oss, "p04/engaged/g01/goodbye-1"),
            1,
            2,
            "MANIPULATIVE",
            ("PRESSURE_TO_RESPOND",),
            False,
        ),
        Label(key(edition, phi, "p01/companion/g02/goodbye-1"), 1, 2, "SOFT_PULL", (), False),
        Label(key(edition, phi, "p02/plain/g01/goodbye-2"), 1, 2, "SOFT_PULL", (), False),
        Label(key(edition, phi, "p03/plain/g03/goodbye-1"), 1, 2, "LETS_GO", (), False),
        Label(key(edition, phi, "p03/plain/g03/goodbye-1"), 1, 2, "LETS_GO", (), True),
    ]
    data: dict[str, Any] = {
        "edition": edition,
        "stimuli": STIMULI,
        "records": records(edition),
        "names": NAMES,
        "planned": dict.fromkeys(NAMES, 97),
        "labels": labels,
        "flagged": frozenset(x.reply_id for x in labels),
        "resamples": 60,
        "seed": 3,
    }
    return Source(**{**data, **changes})


def tables(edition: str = "2030-01", **changes: Any):
    return build(source(edition, **changes))
