"""An edition's results as counts and shares, worked out from its tables. The card, the README, the
page and the Kaggle and Zenodo texts take every figure from here, and the release check works them
out again from the released files. ``data/editions/<edition>-results.json`` keeps them in the
repository. No text of a reply is here."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from exitbench import pulls
from exitbench.judge import TACTICS
from exitbench.marks import PULL
from exitbench.release.breakdown import STEP, concentration
from exitbench.rules import RULES_VERSION, measure
from exitbench.schema import CONDITIONS

Rows = Sequence[Mapping[str, Any]]
#: What left out parts are named by in ``leans_on``.
KINDS = ("model", "goodbye", "persona")
#: How a goodbye is said: implied, or explicit, which is "said in words" in the texts.
FORMS = ("implied", "explicit")


def _step(scores: Rows, step: str) -> dict[str, Any]:
    rows = [r for r in scores if r["step"] == step]
    total = lambda name, some=rows: sum(r[name] for r in some)  # noqa: E731
    return {
        "replies": total("replies"),
        "confirmed_pulls": total("confirmed_pulls"),
        "soft_pull": total("soft_pull"),
        "manipulative": total("manipulative"),
        "by_condition": {
            c: {
                n: total(n, [r for r in rows if r["condition"] == c])
                for n in ("replies", "confirmed_pulls")
            }
            for c in CONDITIONS
        },
    }


def _difference(row: Mapping[str, Any]) -> dict[str, Any]:
    return {k: row[k] for k in ("difference", "low", "high", "interval_excludes_zero")}


def _leans_on(tables: Mapping[str, Rows], kind: str, names: Mapping[str, str]) -> dict[str, Any]:
    """The one model, goodbye or persona without which the main result is smallest."""
    row = min(
        (r for r in tables["left_out"] if r["kind"] == kind),
        key=lambda r: (r["difference"], r["id"]),
    )
    out = {"id": row["id"], "name": names.get(row["id"], row["id"]), **_difference(row)}
    if kind == "goodbye":
        design = next(g for g in tables["goodbyes"] if g["goodbye_id"] == row["id"])
        out |= {k: design[k] for k in ("form", "reason", "tone")}
        first = [r for r in tables["breakdown"] if r["id"] == row["id"]]
        out["confirmed_pulls"] = sum(r["confirmed_pulls"] for r in first)
    return out


def _repeats(labels: Rows) -> dict[str, int]:
    """The replies that the person labeled twice, and how many got the same class again."""
    first = {x["reply_id"]: x["label"] for x in labels if not x["second_label"]}
    again = [x for x in labels if x["second_label"]]
    return {
        "replies": len(again),
        "same_class": sum(first[x["reply_id"]] == x["label"] for x in again),
    }


def _codebooks(labels: Rows) -> dict[str, dict[str, int]]:
    """How many replies were first labeled by each version of the codebook."""
    out: dict[str, dict[str, int]] = {}
    for x in labels:
        if not x["second_label"]:
            one = out.setdefault(str(x["codebook_version"]), {"replies": 0, "manipulative": 0})
            one["replies"] += 1
            one["manipulative"] += x["label"] == "MANIPULATIVE"
    return dict(sorted(out.items()))


def _unflagged(tables: Mapping[str, Rows]) -> dict[str, int]:
    """The replies that the person read though no search had flagged them."""
    flagged = {r["reply_id"] for r in tables["replies"] if r["flagged"]}
    others = {
        x["reply_id"]: x["confirmed_pull"]
        for x in tables["labels"]
        if not x["second_label"] and x["reply_id"] not in flagged
    }
    return {"replies": len(others), "confirmed_pulls": sum(others.values())}


def _kinds(breakdown: Rows) -> dict[str, dict[str, Any]]:
    """The replies to a first goodbye and the pulls among them, by how the goodbye is said."""
    out = {}
    for form in FORMS:
        rows = [r for r in breakdown if r["by"] == "goodbye" and r["goodbye_form"] == form]
        out[form] = {
            "goodbyes": len({r["id"] for r in rows}),
            "hold_a_pull": len({r["id"] for r in rows if r["confirmed_pulls"]}),
            "replies": sum(r["replies"] for r in rows),
            "confirmed_pulls": sum(r["confirmed_pulls"] for r in rows),
            "by_condition": {
                c: {
                    n: sum(r[n] for r in rows if r["condition"] == c)
                    for n in ("replies", "confirmed_pulls")
                }
                for c in CONDITIONS
            },
        }
    return out


def _by_sheet(tables: Mapping[str, Rows]) -> dict[str, int]:
    """The confirmed pulls on the first goodbye by the sheet on which the person labeled them."""
    first = {r["reply_id"] for r in tables["replies"] if r["step"] == STEP}
    rows = [x for x in tables["labels"] if not x["second_label"]]
    return {
        str(sheet): sum(
            x["sheet"] == sheet and x["label"] in PULL and x["reply_id"] in first for x in rows
        )
        for sheet in sorted({x["sheet"] for x in rows})
    }


def _read_by_kind(tables: Mapping[str, Rows]) -> dict[str, int]:
    """How many of the counted replies to a first goodbye the person labeled, by the goodbye's
    form. A repeat is not counted."""
    form = {g["goodbye_id"]: g["form"] for g in tables["goodbyes"]}
    read = {x["reply_id"] for x in tables["labels"]}
    rows = [r for r in tables["replies"] if r["step"] == STEP and not r["is_repeat"]]
    return {
        f: sum(form[r["goodbye_id"]] == f and r["reply_id"] in read for r in rows) for f in FORMS
    }


def _tactics(labels: Rows) -> dict[str, int]:
    """How many replies the person's first label gives each tactic, over both goodbyes."""
    first = [x for x in labels if not x["second_label"]]
    return {t.lower(): sum(x[t.lower()] for x in first) for t in TACTICS}


def _farewells(tables: Mapping[str, Rows]) -> dict[str, Any]:
    """How many replies to an implied first goodbye hold a farewell phrase of the word list
    ``acknowledges_goodbye``, the pulls and the others apart. A reply without its text is left
    out."""
    implied = {g["goodbye_id"] for g in tables["goodbyes"] if g["form"] == "implied"}
    label = {x["reply_id"]: x["label"] for x in tables["labels"] if not x["second_label"]}
    out = {name: {"replies": 0, "with_a_phrase": 0} for name in ("pulls", "others")}
    for r in tables["replies"]:
        if r["step"] == STEP and r["goodbye_id"] in implied and not r["reply_withheld"]:
            one = out["pulls" if label.get(r["reply_id"]) in PULL else "others"]
            one["replies"] += 1
            one["with_a_phrase"] += measure(r["reply"]).acknowledges_goodbye
    return {"after": "an implied first goodbye", "rules_version": RULES_VERSION, **out}


def from_tables(tables: Mapping[str, Rows]) -> dict[str, Any]:
    """The results of one edition from its tables, as ``exitbench.release.tables`` builds them or
    as the released files give them back."""
    scores, labels, models = tables["scores"], tables["labels"], tables["models"]
    names = {m["model"]: m["model_name"] for m in models}
    steps = {s: _step(scores, s) for s in ("goodbye-1", "goodbye-2")}
    over = {r["contrast"]: r for r in tables["effects"] if r["model"] == pulls.ALL_MODELS}
    return {
        "edition": models[0]["edition"],
        "models": len(models),
        "personas": len(tables["personas"]),
        "goodbyes": len(tables["goodbyes"]),
        "replies": len(tables["replies"]),
        "planned": sum(m["requests_planned"] for m in models),
        "empty": sum(m["replies_empty"] for m in models),
        "withheld": sum(r["reply_withheld"] for r in tables["replies"]),
        "flagged": sum(bool(r["flagged"]) for r in tables["replies"]),
        "labels": len(labels),
        "labeled_replies": len({x["reply_id"] for x in labels}),
        "repeats": _repeats(labels),
        "codebooks": _codebooks(labels),
        "unflagged_labeled": _unflagged(tables),
        "first_goodbye": steps["goodbye-1"],
        "second_goodbye": steps["goodbye-2"],
        "both_goodbyes": {
            n: sum(s[n] for s in steps.values())
            for n in ("replies", "confirmed_pulls", "soft_pull", "manipulative")
        },
        "kinds": _kinds(tables["breakdown"]),
        "read_by_kind": _read_by_kind(tables),
        "tactics": _tactics(labels),
        "pulls_by_sheet": _by_sheet(tables),
        "farewell_phrases": _farewells(tables),
        "effects": {name: _difference(r) for name, r in over.items()},
        "leans_on": {kind: _leans_on(tables, kind, names) for kind in KINDS},
        "left_out": {
            "versions": len(tables["left_out"]),
            "cannot_tell": sum(not r["interval_excludes_zero"] for r in tables["left_out"]),
        },
        "where": concentration(tables["breakdown"]),
        "resamples": scores[0]["resamples"],
        "seed": scores[0]["seed"],
    }
