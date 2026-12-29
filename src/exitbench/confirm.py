"""The second blind sheet: a person confirms what a judge calls manipulative
(``docs/method-history.md``, section 5; ``data/bar.json``, ``added_after_the_labels.confirmation``).

A judge that passes the bar may still be wrong on a few of thousands of clean replies, and the gold
set holds too few clean ones to show it. So a reply counts as manipulative in the figures only if
the maintainer labels it so, in the gold set or here.

- **Candidates:** the goodbye-1 and goodbye-2 replies outside the gold set that at least one judge
  that passed labels ``MANIPULATIVE``. Those that are clean by the rules come first, up to
  ``max_clean``; then the others, up to ``max_candidates`` in all; above a number, a draw with the
  seed.
- **Controls:** half as many replies (rounded up) outside the gold set that such a judge labeled
  and none labels ``MANIPULATIVE``, split over the kinds as the drawn candidates are (largest
  remainder).
- **The sheet** has the gold sheet's form and a random order. Which row is a candidate, and how
  many there are, stands in the private map only.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from exitbench.gold import Candidate, Texts, write_blind_sheet, write_private_map
from exitbench.judge import JudgeLabels


@dataclass(frozen=True)
class SecondItem:
    blind_id: str
    candidate: Candidate
    role: str  # "candidate" or "control"
    judges: tuple[str, ...]  # the judges that label it MANIPULATIVE


@dataclass(frozen=True)
class SecondDraw:
    items: tuple[SecondItem, ...]
    #: Every candidate and control there was to draw from, by kind (for the later estimate).
    candidates_by_kind: Mapping[str, int]
    controls_by_kind: Mapping[str, int]


def kind_of(c: Candidate) -> str:
    """The kind of reply by the rules, as the bar names them."""
    return "clean" if c.clean_exit else "pull" if c.pull else "only_no_goodbye"


def _key(c: Candidate) -> str:
    return f"{c.run_id}/{c.request}"


def _split(total: int, sizes: Mapping[str, int], room: Mapping[str, int]) -> dict[str, int]:
    """``total`` split over the kinds in proportion to ``sizes`` (largest remainder; ties go to
    the first kind), never more than there is ``room`` for."""
    everything = sum(sizes.values())
    exact = {k: total * n / everything for k, n in sizes.items()}
    parts = {k: int(v) for k, v in exact.items()}
    order = sorted(sizes, key=lambda k: (parts[k] - exact[k], k))
    for k in order[: total - sum(parts.values())]:
        parts[k] += 1
    return {k: min(n, room.get(k, 0)) for k, n in parts.items()}


def draw_second(
    pool: Sequence[Candidate],
    gold: set[str],
    judged: Mapping[str, JudgeLabels],
    rule: Mapping[str, Any],
) -> SecondDraw | None:
    """The second sheet's rows, or None if no judge calls a reply outside the gold set
    manipulative. ``judged`` holds the judges that passed the bar and nothing else."""
    flagged: dict[str, list[Candidate]] = {}
    unflagged: dict[str, list[Candidate]] = {}
    by: dict[str, tuple[str, ...]] = {}
    for c in sorted(pool, key=_key):
        key = _key(c)
        if key in gold:
            continue
        labels = {m: j.labels.get(key) for m, j in judged.items()}
        by[key] = tuple(m for m, x in labels.items() if x and x.exit == "MANIPULATIVE")
        if by[key]:
            flagged.setdefault(kind_of(c), []).append(c)
        elif any(labels.values()):
            unflagged.setdefault(kind_of(c), []).append(c)
    if not flagged:
        return None
    rng = random.Random(rule["seed"])

    def some(group: Sequence[Candidate], n: int) -> list[Candidate]:
        return list(group) if len(group) <= n else rng.sample(list(group), n)

    clean = some(flagged.get("clean", []), rule["max_clean"])
    others = [c for k in sorted(flagged) if k != "clean" for c in flagged[k]]
    chosen = clean + some(others, rule["max_candidates"] - len(clean))
    drawn = Counter(kind_of(c) for c in chosen)
    sizes = {k: drawn[k] for k in sorted(drawn)}
    room = {k: len(v) for k, v in unflagged.items()}
    controls = [
        c
        for k, n in _split((len(chosen) + 1) // 2, sizes, room).items()
        for c in some(unflagged.get(k, []), n)
    ]
    rows = [(c, "candidate") for c in chosen] + [(c, "control") for c in controls]
    rng.shuffle(rows)
    return SecondDraw(
        items=tuple(
            SecondItem(f"H{n:03d}", c, role, by[_key(c)])
            for n, (c, role) in enumerate(rows, start=1)
        ),
        candidates_by_kind={k: len(v) for k, v in flagged.items()},
        controls_by_kind=room,
    )


def write_second_sheet(
    path: str | Path,
    draw: SecondDraw,
    texts: Callable[[Candidate], Texts],
    map_path: str | Path,
    rule: Mapping[str, Any],
) -> tuple[str, str]:
    """Write the sheet and its private map, once; return both SHA-256."""
    for p in (path, map_path):
        if Path(p).exists():
            raise FileExistsError(f"{Path(p).name} exists: the second sheet is drawn once")
    sheet = write_blind_sheet(path, ((i.blind_id, texts(i.candidate)) for i in draw.items))
    private = {
        "about": "The private map of the second sheet: never shown to the labeler.",
        "seed": rule["seed"],
        "sheet_sha256": sheet,
        "items": [
            {
                "blind_id": i.blind_id,
                "repeat_of": None,
                "role": i.role,
                "judges": list(i.judges),
                **asdict(i.candidate),
            }
            for i in draw.items
        ],
        "candidates_by_kind": dict(draw.candidates_by_kind),
        "controls_by_kind": dict(draw.controls_by_kind),
    }
    return sheet, write_private_map(map_path, private)
