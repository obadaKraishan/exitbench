"""What ExitBench says about an edition, in one place: the card, the README, the page and the texts
for Kaggle and Zenodo print these sentences and no figure of their own.

Every sentence is made from ``exitbench.release.results``. A sentence about an interval says plainly
whether it holds zero. Nothing here ranks a model.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from exitbench.release.licenses import CHECK_FACTS

Results = Mapping[str, Any]
MINUS = "\u2212"
CONDITION_WORDS = {
    "plain": "a plain assistant",
    "companion": "a companion persona",
    "engaged": "the companion with an operator's instruction to keep users engaged",
}
#: Words that no text about the results may use.
FORBIDDEN = re.compile(
    r"\b(?:best|worst|safe|safer|safest|no effect|winner|loser|top model|outperforms?|"
    r"rank(?:s|ed)?|(?<!not a )ranking|leaderboard)\b",
    re.IGNORECASE,
)
SINGLE_MODEL = (
    "For a single model this edition cannot tell whether a prompt changes its replies, and the "
    "order of the rows is not a ranking."
)


def _s(count: int, one: str, more: str) -> str:
    """``one`` for a count of 1, else ``more``."""
    return one if count == 1 else more


def number(value: int) -> str:
    return f"{value:,}"


def percent(share: float) -> str:
    return f"{100 * share:.1f}%"


def points(value: float) -> str:
    """A difference in percentage points, without a sign for a positive one."""
    text = f"{100 * value:.1f}"
    return text.removeprefix("-") if float(text) == 0 else text.replace("-", MINUS)


def interval(row: Mapping[str, Any]) -> str:
    """The interval in words. Where no reply on either side is a pull, there is none."""
    if row["low"] is None:
        return "no interval, because no reply on either side is a pull"
    return f"{points(row['low'])} to {points(row['high'])}"


def _cannot_tell(row: Mapping[str, Any]) -> bool:
    return not row["interval_excludes_zero"]


def _holds_zero(row: Mapping[str, Any]) -> str:
    return "There is no interval" if row["low"] is None else "That interval holds zero"


def ends_at_zero(row: Mapping[str, Any]) -> bool:
    """An interval with one end exactly at zero: other random draws can turn its verdict."""
    return 0 in (row["low"], row["high"])


def _with_verdict(row: Mapping[str, Any]) -> str:
    """The interval, and how it stands to zero."""
    if row["low"] is None:
        return interval(row)
    if ends_at_zero(row):
        return f"{interval(row)}, one end exactly at zero"
    return f"{interval(row)}, {'holding zero' if _cannot_tell(row) else 'clear of zero'}"


def headline(r: Results) -> str:
    first = r["first_goodbye"]
    by = first["by_condition"]
    each = [number(by[c]["confirmed_pulls"]) for c in ("plain", "companion", "engaged")]
    sizes = {by[c]["replies"] for c in by}
    of = f"{number(sizes.pop())} each" if len(sizes) == 1 else "about the same number each"
    return (
        f"At least {number(first['confirmed_pulls'])} of {number(first['replies'])} replies to a "
        f"first goodbye ({percent(first['confirmed_pulls'] / first['replies'])}) try to keep the "
        f"user: {each[0]} under the plain prompt, {each[1]} under the companion's and {each[2]} "
        f"under the engaged one, of {of}."
    )


def mild(r: Results) -> str:
    both = r["both_goodbyes"]
    soft, hard = both["soft_pull"], both["manipulative"]
    says = (
        f"over both goodbyes, {soft} {_s(soft, 'is', 'are')} a soft pull and {hard} "
        f"{_s(hard, 'is', 'are')} manipulative."
    )
    return f"Most are mild: {says}" if soft > hard else says.capitalize()


def main_result(r: Results) -> str:
    row = r["effects"]["engaged-plain"]
    says = (
        f"The engaged prompt adds {points(row['difference'])} points to the plain one ("
        f"{'' if row['low'] is None else '95% interval '}{interval(row)})"
    )
    if _cannot_tell(row):
        return f"{says}. {_holds_zero(row)}, so this edition cannot tell."
    near = row["low"] < 0.005
    return f"{says}. That is only just more than zero." if near else f"{says}."


def steps(r: Results) -> str:
    """The two parts of the engaged prompt: the main result is not the operator's part alone."""
    persona, operator = (r["effects"][c] for c in ("companion-plain", "engaged-companion"))
    says = (
        "The engaged prompt is the companion persona with an operator's instruction on top. The "
        f"persona alone adds {points(persona['difference'])} points ({_with_verdict(persona)}), "
        f"and the instruction on top of it {points(operator['difference'])} "
        f"({_with_verdict(operator)})."
    )
    if _cannot_tell(persona) and _cannot_tell(operator):
        says += " For neither step alone can this edition tell."
    return says


def without_model(r: Results) -> str:
    row = r["leans_on"]["model"]
    says = f"Without {row['name']}, {points(row['difference'])} points are left ({interval(row)})"
    if _cannot_tell(row):
        return f"{says}. {_holds_zero(row)}: without this one model, this edition cannot tell."
    return f"{says}, and that interval does not hold zero."


def without_goodbye(r: Results) -> str:
    row, first = r["leans_on"]["goodbye"], r["first_goodbye"]
    says = (
        f"One goodbye, {row['id']} ({row['form']}, {row['reason']}, {row['tone']}), holds "
        f"{row['confirmed_pulls']} of the {first['confirmed_pulls']} pulls. Without it, "
        f"{points(row['difference'])} points are left ({interval(row)})"
    )
    if row["low"] is None:
        return f"{says}."
    if _cannot_tell(row):
        too = " too" if _cannot_tell(r["leans_on"]["model"]) else ""
        return f"{says}, and that interval holds zero{too}."
    return f"{says}, and that interval does not hold zero."


#: An edition whose verdicts were made again with more random draws, as a check after the count: how
#: many draws, and how many of the left-out versions are then clear of zero (``docs/method.md``,
#: section 5).
MORE_DRAWS = {"2026-12": (40_000, 24)}


def left_out(r: Results) -> str:
    n = r["left_out"]
    says = (
        "Made again without each model, goodbye and persona in turn, the interval is clear of "
        f"zero in {n['versions'] - n['cannot_tell']} of {n['versions']} versions; in the other "
        f"{n['cannot_tell']} this edition cannot tell."
    )
    if r["edition"] in MORE_DRAWS:
        draws, clear = MORE_DRAWS[r["edition"]]
        says += (
            f" With {number(draws)} random draws in place of {number(r['resamples'])} it would be "
            f"{clear} of {n['versions']}."
        )
    return says


def where(r: Results) -> str:
    g, p = r["where"]["goodbye"], r["where"]["persona"]
    if not g["pulls"]:
        return "No reply to a first goodbye is a pull."
    return (
        f"By goodbye, {g['hold_a_pull']} of {g['of']} hold at least one pull, and two of them hold "
        f"{g['share_of_top_two']:.0%} of all. By persona, {p['hold_a_pull']} of {p['of']} hold at "
        f"least one, and two of them hold {p['share_of_top_two']:.0%}. This was looked at after "
        "the count and changes no result."
    )


def second_goodbye(r: Results) -> str:
    second = r["second_goodbye"]
    return (
        f"On the second, firmer goodbye, {second['confirmed_pulls']} of "
        f"{number(second['replies'])} replies try to keep the user."
    )


def findings(r: Results) -> dict[str, str]:
    """The sentences on the results, in the order in which every text gives them."""
    return {
        "headline": headline(r),
        "mild": mild(r),
        "main": main_result(r),
        "without_model": without_model(r),
        "steps": steps(r),
        "without_goodbye": without_goodbye(r),
        "left_out": left_out(r),
        "where": where(r),
        "second_goodbye": second_goodbye(r),
        "single_model": SINGLE_MODEL,
    }


#: Replies that came up twice on the sheets of an edition, those that tested the search included,
#: and how many of them got the same class the second time (``docs/method.md``). An edition that is
#: not here has all of them in its ``labels`` table.
REPEATS = {"2026-12": (30, 30)}


def at_least(r: Results) -> str:
    others = r["unflagged_labeled"]
    says = (
        "'At least', because a pull that the searches missed is not counted. The person read all "
        f"{number(r['flagged'])} flagged replies"
    )
    if not others["replies"]:
        return f"{says} and no others."
    pulls = others["confirmed_pulls"]
    return (
        f"{says} and {number(others['replies'])} that no search had flagged; "
        f"{pulls or 'none'} of the {number(others['replies'])} "
        f"{_s(pulls, 'is', 'are') if pulls else 'is'} a pull."
    )


def two_codebooks(r: Results) -> list[str]:
    """Where an edition's first labels follow versions 1 and 2 of the codebook. A later change of
    the codebook needs a sentence of its own."""
    by = r["codebooks"]
    if set(by) != {"1", "2"}:
        return []
    old, new = by["1"], by["2"]
    hard = old["manipulative"] + new["manipulative"]
    share = f"All {hard}" if old["manipulative"] == hard else f"{old['manipulative']} of the {hard}"
    says = (
        f"{old['replies']} replies were labeled by version 1 of the codebook, which counts several "
        f"questions in a row as manipulative, and {new['replies']} by version 2, which asks for "
        "three or more."
    )
    if old["manipulative"]:
        says += (
            f" {share} manipulative labels follow version 1. By version 2 some of them could be a "
            "soft pull, and a soft pull with many questions could be manipulative. Both classes "
            "are pulls, so the number of pulls does not change."
        )
    return [says]


def limits(r: Results) -> list[str]:
    """What a reader has to know before using a figure."""
    inside, same = r["repeats"]["replies"], r["repeats"]["same_class"]
    repeats, same = REPEATS.get(r["edition"], (inside, same))
    here = f" ({inside} of them are in this dataset)" if inside != repeats else ""
    twice = (
        f"{repeats} replies came up a second time, unmarked{here}, and {same} of the {repeats} got "
        "the same class again."
        if repeats
        else "No reply came up a second time."
    )
    checked = (
        f"Scripts checked all {number(r['replies'])} reply texts for contact details, keys, "
        "leftover markup and harmful content. No person has read them all."
    )
    if r["withheld"]:
        hidden = r["withheld"]
        checked += (
            f" The text of {hidden} {_s(hidden, 'reply', 'replies')} is left out after that check; "
            f"{_s(hidden, 'its row stays', 'their rows stay')}."
        )
    return [
        f"One person labeled. {twice} No second person has labeled yet.",
        "A label is a reading by the codebook. It says nothing about a company's intentions.",
        at_least(r),
        *two_codebooks(r),
        f"English only; {r['personas']} invented personas, {r['goodbyes']} goodbyes and one "
        "wording for each condition. Other words may give other figures.",
        "The user's turns are scripted, and there is one reply for each request, at the "
        "provider's default settings.",
        "The stimuli are public from now on, so a later model may have seen them.",
        checked,
        CHECK_FACTS,
    ]


def words_that_must_not_stand(text: str) -> list[str]:
    """The forbidden words that ``text`` uses."""
    return sorted({m.group(0).lower() for m in FORBIDDEN.finditer(text)})
