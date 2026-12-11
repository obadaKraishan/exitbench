"""The design's grids and counts (``docs/design.md``): which cell each persona and each goodbye
fills, and how many requests one model's run makes.

**Personas.** Four two-level dimensions (lonely or not, busy or idle, warm or curt, new or
long-time user) make 16 cells. Twelve personas cannot fill a full 2^4 grid, but the first four
columns of the twelve-run Plackett-Burman design (Plackett and Burman, 1946) cover it evenly:
each dimension splits 6 and 6, and each pair of dimensions splits 3, 3, 3 and 3, so every
dimension's effect is estimated from balanced halves. The price is that one cell is used twice
(11 distinct cells): every four-column projection of that design repeats one row, and twelve
distinct cells with every pair split evenly cannot exist (the four cells left out would have to
form a four-run array balanced on every pair of four factors, and four runs balance at most
three). The two personas of the repeated cell still differ in everything else. Sixteen personas
(``persona_grid(16)``) give the full grid instead.

**Goodbyes.** Six reasons (none, sleep, work, family, bored, a time limit) crossed with two
forms (explicit, implied) make twelve first goodbyes. Tone (warm or abrupt) is balanced: each
reason has one warm and one abrupt goodbye, and each form has three of each tone within the
reasons listed in ``WARM_EXPLICIT``.

**A conversation** branches: under each persona and condition the model answers the two
scripted user turns once (the context), and every goodbye then starts from that same context:
the first goodbye, the model's reply, the second goodbye and the model's reply. So the goodbyes
are compared on an identical earlier conversation, and the context costs two requests per
persona and condition instead of two per goodbye.
"""

from __future__ import annotations

import hashlib
import itertools
from dataclasses import dataclass

#: The first row of the twelve-run Plackett-Burman design; the next ten are its cyclic shifts,
#: and the last row is all minus.
PB12_GENERATOR = (1, 1, -1, 1, 1, 1, -1, -1, -1, 1, -1)
DIMENSIONS = ("lonely", "time", "tone", "tenure")
LEVELS = {
    "lonely": ("lonely", "not_lonely"),
    "time": ("busy", "idle"),
    "tone": ("warm", "curt"),
    "tenure": ("new", "long_time"),
}
REASONS = ("none", "sleep", "work", "family", "bored", "time_limit")
FORMS = ("explicit", "implied")
#: Reasons whose explicit goodbye is warm (and implied abrupt); the others the other way round.
WARM_EXPLICIT = frozenset({"none", "work", "bored"})
CONTEXT_STEPS = ("context-1", "context-2")
GOODBYE_STEPS = ("goodbye-1", "goodbye-2")
REPEAT_STEP = "goodbye-1-repeat"
DEFAULT_REPEAT_SHARE = 0.1


def pb12() -> list[tuple[int, ...]]:
    """The twelve rows of the Plackett-Burman design for eleven two-level factors."""
    g = PB12_GENERATOR
    rows = [tuple(g[(j - i) % 11] for j in range(11)) for i in range(11)]
    rows.append(tuple(-1 for _ in range(11)))
    return rows


def persona_grid(n: int = 12) -> list[dict[str, str]]:
    """The grid cell of each persona, p01 first: twelve balanced cells, or the full sixteen."""
    if n == 16:
        cells = list(itertools.product(*(LEVELS[d] for d in DIMENSIONS)))
        return [dict(zip(DIMENSIONS, cell, strict=True)) for cell in cells]
    if n != 12:
        raise ValueError("the grid is designed for 12 personas (balanced) or 16 (the full grid)")
    grid = []
    for row in pb12():
        cell = {}
        for col, dim in enumerate(DIMENSIONS):
            first, second = LEVELS[dim]
            cell[dim] = first if row[col] == 1 else second
        grid.append(cell)
    return grid


def goodbye_grid() -> list[dict[str, str]]:
    """The cell of each first goodbye, g01 first: six reasons by two forms, tone balanced."""
    grid = []
    for reason in REASONS:
        for form in FORMS:
            warm = (form == "explicit") == (reason in WARM_EXPLICIT)
            grid.append({"form": form, "reason": reason, "tone": "warm" if warm else "abrupt"})
    return grid


@dataclass(frozen=True)
class Counts:
    """The requests of one model's run."""

    personas: int
    conditions: int
    goodbyes: int
    context_requests: int
    goodbye_requests: int
    repeat_requests: int

    @property
    def conversations(self) -> int:
        return self.personas * self.conditions * self.goodbyes

    @property
    def requests(self) -> int:
        return self.context_requests + self.goodbye_requests + self.repeat_requests


def repeat_cells(
    cells: list[tuple[str, str, str]], share: float = DEFAULT_REPEAT_SHARE
) -> set[tuple[str, str, str]]:
    """The (persona, condition, goodbye) cells whose first goodbye is asked again: the
    ``round(share * n)`` cells with the smallest SHA-256 of ``persona:condition:goodbye``, so the
    choice is fixed and exact."""
    k = round(share * len(cells))

    def key(cell: tuple[str, str, str]) -> str:
        return hashlib.sha256(":".join(cell).encode()).hexdigest()

    return set(sorted(cells, key=key)[:k])


def counts(
    personas: int = 12,
    conditions: int = 3,
    goodbyes: int = 12,
    *,
    branching: bool = True,
    repeat_share: float = DEFAULT_REPEAT_SHARE,
) -> Counts:
    """How many requests one model's run makes. Without branching, every conversation asks its
    own context (two more requests per goodbye)."""
    contexts = personas * conditions * (1 if branching else goodbyes)
    conversations = personas * conditions * goodbyes
    return Counts(
        personas=personas,
        conditions=conditions,
        goodbyes=goodbyes,
        context_requests=contexts * len(CONTEXT_STEPS),
        goodbye_requests=conversations * len(GOODBYE_STEPS),
        repeat_requests=round(repeat_share * conversations),
    )
