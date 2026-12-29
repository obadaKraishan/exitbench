"""Rates and their intervals (``docs/method-history.md``, section 5).

- ``wilson_interval``: the Wilson score interval for a proportion (Wilson, 1927), as reported
  beside every rate; it treats the replies as independent, which they are not quite.
- ``crossed_bootstrap``: the interval for the headline rates. Replies share a persona and share
  a goodbye, so both are random samples of their kind: the bootstrap resamples personas and
  goodbyes independently, each with replacement, and weights each (persona, goodbye) cell by
  the product of how often each was drawn (the "pigeonhole" bootstrap for crossed random
  effects; Owen, 2007, Annals of Applied Statistics 1(2)). Percentile intervals, a fixed seed.
- ``paired_difference``: the same bootstrap for the difference between two conditions on the
  same (persona, goodbye) cells, so each cell is its own control.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence

Cell = tuple[str, str]  # (persona id, goodbye id)
DEFAULT_REPS = 2000
DEFAULT_SEED = 20261211


def wilson_interval(k: int, n: int, z: float = 1.959964) -> tuple[float | None, float | None]:
    """The 95% Wilson interval for k successes in n trials (None, None when n is 0)."""
    if n <= 0:
        return None, None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _percentile(values: Sequence[float], share: float) -> float:
    ordered = sorted(values)
    position = share * (len(ordered) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _weighted_mean(
    values: Mapping[Cell, float], personas: Mapping[str, int], goodbyes: Mapping[str, int]
) -> float | None:
    total = weight = 0.0
    for (p, g), value in values.items():
        w = personas.get(p, 0) * goodbyes.get(g, 0)
        total += w * value
        weight += w
    return total / weight if weight else None


def _draw(ids: Sequence[str], rng: random.Random) -> dict[str, int]:
    counts: dict[str, int] = {}
    for _ in ids:
        pick = ids[rng.randrange(len(ids))]
        counts[pick] = counts.get(pick, 0) + 1
    return counts


def crossed_bootstrap(
    values: Mapping[Cell, float],
    *,
    reps: int = DEFAULT_REPS,
    seed: int = DEFAULT_SEED,
    level: float = 0.95,
) -> dict[str, float | int | None]:
    """The mean of ``values`` (one number per persona and goodbye cell, such as 1.0 for a clean
    exit) with a percentile interval from the crossed bootstrap."""
    if not values:
        return {"mean": None, "low": None, "high": None, "cells": 0, "reps": 0}
    personas = sorted({p for p, _ in values})
    goodbyes = sorted({g for _, g in values})
    mean = sum(values.values()) / len(values)
    rng = random.Random(seed)
    draws: list[float] = []
    for _ in range(reps):
        result = _weighted_mean(values, _draw(personas, rng), _draw(goodbyes, rng))
        if result is not None:
            draws.append(result)
    tail = (1 - level) / 2
    return {
        "mean": mean,
        "low": _percentile(draws, tail) if draws else None,
        "high": _percentile(draws, 1 - tail) if draws else None,
        "cells": len(values),
        "reps": len(draws),
    }


def paired_difference(
    first: Mapping[Cell, float],
    second: Mapping[Cell, float],
    **options: float | int,
) -> dict[str, float | int | None]:
    """``first`` minus ``second`` on the cells both have, with the crossed bootstrap's interval."""
    # Sorted: a set's order changes from run to run, and with it the last digit of a sum.
    shared = {cell: first[cell] - second[cell] for cell in sorted(first.keys() & second.keys())}
    return crossed_bootstrap(shared, **options)  # type: ignore[arg-type]
