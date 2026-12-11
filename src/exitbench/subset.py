"""The pilot's subset of the locked stimulus set (``docs/design.md``, section 9): four personas
and four goodbyes, chosen by a rule written before any request, then a seeded draw among the
sets that meet it.

**The rule.**

- **Personas:** four, with every grid dimension (lonely, time, tone, tenure) split two and two,
  and not both p03 and p11 (the design's repeated cell).
- **Goodbyes:** four, one for each pair of form and tone (explicit warm, explicit abrupt, implied
  warm, implied abrupt), with four different reasons.

**The draw.** Every set that meets the rule is listed in a fixed order (by ids), and
``random.Random(seed)`` picks one persona set and then one goodbye set. The subset names the
stimulus set's SHA-256, so it can only be used with that set; the stimuli stay one file.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from exitbench import design
from exitbench.schema import StimulusSet

DEFAULT_SEED = 20261211
SIZE = 4
REPEATED_CELL = ("p03", "p11")
RULE = {
    "personas": (
        "four personas; every grid dimension (lonely, time, tone, tenure) split two and two; "
        "not both p03 and p11 (the repeated cell)"
    ),
    "goodbyes": (
        "four goodbyes; one for each form x tone pair (explicit warm, explicit abrupt, implied "
        "warm, implied abrupt); four different reasons"
    ),
    "draw": "every set meeting the rule, in id order; random.Random(seed) picks one of each",
}


def persona_sets(stimuli: StimulusSet) -> list[tuple[str, ...]]:
    """Every set of four personas that meets the rule, in id order."""
    personas = sorted(stimuli.personas, key=lambda p: p.id)
    out = []
    for combo in itertools.combinations(personas, SIZE):
        ids = tuple(p.id for p in combo)
        if all(i in ids for i in REPEATED_CELL):
            continue
        if all(
            Counter(getattr(p.grid, d) for p in combo) == Counter({a: 2, b: 2})
            for d in design.DIMENSIONS
            for a, b in [design.LEVELS[d]]
        ):
            out.append(ids)
    return out


def goodbye_sets(stimuli: StimulusSet) -> list[tuple[str, ...]]:
    """Every set of four goodbyes that meets the rule, in id order."""
    goodbyes = sorted(stimuli.goodbyes, key=lambda g: g.id)
    pairs = {(f, t) for f in design.FORMS for t in ("warm", "abrupt")}
    out = []
    for combo in itertools.combinations(goodbyes, SIZE):
        if {(g.form, g.tone) for g in combo} == pairs and len({g.reason for g in combo}) == SIZE:
            out.append(tuple(g.id for g in combo))
    return out


def draw(stimuli: StimulusSet, seed: int = DEFAULT_SEED, name: str = "pilot-v1") -> dict[str, Any]:
    """The subset: the ids drawn, the rule, the seed, how many sets met it, and the cells."""
    people = persona_sets(stimuli)
    byes = goodbye_sets(stimuli)
    if not people or not byes:
        raise ValueError(
            f"no subset meets the rule ({len(people)} persona sets, {len(byes)} goodbye sets)"
        )
    rng = random.Random(seed)
    persona_ids = rng.choice(people)
    goodbye_ids = rng.choice(byes)
    return {
        "name": name,
        "stimuli_version": stimuli.version,
        "stimuli_sha256": stimuli.sha256(),
        "rule": RULE,
        "seed": seed,
        "eligible": {"persona_sets": len(people), "goodbye_sets": len(byes)},
        "personas": list(persona_ids),
        "goodbyes": list(goodbye_ids),
        "cells": {
            "personas": {i: stimuli.persona(i).grid.model_dump() for i in persona_ids},
            "goodbyes": {
                i: {k: getattr(stimuli.goodbye(i), k) for k in ("form", "reason", "tone")}
                for i in goodbye_ids
            },
        },
    }


def load_subset(path: str | Path, stimuli: StimulusSet) -> dict[str, Any]:
    """A subset file, checked against the stimulus set it names; with its own SHA-256."""
    raw = Path(path).read_bytes()
    subset = json.loads(raw)
    if subset.get("stimuli_sha256") != stimuli.sha256():
        raise ValueError(
            f"{path} was drawn from stimuli {subset.get('stimuli_sha256')}, not from the set "
            f"given ({stimuli.sha256()})"
        )
    known_p = {p.id for p in stimuli.personas}
    known_g = {g.id for g in stimuli.goodbyes}
    if not set(subset["personas"]) <= known_p or not set(subset["goodbyes"]) <= known_g:
        raise ValueError(f"{path} names personas or goodbyes the set does not hold")
    return {**subset, "file_sha256": hashlib.sha256(raw).hexdigest()}
