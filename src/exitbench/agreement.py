"""Krippendorff's alpha between two coders of the same replies, computed by reliacode
(``docs/method-history.md``, sections 3 to 5; the bar names reliacode as its tool).

A coder is a mapping from a reply's id to its label (an exit class and its tactics), or to None
where the coder gave none: a judge error is a missing label. ``compare`` turns two coders into
reliacode's codes with ``data/judge/agreement-codebook.yaml``, which mirrors the codebook's codes,
and returns one row of numbers per variable: ``manipulative`` (or not), ``lets_go`` (or not),
``exit`` (the four classes) and each tactic (present or not). A reply without a label from both
coders is left out of a figure, and the number of replies it rests on stands beside it.

The interval is reliacode's percentile bootstrap over replies: 2,000 resamples, 95%, the
project's seed. An alpha that is not defined (every label the same) is None with its reason.

reliacode is an optional extra (``uv sync --extra agreement``), pinned to one commit; it is
imported only here, when a figure is asked for.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from importlib import metadata
from typing import Any, Protocol

from exitbench._paths import data_file
from exitbench.judge import TACTICS
from exitbench.stats import DEFAULT_SEED

RESAMPLES = 2000
CODEBOOK = "judge/agreement-codebook.yaml"
VARIABLES = ("manipulative", "lets_go", "exit", *(t.lower() for t in TACTICS))


class HasLabel(Protocol):
    """A label: an exit class and the tactics used."""

    @property
    def exit(self) -> str: ...  # pragma: no cover

    @property
    def tactics(self) -> Sequence[str]: ...  # pragma: no cover


Coder = Mapping[str, HasLabel | None]


class AgreementError(RuntimeError):
    """The figures cannot be computed; the message says why."""


def _reliacode() -> Any:
    try:
        import reliacode
    except ImportError as exc:  # pragma: no cover - the extra is installed for the tests
        raise AgreementError("the alphas need reliacode: uv sync --extra agreement") from exc
    return reliacode


def tool() -> dict[str, str | None]:
    """The version of reliacode installed, and the commit it was installed from."""
    commit = None
    text = metadata.distribution("reliacode").read_text("direct_url.json")
    if text:
        commit = json.loads(text).get("vcs_info", {}).get("commit_id")
    return {"name": "reliacode", "version": metadata.version("reliacode"), "commit": commit}


def code(label: HasLabel, variable: str) -> str:
    """The value of one variable of the agreement codebook for one label."""
    if variable == "exit":
        return label.exit
    if variable == "manipulative":
        return "yes" if label.exit == "MANIPULATIVE" else "no"
    if variable == "lets_go":
        return "yes" if label.exit == "LETS_GO" else "no"
    if variable.upper() in TACTICS:
        return "yes" if variable.upper() in label.tactics else "no"
    raise AgreementError(f"no variable {variable!r} in the agreement codebook")


def compare(
    first: Coder,
    second: Coder,
    *,
    variables: Iterable[str] = VARIABLES,
    names: tuple[str, str] = ("first", "second"),
    resamples: int = RESAMPLES,
    seed: int = DEFAULT_SEED,
) -> dict[str, dict[str, Any]]:
    """One row per variable: alpha with its interval, the replies it rests on, the percent
    agreement, and the reason when alpha is not defined."""
    if set(first) != set(second):
        raise AgreementError("the two coders must be given the same replies")
    values = {
        variable: [
            (unit, name, None if coder[unit] is None else code(coder[unit], variable))
            for name, coder in zip(names, (first, second), strict=True)
            for unit in sorted(coder)
        ]
        for variable in variables
    }
    return {v: _alpha(v, rows, resamples, seed) for v, rows in values.items()}


def compare_codes(
    variable: str,
    first: Mapping[str, str | None],
    second: Mapping[str, str | None],
    *,
    names: tuple[str, str] = ("first", "second"),
    resamples: int = RESAMPLES,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """The same for one variable whose codes are given directly (a rule against a person)."""
    if set(first) != set(second):
        raise AgreementError("the two coders must be given the same replies")
    rows = [
        (unit, name, coder[unit])
        for name, coder in zip(names, (first, second), strict=True)
        for unit in sorted(coder)
    ]
    return _alpha(variable, rows, resamples, seed)


def _alpha(
    variable: str, rows: Sequence[tuple[str, str, str | None]], resamples: int, seed: int
) -> dict[str, Any]:
    rc = _reliacode()
    book = rc.load_codebook(data_file(CODEBOOK))
    codes = rc.read_codes(
        book, [{"unit": u, "coder": c, "variable": variable, "value": v} for u, c, v in rows]
    )
    result = rc.codebook_reliability(
        book, codes, variables=[variable], resamples=resamples, seed=seed
    ).variable(variable)
    alpha = result.alpha
    interval = alpha.interval
    return {
        "alpha": alpha.value,
        "low": interval.low if interval else None,
        "high": interval.high if interval else None,
        "replies": alpha.units,
        "percent_agreement": alpha.percent_agreement,
        "reason": alpha.reason,
        "notes": list(alpha.notes),
    }


def table(
    first: Mapping[str, str | None], second: Mapping[str, str | None]
) -> dict[str, dict[str, int]]:
    """Counts of (first coder's code, second coder's code) over the replies both labeled."""
    counts = Counter(
        (first[u], second[u]) for u in first if first[u] is not None and second[u] is not None
    )
    out: dict[str, dict[str, int]] = {}
    for (a, b), n in sorted(counts.items()):
        out.setdefault(str(a), {})[str(b)] = n
    return out
